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
    total = earnings.save_rows(valid) if valid else 0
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

    _raw, notes = earnings.read_folder()
    narr = brief.narrative(summaries)
    md = brief.render(summaries, notes, narr)
    page = dashboard.render(summaries, memory.releases(), narr)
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

    for file_path, data in ((path, md.encode()), (html_path, page.encode())):
        try:
            result = box.upload_brief(file_path.name, data)
            entry = (result.get("entries") or [{}])[0]
            print(f"Uploaded to Box: {entry.get('name', file_path.name)} (id {entry.get('id', '?')})")
        except GatewayError as exc:
            print(f"Box upload failed; kept at {file_path}. {exc}")
    print(f"Dashboard saved locally: {html_path}")


def cmd_load_sample(_args) -> None:
    """Load the published monthly totals so judges can run brief without Play data."""
    src = Path("samples/earnings_totals.json")
    dst = Path(CONFIG.state_dir) / "earnings.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text())
    print(f"Loaded {len(earnings.load_rows())} monthly totals from {src}.")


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
    sub.add_parser("load-sample", help="use the published monthly totals").set_defaults(func=cmd_load_sample)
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
