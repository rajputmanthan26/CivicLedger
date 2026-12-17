import tempfile
from pathlib import Path
import pytest

from app import create_app
from app.config import Config
from app.db import session_scope
from app.models import Complaint, Department, SystemSetting, User
from app.seed import ensure_seed_data


def test_production_mode_refuses_silent_sqlite_fallback(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("DB_ENGINE", "auto")
    monkeypatch.setenv("REQUIRE_MYSQL", "false")
    monkeypatch.setenv("MYSQL_PASSWORD", "")
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(RuntimeError, match="SQLite fallback is disabled|credentials missing"):
        Config.resolve_database()

    monkeypatch.setenv("DATABASE_URL", "sqlite:///temp.db")
    with pytest.raises(RuntimeError, match="silent SQLite fallback is disabled"):
        Config.resolve_database()

    monkeypatch.setenv("FLASK_ENV", "development")
    monkeypatch.setenv("DB_ENGINE", "mysql")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("MYSQL_PASSWORD", "")
    with pytest.raises(RuntimeError, match="refuses silent fallback to SQLite"):
        Config.resolve_database()

    monkeypatch.setenv("MYSQL_PASSWORD", "StrongTestPass!123")
    uri, meta = Config.resolve_database()
    assert uri.startswith("mysql+pymysql://")
    assert meta["engine"] == "mysql"
    assert meta["mode"] == "mysql_configured"


def test_production_reference_seed_excludes_demo_users_and_sample_complaints(tmp_path):
    db_file = tmp_path / "prod_clean.db"
    prod_app = create_app(
        {
            "TESTING": True,
            "SKIP_SEED": True,
            "DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "MODEL_PATH": tmp_path / "model.pkl",
        }
    )
    with prod_app.app_context():
        ensure_seed_data(
            prod_app.extensions["ai_engine"],
            prod_app.extensions["blockchain_service"],
            include_demo=False,
        )
        with session_scope() as session:
            assert session.query(Department).count() >= 9
            assert session.query(SystemSetting).count() >= 5
            assert session.query(User).count() == 0
            assert session.query(Complaint).count() == 0


def test_integrations_status_and_sepolia_config_honesty(client):
    res = client.get("/api/system/integrations")
    assert res.status_code == 200
    payload = res.get_json()
    by_id = {i["id"]: i for i in payload["integrations"]}
    # Until credentials supplied, optional services explicitly state setup_required=True
    assert by_id["database"]["setup_required"] is True
    assert by_id["ai_provider"]["setup_required"] is True
    assert by_id["ipfs"]["setup_required"] is True
    assert by_id["smtp"]["setup_required"] is True
    assert by_id["blockchain"]["connected"] is True if "connected" in by_id["blockchain"] else by_id["blockchain"]["configured"] is True


def test_xampp_local_dev_profile_allowed_in_dev_and_forbidden_in_prod(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "development")
    monkeypatch.setenv("REQUIRE_MYSQL", "false")
    monkeypatch.setenv("DB_ENGINE", "xampp")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("XAMPP_HOST", "127.0.0.1")
    monkeypatch.setenv("XAMPP_PORT", "3306")
    monkeypatch.setenv("XAMPP_USER", "root")
    monkeypatch.setenv("XAMPP_PASSWORD", "")
    monkeypatch.setenv("XAMPP_DATABASE", "civicledger")

    uri, meta = Config.resolve_database()
    assert uri == "mysql+pymysql://root:@127.0.0.1:3306/civicledger?charset=utf8mb4"
    assert meta["engine"] == "mariadb"
    assert meta["mode"] == "xampp_mariadb_dev"
    assert meta["setup_required"] is True
    assert meta["host"] == "127.0.0.1"
    assert meta["port"] == 3306
    assert meta["database"] == "civicledger"

    # Must NEVER be allowed when FLASK_ENV=production
    monkeypatch.setenv("FLASK_ENV", "production")
    with pytest.raises(RuntimeError, match="forbidden when FLASK_ENV=production"):
        Config.resolve_database()

    # Must NEVER be allowed when REQUIRE_MYSQL=true
    monkeypatch.setenv("FLASK_ENV", "development")
    monkeypatch.setenv("REQUIRE_MYSQL", "true")
    with pytest.raises(RuntimeError, match="REQUIRE_MYSQL=true"):
        Config.resolve_database()


def test_cloud_mysql_url_normalizes_scheme_and_ssl_mode(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("REQUIRE_MYSQL", "true")
    monkeypatch.setenv("DB_ENGINE", "mysql")
    monkeypatch.setenv(
        "DATABASE_URL",
        "mysql://avnadmin:TestPass@mysql-free.example.com:21234/civicledger?ssl-mode=REQUIRED&charset=utf8mb4",
    )
    uri, meta = Config.resolve_database()
    assert uri.startswith("mysql+pymysql://avnadmin:TestPass@mysql-free.example.com:21234/civicledger")
    assert "ssl-mode" not in uri
    assert meta["engine"] == "mysql"
    assert meta["ssl_required"] is True


def test_blockchain_service_loads_bundled_abi_without_hardhat_artifacts(tmp_path):
    from app.services.blockchain_service import BlockchainService

    svc = BlockchainService(
        rpc_url="http://127.0.0.1:8545",
        deployment_file=tmp_path / "missing_deployment.json",
        contract_address_override="0x5FbDB2315678afecb367f032d93F642f64180aa3",
        artifact_file=tmp_path / "missing_artifact.json",
    )
    addr, abi = svc._load_contract_metadata()
    assert addr == "0x5FbDB2315678afecb367f032d93F642f64180aa3"
    assert isinstance(abi, list) and len(abi) > 10


def test_bootstrap_admin_from_env_idempotent(tmp_path, monkeypatch):
    from app.bootstrap import bootstrap_admin_from_env

    db_file = tmp_path / "bootstrap.db"
    app = create_app(
        {
            "TESTING": True,
            "SKIP_SEED": True,
            "DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "MODEL_PATH": tmp_path / "model.pkl",
        }
    )
    monkeypatch.setenv("BOOTSTRAP_ADMIN_EMAIL", "cloud.admin@civicledger.edu")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "CloudAdmin!2026")
    with app.app_context():
        assert bootstrap_admin_from_env() is True
        assert bootstrap_admin_from_env() is False
        with session_scope() as session:
            admin = session.query(User).filter(User.email == "cloud.admin@civicledger.edu").first()
            assert admin is not None
            assert admin.role == "admin"


def test_digest_and_audit_column_widths_fit_strict_mysql():
    from app.models import AuditLog, BlockchainTransaction, ComplaintStatusHistory
    from app.security import compute_complaint_keccak_hash, compute_text_digest

    digest = compute_text_digest("INITIAL_SUBMISSION")
    keccak_hash = compute_complaint_keccak_hash("CLG-2026-100001", "Title", "Description", "Roads and Potholes")
    assert len(digest) == 71
    assert len(keccak_hash) == 66
    assert ComplaintStatusHistory.remark_digest.type.length >= len(digest)
    assert BlockchainTransaction.payload_hash.type.length >= len(digest)
    assert AuditLog.ip_address.type.length >= 128
