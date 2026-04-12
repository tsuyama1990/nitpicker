import pytest
from ac_cdd_core.domain_models import CycleManifest, ProjectManifest
from ac_cdd_core.state import CycleState
from pydantic import ValidationError


def test_cycle_manifest_immutable():
    cycle = CycleManifest(id="01", status="planned")
    with pytest.raises(ValidationError):
        cycle.status = "in_progress"


def test_project_manifest_immutable():
    project = ProjectManifest(
        project_session_id="test", feature_branch="feat/test", integration_branch="dev/test"
    )
    with pytest.raises(ValidationError):
        project.feature_branch = "feat/new"


def test_cycle_state_immutable():
    state = CycleState(cycle_id="01")
    with pytest.raises(ValidationError):
        state.cycle_id = "02"
