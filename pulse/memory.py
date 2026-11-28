"""Memory for releases and briefs. Pinecone is the durable copy; the local file is a cache."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from .config import CONFIG
from .gateway import GatewayError, call

STORE = Path(CONFIG.state_dir) / "memory.json"


def embed(text: str) -> list[float]:
    """Deterministic hashing vector: no key, works offline. Dimension must match the Pinecone index."""
    dim = CONFIG.pinecone_dim
    vec = [0.0] * dim
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        h = int(hashlib.md5(token.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0 if (h >> 1) & 1 else -1.0
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def _load() -> dict[str, dict]:
    if STORE.exists():
        return {r["id"]: r for r in json.loads(STORE.read_text())}
    return {}


def _save(records: dict[str, dict]) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(list(records.values()), indent=2))


def _pc(path: str, body: dict) -> dict:
    return call(f"pinecone/{CONFIG.pinecone_connection_id}", f"{CONFIG.pinecone_prefix}{path}", method="POST", json=body)


def remember(record: dict) -> str:
    """record needs id, kind, text, plus any metadata. Returns where it was saved."""
    records = _load()
    records[record["id"]] = record
    _save(records)
    try:
        _pc("vectors/upsert", {
            "namespace": CONFIG.pinecone_namespace,
            "vectors": [{"id": record["id"], "values": embed(record["text"]), "metadata": record}],
        })
        return "pinecone"
    except GatewayError as exc:
        return f"local only: {exc}"


def releases(app: str | None = None) -> list[dict]:
    return [r for r in _load().values()
            if r.get("kind") == "release" and (app is None or r["app"] == app)]


def recall(question: str, top_k: int = 5) -> list[dict]:
    try:
        res = _pc("query", {
            "namespace": CONFIG.pinecone_namespace,
            "vector": embed(question),
            "topK": top_k,
            "includeMetadata": True,
        })
        return [m["metadata"] for m in res.get("matches", []) if "metadata" in m]
    except GatewayError:
        words = set(re.findall(r"[a-z0-9]+", question.lower()))
        scored = []
        for r in _load().values():
            overlap = len(words & set(re.findall(r"[a-z0-9]+", r["text"].lower())))
            if overlap:
                scored.append((overlap, r))
        return [r for _, r in sorted(scored, key=lambda x: -x[0])[:top_k]]


def rebuild() -> tuple[int, str]:
    try:
        res = _pc("query", {
            "namespace": CONFIG.pinecone_namespace,
            "vector": embed("release revenue installs brief"),
            "topK": 1000,
            "includeMetadata": True,
        })
    except GatewayError as exc:
        return 0, f"Pinecone unavailable: {exc}"
    records = _load()
    count = 0
    for match in res.get("matches", []):
        meta = match.get("metadata") or {}
        if "id" in meta:
            records[meta["id"]] = meta
            count += 1
    _save(records)
    return count, "pinecone"
