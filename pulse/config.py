"""Non-secret settings. Connector credentials are injected by the Sprites gateway, never read here."""

import os
from dataclasses import dataclass, field


def _e(name: str, default: str = "") -> str:
    return os.getenv(name, default)


# Package IDs from your Play Console exports, mapped to readable names.
APP_NAMES = {
    "com.dntech.videosaver.nowatermark": "ClipGrab",
    "com.dntech.vibecheck.partygame": "VibeCheck",
}


@dataclass(frozen=True)
class Config:
    gateway: str = _e("FLY_GATEWAY_URL", "https://api.sprites.dev/v1/gateway")
    inbox: str = _e("PULSE_INBOX", "inbox")
    state_dir: str = _e("PULSE_STATE", "state")
    out_dir: str = _e("PULSE_OUT", "out")
    alert_pct: float = float(_e("ALERT_PCT", "20"))
    box_folder_id: str = _e("BOX_FOLDER_ID", "0")
    box_inbox_folder_id: str = _e("BOX_INBOX_FOLDER_ID", "0")
    box_connection_id: str = _e("BOX_CONNECTION_ID", "MW9-qMTxdMrSPmK8X2DCcQ")
    box_upload_path: str = _e("BOX_UPLOAD_PATH", "upload/files/content")
    pinecone_connection_id: str = _e("PINECONE_CONNECTION_ID", "HuAhSMJw7nQ_tXWL5PU72A")
    pinecone_prefix: str = _e("PINECONE_PREFIX", "indexes/revenue-pulse/")
    pinecone_namespace: str = _e("PINECONE_NAMESPACE", "revenue-pulse")
    pinecone_dim: int = int(_e("PINECONE_DIM", "512"))
    ollama_url: str = _e("OLLAMA_URL", "")
    ollama_model: str = _e("OLLAMA_MODEL", "llama3.2")
    app_names: dict = field(default_factory=lambda: dict(APP_NAMES))


CONFIG = Config()
