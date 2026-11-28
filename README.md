# Revenue Pulse

A monthly revenue brief for your Android apps, built from Google Play earnings reports. It shows net proceeds, purchases, refunds and chargebacks per app and month, flags drops, and uploads a Markdown brief and HTML dashboard to Box. Pinecone keeps release notes and past briefs, so a fresh Sprite can recall them.

## Data flow

1. Download your earnings reports from Play Console (zip or CSV).
2. Upload them to a Box folder. The Sprite downloads them through the Box connector, so no Google key is stored.
3. `python -m pulse.cli ingest --box` pulls the reports, skips duplicates and non-earnings files, and totals them per app and month.
4. `python -m pulse.cli release "ClipGrab" "3.2" "new paywall" --date YYYY-MM-DD` logs a release.
5. `python -m pulse.cli brief` writes `out/*.md` and `out/*.html`, and uploads both to Box.
6. `python -m pulse.cli wipe-all` then `python -m pulse.cli rebuild` simulates a new Sprite. `recall` answers from Pinecone.

## Privacy

Only monthly totals are stored. Buyer location, city, postal code, and order numbers are read but never kept. Play exports are excluded from git.

## Limits

- Installs and uninstalls are not in earnings reports, so they are not shown.
- Percent changes show as n/m when the prior month is under $20.
- Subscription cancellations are not identified directly. Losses appear as refunds and chargebacks.

## Setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
```

## Settings

| Variable | Default | Purpose |
|---|---|---|
| `BOX_INBOX_FOLDER_ID` | `0` | Box folder holding the earnings reports |
| `BOX_FOLDER_ID` | `0` | Box folder for briefs |
| `ALERT_PCT` | `20` | change that raises an alert |
| `OLLAMA_URL` | empty | optional 3-sentence note at the top of the brief |

## Try it without Play data

The real Play Console exports contain buyer details, so they are not in this repo. Instead, `samples/earnings_totals.json` holds the monthly totals only (app, month, amounts, and counts). To run the full brief without any Play data:

```bash
python -m pulse.cli load-sample
python -m pulse.cli brief
```

The brief and dashboard are written to `out/`. Box and Pinecone still need your own connectors to upload and recall.
