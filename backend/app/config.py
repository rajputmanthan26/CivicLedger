import os
from pathlib import Path
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = BASE_DIR / "backend"
BLOCKCHAIN_DIR = BASE_DIR / "blockchain"

load_dotenv(BASE_DIR / ".env")


class Config:
    """Application configuration loaded from environment variables."""

    APP_NAME = "CivicLedger"
    PROTOTYPE_DISCLAIMER = (
        "Independent Civic Grievance Platform — Not affiliated with, endorsed by, "
        "or integrated with the Government of India or any official municipal authority."
    )

    FLASK_ENV = os.getenv("FLASK_ENV", "development")
    REQUIRE_MYSQL = os.getenv("REQUIRE_MYSQL", "false").lower() == "true"
    ENABLE_DEMO_SEED = (
        os.getenv("ENABLE_DEMO_SEED", "false" if FLASK_ENV == "production" else "true").lower() == "true"
    )
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-civicledger-secret-key-change-in-prod-32chars")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-civicledger-jwt-secret-change-in-prod-32chars")
    JWT_ACCESS_TOKEN_EXPIRES_SECONDS = int(os.getenv("JWT_ACCESS_EXPIRES_SECONDS", "3600"))
    JWT_REFRESH_TOKEN_EXPIRES_SECONDS = int(os.getenv("JWT_REFRESH_EXPIRES_SECONDS", "604800"))

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
        ).split(",")
        if origin.strip()
    ]

    # Database configuration (MySQL 8.0 primary, SQLite local dev fallback when unconfigured)
    DB_ENGINE = os.getenv("DB_ENGINE", "auto").lower()
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "civicledger")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "civicledger")
    EXPLICIT_DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
    SQLITE_PATH = Path(os.getenv("SQLITE_PATH", str(BACKEND_DIR / "civicledger_dev.db")))

    # Isolated local development profile for XAMPP MariaDB (strictly forbidden in production)
    XAMPP_HOST = os.getenv("XAMPP_HOST", "127.0.0.1")
    XAMPP_PORT = int(os.getenv("XAMPP_PORT", "3306"))
    XAMPP_USER = os.getenv("XAMPP_USER", "root")
    XAMPP_PASSWORD = os.getenv("XAMPP_PASSWORD", "")
    XAMPP_DATABASE = os.getenv("XAMPP_DATABASE", "civicledger")

    # Blockchain configuration
    FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "").strip().rstrip("/")
    MYSQL_SSL = os.getenv("MYSQL_SSL", "false").strip().lower() == "true"
    WEB3_RPC_URL = os.getenv("WEB3_RPC_URL", "http://127.0.0.1:8545")
    SEPOLIA_EXPLORER_BASE = os.getenv("SEPOLIA_EXPLORER_BASE", "https://sepolia.etherscan.io").rstrip("/")
    CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS", "").strip()
    DEPLOYER_PRIVATE_KEY = os.getenv("DEPLOYER_PRIVATE_KEY", "").strip()
    DEPLOYMENT_FILE = Path(
        os.getenv("DEPLOYMENT_FILE", str(BLOCKCHAIN_DIR / "deployment.json"))
    )

    # Geocoding & Background Escalation Worker
    GEOCODER_URL = os.getenv("GEOCODER_URL", "https://nominatim.openstreetmap.org/search").strip()
    ENABLE_ESCALATION_WORKER = os.getenv("ENABLE_ESCALATION_WORKER", "true").lower() == "true"
    ESCALATION_POLL_SECONDS = int(os.getenv("ESCALATION_POLL_SECONDS", "60"))

    # Third-party optional integrations
    AI_PROVIDER = os.getenv("AI_PROVIDER", "auto").strip().lower()
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()

    PINATA_JWT = os.getenv("PINATA_JWT", "").strip()
    PINATA_GATEWAY = os.getenv("PINATA_GATEWAY", "https://gateway.pinata.cloud/ipfs").strip()

    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "noreply@civicledger.local").strip()
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    # File upload settings
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BACKEND_DIR / "uploads")))
    MODEL_PATH = Path(os.getenv("MODEL_PATH", str(BACKEND_DIR / "app" / "ml" / "model_bundle.pkl")))

    @staticmethod
    def _normalize_mysql_url(raw_url: str, default_ssl: bool = False) -> tuple[str, bool]:
        parts = urlsplit(raw_url)
        scheme = "mysql+pymysql" if parts.scheme == "mysql" else parts.scheme
        ssl_required = default_ssl
        filtered_qs = []
        for k, v in parse_qsl(parts.query, keep_blank_values=True):
            kl = k.lower()
            vl = v.lower()
            if kl in ("ssl-mode", "sslmode", "ssl_mode"):
                if vl in ("required", "verify_ca", "verify_identity", "true", "1"):
                    ssl_required = True
                continue
            if kl == "ssl":
                if vl in ("true", "1", "required"):
                    ssl_required = True
                continue
            if kl in ("ssl_ca", "ssl-ca"):
                ssl_required = True
            filtered_qs.append((k, v))
        normalized = urlunsplit(
            (scheme, parts.netloc, parts.path, urlencode(filtered_qs), parts.fragment)
        )
        return normalized, ssl_required

    @classmethod
    def resolve_database(cls) -> tuple[str, dict]:
        """Resolve active SQLAlchemy database URI and fail fast when MySQL is required."""
        flask_env = os.getenv("FLASK_ENV", cls.FLASK_ENV).strip().lower()
        require_mysql = os.getenv("REQUIRE_MYSQL", str(cls.REQUIRE_MYSQL)).strip().lower() == "true"
        db_engine = os.getenv("DB_ENGINE", cls.DB_ENGINE).strip().lower()
        explicit_url = os.getenv("DATABASE_URL", cls.EXPLICIT_DATABASE_URL).strip()
        mysql_ssl = os.getenv("MYSQL_SSL", str(cls.MYSQL_SSL)).strip().lower() == "true"
        mysql_host = os.getenv("MYSQL_HOST", cls.MYSQL_HOST).strip()
        mysql_port = int(os.getenv("MYSQL_PORT", str(cls.MYSQL_PORT)))
        mysql_user = os.getenv("MYSQL_USER", cls.MYSQL_USER).strip()
        mysql_pw = os.getenv("MYSQL_PASSWORD", cls.MYSQL_PASSWORD)
        mysql_db = os.getenv("MYSQL_DATABASE", cls.MYSQL_DATABASE).strip()
        xampp_host = os.getenv("XAMPP_HOST", cls.XAMPP_HOST).strip()
        xampp_port = int(os.getenv("XAMPP_PORT", str(cls.XAMPP_PORT)))
        xampp_user = os.getenv("XAMPP_USER", cls.XAMPP_USER).strip()
        xampp_pw = os.getenv("XAMPP_PASSWORD", cls.XAMPP_PASSWORD)
        xampp_db = os.getenv("XAMPP_DATABASE", cls.XAMPP_DATABASE).strip()

        if db_engine == "xampp":
            if flask_env == "production" or require_mysql:
                raise RuntimeError(
                    "DB_ENGINE=xampp is restricted to local development and forbidden when "
                    "FLASK_ENV=production or REQUIRE_MYSQL=true. Configure production MySQL 8.0 instead."
                )
            encoded_xpw = quote_plus(xampp_pw) if xampp_pw else ""
            auth_part = f"{xampp_user}:{encoded_xpw}" if encoded_xpw else f"{xampp_user}:"
            uri = (
                f"mysql+pymysql://{auth_part}"
                f"@{xampp_host}:{xampp_port}/{xampp_db}?charset=utf8mb4"
            )
            return uri, {
                "engine": "mariadb",
                "mode": "xampp_mariadb_dev",
                "setup_required": True,
                "host": xampp_host,
                "port": xampp_port,
                "database": xampp_db,
                "message": (
                    f"Using isolated local XAMPP MariaDB development database at "
                    f"{xampp_host}:{xampp_port}/{xampp_db} (production MySQL 8.0 still required for prod)."
                ),
            }

        strict_mysql = flask_env == "production" or require_mysql or db_engine == "mysql"

        if explicit_url:
            is_mysql = explicit_url.startswith("mysql")
            if strict_mysql and not is_mysql:
                raise RuntimeError(
                    "Production/MySQL mode requires a mysql+pymysql:// DATABASE_URL; silent SQLite fallback is disabled."
                )
            resolved_url = explicit_url
            ssl_req = mysql_ssl
            if is_mysql:
                resolved_url, ssl_req = cls._normalize_mysql_url(explicit_url, default_ssl=mysql_ssl)
            return resolved_url, {
                "engine": "mysql" if is_mysql else "sqlite",
                "mode": "mysql_configured" if is_mysql else "custom_database_url",
                "setup_required": not is_mysql,
                "ssl_required": ssl_req,
                "message": (
                    "Connected via DATABASE_URL."
                    if is_mysql
                    else "Using custom non-MySQL DATABASE_URL."
                ),
            }

        if strict_mysql:
            if not mysql_pw:
                raise RuntimeError(
                    "MySQL 8+ credentials missing (set MYSQL_PASSWORD or DATABASE_URL). "
                    "Application refuses silent fallback to SQLite when production/MySQL mode is required."
                )
            encoded_pw = quote_plus(mysql_pw)
            uri = (
                f"mysql+pymysql://{mysql_user}:{encoded_pw}"
                f"@{mysql_host}:{mysql_port}/{mysql_db}?charset=utf8mb4"
            )
            return uri, {
                "engine": "mysql",
                "mode": "mysql_configured",
                "setup_required": False,
                "ssl_required": mysql_ssl,
                "host": mysql_host,
                "port": mysql_port,
                "database": mysql_db,
                "message": f"Configured MySQL 8.0 at {mysql_host}:{mysql_port}/{mysql_db}.",
            }

        if db_engine == "auto" and mysql_pw:
            encoded_pw = quote_plus(mysql_pw)
            uri = (
                f"mysql+pymysql://{mysql_user}:{encoded_pw}"
                f"@{mysql_host}:{mysql_port}/{mysql_db}?charset=utf8mb4"
            )
            return uri, {
                "engine": "mysql",
                "mode": "mysql_configured",
                "setup_required": False,
                "ssl_required": mysql_ssl,
                "host": mysql_host,
                "port": mysql_port,
                "database": mysql_db,
                "message": f"Configured MySQL 8.0 at {mysql_host}:{mysql_port}/{mysql_db}.",
            }

        cls.SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{cls.SQLITE_PATH.as_posix()}", {
            "engine": "sqlite",
            "mode": "sqlite_dev_fallback",
            "setup_required": True,
            "sqlite_path": str(cls.SQLITE_PATH),
            "message": (
                "Running on local SQLite development fallback because MySQL credentials "
                "(MYSQL_PASSWORD / DATABASE_URL) are not configured. Schema in database/schema.sql "
                "targets MySQL 8.0+."
            ),
        }
