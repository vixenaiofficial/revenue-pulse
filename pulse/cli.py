"""Revenue Pulse CLI.

    python -m pulse.cli doctor
    python -m pulse.cli ingest [--box]   # --box first pulls reports from the Box inbox folder
    python -m pulse.cli release "<app>" "<version>" "<note>" [--date YYYY-MM-DD]
    python -m pulse.cli brief
    python -m pulse.cli recall "<question>"
    python -m pulse.cli wipe-all
    python -m pulse.cli rebuild
"""

from __future__ import annotations

import argparse
import json
import os
import datetime as dt
import hashlib
import shutil
import time
from pathlib import Path

from . import box, brief, dashboard, earnings, memory
from .config import CONFIG
from .gateway import GatewayError, secret_scan
from .schema import validate_rows


def cmd_doctor(_args) -> None:
    leaks = secret_scan()
    print(f"Secret-looking env vars: {leaks or 'none'}")
    print(f"Gateway:  {CONFIG.gateway}")
    print(f"Inbox:    {CONFIG.inbox} (csv and zip)  Box inbox folder={CONFIG.box_inbox_folder_id}")
    print(f"Apps:     {', '.join(CONFIG.app_names.values())}")
    print(f"Box:      folder={CONFIG.box_folder_id} connection={CONFIG.box_connection_id}")
    print(f"Pinecone: connection={CONFIG.pinecone_connection_id} prefix={CONFIG.pinecone_prefix}")
    if leaks:
        print("WARNING: remove these from the Sprite environment before the demo.")


def cmd_ingest(args) -> None:
    if args.box:
        fetched = 0
        for item in box.list_folder(CONFIG.box_inbox_folder_id):
            name = item["name"]
            if name.lower().endswith((".zip", ".csv")):
                Path(CONFIG.inbox).mkdir(parents=True, exist_ok=True)
                (Path(CONFIG.inbox) / name).write_bytes(box.download(item["id"]))
                fetched += 1
        print(f"Downloaded {fetched} report file(s) from Box folder {CONFIG.box_inbox_folder_id}.")
    raw, notes = earnings.read_folder()
    for note in notes:
        print(note)
    valid, rejected = validate_rows(raw)
    for _, message in rejected[:10]:
        print(f"rejected: {message}")
    if valid:
        # Play exports are cumulative, so the inbox is the full truth. Replace stored totals
        # instead of merging, so demo data can never mix into real numbers.
        earnings.STORE.unlink(missing_ok=True)
    total = earnings.save_rows(valid) if valid else 0
    Path(CONFIG.state_dir).mkdir(parents=True, exist_ok=True)
    (Path(CONFIG.state_dir) / "source.txt").write_text("play")
    months = sorted({r.month for r in valid})
    print(f"{len(valid)} totals loaded for months {', '.join(months) or 'none'}; {total} stored.")


def cmd_release(args) -> None:
    day = args.date or dt.datetime.now(dt.timezone.utc).date().isoformat()
    record = {
        "id": hashlib.sha1(f"{args.app}|{args.version}".encode()).hexdigest()[:16],
        "kind": "release",
        "app": args.app,
        "version": args.version,
        "date": day,
        "note": args.note,
        "text": f"{args.app} release {args.version} on {day}: {args.note}",
    }
    print(f"Stored release {args.version} for {args.app} on {day} ({memory.remember(record)}).")


def cmd_brief(_args) -> None:
    rows = earnings.load_rows()
    if not rows:
        print("No earnings stored. Run ingest first.")
        return
    summaries = earnings.summarize(rows)
    for s in summaries:
        cur = s["months"][-1]
        print(f"{s['app']} {s['latest']}: net ${cur['net']:.2f}, purchases {cur['purchases']}, "
              f"refunds lost ${abs(cur['refunds']):.2f}")
        for a in s["alerts"]:
            print(f"   ALERT  {a}")

    marker = Path(CONFIG.state_dir) / "source.txt"
    source_name = marker.read_text().strip() if marker.exists() else "play"
    if source_name.startswith("scenario:"):
        scenario = source_name.split(":", 1)[1]
        notes = [f"Demo scenario '{scenario}': fictional apps and numbers, not real revenue."]
        source = f"SYNTHETIC demo data ({scenario}), not real revenue"
    else:
        _raw, notes = earnings.read_folder()
        source = "Google Play earnings reports, in USD"
    narr = brief.narrative(summaries)
    md = brief.render(summaries, notes, narr, source)
    page = dashboard.render(summaries, memory.releases(), narr, source)
    out = Path(CONFIG.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = out / f"revenue-pulse-{stamp}.md"
    html_path = out / f"revenue-pulse-{stamp}.html"
    path.write_text(md)
    html_path.write_text(page)

    for s in summaries:
        cur = s["months"][-1]
        memory.remember({
            "id": f"snap-{s['latest']}-{s['app']}",
            "kind": "snapshot",
            "app": s["app"],
            "text": (f"{s['app']} in {s['latest']}: net {cur['net']} USD, purchases {cur['purchases']}, "
                     f"refunds lost {abs(cur['refunds'])} USD. Alerts: "
                     f"{'; '.join(s['alerts']) or 'none'}."),
        })

    if os.getenv("PULSE_NO_UPLOAD"):
        print("Box upload skipped (PULSE_NO_UPLOAD is set).")
        print(f"Dashboard saved locally: {html_path}")
        return
    for file_path, data in ((path, md.encode()), (html_path, page.encode())):
        try:
            result = box.upload_brief(file_path.name, data)
            entry = (result.get("entries") or [{}])[0]
            print(f"Uploaded to Box: {entry.get('name', file_path.name)} (id {entry.get('id', '?')})")
        except GatewayError as exc:
            print(f"Box upload failed; kept at {file_path}. {exc}")
    print(f"Dashboard saved locally: {html_path}")


SCENARIO_DIR = Path("samples/scenarios")


def _scenario_file(name: str) -> Path:
    return Path("samples/earnings_totals.json") if name == "real" else SCENARIO_DIR / f"{name}.json"


def cmd_scenarios(_args) -> None:
    print("real            your own Play totals, June to October 2026 (not synthetic)")
    for p in sorted(SCENARIO_DIR.glob("*.json")):
        print(f"{p.stem:<15} {json.loads(p.read_text())['description']}")


def cmd_load_sample(args) -> None:
    """Load monthly totals and release notes so judges can run brief without any Play account."""
    src = _scenario_file(args.scenario)
    if not src.exists():
        print(f"Unknown scenario '{args.scenario}'. Run: python -m pulse.cli scenarios")
        return
    data = json.loads(src.read_text())
    rows = data if isinstance(data, list) else data["rows"]
    releases = [] if isinstance(data, list) else data.get("releases", [])
    state = Path(CONFIG.state_dir)
    state.mkdir(parents=True, exist_ok=True)
    (state / "earnings.json").write_text(json.dumps(rows, indent=2))
    memory_records = []
    for rel in releases:
        memory_records.append({
            "id": hashlib.sha1(f"{rel['app']}|{rel['version']}".encode()).hexdigest()[:16],
            "kind": "release",
            **rel,
            "text": f"{rel['app']} release {rel['version']} on {rel['date']}: {rel['note']}",
        })
    (state / "memory.json").write_text(json.dumps(memory_records, indent=2))
    (state / "source.txt").write_text("play" if args.scenario == "real" else f"scenario:{args.scenario}")
    apps = sorted({r["app"] for r in rows})
    print(f"Loaded '{args.scenario}': {len(rows)} monthly totals, {len(releases)} releases, "
          f"apps: {', '.join(apps)}.")


def cmd_recall(args) -> None:
    hits = memory.recall(args.question)
    if not hits:
        print("Nothing in memory matches that yet.")
        return
    for h in hits:
        print(f"- [{h.get('kind')}] {h.get('text', '')}")


def cmd_wipe_all(_args) -> None:
    for path in (Path(CONFIG.state_dir), Path(CONFIG.out_dir)):
        if path.exists():
            shutil.rmtree(path)
    print("Local state wiped. Memory now lives only in Pinecone and Box.")


def cmd_rebuild(_args) -> None:
    count, source = memory.rebuild()
    print(f"Restored {count} memory records from {source}.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="pulse")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor").set_defaults(func=cmd_doctor)
    ing = sub.add_parser("ingest")
    ing.add_argument("--box", action="store_true", help="first pull reports from the Box inbox folder")
    ing.set_defaults(func=cmd_ingest)
    rel = sub.add_parser("release")
    rel.add_argument("app")
    rel.add_argument("version")
    rel.add_argument("note")
    rel.add_argument("--date")
    rel.set_defaults(func=cmd_release)
    ls = sub.add_parser("load-sample", help="load a demo scenario or your real totals")
    ls.add_argument("--scenario", default="real")
    ls.set_defaults(func=cmd_load_sample)
    sub.add_parser("scenarios", help="list demo scenarios").set_defaults(func=cmd_scenarios)
    sub.add_parser("brief").set_defaults(func=cmd_brief)
    rec = sub.add_parser("recall")
    rec.add_argument("question")
    rec.set_defaults(func=cmd_recall)
    sub.add_parser("wipe-all").set_defaults(func=cmd_wipe_all)
    sub.add_parser("rebuild").set_defaults(func=cmd_rebuild)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
