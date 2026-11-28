"""All connector calls go through the Sprites gateway. No credential is read or sent from here."""

import os
import re

import httpx

from .config import CONFIG

SECRET_NAME = re.compile(r"(API_KEY|TOKEN|SECRET|PASSWORD)", re.IGNORECASE)


class GatewayError(RuntimeError):
    pass


def call(connector: str, path: str, *, method: str = "GET", json=None,
         files=None, params=None, timeout: float = 60.0):
    url = f"{CONFIG.gateway.rstrip('/')}/{connector}/{path.lstrip('/')}"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.request(method, url, json=json, files=files, params=params)
    except httpx.HTTPError as exc:
        raise GatewayError(f"{connector}: network error: {exc}") from exc
    if resp.status_code >= 400:
        raise GatewayError(f"{connector} {path} returned {resp.status_code}: {resp.text[:300]}")
    if "application/json" in resp.headers.get("content-type", ""):
        return resp.json()
    return resp.text


def call_bytes(connector: str, path: str, *, timeout: float = 120.0) -> bytes:
    """Raw download through the gateway (for example, a Box file)."""
    url = f"{CONFIG.gateway.rstrip('/')}/{connector}/{path.lstrip('/')}"
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url)
    except httpx.HTTPError as exc:
        raise GatewayError(f"{connector}: network error: {exc}") from exc
    if resp.status_code >= 400:
        raise GatewayError(f"{connector} {path} returned {resp.status_code}: {resp.text[:300]}")
    return resp.content


def secret_scan() -> list[str]:
    return sorted(k for k in os.environ if SECRET_NAME.search(k))
