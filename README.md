# Plates

A local desk for **Abu Dhabi distinctive number plates**. It prices a plate from premium auction sales, shows that market, builds an auction lot list from unsold stock, and runs a separate ownership workflow whose price is not the auction model.

English and Arabic. Light and dark. Nothing on the desk is a bid, a reserve, or a promised sale.

**Typical** always means the **median** of real sales on file. Half of those sales were higher and half were lower.

---

## Open the desk

| Path | What it is |
| --- | --- |
| `/` | Landing. |
| `/signin` | Sign-in. The session is stored in the browser. |
| `/app` | The desk. |

The sidebar is the navigation. **Dashboard** stays open and holds two pages:

| Page | What it is |
| --- | --- |
| **Analysis** | Premium-auction sales only: money, kinds, lengths, patterns, and auctions over time. Click a chart to open the sales behind it. Ordinary general-lot prices are not in these charts. |
| **Ownership books** | A read-only look at the three ADTR extracts. They carry no amounts, so nothing on this page is a price. |

The other pages sit beside Dashboard:

| Page | What it is |
| --- | --- |
| **Past sales** | The sold book. Search is an **exact** plate number. When every kind is in view, kinds are mixed rather than stacked in one stripe. |
| **Unsold** | Distinctive plates still listed. Search is an **exact** plate number, filtered as you type. **Typical sold** is the middle auction price for the same kind, number of digits, and category. |
| **Compare** | Two sides: years, auctions, or live vs electronic. |
| **Auction strategy** | A four-step list builder: kind and how many lots, number styles, sales target and auction day, then a preview you can export. |
| **Estimate** | Type a plate. Distinctive numbers are priced from the premium book. Ordinary 5-digit plates are priced like general lots, usually a few thousand dirhams. |
| **Ownership** | The mulkiya workflow. This is not Estimate, and it is not Ownership books. |
| **Plate AI** | Bottom-right copilot. English and Arabic. It fills Auction strategy and can open the other pages, including Ownership books. It does not invent plates or prices, and it does not vote or submit an ownership request. |

---

## Two prices, kept apart

| Question | Answer | Source |
| --- | --- | --- |
| What would this plate sell for at auction? | Estimate. Quantile model on the premium sold book, or the general-lot figure for an ordinary 5-digit plate. | `sold` book, LightGBM |
| What is the ownership (mulkiya) figure? | Average of sample sales for the same category and pattern, over the years you pick, times 25%. Committee, then the Director General. | `sample_sales.json` |
| Has this plate been titled, granted, or transferred? | Facts from the ADTR extracts. Plate identity is **plate + category**. A plate in another category is a different plate. | The three workbooks below |

An auction sale on the same plate is labelled as an auction price. It is never stored as a grant price or a transfer price. The ADTR files have no amounts.

A plate already in the titled-stock extract or the grants extract cannot be submitted as a new ownership. Transfers alone do not block submission.

---

## Ownership books

The page reads three extracts. Counts are never added together.

| File | What a row is |
| --- | --- |
| `translated_files/Ownership old categories.xlsx` | A plate and category currently titled. No dates. |
| `translated_files/Ownership transactions.xlsx` | A grant, with a date. |
| `translated_files/Distinctive plate transfers.xlsx` | A transfer, with a date and an ADTR pattern code. |

**Moved more than once** counts a plate and category that appears twice or more in the transfers file. The current extracts hold **7,146** such pairs, out of **14,780** transfer pairs across **8,390** plate numbers. Of those transfer pairs, some are also titled, some also have a grant, and some also sold at auction. Those three facts overlap. They are not a sum.

2026 is a part year wherever the latest date is not 31 December.

The Arabic source workbooks sit at the repo root. `src/translate_books.py` maps them to the English files with a glossary. Numbers, dates, and Latin pattern codes are copied as-is. `src/combine_books.py` and `src/compare_books.py` write the joined workbooks used to check repeats across files. The desk does not read those joined files. It reads the three extracts above.

---

## Ownership workflow

Draft, letter, submit, committee vote, Director General, then an ADTR line and an SMS stub. Payment is outside this POC.

Roles are company, reviewer, Director General, and admin. The role is a header on the request (`x-mulkiya-role`), not a login system. Reviewer names and the 25% multiplier live in the admin settings.

Recalculate rebuilds the sample-average price for an approved request. It does not read the ADTR extracts.

---

## How an estimate is made

1. Features come from the digits (length, runs, palindrome, round zeros, sequences, pairs, category echo, and so on).
2. Distinctive plates are priced with quantile LightGBM models (10th / 50th / 90th) trained on log sale price, then shown as a mid and a range.
3. Ordinary 5-digit lots are **not** treated as premium. They use the general-auction figure. Category only moves that a little unless the category digits show up in the number.
4. Trend on a lot is the path of **similar sold plates** (same kind, length, and pattern class). If there are not enough sales, the app says so. It does not invent a path.

The 2026 holdout (sales from an unseen year) sits in `models/metrics.json`. Overall median absolute error on that split is about **AED 19,000** across 1,994 sales. Short plates are few and the error is larger there. That is in the file, not smoothed away.

---

## Auction strategy

The builder packs unsold stock toward a sales target, using the historic mix for that month when the file is thick enough.

1. **Kind**: private, classic, motorcycle, or all, and how many lots (8–80).
2. **Pattern**: palindrome, all same digits, round (3+ zeros), sequence, paired 4-digit (1122 / 1212 / 1221), a year, a run of the same digit, or any distinctive.
3. **Target**: amount needed from the sale, and the auction day.
4. **Preview**: estimated mid, trend (sale path only), and why the plate is on the list.

Build list streams real stages (stock, score, shortlist, mix, price, pack, trend). If that stream is missing, the same plan still returns as one JSON payload. Export writes a CSV of the current list.

Kind, category, and the plate number already have their own columns. **Trend** is only the path and how many comps there were. **Why** is only why the lot is on the sheet.

---

## Run

Python 3.12. The model and parquet files in `models/` and `data/` are enough to serve the app. Retraining needs the Excel workbooks in `translated_files/`.

```bash
py -3.12 -m pip install -r requirements.txt
py -3.12 -m uvicorn app:app --host 127.0.0.1 --port 8766
```

Open [http://127.0.0.1:8766/](http://127.0.0.1:8766/). The desk is [http://127.0.0.1:8766/app](http://127.0.0.1:8766/app).

`python app.py` is the same app on port **8765**.

### Plate AI

Plate AI runs on **rules only by default**. Every command is parsed by `src/assistant/normalize.py` and never leaves the machine. No model, no GPU, no download. Greetings and thanks get a short canned reply.

To use a local model instead, only for free text the rules do not cover, install Ollama and start the server with `ASSISTANT_LLM=ollama`:

```bash
ollama pull qwen3:14b
ASSISTANT_LLM=ollama py -3.12 -m uvicorn app:app --host 127.0.0.1 --port 8766
```

Falls back to `qwen3:8b`, then `qwen3-vl:8b`. Optional env: `OLLAMA_URL` (default `http://127.0.0.1:11434`), `ASSISTANT_MODEL` (default `qwen3:14b`). If Ollama is down in that mode, the panel shows offline and the rest of the site still works.

The assistant search is the same **exact** plate match as the pages. “Containing 333” is refused. Auction strategy still allows **8 to 80** lots. “Ownership books” opens the ADTR page. “Ownership” opens the workflow.

If estimates fail with a missing-model error:

```bash
py -3.12 train_model.py
```

That writes `models/plate_model.joblib`, `models/metrics.json`, `data/sold.parquet`, `data/unsold.parquet`, and `data/market.json`.

### Tests

```bash
py -3.12 -m pytest
```

Book lookups use small frames injected in tests. They do not read the full workbooks.

### Rebuild the English extracts

```bash
py -3.12 -m src.translate_books
py -3.12 -m src.compare_books
py -3.12 -m src.combine_books
```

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
  dashboard.py         Analysis and Compare aggregates
  strategy.py          Auction list builder, typical-sold map
  queries.py           Shared sold / unsold filters
  train.py             Quantile models and time split
  translate_books.py   Arabic ADTR workbooks to English
  compare_books.py     Plate+category pairs that repeat across extracts
  combine_books.py     Joined workbooks for that check
  assistant/           Copilot: schema, tools, rule parser, optional Ollama
  mulkiya/             Ownership workflow, sample pricing, ADTR book lookup
data/                  sold / unsold parquet, market snapshot, sample sales
models/                fitted model and holdout metrics
static/                HTML, CSS, JS, favicon, plate type
translated_files/      Sold book, inventories, and the three ADTR extracts
```

The UI is static files from disk. Hard-refresh after a pull if the browser keeps an old script. HTML responses are sent with `Cache-Control: no-store`.

---

## HTTP

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Landing |
| `GET` | `/signin` | Sign-in |
| `GET` | `/app` | Desk |
| `GET` | `/api/meta` | Categories, kinds, holdout snapshot |
| `GET` | `/api/market` `/overview` `/timeline` `/series` | Analysis |
| `GET` | `/api/market/auction` `/auctions` | One auction, or the auction list |
| `POST` | `/api/market/compare` | Compare two sides |
| `POST` | `/api/predict` | Estimate a plate |
| `GET` | `/api/sold` | Past sales (exact plate match) |
| `GET` | `/api/available` | Unsold stock (exact plate match) |
| `GET` | `/api/strategy/hint` | Historic mix for a month |
| `POST` | `/api/strategy` | Build the lot list |
| `POST` | `/api/strategy/progress` | Same build, NDJSON stages |
| `GET` | `/api/strategy/export` | CSV of that list |
| `GET` | `/api/mulkiya/lookup` | Stock, grants, transfers, and auction line for one plate and category |
| `GET` | `/api/mulkiya/activity` | Counts for the three extracts, kept separate |
| `GET` | `/api/mulkiya/movers` | Plates that moved more than once |
| `GET` | `/api/mulkiya/movers/facets` | Filter choices for that list |
| `GET` `POST` | `/api/mulkiya/requests` | Ownership requests |
| `POST` | `/api/mulkiya/quote` | Sample-average price times the multiplier |
| `GET` | `/api/assistant/health` | `rules` or `ollama`, and whether Ollama answers |
| `GET` | `/api/assistant/tools` | Typed action catalogue |
| `POST` | `/api/assistant/chat` | One copilot turn |

Ownership routes take the role from `x-mulkiya-role` or `?role=`.

---

## Data

| Source | Role |
| --- | --- |
| `translated_files/Premium numbers sold at auction.xlsx` | Premium sold book (private, classic, motorcycle). File range in the current snapshot: **14 Feb 2023 – 21 Jul 2026**, 10,799 sales. |
| `translated_files/translated_Category *.xlsx` and classic / motorcycle workbooks | Distinctive inventory. Sold plates are removed. The rest is unsold. |
| `translated_files/Ownership old categories.xlsx` | Titled stock. 25,399 plate and category pairs. No dates, no amounts. |
| `translated_files/Ownership transactions.xlsx` | Grants. 9,912 rows, 1 Sep 2025 – 16 Sep 2026. No amounts. |
| `translated_files/Distinctive plate transfers.xlsx` | Transfers. 27,143 rows, 1 Jan 2023 – 15 Sep 2026. No amounts. |

Charts and “typical” figures are medians and counts from the sold book. They are not forecasts.

---

## Desk

The shell is a sidebar and a main column. Dashboard is a parent row. Its chevron opens Analysis and Ownership books. Child rows have no chevron of their own.

Analysis leads with six figure cards. Each card is a number, a label, and a colour band for the change against the same months last year. Ownership books uses the same card, with a band that says what the file does not contain.

Plate faces are drawn in the page, in FE-Schrift, at the size of the row they sit in. The browser tab uses the same green **P** as the sidebar (`static/favicon.svg`).

Type is IBM Plex Sans, IBM Plex Mono, and Noto Naskh Arabic. Plate digits use [FE-Schrift](https://github.com/Gutenberg-Labo) (`static/fonts/`, see that folder’s licence).

---

## Stack

Python, FastAPI, pandas, LightGBM, and a static front end with no build step.

---

## Honesty rules this repo keeps

- No fake gauges, no invented mid-totals, no “AI score.”
- Analysis does not mix in general-lot prices.
- Search does not do contains-match. The plate on file has to equal the number you typed.
- An estimate is the model’s mid and range from the file, not a sale and not a bid.
- An ownership price is the sample average times 25%. It is not the estimate, and it is not an ADTR amount.
- Stock, grant, transfer, and auction are separate facts about one plate and category. They are never added into one total.
