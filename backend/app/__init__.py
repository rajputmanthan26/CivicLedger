import os
from datetime import timedelta
from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from .config import Config
from .db import init_db
from .ml.engine import GrievanceAIEngine
from .openapi import init_swagger
from .routes.admin import admin_bp
from .routes.ai import ai_bp
from .routes.analytics import analytics_bp
from .routes.auth import auth_bp
from .routes.blockchain import blockchain_bp
from .routes.complaints import complaints_bp
from .routes.geo import geo_bp
from .routes.system import system_bp
from .routes.v1 import v1_bp
from .seed import ensure_seed_data
from .services.blockchain_service import BlockchainService
from .services.escalation_worker import start_escalation_scheduler
from .services.integrations_service import EmailNotificationService, IPFSService


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)

    app.config["SECRET_KEY"] = Config.SECRET_KEY
    app.config["JWT_SECRET_KEY"] = Config.JWT_SECRET_KEY
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(seconds=Config.JWT_ACCESS_TOKEN_EXPIRES_SECONDS)
    app.config["JWT_REFRESH_TOKEN_EXPIRES"] = timedelta(seconds=Config.JWT_REFRESH_TOKEN_EXPIRES_SECONDS)
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_CONTENT_LENGTH
    app.config["UPLOAD_DIR"] = Config.UPLOAD_DIR
    app.config["GEOCODER_URL"] = Config.GEOCODER_URL
    app.config["FRONTEND_BASE_URL"] = Config.FRONTEND_BASE_URL

    if test_config:
        app.config.update(test_config)

    if "DATABASE_URI" in app.config:
        db_uri = app.config["DATABASE_URI"]
        db_meta = app.config.get("DB_META", {"engine": "sqlite", "mode": "test_override", "setup_required": False})
    else:
        db_uri, db_meta = Config.resolve_database()

    init_db(app, db_uri, db_meta)
    init_swagger(app)

    CORS(
        app,
        resources={r"/api/*": {"origins": Config.CORS_ORIGINS}},
        supports_credentials=False,
    )
    jwt = JWTManager(app)

    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(_jwt_header, jwt_payload):
        from .db import session_scope
        from .models import RevokedToken

        jti = jwt_payload.get("jti")
        if not jti:
            return False
        with session_scope() as session:
            return session.query(RevokedToken.id).filter(RevokedToken.jti == jti).first() is not None

    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=["300 per minute"],
        storage_uri="memory://",
    )
    limiter.init_app(app)

    ai_engine = GrievanceAIEngine(
        model_path=app.config.get("MODEL_PATH", Config.MODEL_PATH),
        ai_provider=Config.AI_PROVIDER,
        openai_api_key=Config.OPENAI_API_KEY,
        openai_model=Config.OPENAI_MODEL,
        gemini_api_key=Config.GEMINI_API_KEY,
        gemini_model=Config.GEMINI_MODEL,
    )
    blockchain_service = app.config.get("BLOCKCHAIN_SERVICE_OVERRIDE") or BlockchainService(
        rpc_url=app.config.get("WEB3_RPC_URL", Config.WEB3_RPC_URL),
        deployment_file=app.config.get("DEPLOYMENT_FILE", Config.DEPLOYMENT_FILE),
        contract_address_override=Config.CONTRACT_ADDRESS,
        private_key=Config.DEPLOYER_PRIVATE_KEY,
    )
    ipfs_service = IPFSService(pinata_jwt=Config.PINATA_JWT, gateway_url=Config.PINATA_GATEWAY)
    email_service = EmailNotificationService(
        host=Config.SMTP_HOST,
        port=Config.SMTP_PORT,
        user=Config.SMTP_USER,
        password=Config.SMTP_PASSWORD,
        from_email=Config.SMTP_FROM_EMAIL,
        use_tls=Config.SMTP_USE_TLS,
    )

    app.extensions["ai_engine"] = ai_engine
    app.extensions["blockchain_service"] = blockchain_service
    app.extensions["ipfs_service"] = ipfs_service
    app.extensions["email_service"] = email_service

    limiter.limit("20 per minute")(auth_bp)

    app.register_blueprint(system_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(complaints_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(blockchain_bp)
    app.register_blueprint(geo_bp)
    app.register_blueprint(v1_bp)

    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(self)"
        return response

    @app.errorhandler(413)
    def payload_too_large(_err):
        return jsonify({"error": f"Uploaded file exceeds maximum allowed size ({Config.MAX_UPLOAD_MB} MB)."}), 413

    @app.errorhandler(500)
    def internal_server_error(err):
        app.logger.exception("Unhandled server error: %s", err)
        return jsonify({"error": "Internal server error while processing request."}), 500

    if not app.config.get("SKIP_SEED") and os.getenv("CIVICLEDGER_SKIP_CREATE_ALL") != "1":
        flask_env = os.getenv("FLASK_ENV", Config.FLASK_ENV).strip().lower()
        allow_demo_env = os.getenv("ENABLE_DEMO_SEED", "false" if flask_env == "production" else "true").strip().lower() == "true"
        include_demo = bool(app.config.get("TESTING")) or (flask_env != "production" and allow_demo_env)
        app.config["DEMO_SEED_ACTIVE"] = include_demo
        with app.app_context():
            ensure_seed_data(ai_engine, blockchain_service, include_demo=include_demo)
            if not app.config.get("TESTING"):
                from .bootstrap import bootstrap_admin_from_env

                bootstrap_admin_from_env()

    if Config.ENABLE_ESCALATION_WORKER and not app.config.get("TESTING") and os.getenv("CIVICLEDGER_SKIP_CREATE_ALL") != "1":
        start_escalation_scheduler(app, Config.ESCALATION_POLL_SECONDS)

    return app
