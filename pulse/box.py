"""Box through the Sprites gateway: publish briefs and read the report inbox."""

import json

from .config import CONFIG
from .gateway import call, call_bytes


def upload_brief(name: str, content: bytes) -> dict:
    attributes = json.dumps({"name": name, "parent": {"id": CONFIG.box_folder_id}})
    # Box expects the attributes part before the file part.
    files = {
        "attributes": (None, attributes),
        "file": (name, content, "text/markdown"),
    }
    return call(f"box/{CONFIG.box_connection_id}", CONFIG.box_upload_path,
                method="POST", files=files, timeout=120)


def list_folder(folder_id: str) -> list[dict]:
    res = call(f"box/{CONFIG.box_connection_id}", f"2.0/folders/{folder_id}/items",
               params={"limit": 1000, "fields": "id,name,type"})
    return [e for e in res.get("entries", []) if e.get("type") == "file"]


def download(file_id: str) -> bytes:
    return call_bytes(f"box/{CONFIG.box_connection_id}", f"2.0/files/{file_id}/content")
