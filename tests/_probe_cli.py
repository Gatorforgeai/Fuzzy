import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy import cli


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        data_root = tmp_path / "data"
        prompt_ok = tmp_path / "task.md"
        prompt_ok.write_text(
            "Design a lightweight telescope focuser board.\n"
            "- Width must be at most 6.7 inches.\n"
            "- Thickness must not exceed 1.0 inch.\n",
            encoding="utf-8",
        )
        prompt_empty = tmp_path / "empty.md"
        prompt_empty.write_text("   \n", encoding="utf-8")

        cfg_path = ROOT / "config.example.yaml"

        # 1. Parser builds cleanly
        parser = cli.build_parser()
        assert parser is not None

        # 2. lint PASS on valid prompt
        rc_ok = cli.main(["lint", str(prompt_ok), "--config", str(cfg_path)])
        assert rc_ok == 0, f"Expected lint rc=0, got {rc_ok}"

        # 3. lint BLOCK on empty prompt
        rc_block = cli.main(["lint", str(prompt_empty), "--config", str(cfg_path)])
        assert rc_block == 2, f"Expected lint rc=2 for empty prompt, got {rc_block}"

        # 4. run --dry-run creates run directory, brief.md, viewer.html without network
        rc_run = cli.main([
            "run",
            str(prompt_ok),
            "--profile",
            "mechanical",
            "--n",
            "6",
            "--dry-run",
            "--config",
            str(cfg_path),
            "--data-root",
            str(data_root),
            "--title",
            "Dry Run Focuser",
        ])
        assert rc_run == 0, f"Expected dry-run rc=0, got {rc_run}"

        runs_root = data_root / "runs"
        assert runs_root.is_dir(), f"Expected runs dir at {runs_root}"
        run_dirs = [p for p in runs_root.iterdir() if p.is_dir()]
        assert len(run_dirs) == 1, f"Expected 1 run dir, found {run_dirs}"
        run_id = run_dirs[0].name
        assert (run_dirs[0] / "viewer.html").is_file(), "viewer.html missing after dry-run"
        assert (run_dirs[0] / "brief.md").is_file(), "brief.md missing after dry-run"
        assert (run_dirs[0] / "bundle.json").is_file(), "bundle.json missing after dry-run (breaks fuzzy serve!)"
        import json as _json
        bdata = _json.loads((run_dirs[0] / "bundle.json").read_text(encoding="utf-8"))
        assert len(bdata.get("candidates") or []) >= 1, "dry-run must seed placeholder candidates for immediate viewer/serve testing"
        assert (data_root / "fuzzy.sqlite").is_file(), "fuzzy.sqlite must be auto-ingested after run"
        first_cid = bdata["candidates"][0]["candidate_id"]

        # 5. report regenerates viewer.html & bundle.json offline
        rc_rep = cli.main(["report", run_id, "--config", str(cfg_path), "--data-root", str(data_root)])
        assert rc_rep == 0, f"Expected report rc=0, got {rc_rep}"
        assert (run_dirs[0] / "bundle.json").is_file(), "bundle.json missing after report"

        # 6. rerun --dry-run with --roster frosty creates second run linked to first
        rc_rerun = cli.main([
            "rerun",
            run_id,
            "--n",
            "6",
            "--roster",
            "frosty",
            "--dry-run",
            "--config",
            str(cfg_path),
            "--data-root",
            str(data_root),
        ])
        assert rc_rerun == 0, f"Expected rerun --roster frosty rc=0, got {rc_rerun}"
        run_dirs2 = [p for p in runs_root.iterdir() if p.is_dir()]
        assert len(run_dirs2) == 2, f"Expected 2 run dirs after rerun, found {len(run_dirs2)}"

        # 6b. unknown --roster fails with rc=2
        rc_bad_roster = cli.main([
            "run", str(prompt_ok), "--roster", "bogus_roster", "--dry-run",
            "--config", str(cfg_path), "--data-root", str(data_root),
        ])
        assert rc_bad_roster == 2, f"Expected rc=2 for bogus roster, got {rc_bad_roster}"

        # 6c. develop subcommand works IMMEDIATELY on auto-ingested dry-run candidate (no manual ingest!)
        dev_out = tmp_path / "idea_dev.md"
        rc_dev = cli.main([
            "develop", run_id, first_cid, "--out", str(dev_out), "--project", "Telescope",
            "--data-root", str(data_root),
        ])
        assert rc_dev == 0 and dev_out.is_file() and "[DRY RUN]" in dev_out.read_text(encoding="utf-8")

        # 7. missing run_id returns 2 and does NOT create an empty run dir
        rc_missing = cli.main(["report", "nonexistent-run-id", "--config", str(cfg_path), "--data-root", str(data_root)])
        assert rc_missing == 2, f"Expected rc=2 for missing run_id, got {rc_missing}"
        assert not (runs_root / "nonexistent-run-id").exists(), "missing report should not create run dir"

        # 8. serve subcommand parser + loopback host validation
        ns_srv = parser.parse_args(["serve", "--port", "8765", "--host", "127.0.0.1", "--run", run_id])
        assert ns_srv.command == "serve" and ns_srv.port == 8765 and ns_srv.run == run_id
        rc_bad_host = cli.main(["serve", "--host", "0.0.0.0", "--port", "8765", "--data-root", str(data_root)])
        assert rc_bad_host == 2, f"Expected rc=2 for non-loopback serve host, got {rc_bad_host}"

        # 9. FUZZY-DEF-04: omitting --data-root honors cfg.paths.data_root
        cfg_custom = tmp_path / "custom.yaml"
        custom_root = tmp_path / "from_cfg_paths"
        cfg_custom.write_text(
            cfg_path.read_text(encoding="utf-8").replace(
                'data_root: "./fuzzy_data"',
                f'data_root: "{custom_root.as_posix()}"',
            ),
            encoding="utf-8",
        )
        rc_cfg_dr = cli.main(["run", str(prompt_ok), "--dry-run", "--config", str(cfg_custom)])
        assert rc_cfg_dr == 0 and (custom_root / "fuzzy.sqlite").is_file(), "FUZZY-DEF-04: cfg.paths.data_root ignored!"

        # 10. _resolve_data_root accepts PathLike values in args, cfg.paths.data_root, and cfg.data_root
        import argparse
        ns_none = argparse.Namespace(data_root=None)
        assert cli._resolve_data_root(ns_none, {"paths": {"data_root": custom_root}}) == custom_root
        assert cli._resolve_data_root(ns_none, {"data_root": custom_root}) == custom_root
        assert cli._resolve_data_root(argparse.Namespace(data_root=custom_root), None) == custom_root

    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
