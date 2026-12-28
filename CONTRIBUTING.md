# Contributing to Fuzzy

Thanks for helping push **Fuzzy** from public Beta toward a rigorous open-source conceptual design explorer!

## Quick Dev Setup

```bash
git clone https://github.com/Gatorforgeai/Fuzzy.git
cd Fuzzy
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Running the Deterministic Test Suite

Every core module has a fast, zero-network deterministic probe under `tests/_probe_*.py` that must pass under both normal Python and optimized (`python -O`) mode:

```bash
# Run all probes (normal + -O)
for probe in tests/_probe_*.py; do
  python "$probe"
  python -O "$probe"
done
```

On Windows PowerShell:
```powershell
Get-ChildItem tests\_probe_*.py | ForEach-Object {
  python $_.FullName; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  python -O $_.FullName; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
```

## Core Architectural Invariants (Please Preserve in PRs)

1. **Zero Frankenstein Averaging:** Never blend incompatible candidates into a composite recommendation. Every recommended Body, Surviving Tail Spark, or Open Discovery item must point verbatim to an immutable `candidate_id`.
2. **Zero External CDNs / Zero `innerHTML` in `fuzzy/viewer.py`:** `viewer.html` must remain 100% self-contained offline HTML built via safe DOM APIs (`createElement` / `textContent`), and its inline JS must parse cleanly under `node -e "new Function(...)"`.
3. **Loopback-Only `fuzzy serve`:** `fuzzy/server.py` must strictly reject non-loopback bind hosts (`127.0.0.1`, `localhost`, `::1` only) and never allow path traversal via `run_id`.
4. **ASCII-Only Source & Zero `SyntaxWarning`:** All `fuzzy/*.py` files must compile cleanly under `python -W error::SyntaxWarning -m py_compile`.

## High-Impact Areas for Beta Contributions

- **Domain Verifiers (`fuzzy/verifier.py`):** Deterministic `V0`/`V1` checks for new engineering domains (electronics/PCB, SQL schemas, structural physics, API contracts).
- **Stage A Benchmark Tasks (`examples/`):** Well-scoped conceptual design prompts with known omitted constraints for evaluating Fuzzy vs. `Base T=0`, `1-Shot Creative`, and `Karpathy Council (3x1)`.
- **Viewer UX & Filtering (`fuzzy/viewer.py`):** Keyboard shortcuts, side-by-side candidate diffing, and improved accessibility while preserving zero-CDN / zero-`innerHTML`.

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
