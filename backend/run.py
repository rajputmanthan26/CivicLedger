import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    is_prod = os.getenv("FLASK_ENV", "development").strip().lower() == "production"
    host = os.getenv("HOST") or ("0.0.0.0" if (is_prod or os.getenv("PORT")) else "127.0.0.1")
    app.run(host=host, port=port, debug=os.getenv("FLASK_ENV") == "development")
