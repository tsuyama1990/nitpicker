import httpx
from ac_cdd_core.domain_models import ProjectManifest
from ac_cdd_core.services.git_ops import GitManager
from ac_cdd_core.services.jules_client import JulesClient
from ac_cdd_core.state_manager import StateManager


class FakeGitManager(GitManager):
    def __init__(self, throw_conflict_on_merge: bool = False) -> None:
        self.throw_conflict_on_merge = throw_conflict_on_merge
        self.repo_dir = "/fake/repo"
        self.current_branch = "main"

    def setup_repository(self, remote_url: str | None = None) -> None:
        pass

    def checkout(self, branch: str, create: bool = False) -> None:
        self.current_branch = branch

    def commit(self, message: str) -> None:
        pass

    def merge(self, source_branch: str, target_branch: str) -> bool:
        if self.throw_conflict_on_merge:
            msg = "Merge conflict simulated in FakeGitManager"
            raise RuntimeError(msg)
        return True

    def resolve_conflicts(self, strategy: str = "ours") -> None:
        pass


class FakeJulesClient(JulesClient):
    def __init__(self, throw_429_count: int = 0) -> None:
        super().__init__(git=FakeGitManager())
        self.throw_429_count = throw_429_count
        self.num_429_thrown = 0

    async def _async_request(self, method: str, url: str, **kwargs) -> httpx.Response:
        if self.num_429_thrown < self.throw_429_count:
            self.num_429_thrown += 1
            # Raise an httpx.HTTPStatusError as expected for a 429
            req = httpx.Request(method, url)
            resp = httpx.Response(429, request=req)
            resp.read()  # just in case
            resp.raise_for_status()

        # Success case
        req = httpx.Request(method, url)
        return httpx.Response(200, request=req, json={"status": "success", "activities": []})

    async def _create_manual_pr(self, session_url: str) -> str | None:
        return "https://github.com/fake/fake/pull/1"


class FakeStateManager(StateManager):
    def __init__(self) -> None:
        self.manifest = None
        self.root = "/fake/root"
        self.STATE_DIR = "/fake/root/.ac_cdd"

    def load_manifest(self) -> ProjectManifest | None:
        return self.manifest

    def save_manifest(self, manifest: ProjectManifest) -> None:
        self.manifest = manifest

    def create_manifest(
        self, project_session_id: str, feature_branch: str, integration_branch: str
    ) -> ProjectManifest:
        self.manifest = ProjectManifest(
            project_session_id=project_session_id,
            feature_branch=feature_branch,
            integration_branch=integration_branch,
        )
        return self.manifest
