"""Builds the demo scenarios judges can load with `python -m pulse.cli load-sample --scenario <name>`.

Every number here is SYNTHETIC. The app names are fictional examples, not real apps.
Your real totals live in samples/earnings_totals.json and are loaded with --scenario real.

Run from the project root:  python samples/make_scenarios.py
"""

import json
from pathlib import Path

OUT = Path(__file__).parent / "scenarios"
MONTHS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]


def month_rows(app, month, purchases, price, refunds=0, refund_value=0.0):
    """Same shape the real Play reports produce: gross charge, Google's 15% fee, a small tax, refunds."""
    rows = []
    if True:  # keep every month present, even with zero sales
        gross = round(purchases * price, 2)
        rows.append({"month": month, "app": app, "kind": "charge", "usd": gross,
                     "purchases": purchases, "events": 0})
        rows.append({"month": month, "app": app, "kind": "fee", "usd": round(-0.15 * gross, 2),
                     "purchases": 0, "events": 0})
        rows.append({"month": month, "app": app, "kind": "tax", "usd": round(-0.02 * gross, 2),
                     "purchases": 0, "events": 0})
    if refunds:
        rows.append({"month": month, "app": app, "kind": "refund", "usd": -round(refund_value, 2),
                     "purchases": 0, "events": refunds})
    return rows


def series(app, purchases, price, refunds=None):
    refunds = refunds or [0] * len(MONTHS)
    out = []
    for m, p, r in zip(MONTHS, purchases, refunds):
        out += month_rows(app, m, p, price, r, r * price)
    return out


def release(app, version, date, note):
    return {"app": app, "version": version, "date": date, "note": note}


SCENARIOS = {
    "growth": {
        "description": "Two apps growing. FocusFlow adds a widget, NoteSnap launches in August.",
        "rows": series("FocusFlow", [20, 28, 35, 44, 52, 61], 2.99)
                + series("NoteSnap", [0, 0, 6, 11, 15, 19], 1.99),
        "releases": [release("FocusFlow", "2.0", "2026-07-03", "Home screen widget"),
                     release("NoteSnap", "1.0", "2026-08-01", "First release")],
    },
    "paywall_drop": {
        "description": "ClipCraft's October paywall change cuts purchases in half and refunds spike.",
        "rows": series("ClipCraft", [40, 42, 41, 43, 44, 17], 3.49, [0, 1, 0, 1, 2, 4]),
        "releases": [release("ClipCraft", "3.8", "2026-07-12", "New onboarding"),
                     release("ClipCraft", "4.0", "2026-10-06", "Stricter paywall, weekly plan removed")],
    },
    "churn": {
        "description": "PixelPal's monthly subscribers leave one by one. No purchases in October.",
        "rows": series("PixelPal", [30, 26, 22, 15, 9, 0], 0.99),
        "releases": [release("PixelPal", "2.4", "2026-08-15", "Redesigned home screen")],
    },
    "new_app": {
        "description": "A brand-new app with one month of data, so the brief explains there is no trend yet.",
        "rows": series("Quizly", [0, 0, 0, 0, 0, 7], 2.49),
        "releases": [release("Quizly", "1.0", "2026-10-02", "Launch")],
    },
    "portfolio": {
        "description": "Four apps side by side: the full dashboard view judges see first.",
        "rows": series("FocusFlow", [20, 28, 35, 44, 52, 61], 2.99)
                + series("ClipCraft", [40, 42, 41, 43, 44, 17], 3.49, [0, 1, 0, 1, 2, 4])
                + series("PixelPal", [30, 26, 22, 15, 9, 6], 0.99)
                + series("NoteSnap", [0, 0, 6, 11, 15, 19], 1.99),
        "releases": [release("ClipCraft", "4.0", "2026-10-06", "Stricter paywall, weekly plan removed"),
                     release("NoteSnap", "1.0", "2026-08-01", "First release")],
    },
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, spec in SCENARIOS.items():
        payload = {"name": name, "synthetic": True, **spec}
        (OUT / f"{name}.json").write_text(json.dumps(payload, indent=2))
        print(f"wrote samples/scenarios/{name}.json ({len(spec['rows'])} rows)")


if __name__ == "__main__":
    main()
