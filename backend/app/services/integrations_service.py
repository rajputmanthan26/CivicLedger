import smtplib
from email.message import EmailMessage
import requests


class IPFSService:
    """Pins evidence files to Pinata IPFS when configured, otherwise reports explicit local SHA-256 mode."""

    def __init__(self, pinata_jwt: str = "", gateway_url: str = "https://gateway.pinata.cloud/ipfs"):
        self.pinata_jwt = pinata_jwt
        self.gateway_url = gateway_url.rstrip("/")

    def is_configured(self) -> bool:
        return bool(self.pinata_jwt)

    def pin_bytes(self, filename: str, data: bytes, mime_type: str) -> dict:
        if not self.is_configured():
            return {
                "ipfs_cid": None,
                "storage_mode": "local_sha256",
                "setup_required": True,
                "message": "PINATA_JWT not configured; stored locally with SHA-256 integrity anchoring.",
            }

        resp = requests.post(
            "https://api.pinata.cloud/pinning/pinFileToIPFS",
            headers={"Authorization": f"Bearer {self.pinata_jwt}"},
            files={"file": (filename, data, mime_type)},
            timeout=20,
        )
        resp.raise_for_status()
        payload = resp.json()
        cid = payload.get("IpfsHash")
        return {
            "ipfs_cid": cid,
            "storage_mode": "pinata_ipfs",
            "setup_required": False,
            "gateway_url": f"{self.gateway_url}/{cid}" if cid else None,
        }

    def status(self) -> dict:
        return {
            "name": "IPFS Decentralized Storage (Pinata)",
            "configured": self.is_configured(),
            "setup_required": not self.is_configured(),
            "active_mode": "pinata_ipfs" if self.is_configured() else "local_sha256_fallback",
            "required_env_vars": ["PINATA_JWT", "PINATA_GATEWAY"],
            "message": (
                "Connected to Pinata IPFS pinning."
                if self.is_configured()
                else "Setup required for IPFS pinning (PINATA_JWT unset). Evidence files are hashed with SHA-256 and anchored on-chain."
            ),
        }


class EmailNotificationService:
    """Dispatches real SMTP TLS alerts when configured; otherwise records explicit setup_required status."""

    def __init__(
        self,
        host: str = "",
        port: int = 587,
        user: str = "",
        password: str = "",
        from_email: str = "noreply@civicledger.local",
        use_tls: bool = True,
    ):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.from_email = from_email
        self.use_tls = use_tls

    def is_configured(self) -> bool:
        return bool(self.host and self.user and self.password)

    def send_email(self, to_email: str, subject: str, body: str) -> str:
        if not self.is_configured():
            return "setup_required"

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.from_email
        msg["To"] = to_email
        msg.set_content(body)

        with smtplib.SMTP(self.host, self.port, timeout=15) as server:
            if self.use_tls:
                server.starttls()
            server.login(self.user, self.password)
            server.send_message(msg)
        return "delivered"

    def status(self) -> dict:
        return {
            "name": "SMTP Email Notifications",
            "configured": self.is_configured(),
            "setup_required": not self.is_configured(),
            "active_mode": "smtp_tls" if self.is_configured() else "in_app_only",
            "required_env_vars": ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM_EMAIL"],
            "message": (
                f"SMTP configured at {self.host}:{self.port}."
                if self.is_configured()
                else "Setup required for external email delivery (SMTP_HOST/SMTP_USER/SMTP_PASSWORD unset). In-app notifications remain active."
            ),
        }
