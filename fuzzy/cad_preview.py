# cad_preview.py  -  FUZZY-F04-CAD-PREVIEW
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path

_SENSITIVE_ENV_TOKENS = (
    "KEY",
    "TOKEN",
    "SECRET",
    "PASSWORD",
    "PASSWD",
    "CREDENTIAL",
    "AUTH",
    "COOKIE",
)


def _scrubbed_subprocess_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Return a copy of the environment with API keys/tokens/secrets removed."""
    src = os.environ if base_env is None else base_env
    return {
        k: v
        for k, v in src.items()
        if not any(tok in k.upper() for tok in _SENSITIVE_ENV_TOKENS)
    }

_WINDOWS_RESERVED = frozenset(
    n.upper() for n in (
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    )
)


@dataclass
class CadPreviewResult:
    candidate_id: str
    passed: bool
    stl_path: str | None
    glb_path: str | None
    step_path: str | None
    thumb_path: str | None
    bbox_mm: tuple[float, float, float] | None
    volume_mm3: float | None
    mass_g: float | None
    envelope_ok: bool | None
    error: str | None


def _run_f3d_thumbnail(
    f3d_executable: str,
    model_path: Path,
    png_path: Path,
    timeout_sec: int,
) -> bool:
    try:
        proc = subprocess.run(
            [f3d_executable, str(model_path), "--output=" + str(png_path), "--resolution=800,600"],
            env=_scrubbed_subprocess_env(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            timeout=timeout_sec,
        )
        return proc.returncode == 0 and png_path.is_file() and png_path.stat().st_size > 0
    except (OSError, subprocess.SubprocessError):
        return False


def extract_cad_block(text: str) -> str | None:
    """Return dedented Python code from a fenced python/py block, or None."""
    if not text:
        return None
    for m in re.finditer(r"```([a-zA-Z0-9_]*)\s*\n(.*?)```", text, re.DOTALL):
        if m.group(1).lower() in ("python", "py"):
            return textwrap.dedent(m.group(2))
    return None


def render_cad_candidate(
    candidate_id: str,
    cad_code: str,
    out_dir: str | Path,
    material_density_g_cm3: float = 1.27,
    max_bbox_mm: tuple[float, float, float] | None = None,
    f3d_executable: str | None = "f3d",
    timeout_sec: int = 45,
    python_executable: str | None = None,
) -> CadPreviewResult:
    # ---- validation (ValueError is the only thing allowed to escape) ----
    if not isinstance(candidate_id, str):
        raise ValueError("candidate_id must be a str")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", candidate_id):
        raise ValueError(
            "candidate_id must contain only alphanumeric, hyphen, underscore"
        )
    if candidate_id.upper() in _WINDOWS_RESERVED:
        raise ValueError(f"candidate_id {candidate_id!r} is a Windows reserved name")

    child_src = textwrap.dedent("""\
        import json, sys, traceback
        _g = {"__name__": "__candidate__"}
        trimesh_available = False
        try:
            import trimesh
            trimesh_available = True
        except Exception:
            pass
        try:
            with open("candidate.py", encoding="utf-8") as _f:
                _src = _f.read()
            exec(compile(_src, "candidate.py", "exec"), _g)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            sys.exit(1)
        cad = _g.get("cad")
        if cad is None:
            cad = _g.get("result")
        if cad is None:
            sys.stderr.write("cad / result not found in exec globals\\n")
            sys.exit(1)
        from build123d import export_stl, export_step, export_gltf
        export_stl(cad, "cad.stl")
        try:
            export_step(cad, "cad.step")
        except Exception:
            pass
        glb_ok = False
        try:
            export_gltf(cad, "cad.glb", binary=True)
            glb_ok = True
        except Exception:
            pass
        if not glb_ok and trimesh_available:
            try:
                trimesh.load("cad.stl").export("cad.glb")
                glb_ok = True
            except Exception:
                pass
        _sz = None
        try:
            bb = cad.bounding_box()
            sz = bb.size
            try:
                _sz = (float(sz.X), float(sz.Y), float(sz.Z))
            except AttributeError:
                try:
                    _sz = (float(sz.x), float(sz.y), float(sz.z))
                except AttributeError:
                    _sz = (float(sz[0]), float(sz[1]), float(sz[2]))
        except Exception:
            _sz = None
        volume_mm3 = None
        try:
            volume_mm3 = float(cad.volume)
        except Exception:
            pass
        if volume_mm3 is None and trimesh_available:
            try:
                volume_mm3 = float(trimesh.load("cad.stl").volume)
            except Exception:
                pass
        with open("cad_result.json", "w", encoding="utf-8") as _f:
            json.dump(
                {
                    "bbox_mm": list(_sz) if _sz else None,
                    "volume_mm3": volume_mm3,
                    "trimesh_available": trimesh_available,
                },
                _f,
            )
    """)

    try:
        out_path = Path(out_dir).resolve()
        out_path.mkdir(parents=True, exist_ok=True)
        py = python_executable or sys.executable

        with tempfile.TemporaryDirectory(dir=out_path, prefix="_cad_tmp_") as tmp_dir:
            tmp_path = Path(tmp_dir).resolve()
            (tmp_path / "candidate.py").write_text(cad_code, encoding="utf-8")
            (tmp_path / "child.py").write_text(child_src, encoding="utf-8")

            proc = subprocess.run(
                [py, "child.py"],
                cwd=str(tmp_path),
                env=_scrubbed_subprocess_env(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                timeout=timeout_sec,
            )

            if proc.returncode != 0:
                err = proc.stderr.decode("utf-8", errors="replace").strip()
                return CadPreviewResult(
                    candidate_id=candidate_id,
                    passed=False,
                    stl_path=None,
                    glb_path=None,
                    step_path=None,
                    thumb_path=None,
                    bbox_mm=None,
                    volume_mm3=None,
                    mass_g=None,
                    envelope_ok=None,
                    error=f"Child process failed (rc={proc.returncode}): {err}",
                )

            result_json = tmp_path / "cad_result.json"
            if not result_json.is_file():
                return CadPreviewResult(
                    candidate_id=candidate_id,
                    passed=False,
                    stl_path=None,
                    glb_path=None,
                    step_path=None,
                    thumb_path=None,
                    bbox_mm=None,
                    volume_mm3=None,
                    mass_g=None,
                    envelope_ok=None,
                    error="cad_result.json not produced by child",
                )

            data = json.loads(result_json.read_text(encoding="utf-8"))
            trimesh_available = bool(data.get("trimesh_available", False))
            bbox_raw = data.get("bbox_mm")
            bbox_mm = tuple(bbox_raw) if bbox_raw and len(bbox_raw) == 3 else None
            volume_mm3 = data.get("volume_mm3")
            if volume_mm3 is not None:
                volume_mm3 = float(volume_mm3)

            # ---- STL mandatory ----
            tmp_stl = tmp_path / "cad.stl"
            if not tmp_stl.is_file() or tmp_stl.stat().st_size == 0:
                return CadPreviewResult(
                    candidate_id=candidate_id,
                    passed=False,
                    stl_path=None,
                    glb_path=None,
                    step_path=None,
                    thumb_path=None,
                    bbox_mm=None,
                    volume_mm3=None,
                    mass_g=None,
                    envelope_ok=None,
                    error="STL missing or empty in child output",
                )
            stl_final = out_path / f"{candidate_id}.stl"
            shutil.copy2(str(tmp_stl), str(stl_final))
            if not stl_final.is_file() or stl_final.stat().st_size == 0:
                return CadPreviewResult(
                    candidate_id=candidate_id,
                    passed=False,
                    stl_path=None,
                    glb_path=None,
                    step_path=None,
                    thumb_path=None,
                    bbox_mm=None,
                    volume_mm3=None,
                    mass_g=None,
                    envelope_ok=None,
                    error="STL copy to out_dir failed verification",
                )

            # ---- GLB conditional on trimesh ----
            glb_path: str | None = None
            tmp_glb = tmp_path / "cad.glb"
            glb_present = tmp_glb.is_file() and tmp_glb.stat().st_size > 0
            if trimesh_available:
                if not glb_present:
                    return CadPreviewResult(
                        candidate_id=candidate_id,
                        passed=False,
                        stl_path=None,
                        glb_path=None,
                        step_path=None,
                        thumb_path=None,
                        bbox_mm=None,
                        volume_mm3=None,
                        mass_g=None,
                        envelope_ok=None,
                        error="GLB missing or empty in child output (trimesh available)",
                    )
                glb_final = out_path / f"{candidate_id}.glb"
                try:
                    shutil.copy2(str(tmp_glb), str(glb_final))
                    if glb_final.is_file() and glb_final.stat().st_size > 0:
                        glb_path = str(glb_final)
                    else:
                        return CadPreviewResult(
                            candidate_id=candidate_id,
                            passed=False,
                            stl_path=None,
                            glb_path=None,
                            step_path=None,
                            thumb_path=None,
                            bbox_mm=None,
                            volume_mm3=None,
                            mass_g=None,
                            envelope_ok=None,
                            error="GLB copy to out_dir failed verification",
                        )
                except Exception:
                    return CadPreviewResult(
                        candidate_id=candidate_id,
                        passed=False,
                        stl_path=None,
                        glb_path=None,
                        step_path=None,
                        thumb_path=None,
                        bbox_mm=None,
                        volume_mm3=None,
                        mass_g=None,
                        envelope_ok=None,
                        error="GLB copy raised an exception",
                    )
            else:
                if glb_present:
                    glb_final = out_path / f"{candidate_id}.glb"
                    try:
                        shutil.copy2(str(tmp_glb), str(glb_final))
                        if glb_final.is_file() and glb_final.stat().st_size > 0:
                            glb_path = str(glb_final)
                    except Exception:
                        pass

            # ---- STEP best-effort ----
            step_path: str | None = None
            tmp_step = tmp_path / "cad.step"
            if tmp_step.is_file() and tmp_step.stat().st_size > 0:
                step_final = out_path / f"{candidate_id}.step"
                try:
                    shutil.copy2(str(tmp_step), str(step_final))
                    if step_final.is_file() and step_final.stat().st_size > 0:
                        step_path = str(step_final)
                except OSError:
                    pass

            # ---- mass / envelope ----
            mass_g = None
            if volume_mm3 is not None:
                mass_g = (volume_mm3 / 1000.0) * material_density_g_cm3

            envelope_ok = None
            if max_bbox_mm is not None and bbox_mm is not None:
                envelope_ok = all(
                    b <= m for b, m in zip(bbox_mm, max_bbox_mm)
                )

            # ---- F3D thumbnail ----
            thumb_path: str | None = None
            png_path = out_path / f"{candidate_id}.png"
            unlink_ok = True
            try:
                if png_path.exists():
                    png_path.unlink()
            except OSError:
                unlink_ok = False

            if unlink_ok and f3d_executable and shutil.which(f3d_executable):
                if _run_f3d_thumbnail(f3d_executable, stl_final, png_path, timeout_sec):
                    thumb_path = str(png_path)

            return CadPreviewResult(
                candidate_id=candidate_id,
                passed=True,
                stl_path=str(stl_final),
                glb_path=glb_path,
                step_path=step_path,
                thumb_path=thumb_path,
                bbox_mm=bbox_mm,
                volume_mm3=volume_mm3,
                mass_g=mass_g,
                envelope_ok=envelope_ok,
                error=None,
            )

    except Exception as exc:
        return CadPreviewResult(
            candidate_id=candidate_id,
            passed=False,
            stl_path=None,
            glb_path=None,
            step_path=None,
            thumb_path=None,
            bbox_mm=None,
            volume_mm3=None,
            mass_g=None,
            envelope_ok=None,
            error=str(exc),
        )
