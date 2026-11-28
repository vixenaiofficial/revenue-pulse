"""Single-file HTML dashboard. No external assets, so it opens offline and from Box."""

from __future__ import annotations

import html
import time

from .brief import MIN_BASE, money

STYLE = """
:root { --bg:#f6f7f9; --card:#fff; --text:#16181d; --muted:#6b7280; --line:#e5e7eb; --bar:#4f46e5; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#0f1115; --card:#181b22; --text:#eef0f4; --muted:#9aa3b2; --line:#2a2f3a; --bar:#818cf8; }
}
* { box-sizing: border-box; }
body { margin:0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
       background:var(--bg); color:var(--text); padding:20px; }
h1 { margin:0 0 4px; font-size:24px; }
.sub { color:var(--muted); margin-bottom:20px; font-size:14px; }
.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:16px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; }
.card header { display:flex; justify-content:space-between; align-items:center; gap:8px; }
.card h2 { font-size:17px; margin:0; }
.card h3 { font-size:12px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); margin:16px 0 6px; }
.badge { font-size:12px; font-weight:600; padding:4px 10px; border-radius:999px; white-space:nowrap; }
.green { background:#dcfce7; color:#166534; } .amber { background:#fef3c7; color:#92400e; }
.red { background:#fee2e2; color:#991b1b; }
.big { font-size:28px; font-weight:700; margin-top:12px; }
.change { font-size:13px; color:var(--muted); }
.bars { display:flex; align-items:flex-end; gap:8px; height:110px; margin-top:24px; }
.bars div { flex:1; background:var(--bar); border-radius:6px 6px 0 0; min-height:3px; position:relative; }
.bars span { position:absolute; bottom:-18px; left:0; right:0; text-align:center; font-size:11px; color:var(--muted); }
.bars b { position:absolute; top:-18px; left:-4px; right:-4px; text-align:center; font-size:11px; }
ul { margin:0; padding-left:18px; font-size:14px; line-height:1.6; }
.note { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:16px; }
.muted { color:var(--muted); font-size:13px; }
"""


def _status(s: dict) -> tuple[str, str]:
    text = " ".join(s["alerts"])
    if "down" in text or "No purchases" in text:
        return "red", "Needs attention"
    if s["alerts"]:
        return "amber", "Watch"
    return "green", "Healthy"


def render(summaries: list[dict], releases: list[dict], narr: str,
           source: str = "Google Play earnings reports, in USD") -> str:
    e = html.escape
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    cards = []
    for s in summaries:
        months = s["months"]
        cur = months[-1]
        prev = months[-2] if len(months) > 1 else None
        color, label = _status(s)
        change = ""
        if prev is not None and abs(prev["net"]) >= MIN_BASE:
            change = f"{(cur['net'] - prev['net']) / abs(prev['net']) * 100:+.1f}% vs {prev['month']}"
        peak = max((abs(m["net"]) for m in months), default=1) or 1
        bars = "".join(
            f"<div style='height:{max(3, abs(m['net']) / peak * 100):.0f}%'>"
            f"<b>{money(m['net'])}</b><span>{m['month'][5:]}</span></div>"
            for m in months)
        alerts = "".join(f"<li>{e(a)}</li>" for a in s["alerts"]) or "<li>No alerts</li>"
        cards.append(
            "<section class='card'>"
            f"<header><h2>{e(s['app'])}</h2><span class='badge {color}'>{label}</span></header>"
            f"<div class='big'>{money(cur['net'])}</div>"
            f"<div class='change'>net proceeds in {cur['month']} {e(change)}</div>"
            f"<div class='muted'>{cur['purchases']} purchases · {money(cur['refunds'])} refunds lost</div>"
            f"<div class='bars'>{bars}</div>"
            f"<h3>Alerts</h3><ul>{alerts}</ul>"
            "</section>")

    release_items = "".join(
        f"<li><b>{e(r['app'])}</b> {e(r['version'])} on {e(r['date'])}: {e(r['note'])}</li>"
        for r in releases) or "<li>None logged yet</li>"
    note = f"<section class='note'>{e(narr)}</section>" if narr else ""
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>Revenue Pulse</title>"
        f"<style>{STYLE}</style></head><body>"
        "<h1>Revenue Pulse</h1>"
        f"<div class='sub'>Generated {stamp}. {e(source)}. "
        "Installs are not in these reports.</div>"
        f"{note}<div class='grid'>{''.join(cards)}</div>"
        f"<section class='note'><h3>Releases logged</h3><ul>{release_items}</ul></section>"
        "</body></html>")
