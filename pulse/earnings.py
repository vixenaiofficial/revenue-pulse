"""Read Google Play earnings reports (CSV or zip), aggregate by app and month, and check for changes.

Only totals are kept. Buyer location, order numbers, and other per-transaction details are never stored.
"""

from __future__ import annotations

import csv
import glob
import hashlib
import io
import json
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .config import CONFIG
from .schema import EarningsRow

KIND = {
    "Charge": "charge",
    "Google fee": "fee", "Google fee refund": "fee",
    "Tax": "tax", "Tax refund": "tax", "Tax chargeback": "tax",
    "Charge refund": "refund",
    "Chargeback": "chargeback",
}
LOSS_TYPES = {"Charge refund", "Chargeback"}
STORE = Path(CONFIG.state_dir) / "earnings.json"
REQUIRED = {"Transaction Type", "Transaction Date", "Amount (Merchant Currency)"}


def _sources(folder: str):
    for path in sorted(glob.glob(f"{folder}/*")):
        p = Path(path)
        if p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for name in sorted(z.namelist()):
                    if name.lower().endswith(".csv"):
                        yield f"{p.name}:{name}", z.read(name)
        elif p.suffix.lower() == ".csv":
            yield p.name, p.read_bytes()


def read_folder(folder: str = CONFIG.inbox) -> tuple[list[dict], list[str]]:
    notes: list[str] = []
    seen: set[str] = set()
    agg: dict[tuple, dict] = defaultdict(lambda: {"usd": 0.0, "purchases": 0, "events": 0})
    unknown: dict[str, int] = defaultdict(int)

    for name, data in _sources(folder):
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            notes.append(f"{name}: identical to an earlier file, skipped")
            continue
        seen.add(digest)

        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
        if not REQUIRED <= set(reader.fieldnames or []):
            notes.append(f"{name}: skipped, not a Play earnings report")
            continue

        count = 0
        for row in reader:
            ttype = (row.get("Transaction Type") or "").strip()
            kind = KIND.get(ttype)
            if kind is None:
                unknown[ttype or "(blank)"] += 1
                continue
            month = datetime.strptime(row["Transaction Date"].strip(), "%b %d, %Y").strftime("%Y-%m")
            pkg = (row.get("Package ID") or "").strip()
            app = CONFIG.app_names.get(pkg, pkg or "Unattributed")
            a = agg[(month, app, kind)]
            a["usd"] += float(row.get("Amount (Merchant Currency)") or 0)
            if kind == "charge":
                a["purchases"] += 1
            if ttype in LOSS_TYPES:
                a["events"] += 1
            count += 1
        notes.append(f"{name}: {count} rows read")

    if unknown:
        notes.append(f"Unrecognized transaction types ignored: {dict(unknown)}")
    raw = [
        {"month": m, "app": a, "kind": k, "usd": round(v["usd"], 2),
         "purchases": v["purchases"], "events": v["events"]}
        for (m, a, k), v in agg.items()
    ]
    return raw, notes


def load_rows() -> list[EarningsRow]:
    if not STORE.exists():
        return []
    return [EarningsRow(**r) for r in json.loads(STORE.read_text())]


def save_rows(rows: list[EarningsRow]) -> int:
    merged = {(r.month, r.app, r.kind): r for r in load_rows()}
    for r in rows:
        merged[(r.month, r.app, r.kind)] = r  # newer export replaces older totals
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps([r.model_dump() for r in merged.values()], indent=2))
    return len(merged)


def _pct(new: float, old: float) -> float | None:
    if old == 0:
        return None
    return round((new - old) / abs(old) * 100, 1)


def monthly(rows: list[EarningsRow]) -> dict[str, list[dict]]:
    keys = ("gross", "fees", "taxes", "refunds", "net", "purchases", "lost_events")
    by: dict[str, dict[str, dict]] = defaultdict(lambda: defaultdict(lambda: dict.fromkeys(keys, 0.0)))
    for r in rows:
        m = by[r.app][r.month]
        m["net"] += r.usd
        if r.kind == "charge":
            m["gross"] += r.usd
            m["purchases"] += r.purchases
        elif r.kind == "fee":
            m["fees"] += r.usd
        elif r.kind == "tax":
            m["taxes"] += r.usd
        else:  # refund or chargeback
            m["refunds"] += r.usd
            m["lost_events"] += r.events
    out = {}
    for app, months in by.items():
        series = []
        for month in sorted(months):
            d = {k: round(v, 2) for k, v in months[month].items()}
            d["purchases"] = int(d["purchases"])
            d["lost_events"] = int(d["lost_events"])
            d["month"] = month
            series.append(d)
        out[app] = series
    return out


def alerts(series: list[dict]) -> list[str]:
    if not series:
        return []
    if len(series) < 2:
        return ["Only one month of data so far, so no trend yet."]
    cur, prev = series[-1], series[-2]
    out = []
    p = _pct(cur["net"], prev["net"])
    if p is not None and p <= -CONFIG.alert_pct:
        out.append(f"Net proceeds down {abs(p)}% in {cur['month']} vs {prev['month']}")
    q = _pct(cur["purchases"], prev["purchases"])
    if q is not None and q <= -CONFIG.alert_pct:
        out.append(f"Purchases down {abs(q)}% in {cur['month']} vs {prev['month']}")
    if cur["lost_events"] > 0:
        out.append(f"{cur['lost_events']} refund(s)/chargeback(s) in {cur['month']} "
                   f"cost ${abs(cur['refunds']):.2f} (before fee reversals)")
    if cur["purchases"] == 0 and prev["purchases"] > 0:
        out.append(f"No purchases in {cur['month']}")
    return out


def summarize(rows: list[EarningsRow]) -> list[dict]:
    series = monthly(rows)
    return [
        {"app": app, "currency": "USD", "months": s, "latest": s[-1]["month"], "alerts": alerts(s)}
        for app, s in sorted(series.items())
    ]
