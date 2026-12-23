"""Test configuration.

Every test run uses its own throwaway SQLite database (never the developer's twiggy.db).
`live` starts the real FastAPI app with uvicorn so MCP and agent tests go over real HTTP.
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pytest

BACKEND = Path(__file__).resolve().parents[1]
_tmp = tempfile.mkdtemp(prefix="twiggy-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/inprocess.db"
os.environ["LLM_PROVIDER"] = "none"
os.environ["JWT_SECRET"] = "test-secret-not-for-production"
os.environ["EVAL_TOKEN_REQUESTS_PER_MINUTE"] = "1000"
os.environ["DELIVERY_FEE"] = "35"  # tests exercise the fee-inclusive budget path (default is free delivery)
sys.path.insert(0, str(BACKEND))


class Live:
    def __init__(self, base_url: str, db_path: str):
        self.base_url = base_url
        self.db_path = db_path

    def token(self, **profile) -> str:
        body = {"diet": "veg", "allergens": [], "city": "Bengaluru", **profile}
        response = httpx.post(f"{self.base_url}/api/eval/token", json=body, timeout=20)
        assert response.status_code == 200, response.text
        return response.json()["token"]

    def headers(self, **profile) -> dict:
        return {"Authorization": f"Bearer {self.token(**profile)}"}

    def client(self, headers: dict | None = None) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, headers=headers or {}, timeout=60)


@pytest.fixture(scope="session")
def live():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    db_path = f"{_tmp}/live.db"
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{db_path}",
        "PORT": str(port),
        "MCP_BASE_URL": f"http://127.0.0.1:{port}",
        "SIMULATOR_STEP_SECONDS": "2",
        "LLM_PROVIDER": "none",
    }
    log = open(f"{_tmp}/server.log", "w")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=BACKEND, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                if httpx.get(f"{base}/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
        else:
            raise RuntimeError("live server did not start: " + Path(f"{_tmp}/server.log").read_text()[-2000:])
        yield Live(base, db_path)
    finally:
        proc.terminate()
        proc.wait(timeout=10)
