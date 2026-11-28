"""Brief renderer. Numbers come from earnings.py; the optional Ollama note may only restate them."""

from __future__ import annotations

import time

import httpx

from .config import CONFIG

MIN_BASE = 20.0  # percent changes off a smaller base are not meaningful


def money(x: float) -> str:
    return f"-${abs(x):.2f}" if x < 0 else f"${x:.2f}"


def narrative(summaries: list[dict]) -> str:
    if not CONFIG.ollama_url or not summaries:
        return ""
    facts = "\n".join(
        f"- {s['app']} {s['latest']}: net {money(s['months'][-1]['net'])} USD, "
        f"purchases {s['months'][-1]['purchases']}, alerts: {'; '.join(s['alerts']) or 'none'}"
        for s in summaries
    )
    prompt = ("Write a 3-sentence note for an indie app developer. Use only these numbers and "
              "do not invent any:\n" + facts)
    try:
        resp = httpx.post(f"{CONFIG.ollama_url}/api/generate",
                          json={"model": CONFIG.ollama_model, "prompt": prompt, "stream": False},
                          timeout=90)
        return resp.json().get("response", "").strip()
    except (httpx.HTTPError, ValueError):
        return ""


def render(summaries: list[dict], notes: list[str], narr: str,
           source: str = "Google Play earnings reports, in USD") -> str:
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    lines = [
        "# Revenue Pulse",
        f"**Generated:** {stamp}  ",
        f"**Source:** {source}. Installs and uninstalls are not in these "
        "reports, so they are not shown.",
        "",
    ]
    if narr:
        lines += ["## Note", narr, ""]
    for s in summaries:
        lines += [f"## {s['app']}",
                  "| Month | Purchases | Gross | Fees and tax | Refunds lost | Net | Net vs prior |",
                  "|---|---|---|---|---|---|---|"]
        prev = None
        for m in s["months"]:
            if prev is None:
                change = "-"
            elif abs(prev["net"]) < MIN_BASE:
                change = "n/m"
            else:
                change = f"{(m['net'] - prev['net']) / abs(prev['net']) * 100:+.1f}%"
            lines.append(
                f"| {m['month']} | {m['purchases']} | {money(m['gross'])} | "
                f"{money(m['fees'] + m['taxes'])} | {money(m['refunds'])} | {money(m['net'])} | {change} |")
            prev = m
        lines += [""] + [f"- ALERT: {a}" for a in s["alerts"]] + [""]
    if notes:
        lines += ["## Import log"] + [f"- {n}" for n in notes] + [""]
    return "\n".join(lines)
