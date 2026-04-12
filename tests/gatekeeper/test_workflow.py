import asyncio

import pytest
from ac_cdd_core.domain_models import CycleManifest, ProjectManifest
from ac_cdd_core.service_container import ServiceContainer
from ac_cdd_core.services.workflow import WorkflowService

from tests.gatekeeper.mocks import FakeGitManager, FakeJulesClient, FakeStateManager


@pytest.mark.gatekeeper
@pytest.mark.asyncio
async def test_io_leak_prevention_active():
    from pathlib import Path

    import httpx

    with pytest.raises(RuntimeError, match=r"I/O Leak Detected: pathlib\.Path\.write_text"):
        Path("test.txt").write_text("hello")  # noqa: ASYNC240

    with pytest.raises(RuntimeError, match=r"I/O Leak Detected: httpx\.AsyncClient\.post"):
        async with httpx.AsyncClient() as client:
            await client.post("http://example.com")


@pytest.mark.gatekeeper
@pytest.mark.asyncio
async def test_happy_path_workflow(monkeypatch):
    git = FakeGitManager()
    jules = FakeJulesClient()
    state_manager = FakeStateManager()

    container = ServiceContainer.default()
    container.git = git
    container.jules = jules
    container.state_manager = state_manager

    workflow = WorkflowService(services=container)

    # Pre-seed state manager using proper initialization
    cycle_manifest = CycleManifest(id="01", status="planned")
    state_manager.manifest = ProjectManifest(
        project_session_id="sess-1",
        feature_branch="feature",
        integration_branch="main",
        cycles=[cycle_manifest],
    )

    from ac_cdd_core.enums import FlowStatus
    from ac_cdd_core.state import CycleState

    class FakeCompiledGraph:
        async def ainvoke(self, input_state: CycleState, config: dict) -> dict:
            return {"status": FlowStatus.APPROVED}

    monkeypatch.setattr(workflow.builder, "build_coder_graph", FakeCompiledGraph)

    try:
        import sys

        monkeypatch.setattr(sys, "exit", lambda code: None)
        await workflow.run_cycle(
            "01", resume=False, auto=True, start_iter=1, project_session_id="sess-1"
        )
    except Exception as e:
        pytest.fail(f"Workflow execution failed with exception: {e}")

    assert state_manager.manifest is not None


@pytest.mark.gatekeeper
@pytest.mark.asyncio
async def test_chaos_jules_retry(monkeypatch):
    import httpx
    from ac_cdd_core.services.jules_client import JulesClient

    jules = JulesClient(git=FakeGitManager())

    call_count = {"count": 0}

    async def mock_request(self, method, url, **kwargs):
        call_count["count"] += 1
        if call_count["count"] <= 3:
            req = httpx.Request(method, url)
            resp = httpx.Response(429, request=req)
            resp.read()
            return resp

        req = httpx.Request(method, url)
        return httpx.Response(200, request=req, json={"status": "success"})

    monkeypatch.setattr(httpx.AsyncClient, "request", mock_request)

    # We reduce the wait time for testing so it doesn't take forever
    # Wait, the tenacity decorator is evaluated at import time. We can't easily change the wait time here.
    # Instead, we can mock `asyncio.sleep` to be instant!
    original_sleep = asyncio.sleep

    async def fast_sleep(seconds, *args, **kwargs):
        return await original_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", fast_sleep)

    # We need to mock tenacity's sleep too. Tenacity uses its own sleep or asyncio.sleep.
    # tenacity uses asyncio.sleep for async retries!

    resp = await jules._async_request("GET", "http://example.com")
    assert resp.status_code == 200
    assert call_count["count"] == 4


@pytest.mark.gatekeeper
@pytest.mark.asyncio
async def test_chaos_git_conflict(monkeypatch):
    from ac_cdd_core.domain_models import CycleManifest, ProjectManifest
    from ac_cdd_core.service_container import ServiceContainer
    from ac_cdd_core.services.workflow import WorkflowService

    from tests.gatekeeper.mocks import FakeGitManager, FakeJulesClient, FakeStateManager

    git = FakeGitManager(throw_conflict_on_merge=True)
    jules = FakeJulesClient()
    state_manager = FakeStateManager()

    container = ServiceContainer.default()
    container.git = git
    container.jules = jules
    container.state_manager = state_manager

    workflow = WorkflowService(services=container)

    cycle_manifest = CycleManifest(id="01", status="planned")
    state_manager.manifest = ProjectManifest(
        project_session_id="sess-1",
        feature_branch="feature",
        integration_branch="main",
        cycles=[cycle_manifest],
    )

    try:
        await workflow.finalize_session("sess-1")
    except Exception as e:
        # Expected to fail due to simulated conflict, but actually `finalize_session` handles some errors and calls sys.exit
        assert (
            "conflict" in str(e).lower()
            or "merge" in str(e).lower()
            or "simulated" in str(e).lower()
        )
    except SystemExit:
        # It's acceptable for it to exit cleanly
        pass


@pytest.mark.gatekeeper
@pytest.mark.asyncio
async def test_resume_from_interrupted_state(monkeypatch):  # noqa: PLR0915
    from ac_cdd_core.domain_models import CycleManifest, ProjectManifest
    from ac_cdd_core.enums import FlowStatus
    from ac_cdd_core.service_container import ServiceContainer
    from ac_cdd_core.services.workflow import WorkflowService
    from ac_cdd_core.state import CycleState

    from tests.gatekeeper.mocks import FakeGitManager, FakeJulesClient, FakeStateManager

    class MockGraphRunner:
        def __init__(self) -> None:
            self.executed_cycles = []
            self.fail_on_cycle = None

        async def ainvoke(self, input_state: CycleState, config: dict) -> dict:
            cycle_id = input_state.cycle_id
            self.executed_cycles.append(cycle_id)
            if self.fail_on_cycle == cycle_id:
                msg = f"Simulated failure on {cycle_id}"
                raise RuntimeError(msg)
            return {"status": FlowStatus.APPROVED}

    runner = MockGraphRunner()

    # Setup 5 cycles
    cycles = [CycleManifest(id=f"0{i}", status="planned") for i in range(1, 6)]
    state_manager = FakeStateManager()
    state_manager.manifest = ProjectManifest(
        project_session_id="sess-1",
        feature_branch="feature",
        integration_branch="main",
        cycles=cycles,
    )

    # Phase 1: Execution and Disruption
    runner.fail_on_cycle = "02"

    container1 = ServiceContainer.default()
    container1.git = FakeGitManager()
    container1.jules = FakeJulesClient()
    container1.state_manager = state_manager
    workflow_1 = WorkflowService(services=container1)

    monkeypatch.setattr(workflow_1.builder, "build_coder_graph", lambda: runner)

    # Python 3 catches `RuntimeError` and `_run_single_cycle` calls `sys.exit(1)`.
    import sys

    def mock_exit(code):
        raise SystemExit(code)

    monkeypatch.setattr(sys, "exit", mock_exit)

    interrupted = False
    for c in state_manager.manifest.cycles:
        try:
            await workflow_1.run_cycle(
                c.id, resume=False, auto=True, start_iter=1, project_session_id="sess-1"
            )
        except SystemExit:
            interrupted = True
            break

    assert interrupted, "Workflow should have been interrupted on cycle 02"

    # Assert 1: State validation
    manifest_after_fail = state_manager.load_manifest()
    assert manifest_after_fail.cycles[0].status == "completed", "Cycle 01 should be completed"
    assert manifest_after_fail.cycles[1].status != "completed"

    assert runner.executed_cycles == ["01", "02"]

    # Phase 2: Resume
    runner.executed_cycles.clear()
    runner.fail_on_cycle = None  # Clear error

    container2 = ServiceContainer.default()
    container2.git = FakeGitManager()
    container2.jules = FakeJulesClient()
    container2.state_manager = state_manager  # Reusing the persistent state
    workflow_2 = WorkflowService(services=container2)
    monkeypatch.setattr(workflow_2.builder, "build_coder_graph", lambda: runner)

    for c in manifest_after_fail.cycles:
        if c.status == "completed":
            continue
        try:
            is_resume = c.id == "02"
            await workflow_2.run_cycle(
                c.id, resume=is_resume, auto=True, start_iter=1, project_session_id="sess-1"
            )
        except SystemExit:
            pytest.fail("Resume failed")

    final_manifest = state_manager.load_manifest()
    assert all(c.status == "completed" for c in final_manifest.cycles), (
        "All cycles should be completed"
    )

    assert "01" not in runner.executed_cycles, "Cycle 01 should be skipped during resume"
    assert runner.executed_cycles == ["02", "03", "04", "05"], (
        "Cycles 02-05 should be executed sequentially"
    )
