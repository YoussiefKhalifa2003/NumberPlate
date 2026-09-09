# Plate price

A local app for **Abu Dhabi distinctive number plates**. It estimates a plate from premium auction sales, shows that market on one page, and builds an auction lot list from unsold stock.

English and Arabic. Light and dark. Nothing here is a bid, a reserve, or a promised sale.

Typical price in this project always means the **median** of real sales on file.

---

## What you can do

| Tab | What it is |
| --- | --- |
| **Analysis** | Premium-auction sales only: money, kinds, lengths, patterns, auctions over time. Click a chart to open the sales behind it. Ordinary general-lot prices are not in these charts. |
| **Past sales** | The sold book. Search is an **exact** plate number. |
| **Unsold** | Distinctive plates still listed. Search is an **exact** plate number, filtered as you type. |
| **Auction strategy** | A four-step list builder: kind and how many lots, number styles, sales target and auction day, then a preview you can export. |
| **Estimate** | Type a plate. Distinctive numbers are priced from the premium book. Ordinary 5-digit plates are priced like general lots, usually a few thousand dirhams. |
| **Compare** | Two sides: years, auctions, or live vs electronic. |
| **Assistant** | Bottom-right copilot. Speaks English and Arabic. It fills Auction strategy and can open the other tabs. It does not invent plates or prices. |

---

## Run

Python 3.12. The model and parquet files in `models/` and `data/` are enough to serve the app. Retraining needs the Excel workbooks in `translated_files/`.

```bash
py -3.12 -m pip install -r requirements.txt
py -3.12 -m uvicorn app:app --host 127.0.0.1 --port 8766
```

Open [http://127.0.0.1:8766/](http://127.0.0.1:8766/).

`python app.py` is the same app on port **8765**.

### Assistant

Plate AI runs on **rules only by default**: every command (filters, wizard steps, chips, estimate, past sales, unsold, compare, Arabic and English) is parsed by `src/assistant/normalize.py` and never leaves the machine. No model, no GPU, no download. Greetings and thanks get a short canned reply.

To use a local model instead (only for free-text the rules do not cover), install Ollama and start the server with `ASSISTANT_LLM=ollama`:

```bash
ollama pull qwen3:14b
ASSISTANT_LLM=ollama py -3.12 -m uvicorn app:app --host 127.0.0.1 --port 8766
```

Falls back to `qwen3:8b`, then `qwen3-vl:8b`. Optional env: `OLLAMA_URL` (default `http://127.0.0.1:11434`), `ASSISTANT_MODEL` (default `qwen3:14b`). If Ollama is down in that mode, the panel shows offline and the rest of the site still works.

The assistant search is the same **exact** plate match as the tabs. “Containing 333” is refused. Auction strategy still allows **8 to 80** lots.

If estimates fail with a missing-model error:

```bash
py -3.12 train_model.py
```

That writes `models/plate_model.joblib`, `models/metrics.json`, `data/sold.parquet`, `data/unsold.parquet`, and `data/market.json`.

---

## How an estimate is made

1. Features come from the digits (length, runs, palindrome, round zeros, sequences, pairs, category echo, and so on).
2. Distinctive plates are priced with quantile LightGBM models (10th / 50th / 90th) trained on log sale price, then shown as a mid and a range.
3. Ordinary 5-digit lots are **not** treated as premium. They use the general-auction figure. Category only moves that a little unless the category digits show up in the number.
4. Trend on a lot is the path of **similar sold plates** (same kind, length, and pattern class). If there are not enough sales, the app says so. It does not invent a path.

The 2026 holdout (sales from an unseen year) sits in `models/metrics.json`. Overall median absolute error on that split is about **AED 19,000** across 1,994 sales. Short plates are few and the error is larger there; that is in the file, not smoothed away.

---

## Auction strategy

The builder packs unsold stock toward a sales target, using the historic mix for that month when the file is thick enough.

1. **Kind**: private, classic, motorcycle, or all, and how many lots (8–80).
2. **Pattern**: palindrome, all same digits, round (3+ zeros), sequence, paired 4-digit (1122 / 1212 / 1221), a year, a run of the same digit, or any distinctive.
3. **Target**: amount needed from the sale, and the auction day.
4. **Preview**: estimated mid, trend (sale path only), and why the plate is on the list.

Build list streams real stages (stock → score → shortlist → mix → price → pack → trend). If that stream is missing, the same plan still returns as one JSON payload. Export writes a CSV of the current list.

Kind, category, and the plate number already have their own columns. **Trend** is only the path and how many comps there were. **Why** is only why the lot is on the sheet.

---

## Layout

```
app.py                 FastAPI app
train_model.py         Train, evaluate, write artifacts
src/
  clean.py             Load and normalise the sold book
  features.py          Digit and category features
  inventory.py         Unsold distinctive stock
  predict.py           Estimate, comps, trend
  dashboard.py         Market charts (real aggregates)
  strategy.py          Auction list builder
  assistant/           Copilot: schema, tools, rule parser, optional Ollama, chat
  queries.py           Shared sold / unsold filters
  train.py             Quantile models and time split
data/                  sold / unsold parquet, market snapshot
models/                fitted model and holdout metrics
static/                HTML, CSS, JS
translated_files/      Source Excel (sold book + category inventories)
```

The UI is static files from disk. Hard-refresh after a pull if the browser keeps an old script.

---

## HTTP

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | App |
| `GET` | `/api/meta` | Categories, kinds, holdout snapshot |
| `GET` | `/api/market` `/overview` `/timeline` `/series` | Analysis page |
| `GET` | `/api/market/auction` | One auction’s sales |
| `POST` | `/api/predict` | Estimate a plate |
| `GET` | `/api/sold` | Past sales (exact plate match) |
| `GET` | `/api/available` | Unsold stock (exact plate match) |
| `GET` | `/api/strategy/hint` | Historic mix for a month |
| `POST` | `/api/strategy` | Build the lot list |
| `POST` | `/api/strategy/progress` | Same build, NDJSON stages |
| `GET` | `/api/strategy/export` | CSV of that list |
| `GET` | `/api/assistant/health` | Assistant mode (`rules` or `ollama`) and reachability |
| `GET` | `/api/assistant/tools` | Typed action catalogue |
| `POST` | `/api/assistant/chat` | Copilot turn (rules; local Ollama if enabled) |

---

## Data

| Source | Role |
| --- | --- |
| `translated_files/Premium numbers sold at auction.xlsx` | Premium sold book (private, classic, motorcycle). File range in the current snapshot: **14 Feb 2023 – 21 Jul 2026**, 10,799 sales. |
| `translated_files/translated_Category *.xlsx` and classic / motorcycle workbooks | Distinctive inventory. Sold plates are removed; the rest is unsold. |

Charts and “typical” figures are medians (and counts) from that sold book. They are not forecasts.

---

## Stack

Python, FastAPI, pandas, LightGBM, a small static front end (no build step). Plate faces use [FE-Schrift](https://github.com/Gutenberg-Labo) (`static/fonts/`, see that folder’s licence). UI type is Cormorant Garamond, IBM Plex, and Noto Naskh Arabic.

---

## Honesty rules this repo keeps

- No fake gauges, no invented mid-totals, no “AI score.”
- Analysis pages do not mix in general-lot prices.
- Search does not do contains-match; the plate on file has to equal the number you typed.
- An estimate is the model’s mid (and range) from the file, not a sale and not a bid.
