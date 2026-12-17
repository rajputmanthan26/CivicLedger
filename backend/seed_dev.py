"""Explicit standalone development seed script (never run automatically in production)."""
from app import create_app
from app.seed import ensure_seed_data

if __name__ == "__main__":
    app = create_app({"SKIP_SEED": True})
    with app.app_context():
        ensure_seed_data(
            app.extensions["ai_engine"],
            app.extensions["blockchain_service"],
            include_demo=True,
        )
    print("Development reference & demo dataset synchronized.")
