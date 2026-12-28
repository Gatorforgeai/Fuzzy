import asyncio
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy import config, runner, storage
from fuzzy.arbiter import ArbiterError, ArbiterHealth


class FakeLocalClient:
    def __init__(self, healthy: bool = True, identical_outputs: bool = False):
        self.healthy = healthy
        self.identical_outputs = identical_outputs
        self.calls = []
        self.scout_max_tokens = []

    async def check_health(self):
        return ArbiterHealth(
            lanes_ok=self.healthy,
            queue_ok=self.healthy,
            available_slots=6 if self.healthy else 0,
            scheduler_alive=self.healthy,
            scheduler_fault=None if self.healthy else "busy",
            detail="ok" if self.healthy else "faulted",
        )

    async def complete(self, model_id, messages, temperature, max_tokens, seed=None, min_p=None):
        assert isinstance(model_id, str) and not model_id.startswith("id=")
        self.calls.append(("local_complete", model_id, max_tokens))
        self.scout_max_tokens.append(max_tokens)
        return {
            "text": "Design uses a ribbed plate with 100 x 50 x 20 mm envelope.",
            "prompt_tokens": 10,
            "completion_tokens": 20,
            "latency_ms": 5,
            "model": model_id,
            "raw_finish_reason": "stop",
        }

    async def run_batch(self, draws, prompt_builder, max_concurrency=None):
        self.calls.append(("local_batch", len(draws)))
        out = []
        for d in draws:
            if self.identical_outputs:
                txt = "IDENTICAL SEED FAULT OUTPUT TEXT ACROSS DIFFERENT SEEDS."
            else:
                txt = f"Variant {d.draw_index} ({d.model_id}, {d.stratum}) uses a ribbed plate with 100 x 50 x 20 mm envelope."
            out.append({
                "text": txt,
                "prompt_tokens": 10,
                "completion_tokens": 25,
                "latency_ms": 5,
                "model": d.model_id,
                "raw_finish_reason": "stop",
            })
        return out


class FakeFrontierJudge:
    def __init__(self, test_retry_and_skip: bool = False):
        self.model_id = "frontier-judge-test"
        self.calls = 0
        self.test_retry_and_skip = test_retry_and_skip
        self._v1_failed_once = False
        self.failed_attempts = 0
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0}

    async def complete(self, messages, temperature=0.1, max_tokens=2048, model_id=None):
        user_msg = messages[-1]["content"] if messages else ""
        if self.test_retry_and_skip and "CANDIDATE TEXT:" in user_msg:
            if "Variant 1 " in user_msg and not self._v1_failed_once:
                self._v1_failed_once = True
                self.failed_attempts += 1
                raise ArbiterError(200, True, "Judge: content not a string")
            if "Variant 2 " in user_msg:
                self.failed_attempts += 1
                raise ArbiterError(200, True, "Judge: persistent transient empty content")
        self.calls += 1
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += 15
        self.usage["completion_tokens"] += 25
        if "CANDIDATE TEXT:" not in user_msg:
            return {
                "text": '{"axes": [{"name": "load_path", "kind": "hard", "description": "Load path", "allowed_values": ["plate", "truss"]}]}',
                "prompt_tokens": 15,
                "completion_tokens": 25,
                "latency_ms": 5,
                "model": self.model_id,
                "raw_finish_reason": "stop",
            }
        # Inject an extra unmapped axis key on Variant 4 so axes.parse_and_ground_extraction logs it in schema_gaps
        gap_json = ', "independent_ring_load_transfer": {"value": "ring_truss", "quote": "ribbed plate"}' if "Variant 4 " in user_msg else ""
        return {
            "text": '{"load_path": {"value": "plate", "quote": "ribbed plate"}' + gap_json + '}',
            "prompt_tokens": 15,
            "completion_tokens": 25,
            "latency_ms": 5,
            "model": self.model_id,
            "raw_finish_reason": "stop",
        }


def main() -> int:
    cfg = config.load_config(ROOT / "config.example.yaml")

    # 0. D11 relaxed seed-integrity check unit tests:
    # Low-T (0.20) duplicate outputs across 2 distinct seeds MUST NOT fault (only log collision diagnostic)!
    low_draws = [
        type("D", (), {"temperature": 0.20, "seed": 101, "stratum": "low"})(),
        type("D", (), {"temperature": 0.20, "seed": 102, "stratum": "low"})(),
    ]
    low_resps = [{"text": "IDENTICAL LOW-TEMP OUTPUT LONG ENOUGH"}, {"text": "IDENTICAL LOW-TEMP OUTPUT LONG ENOUGH"}]
    assert runner.check_duplicate_seed_fault(low_draws, low_resps) is None, "T=0.20 collision must NOT hard-abort!"
    assert runner.count_seed_collisions(low_draws, low_resps).get("low") == 1

    # High-T (0.95) with only 2 identical draws does NOT fault; 3 identical distinct-seed draws DOES fault!
    hi_draws_2 = [
        type("D", (), {"temperature": 0.95, "seed": 201, "stratum": "high"})(),
        type("D", (), {"temperature": 0.95, "seed": 202, "stratum": "high"})(),
    ]
    assert runner.check_duplicate_seed_fault(hi_draws_2, low_resps) is None
    hi_draws_3 = hi_draws_2 + [type("D", (), {"temperature": 0.95, "seed": 203, "stratum": "high"})()]
    hi_resps_3 = low_resps + [{"text": "IDENTICAL LOW-TEMP OUTPUT LONG ENOUGH"}]
    assert runner.check_duplicate_seed_fault(hi_draws_3, hi_resps_3) is not None, "3x identical at T>=0.95 must fault!"

    # Build a 3-per-model uniform (T=1.0) plan so identical_outputs triggers >= 3 distinct-seed fault at T>=0.95
    plan_3 = config.build_sampling_plan(cfg, n_per_model=3, policy="uniform")
    plan_2 = config.build_sampling_plan(cfg, n_per_model=2, policy="uniform")

    with tempfile.TemporaryDirectory() as tmp:
        with storage.RunStore(tmp, "run-test-01") as store:
            store.save_run_meta("focuser", "software", "Design a focuser", {"k": 1}, ["<= 1 inch"])
            # 1. Unhealthy local endpoint raises ArbiterError
            try:
                asyncio.run(runner.run_live_pipeline(
                    cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_2, "Focuser",
                    no_scout=True, skip_baselines=True, client=FakeLocalClient(healthy=False), judge_client=FakeFrontierJudge(),
                ))
                raise AssertionError("Expected ArbiterError for unhealthy client")
            except ArbiterError:
                pass

            # 2. >= 3 byte-identical outputs at T >= 0.95 across distinct seeds abort with ArbiterError
            try:
                asyncio.run(runner.run_live_pipeline(
                    cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_3, "Focuser",
                    no_scout=True, skip_baselines=True,
                    client=FakeLocalClient(healthy=True, identical_outputs=True),
                    judge_client=FakeFrontierJudge(),
                    strict_seed_check=True,
                ))
                raise AssertionError("Expected ArbiterError on 3x high-T duplicate-seed fault")
            except ArbiterError:
                pass

        with storage.RunStore(tmp, "run-test-02") as store:
            store.save_run_meta("focuser", "software", "Design a focuser", {"k": 1}, ["<= 1 inch"])
            local_cli = FakeLocalClient(healthy=True)
            judge = FakeFrontierJudge(test_retry_and_skip=True)
            # 3. Healthy asymmetric run: Scout=1024, baselines=expansion_max_tokens (16384, FUZZY-DEF-02),
            # D9 extraction retries once & skips persistent retryable single-candidate errors cleanly,
            # D11 wires joint-feasibility & unmapped_discoveries.
            bundle, brief_md = asyncio.run(runner.run_live_pipeline(
                cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_2, "Focuser",
                no_scout=False, skip_baselines=False,
                client=local_cli,
                judge_client=judge,
                strict_seed_check=True,
            ))
            assert 4096 in local_cli.scout_max_tokens, (
                f"FUZZY-DEF-04: scout max_tokens must honor config (4096), got {local_cli.scout_max_tokens}"
            )
            assert 16384 in local_cli.scout_max_tokens, (
                f"FUZZY-DEF-02: baseline max_tokens must use expansion_max_tokens (16384), got {local_cli.scout_max_tokens}"
            )
            assert isinstance(bundle, dict) and len(bundle["candidates"]) == len(plan_2)
            assert judge.failed_attempts == 3, (
                f"FUZZY-DEF-02: expected 1 retryable fail on Variant 1 + 2 on Variant 2, got {judge.failed_attempts}"
            )
            expected_calls = 2 + 1 + (len(plan_2) - 1)
            assert judge.calls == expected_calls, (
                f"expected 2 frontier baselines + 1 schema + {len(plan_2) - 1} extractions = {expected_calls}, got {judge.calls}"
            )
            assert bundle["judge_usage"]["calls"] == judge.calls
            assert "load_path" in bundle["drift_map"], f"drift_map missing extracted axis: {bundle['drift_map']}"
            assert "agreement_joint_feasibility" in bundle["agreement_views"]
            assert "seed_diagnostics" in bundle
            assert "independent_ring_load_transfer" in bundle["schema_gaps"]
            unmapped = bundle["synthesis"].get("unmapped_discoveries")
            assert isinstance(unmapped, list) and len(unmapped) >= 1, f"expected Open Discovery Track item, got {unmapped}"
            assert isinstance(brief_md, str) and len(brief_md) > 20

            # 4. Offline report regeneration succeeds and includes agreement_joint_feasibility
            bundle2, brief2 = runner.build_report_from_store(store, task_title="Focuser")
            assert isinstance(bundle2, dict) and "agreement_joint_feasibility" in bundle2["agreement_views"]
            assert isinstance(brief2, str) and len(brief2) > 20

        # 5. Fatal auth ArbiterError (401) during extraction MUST still propagate immediately
        class FatalAuthJudge(FakeFrontierJudge):
            async def complete(self, messages, temperature=0.1, max_tokens=2048, model_id=None):
                user_msg = messages[-1]["content"] if messages else ""
                if "CANDIDATE TEXT:" in user_msg:
                    raise ArbiterError(401, True, "Unauthorized key")
                return await super().complete(messages, temperature=temperature, max_tokens=max_tokens, model_id=model_id)

        with storage.RunStore(tmp, "run-test-03") as store:
            store.save_run_meta("focuser", "software", "Design a focuser", {"k": 1}, ["<= 1 inch"])
            try:
                asyncio.run(runner.run_live_pipeline(
                    cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_2, "Focuser",
                    no_scout=True, skip_baselines=True,
                    client=FakeLocalClient(healthy=True),
                    judge_client=FatalAuthJudge(),
                ))
                raise AssertionError("Expected 401 ArbiterError to propagate during extraction")
            except ArbiterError as exc:
                assert exc.status_code == 401

        # 6. FUZZY-DEF-04: non-fatal ArbiterError (e.g. 500 done_reason=length) during Scout/Baselines warns & continues;
        # fatal 409 still aborts immediately.
        class TruncatedScoutClient(FakeLocalClient):
            async def complete(self, model_id, messages, temperature, max_tokens, seed=None, min_p=None):
                raise ArbiterError(500, True, "done_reason=length truncated")

        with storage.RunStore(tmp, "run-test-04") as store:
            store.save_run_meta("focuser", "software", "Design a focuser", {"k": 1}, ["<= 1 inch"])
            bundle_res, _ = asyncio.run(runner.run_live_pipeline(
                cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_2, "Focuser",
                no_scout=False, skip_baselines=False,
                client=TruncatedScoutClient(healthy=True),
                judge_client=FakeFrontierJudge(),
            ))
            assert len(bundle_res["candidates"]) == len(plan_2), "non-fatal scout/baseline truncation must not kill discovery run!"

        class Busy409ScoutClient(FakeLocalClient):
            async def complete(self, model_id, messages, temperature, max_tokens, seed=None, min_p=None):
                raise ArbiterError(409, False, "GPU reserved")

        with storage.RunStore(tmp, "run-test-05") as store:
            store.save_run_meta("focuser", "software", "Design a focuser", {"k": 1}, ["<= 1 inch"])
            try:
                asyncio.run(runner.run_live_pipeline(
                    cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_2, "Focuser",
                    no_scout=False, skip_baselines=True,
                    client=Busy409ScoutClient(healthy=True),
                    judge_client=FakeFrontierJudge(),
                ))
                raise AssertionError("Expected fatal 409 ArbiterError to propagate during Scout")
            except ArbiterError as exc:
                assert exc.status_code == 409

        # 7. Plain Mapping/dict cfg works for Scout/Baselines/sampling AND 409 during extraction propagates immediately
        dict_cfg = {
            "models": [{"id": "dict-model-a"}, {"id": "dict-model-b"}],
            "sampling": {
                "strict_seed_check": True,
                "expansion_max_tokens": 12000,
                "scout": {"max_tokens": 3072, "temperature": 0.6},
            },
            "synthesis": {"drift": {"seed": 7}},
        }
        with storage.RunStore(tmp, "run-test-06") as store:
            store.save_run_meta("focuser", "software", "Design a focuser", {"k": 1}, ["<= 1 inch"])
            dict_cli = FakeLocalClient(healthy=True)
            asyncio.run(runner.run_live_pipeline(
                dict_cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_2, "Focuser",
                no_scout=False, skip_baselines=False,
                client=dict_cli,
                judge_client=FakeFrontierJudge(),
            ))
            assert 3072 in dict_cli.scout_max_tokens, f"dict cfg scout.max_tokens ignored: {dict_cli.scout_max_tokens}"
            assert 12000 in dict_cli.scout_max_tokens, f"dict cfg expansion_max_tokens ignored: {dict_cli.scout_max_tokens}"
            assert ("local_complete", "dict-model-a", 3072) in dict_cli.calls

        class Busy409ExtractJudge(FakeFrontierJudge):
            async def complete(self, messages, temperature=0.1, max_tokens=2048, model_id=None):
                user_msg = messages[-1]["content"] if messages else ""
                if "CANDIDATE TEXT:" in user_msg:
                    raise ArbiterError(409, True, "GPU reserved during extraction")
                return await super().complete(messages, temperature=temperature, max_tokens=max_tokens, model_id=model_id)

        with storage.RunStore(tmp, "run-test-07") as store:
            store.save_run_meta("focuser", "software", "Design a focuser", {"k": 1}, ["<= 1 inch"])
            try:
                asyncio.run(runner.run_live_pipeline(
                    cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_2, "Focuser",
                    no_scout=True, skip_baselines=True,
                    client=FakeLocalClient(healthy=True),
                    judge_client=Busy409ExtractJudge(),
                ))
                raise AssertionError("Expected fatal 409 ArbiterError to propagate during extraction")
            except ArbiterError as exc:
                assert exc.status_code == 409

        # 8. FUZZY-DEF-05: 100%-failed discovery batch (e.g. mid-run queue restart) MUST raise ArbiterError(503)
        class AllErrorBatchClient(FakeLocalClient):
            async def run_batch(self, draws, prompt_builder, max_concurrency=None):
                return [{"error": "ConnectError: queue restarted Bearer secret999"} for _ in draws]

        with storage.RunStore(tmp, "run-test-08") as store:
            store.save_run_meta("focuser", "software", "Design a focuser", {"k": 1}, ["<= 1 inch"])
            try:
                asyncio.run(runner.run_live_pipeline(
                    cfg, store, "Design a focuser", "software", ["<= 1 inch"], plan_2, "Focuser",
                    no_scout=True, skip_baselines=True,
                    client=AllErrorBatchClient(healthy=True),
                    judge_client=FakeFrontierJudge(),
                ))
                raise AssertionError("Expected ArbiterError(503) when all discovery draws fail")
            except ArbiterError as exc:
                assert exc.status_code == 503 and exc.retryable is True
                assert "secret999" not in str(exc), "secret leaked in batch failure detail!"

        # 9. FUZZY-DEF-05: cfg.paths.f3d_executable is forwarded to render_cad_candidate on mechanical runs
        seen_f3d: list[str] = []
        orig_render = runner.render_cad_candidate

        def _fake_render(cid, code, out_dir, **kwargs):
            seen_f3d.append(str(kwargs.get("f3d_executable")))
            return {"candidate_id": cid, "passed": True}

        class CadBatchClient(FakeLocalClient):
            async def run_batch(self, draws, prompt_builder, max_concurrency=None):
                return [
                    {
                        "text": "Bracket proposal\n```python\nresult = 1\n```\n",
                        "prompt_tokens": 10,
                        "completion_tokens": 20,
                        "latency_ms": 5,
                        "model": d.model_id,
                        "raw_finish_reason": "stop",
                    }
                    for d in draws
                ]

        runner.render_cad_candidate = _fake_render
        try:
            with storage.RunStore(tmp, "run-test-09") as store:
                store.save_run_meta("focuser", "mechanical", "Design a focuser", {"k": 1}, ["<= 1 inch"])
                dict_cad_cfg = {
                    "models": [{"id": "m1"}],
                    "paths": {"f3d_executable": "/custom/bin/f3d"},
                }
                # Default render_cad=False must NOT execute model-generated CAD code
                asyncio.run(runner.run_live_pipeline(
                    dict_cad_cfg, store, "Design a focuser", "mechanical", ["<= 1 inch"], plan_2[:1], "Focuser",
                    no_scout=True, skip_baselines=True,
                    client=CadBatchClient(healthy=True),
                    judge_client=FakeFrontierJudge(),
                ))
                assert seen_f3d == [], f"CAD rendered unexpectedly by default: {seen_f3d}"
            with storage.RunStore(tmp, "run-test-10") as store:
                store.save_run_meta("focuser", "mechanical", "Design a focuser", {"k": 1}, ["<= 1 inch"])
                # Explicit opt-in render_cad=True executes and forwards f3d_executable
                asyncio.run(runner.run_live_pipeline(
                    dict_cad_cfg, store, "Design a focuser", "mechanical", ["<= 1 inch"], plan_2[:1], "Focuser",
                    no_scout=True, skip_baselines=True, render_cad=True,
                    client=CadBatchClient(healthy=True),
                    judge_client=FakeFrontierJudge(),
                ))
                assert seen_f3d == ["/custom/bin/f3d"], f"f3d_executable not forwarded: {seen_f3d}"
        finally:
            runner.render_cad_candidate = orig_render

    assert "secret123" not in runner.redact_error("Bearer secret123 failed", "secret123")
    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
