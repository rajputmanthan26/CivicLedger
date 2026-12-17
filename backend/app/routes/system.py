from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from ..config import Config
from ..db import get_db_meta, get_engine

system_bp = Blueprint("system", __name__, url_prefix="/api")


@system_bp.get("/health")
def health():
    db_ok = False
    db_error = None
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        db_error = str(exc)

    blockchain = current_app.extensions["blockchain_service"].get_status()
    ai_engine = current_app.extensions["ai_engine"]

    return jsonify(
        {
            "app": Config.APP_NAME,
            "prototype_disclaimer": Config.PROTOTYPE_DISCLAIMER,
            "status": "healthy" if (db_ok and blockchain.get("connected")) else "degraded",
            "swagger_docs_url": "/api/docs/",
            "database": {
                "connected": db_ok,
                "error": db_error,
                **(current_app.extensions.get("db_meta") or get_db_meta()),
            },
            "blockchain": blockchain,
            "ai_engine": {
                "ready": True,
                "model_version": ai_engine.model_version,
                "category_cv_accuracy": ai_engine.metrics.get("category_cv_accuracy"),
                "provider_status": ai_engine.provider_status(),
            },
        }
    )


@system_bp.get("/system/integrations")
def integrations_status():
    db_meta = current_app.extensions.get("db_meta") or get_db_meta()
    blockchain = current_app.extensions["blockchain_service"].get_status()
    ai_provider = current_app.extensions["ai_engine"].provider_status()
    ipfs = current_app.extensions["ipfs_service"].status()
    email = current_app.extensions["email_service"].status()

    return jsonify(
        {
            "prototype_disclaimer": Config.PROTOTYPE_DISCLAIMER,
            "environment": current_app.config.get("FLASK_ENV", Config.FLASK_ENV),
            "demo_seed_active": bool(current_app.config.get("DEMO_SEED_ACTIVE", False)),
            "integrations": [
                {
                    "id": "database",
                    "name": "MySQL 8.0 Relational Database",
                    "configured": not db_meta.get("setup_required", True),
                    "setup_required": db_meta.get("setup_required", True),
                    "active_mode": db_meta.get("mode"),
                    "engine": db_meta.get("engine"),
                    "server_version": db_meta.get("server_version"),
                    "required_env_vars": [
                        "DB_ENGINE=mysql",
                        "MYSQL_HOST",
                        "MYSQL_PORT",
                        "MYSQL_USER",
                        "MYSQL_PASSWORD",
                        "MYSQL_DATABASE",
                    ],
                    "message": db_meta.get("message"),
                },
                {
                    "id": "blockchain",
                    "name": "Ethereum EVM / Solidity Smart Contract",
                    "configured": blockchain.get("connected", False),
                    "setup_required": not blockchain.get("connected", False),
                    "active_mode": f"evm_chain_{blockchain.get('chain_id')}"
                    if blockchain.get("connected")
                    else "node_offline_or_undeployed",
                    "required_env_vars": ["WEB3_RPC_URL", "SEPOLIA_RPC_URL", "CONTRACT_ADDRESS", "DEPLOYER_PRIVATE_KEY"],
                    "message": blockchain.get("message"),
                    "details": blockchain,
                },
                {"id": "ai_provider", **ai_provider},
                {"id": "ipfs", **ipfs},
                {"id": "smtp", **email},
            ],
        }
    )
