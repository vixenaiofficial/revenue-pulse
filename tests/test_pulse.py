import csv
import io
import zipfile

from pulse import earnings
from pulse.schema import EarningsRow, validate_rows

HEADER = ["Description", "Transaction Date", "Transaction Type", "Package ID",
          "Amount (Merchant Currency)"]


def _csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(HEADER)
    for date, ttype, pkg, usd in rows:
        w.writerow(["GPA.TEST", date, ttype, pkg, usd])
    return buf.getvalue().encode()


def _folder(tmp_path, rows_by_file):
    for name, rows in rows_by_file.items():
        (tmp_path / name).write_bytes(_csv(rows))
    return str(tmp_path)


def test_monthly_totals_and_losses(tmp_path):
    pkg = "com.dntech.videosaver.nowatermark"
    folder = _folder(tmp_path, {"oct.csv": [
        ("Oct 1, 2026", "Charge", pkg, "10.00"),
        ("Oct 2, 2026", "Charge", pkg, "5.00"),
        ("Oct 2, 2026", "Google fee", pkg, "-4.50"),
        ("Oct 8, 2026", "Chargeback", pkg, "-3.00"),
    ]})
    raw, _ = earnings.read_folder(folder)
    rows, _ = validate_rows(raw)
    s = earnings.summarize(rows)[0]
    assert s["app"] == "ClipGrab"
    oct_ = s["months"][-1]
    assert oct_["purchases"] == 2
    assert oct_["gross"] == 15.0
    assert oct_["net"] == 7.5
    assert oct_["lost_events"] == 1


def test_identical_files_are_counted_once(tmp_path):
    rows = [("Oct 1, 2026", "Charge", "com.dntech.vibecheck.partygame", "4.32")]
    folder = _folder(tmp_path, {"a.csv": rows})
    (tmp_path / "copy.csv").write_bytes((tmp_path / "a.csv").read_bytes())
    raw, notes = earnings.read_folder(folder)
    assert any("identical" in n for n in notes)
    assert earnings.summarize(validate_rows(raw)[0])[0]["months"][-1]["purchases"] == 1


def test_zip_inbox_is_read(tmp_path):
    rows = [("Oct 1, 2026", "Charge", "com.dntech.videosaver.nowatermark", "9.00")]
    with zipfile.ZipFile(tmp_path / "earn.zip", "w") as z:
        z.writestr("PlayApps_202610.csv", _csv(rows))
    raw, notes = earnings.read_folder(str(tmp_path))
    assert raw and any("earn.zip" in n for n in notes)


def test_net_drop_raises_alert():
    rows = [
        EarningsRow(month="2026-09", app="ClipGrab", kind="charge", usd=60.0, purchases=20),
        EarningsRow(month="2026-10", app="ClipGrab", kind="charge", usd=20.0, purchases=5),
    ]
    alerts = earnings.summarize(rows)[0]["alerts"]
    assert any("Net proceeds down" in a for a in alerts)
    assert any("Purchases down" in a for a in alerts)


def test_bad_month_is_rejected():
    valid, rejected = validate_rows([{"month": "Oct", "app": "ClipGrab", "kind": "charge", "usd": 1}])
    assert not valid and rejected


def test_refund_totals_in_separate_kind():
    rows = [EarningsRow(month="2026-07", app="ClipGrab", kind="refund", usd=-10.15, events=1)]
    m = earnings.monthly(rows)["ClipGrab"][0]
    assert m["refunds"] == -10.15 and m["lost_events"] == 1
