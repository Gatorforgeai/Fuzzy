import argparse
import asyncio
import json
import os
import re
import sys
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from fuzzy.config import load_config, build_sampling_plan, select_model_roster
except ImportError:
    from config import load_config, build_sampling_plan, select_model_roster

try:
    from fuzzy.preflight import lint_prompt
except ImportError:
    from preflight import lint_prompt

try:
    from fuzzy.storage import RunStore
except ImportError:
    from storage import RunStore

try:
    from fuzzy.database import FuzzyDB
except ImportError:
    from database import FuzzyDB

try:
    from fuzzy.arbiter import ArbiterError
except ImportError:
    from arbiter import ArbiterError

try:
    from fuzzy.runner import run_live_pipeline, build_report_from_store, redact_error
except ImportError:
    from runner import run_live_pipeline, build_report_from_store, redact_error

try:
    from fuzzy.viewer import write_viewer
except ImportError:
    from viewer import write_viewer

try:
    from fuzzy.server import serve_runs
except ImportError:
    from server import serve_runs


_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class _DryRunSpec:
    __slots__ = ("model_id", "stratum", "temperature", "min_p", "seed")

    def __init__(self, model_id, stratum, temperature, min_p, seed):
        self.model_id = model_id
        self.stratum = stratum
        self.temperature = temperature
        self.min_p = min_p
        self.seed = seed


def _err(msg: str) -> None:
    print(redact_error(msg), file=sys.stderr)


def _resolve_config_path(explicit: str | None) -> str | None:
    if explicit is not None:
        return explicit
    if Path("config.local.yaml").is_file():
        return "config.local.yaml"
    if Path("config.yaml").is_file():
        return "config.yaml"
    return None


def _coerce_path(val: Any) -> Path | None:
    if isinstance(val, (str, os.PathLike)):
        s = os.fspath(val)
        if isinstance(s, str) and s.strip():
            return Path(s)
    return None


def _resolve_data_root(args: argparse.Namespace, cfg: Any) -> Path:
    p = _coerce_path(getattr(args, "data_root", None))
    if p is not None:
        return p
    if cfg is not None:
        paths = cfg.get("paths") if isinstance(cfg, Mapping) else getattr(cfg, "paths", None)
        pr = paths.get("data_root") if isinstance(paths, Mapping) else getattr(paths, "data_root", None)
        p = _coerce_path(pr)
        if p is not None:
            return p
        dr = cfg.get("data_root") if isinstance(cfg, Mapping) else getattr(cfg, "data_root", None)
        p = _coerce_path(dr)
        if p is not None:
            return p
    return Path("./fuzzy_data")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fuzzy")
    sub = parser.add_subparsers(dest="command", required=True)

    p_lint = sub.add_parser("lint")
    p_lint.add_argument("prompt_file")
    p_lint.add_argument("--config", default=None)

    p_run = sub.add_parser("run")
    p_run.add_argument("prompt_file")
    p_run.add_argument("--profile", choices=["software", "mechanical", "culinary", "recipe", "general"], default=None)
    p_run.add_argument("--n", type=int, default=None)
    p_run.add_argument("--policy", choices=["ladder", "uniform", "perspectives"], default=None)
    p_run.add_argument("--no-scout", action="store_true")
    p_run.add_argument("--skip-baselines", action="store_true")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument(
        "--render-cad",
        action="store_true",
        help="Opt in to executing model-generated build123d Python locally for mechanical CAD previews (unsandboxed; API keys scrubbed from subprocess env).",
    )
    p_run.add_argument("--config", default=None)
    p_run.add_argument("--data-root", default=None)
    p_run.add_argument("--title", default=None)
    p_run.add_argument("--roster", default=None)

    p_report = sub.add_parser("report")
    p_report.add_argument("run_id")
    p_report.add_argument("--config", default=None)
    p_report.add_argument("--data-root", default=None)

    p_rerun = sub.add_parser("rerun")
    p_rerun.add_argument("run_id")
    p_rerun.add_argument("--profile", choices=["software", "mechanical", "culinary", "recipe", "general"], default=None)
    p_rerun.add_argument("--n", type=int, default=None)
    p_rerun.add_argument("--policy", choices=["ladder", "uniform", "perspectives"], default=None)
    p_rerun.add_argument("--no-scout", action="store_true")
    p_rerun.add_argument("--skip-baselines", action="store_true")
    p_rerun.add_argument("--dry-run", action="store_true")
    p_rerun.add_argument(
        "--render-cad",
        action="store_true",
        help="Opt in to executing model-generated build123d Python locally for mechanical CAD previews (unsandboxed; API keys scrubbed from subprocess env).",
    )
    p_rerun.add_argument("--config", default=None)
    p_rerun.add_argument("--data-root", default=None)
    p_rerun.add_argument("--roster", default=None)

    p_develop = sub.add_parser("develop")
    p_develop.add_argument("run_id")
    p_develop.add_argument("candidate_id")
    p_develop.add_argument("--out", default=None)
    p_develop.add_argument("--project", default=None)
    p_develop.add_argument("--rationale", default=None)
    p_develop.add_argument("--config", default=None)
    p_develop.add_argument("--data-root", default=None)

    p_serve = sub.add_parser("serve")
    p_serve.add_argument("--run", default=None)
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--open", action="store_true")
    p_serve.add_argument("--config", default=None)
    p_serve.add_argument("--data-root", default=None)

    return parser


def _read_prompt(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def _write_outputs(run_dir: Path, brief_md: str, bundle: Any, data_root: Path | None = None) -> None:
    if isinstance(bundle, dict):
        (run_dir / "bundle.json").write_text(
            json.dumps(bundle, indent=2, ensure_ascii=True, default=str),
            encoding="utf-8",
        )
    (run_dir / "brief.md").write_text(brief_md, encoding="utf-8")
    write_viewer(bundle, run_dir / "viewer.html")
    if data_root is not None and isinstance(bundle, dict) and bundle.get("run_id"):
        with FuzzyDB(data_root / "fuzzy.sqlite") as db:
            db.ingest_run_bundle(bundle)


def _do_run(args: argparse.Namespace, prompt_text: str, parent_run_id: str | None = None) -> int:
    try:
        try:
            cfg_path = _resolve_config_path(args.config)
            if cfg_path is None:
                cfg_path = "config.yaml"
            cfg = load_config(cfg_path)
        except ArbiterError as e:
            _err(str(e))
            return 3
        except Exception as e:
            _err(str(e))
            return 2
        if getattr(args, "roster", None) is not None:
            try:
                cfg = select_model_roster(cfg, args.roster)
            except ValueError as e:
                _err(str(e))
                return 2
            except ArbiterError as e:
                _err(str(e))
                return 3
        snap = cfg.model_dump(mode="json") if hasattr(cfg, "model_dump") else dict(cfg)
        if parent_run_id is not None:
            if not isinstance(snap, dict):
                _err("config_snapshot is not a dict")
                return 2
            snap["parent_run_id"] = parent_run_id
        try:
            lint_res = lint_prompt(prompt_text)
        except ArbiterError as e:
            _err(str(e))
            return 3
        except Exception as e:
            _err(str(e))
            return 2
        if lint_res.status == "BLOCK":
            _err("preflight BLOCK")
            return 2
        data_root = _resolve_data_root(args, cfg)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        run_id = f"run-{ts}-{uuid.uuid4().hex[:6]}"
        task_id = args.title if getattr(args, "title", None) else (Path(args.prompt_file).stem if getattr(args, "prompt_file", None) else (parent_run_id or "rerun"))
        profile = args.profile if args.profile is not None else "software"
        with RunStore(data_root, run_id) as store:
            store.save_run_meta(
                task_id=task_id,
                profile=profile,
                prompt=prompt_text,
                config_snapshot=snap,
                hard_constraints=lint_res.hard_constraints,
            )
            plan = build_sampling_plan(cfg, n_per_model=args.n, policy=args.policy)
            run_dir = store.run_dir
            if getattr(args, "dry_run", False):
                plan_specs = list(plan)[:3]
                if not plan_specs:
                    plan_specs = [_DryRunSpec("dry-run", "dry", 0.0, 0.9, 0)]
                for idx, spec in enumerate(plan_specs):
                    cid = f"DRY-{idx + 1:03d}"
                    store.append_candidate(
                        candidate_id=cid,
                        arm="fuzzy",
                        model_id=spec.model_id,
                        model_family=getattr(spec, "model_family", "dry-run"),
                        stratum=spec.stratum,
                        temperature=float(spec.temperature),
                        min_p=spec.min_p,
                        seed=int(spec.seed),
                        raw_text=(
                            f"[DRY RUN] Placeholder design proposal {idx + 1} for {task_id} "
                            f"({spec.model_id}, stratum={spec.stratum}, T={spec.temperature})."
                        ),
                        prompt_tokens=20,
                        completion_tokens=40,
                        latency_ms=1,
                    )
                bundle, brief_md = build_report_from_store(store, task_title=task_id)
                brief_md = f"Run ID: {run_id}\nTask: {task_id}\nPlan Count: {len(plan)}\n\n" + brief_md
                _write_outputs(run_dir, brief_md, bundle, data_root)
                print(run_id)
                print(str(run_dir / "brief.md"))
                print(str(run_dir / "viewer.html"))
                return 0
            try:
                bundle, brief_md = asyncio.run(
                    run_live_pipeline(
                        cfg, store, prompt_text, profile, lint_res.hard_constraints, plan, task_id,
                        no_scout=args.no_scout,
                        skip_baselines=args.skip_baselines,
                        render_cad=bool(getattr(args, "render_cad", False)),
                    )
                )
            except ArbiterError as e:
                _err(str(e))
                return 3
            _write_outputs(run_dir, brief_md, bundle, data_root)
            print(run_id)
            print(str(run_dir / "brief.md"))
            print(str(run_dir / "viewer.html"))
            return 0
    except ArbiterError as e:
        _err(str(e))
        return 3
    except Exception as e:
        _err(str(e))
        return 2


def _cmd_lint(args: argparse.Namespace) -> int:
    try:
        if args.config is not None:
            try:
                load_config(args.config)
            except ArbiterError as e:
                _err(str(e))
                return 3
            except Exception as e:
                _err(str(e))
                return 2
        try:
            prompt_text = _read_prompt(args.prompt_file)
        except (OSError, UnicodeDecodeError) as e:
            _err(str(e))
            return 2
        try:
            report = lint_prompt(prompt_text)
        except ArbiterError as e:
            _err(str(e))
            return 3
        except Exception as e:
            _err(str(e))
            return 2
        print(report.status)
        print(report.hard_constraints)
        print(report.warnings)
        print(report.blockers)
        if report.status == "BLOCK":
            return 2
        return 0
    except ArbiterError as e:
        _err(str(e))
        return 3
    except Exception as e:
        _err(str(e))
        return 2


def _cmd_run(args: argparse.Namespace) -> int:
    try:
        try:
            prompt_text = _read_prompt(args.prompt_file)
        except (OSError, UnicodeDecodeError) as e:
            _err(str(e))
            return 2
        return _do_run(args, prompt_text)
    except ArbiterError as e:
        _err(str(e))
        return 3
    except Exception as e:
        _err(str(e))
        return 2


def _cmd_report(args: argparse.Namespace) -> int:
    try:
        try:
            cfg_path = _resolve_config_path(args.config)
            cfg = load_config(cfg_path) if cfg_path is not None else None
        except ArbiterError as e:
            _err(str(e))
            return 3
        except Exception as e:
            _err(str(e))
            return 2
        data_root = _resolve_data_root(args, cfg)
        run_id = args.run_id
        if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id) or not (data_root / "runs" / run_id / "run.sqlite").is_file():
            _err("invalid or missing run_id")
            return 2
        with RunStore(data_root, run_id) as store:
            run_dir = store.run_dir
            bundle, brief_md = build_report_from_store(store)
            _write_outputs(run_dir, brief_md, bundle, data_root)
            print(run_id)
            print(str(run_dir / "brief.md"))
            print(str(run_dir / "viewer.html"))
            return 0
    except ArbiterError as e:
        _err(str(e))
        return 3
    except Exception as e:
        _err(str(e))
        return 2


def _cmd_rerun(args: argparse.Namespace) -> int:
    try:
        try:
            cfg_path = _resolve_config_path(args.config)
            if cfg_path is None:
                cfg_path = "config.yaml"
            cfg = load_config(cfg_path)
        except ArbiterError as e:
            _err(str(e))
            return 3
        except Exception as e:
            _err(str(e))
            return 2
        data_root = _resolve_data_root(args, cfg)
        run_id = args.run_id
        if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id) or not (data_root / "runs" / run_id / "prompt.md").is_file():
            _err("invalid or missing run_id")
            return 2
        try:
            prompt_text = (data_root / "runs" / run_id / "prompt.md").read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            _err(str(e))
            return 2
        return _do_run(args, prompt_text, parent_run_id=run_id)
    except ArbiterError as e:
        _err(str(e))
        return 3
    except Exception as e:
        _err(str(e))
        return 2


def _cmd_develop(args: argparse.Namespace) -> int:
    try:
        try:
            cfg_path = _resolve_config_path(args.config)
            cfg = load_config(cfg_path) if cfg_path is not None else None
        except ArbiterError as e:
            _err(str(e))
            return 3
        except Exception as e:
            _err(str(e))
            return 2
        data_root = _resolve_data_root(args, cfg)
        run_id = args.run_id
        candidate_id = args.candidate_id
        if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id) or not (data_root / "fuzzy.sqlite").is_file():
            _err("invalid or missing run_id")
            return 2
        out_p = Path(args.out) if args.out else (data_root / "development" / f"{run_id}_{candidate_id}_dev.md")
        try:
            with FuzzyDB(data_root / "fuzzy.sqlite") as db:
                md_text, out_path = db.export_development_brief(
                    run_id, candidate_id, output_path=out_p,
                    target_project=args.project or "", rationale=args.rationale or "",
                )
        except ValueError as e:
            _err(str(e))
            return 2
        print(str(out_path))
        return 0
    except ArbiterError as e:
        _err(str(e))
        return 3
    except Exception as e:
        _err(str(e))
        return 2


def _cmd_serve(args: argparse.Namespace) -> int:
    try:
        try:
            cfg_path = _resolve_config_path(args.config)
            cfg = load_config(cfg_path) if cfg_path is not None else None
        except ArbiterError as e:
            _err(str(e))
            return 3
        except Exception as e:
            _err(str(e))
            return 2
        data_root = _resolve_data_root(args, cfg)
        run_id = args.run
        if run_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
            _err("invalid or missing run_id")
            return 2
        host = args.host
        if host not in _LOOPBACK_HOSTS:
            _err("host must be loopback (one of %s)" % sorted(_LOOPBACK_HOSTS))
            return 2
        port = args.port
        if isinstance(port, bool) or not isinstance(port, int) or port < 0 or port > 65535:
            _err("port must be an int in 0..65535")
            return 2
        try:
            return serve_runs(data_root, host=host, port=port, run_id=run_id, open_browser=bool(args.open))
        except (ValueError, OSError) as e:
            _err(str(e))
            return 2
    except ArbiterError as e:
        _err(str(e))
        return 3
    except Exception as e:
        _err(str(e))
        return 2


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return int(e.code) if isinstance(e.code, int) else 2
    if args.command == "lint":
        return _cmd_lint(args)
    elif args.command == "run":
        return _cmd_run(args)
    elif args.command == "report":
        return _cmd_report(args)
    elif args.command == "rerun":
        return _cmd_rerun(args)
    elif args.command == "develop":
        return _cmd_develop(args)
    elif args.command == "serve":
        return _cmd_serve(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
