import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
BLOCKCHAIN_DIR = ROOT_DIR / "blockchain"

sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402


def _wait_for_port(port: int, timeout_s: float = 20.0):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.3)
    raise RuntimeError(f"Timed out waiting for Hardhat node on port {port}")


@pytest.fixture(scope="session")
def hardhat_node():
    """Start an isolated Hardhat EVM node on port 8546 and deploy CivicLedger.sol."""
    test_port = 8546
    venv_scripts = ROOT_DIR / ".venv" / "Scripts"
    node_exe = venv_scripts / "node.exe"
    if not node_exe.exists():
        node_exe = Path("node")

    cache_dir = BLOCKCHAIN_DIR / ".hardhat-cache"
    appdata = cache_dir / "AppData"
    localappdata = cache_dir / "LocalAppData"
    appdata.mkdir(parents=True, exist_ok=True)
    localappdata.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PATH"] = f"{venv_scripts};{env.get('PATH', '')}"
    env["APPDATA"] = str(appdata)
    env["LOCALAPPDATA"] = str(localappdata)
    env["WEB3_RPC_URL"] = f"http://127.0.0.1:{test_port}"

    log_file = open(cache_dir / "hardhat_test_node.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            str(node_exe),
            "node_modules/hardhat/internal/cli/cli.js",
            "node",
            "--hostname",
            "127.0.0.1",
            "--port",
            str(test_port),
        ],
        cwd=str(BLOCKCHAIN_DIR),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    try:
        _wait_for_port(test_port, timeout_s=25.0)
        deploy_res = subprocess.run(
            [str(node_exe), "node_modules/hardhat/internal/cli/cli.js", "run", "scripts/deploy.js", "--network", "localhost"],
            cwd=str(BLOCKCHAIN_DIR),
            env=env,
            capture_output=True,
            text=True,
        )
        if deploy_res.returncode != 0:
            raise RuntimeError(
                f"Hardhat deploy failed (rc={deploy_res.returncode}):\nSTDOUT:\n{deploy_res.stdout}\nSTDERR:\n{deploy_res.stderr}"
            )
        assert "CivicLedger deployed to" in deploy_res.stdout
        yield {
            "rpc_url": f"http://127.0.0.1:{test_port}",
            "deployment_file": BLOCKCHAIN_DIR / "deployment.json",
        }
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_file.close()


@pytest.fixture(scope="session")
def app(hardhat_node, tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("civicledger_test")
    db_file = tmp_dir / "test_civicledger.db"
    upload_dir = tmp_dir / "uploads"
    model_path = tmp_dir / "model_bundle.pkl"

    flask_app = create_app(
        {
            "TESTING": True,
            "DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "DB_META": {
                "engine": "sqlite",
                "mode": "pytest_isolated",
                "setup_required": True,
                "message": "Isolated pytest database",
            },
            "WEB3_RPC_URL": hardhat_node["rpc_url"],
            "DEPLOYMENT_FILE": hardhat_node["deployment_file"],
            "UPLOAD_DIR": upload_dir,
            "MODEL_PATH": model_path,
        }
    )
    return flask_app


@pytest.fixture()
def client(app):
    return app.test_client()


def login_token(client, email: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.get_json()
    return res.get_json()["access_token"]
