from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def prevent_io_leak(monkeypatch):
    """
    Globally prevents actual I/O across all gatekeeper tests.
    """
    import subprocess

    import httpx

    def block_open(*args, **kwargs):
        msg = f"I/O Leak Detected: builtins.open called with {args} {kwargs}"
        raise RuntimeError(msg)

    def block_read_text(*args, **kwargs):
        msg = f"I/O Leak Detected: pathlib.Path.read_text called with {args} {kwargs}"
        raise RuntimeError(msg)

    def block_write_text(*args, **kwargs):
        msg = f"I/O Leak Detected: pathlib.Path.write_text called with {args} {kwargs}"
        raise RuntimeError(msg)

    def block_subprocess(*args, **kwargs):
        msg = f"I/O Leak Detected: subprocess.run called with {args} {kwargs}"
        raise RuntimeError(msg)

    async def block_httpx_post(*args, **kwargs):
        msg = f"I/O Leak Detected: httpx.AsyncClient.post called with {args} {kwargs}"
        raise RuntimeError(msg)

    async def block_httpx_get(*args, **kwargs):
        msg = f"I/O Leak Detected: httpx.AsyncClient.get called with {args} {kwargs}"
        raise RuntimeError(msg)

    # Don't completely mock all I/O or pytest breaks. Only mock application layer ones.
    # Note: mocking read_text might break pytest if it tries to read test files during execution.
    # A safer approach is to only raise on certain paths (e.g., .ac_cdd or .git)

    original_read_text = Path.read_text

    def safe_read_text(self, *args, **kwargs):
        # Allow read_text for all, as reading doesn't pollute state
        return original_read_text(self, *args, **kwargs)

    def safe_write_text(self, *args, **kwargs):
        msg = f"I/O Leak Detected: pathlib.Path.write_text called for {self}"
        raise RuntimeError(msg)

    monkeypatch.setattr(Path, "read_text", safe_read_text)
    monkeypatch.setattr(Path, "write_text", safe_write_text)

    monkeypatch.setattr(subprocess, "run", block_subprocess)
    monkeypatch.setattr(httpx.AsyncClient, "post", block_httpx_post)
    monkeypatch.setattr(httpx.AsyncClient, "get", block_httpx_get)
