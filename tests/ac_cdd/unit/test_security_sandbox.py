import shlex
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from ac_cdd_core.sandbox import SandboxRunner


@pytest.mark.asyncio
async def test_mkdir_command_injection_fix() -> None:
    """
    Test for command injection fix in mkdir command.
    """
    malicious_cwd = "/tmp/project; touch /tmp/pwned"  # noqa: S108
    runner = SandboxRunner(cwd=malicious_cwd)

    mock_sandbox = MagicMock()
    # Mocking Sandbox.create to return our mock_sandbox
    with (
        patch("ac_cdd_core.sandbox.Sandbox.create", return_value=mock_sandbox),
        patch.object(runner, "_sync_to_sandbox", new_callable=AsyncMock),
    ):
        await runner._get_sandbox()

        # Check if mkdir was called with the quoted malicious cwd
        expected_cmd = f"mkdir -p {shlex.quote(malicious_cwd)}"
        mock_sandbox.commands.run.assert_any_call(expected_cmd)


@pytest.mark.asyncio
async def test_tar_command_injection_fix() -> None:
    """
    Test for command injection fix in tar command within _sync_to_sandbox.
    """
    malicious_cwd = "/tmp/project; touch /tmp/pwned_tar"  # noqa: S108
    runner = SandboxRunner(cwd=malicious_cwd)

    mock_sandbox = MagicMock()

    with (
        patch.object(runner, "_compute_sync_hash", return_value="new_hash"),
        patch.object(runner, "_create_sync_tarball", return_value=b"fake_tar"),
    ):
        await runner._sync_to_sandbox(mock_sandbox)

        # The fixed code should quote the paths:
        remote_tar_path = f"{malicious_cwd}/bundle.tar.gz"
        expected_cmd = (
            f"tar -xzf {shlex.quote(remote_tar_path)} -C {shlex.quote(malicious_cwd)}"
        )

        # Check if any call to run contained the quoted malicious string
        calls = [call.args[0] for call in mock_sandbox.commands.run.call_args_list]
        assert expected_cmd in calls
