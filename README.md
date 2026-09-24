# Plates

A desk for Abu Dhabi distinctive number plates. It reads the premium auction book, the unsold inventory, and three ADTR extracts, and it keeps those sources apart.

The desk does three jobs:

- **Price a plate for auction** from sales that actually happened.
- **Read the market** as medians, counts, and comparisons. Nothing on those charts is a bid or a reserve.
- **Run an ownership request** whose price is a sample average, not the auction model.

The interface is English and Arabic, with a light theme and a dark theme. A session lives in the browser and expires after eight hours of inactivity.

**Typical** always means the **median**. Half of the sales in view were higher, and half were lower.

---

## Open it

Python 3.12.

```bash
py -3.12 -m pip install -r requirements.txt
py -3.12 -m uvicorn app:app --host 0.0.0.0 --port 8766
```

| Address | Page |
| --- | --- |
| http://127.0.0.1:8766/ | Landing |
| http://127.0.0.1:8766/signin | Sign-in. The session is stored in the browser. |
| http://127.0.0.1:8766/app | The desk |

`0.0.0.0` is what makes the desk reachable from other machines on the network. `python app.py` serves the same app on port **8765**.

Static files are read from disk. HTML is sent with `Cache-Control: no-store`. After a pull, refresh the desk if a script looks old. Script URLs carry a version query so a changed file is fetched again.

---

## Pages

**Dashboard** stays open. It holds two pages.

| Page | What it shows |
| --- | --- |
| **Analysis** | Premium-auction sales only: money, kind, length, pattern, channel, and auctions over time. Click a chart to open the sales behind it. Ordinary general-lot prices are not in these charts. |
| **Ownership books** | The three ADTR extracts, read only. They carry no amounts, so nothing on this page is a price. |

The other pages sit beside Dashboard.

| Page | What it shows |
| --- | --- |
| **Past sales** | The sold book. Search is an exact plate number. When every kind is in view, kinds are mixed rather than stacked in one stripe. |
| **Unsold** | Distinctive plates still listed. Search is an exact plate number, filtered as you type. The estimated price is the model’s mid for that plate. |
| **Compare** | Two sides: years, auctions, or live against electronic. A thin slice says there are not enough sales for that filter. |
| **Auction strategy** | A four-step list from unsold stock. A row can be removed and the list rebuilt without it. |
| **Estimate** | Type a plate. Distinctive numbers are priced from the premium book. Ordinary 5-digit plates are priced like general lots, usually a few thousand dirhams. The slip states the mid and the range in plain language. |
| **Ownership** | The mulkiya workflow. This is not Estimate, and it is not Ownership books. |
| **Plate AI** | The copilot at the bottom right. It follows the page language. It can open pages and fill Auction strategy. It does not invent plates or prices, and it does not vote or submit an ownership request. |

Signing in as a company does not hide the rest of the desk.

---

## Two prices, kept apart

| Question | Answer | Source |
| --- | --- | --- |
| What would this plate sell for at auction? | The estimate. A quantile model on the premium sold book, or the general-lot figure for an ordinary 5-digit plate. | Sold book, LightGBM |
| What is the ownership figure? | The average of sample sales for the same category and pattern, over the years the evaluator picks, times a percentage from the admin list. | `data/mulkiya/sample_sales.json` |
| Has this plate been titled, granted, or transferred? | Facts from the ADTR extracts. Identity is **plate + category**. The same number in another category is a different plate. | The three workbooks below |

An auction sale of the same plate is labelled as an auction price. It is never stored as a grant price or a transfer price. The ADTR files have no amounts.

A plate already on the titled-stock extract, or one that already has a grant, cannot be submitted as a new ownership. Transfers alone do not block a new request. The category has to be one the ownership service allows (4 through 10), and there have to be similar sample sales so a price can be calculated.

---

## Ownership books

The page reads three extracts. Counts are never added together.

| File | What a row is |
| --- | --- |
| `translated_files/Ownership old categories.xlsx` | A plate and category currently titled. No dates. |
| `translated_files/Ownership transactions.xlsx` | A grant, with a date. |
| `translated_files/Distinctive plate transfers.xlsx` | One transfer. Dates run from 1 January 2023 through 15 September 2026. |

**Moved more than once** counts a plate and category that appears twice or more in the transfers file. Some of those pairs are also titled, some also have a grant, and some also sold at auction. Those facts overlap. They are not a sum.

2026 is a part year. The file does not run through 31 December, so that year is not treated as a quiet year and it is not used as a finished year in the yearly average.

The chart drills from year to month to day. Every calendar day from 1 January 2023 through 15 September 2026 has at least one transfer. Days after 15 September 2026 are empty because the file ends, not because the market was closed.

The Arabic source workbooks and the English extracts live on the machine that runs the desk. They are not in git. `src/translate_books.py` maps the Arabic files to the English extracts. Numbers, dates, and Latin pattern codes are copied as they are. `src/combine_books.py` and `src/compare_books.py` write joined workbooks used to check repeats. The desk does not read those joined files.

---

## Ownership workflow

The price starts with the evaluator, not with the company.

1. A company opens a draft: entity, plate, and three PDFs (official letter, trade licence, representative card). Extra document names, when the client supplies them, come from the admin list.
2. Submit checks that the plate is not already titled and that the papers are attached. The request is then **submitted**. It is not yet with the committee.
3. The evaluator chooses the category, the pattern, the number of years, and the percentage. Both lists are configured by the admin. A value off either list is rejected. The price is the average of sample sales in that window, times the percentage.
4. Reviewers vote independently. The request waits until every reviewer has voted, then it goes to the Director General.
5. If the Director General rejects it, the request returns to the evaluator with the remark and the previous price. Votes are cleared for the next round.
6. If the Director General accepts it, the desk stores a sample ADTR record of the price and a sample SMS to the current owner. Neither is sent.
7. A company then finishes at the service centre. ITC records the signature and the payment, and the desk stores a second sample ADTR record for the ownership itself.
8. An individual finishes on TAMM after that approval (open, choose the plate, pay). That path is not offered on the company form. Nothing is sent to TAMM.

Roles are company, evaluator, reviewer, Director General, and admin. The role is the `X-Mulkiya-Role` header, not a login system. Demo names and the admin’s user list switch the role in the header menu.

Recalculate rebuilds the sample-average price for an approved request. It does not read the ADTR extracts.

---

## How an estimate is made

1. Features come from the digits: length, runs, palindrome, round zeros, sequences, pairs, and whether the number echoes its category.
2. Distinctive plates are priced with quantile LightGBM models (10th, 50th, and 90th) trained on log sale price, then shown as a mid and a range.
3. Ordinary 5-digit lots are not treated as premium. They use the general-auction figure. Category only moves that a little unless the category digits show up in the number.
4. Trend on a lot is the path of similar sold plates (same kind, length, and pattern class). If there are not enough sales, the desk says so. It does not invent a path.

The 2026 holdout, sales from a year the model did not train on, sits in `models/metrics.json`. Overall median absolute error on that split is about **AED 19,000** across 1,994 sales. Short plates are few, and the error is larger there. That figure is in the file, not smoothed away.

Pattern names used across the desk: palindrome, all same digits, round (three or more trailing zeros), sequence, paired 4-digit, a year (1950–2030), a run of the same digit, and no special pattern. A 4-digit year wins over a palindrome. `1881` is a palindrome. `2024` is a year.

---

## Auction strategy

The builder packs unsold stock toward a sales target, using the historic mix for that month when the file is thick enough.

1. **Kind.** Private, classic, motorcycle, or all, and how many lots (8–80).
2. **Pattern.** One of the pattern names above, or any distinctive plate.
3. **Target.** The amount needed from the sale, and the auction day.
4. **Preview.** Estimated mid, the sale path, and why the plate is on the list. A row can be removed. The next build leaves it out.

Build list streams real stages: stock, score, shortlist, mix, price, pack, trend. If that stream is missing, the same plan still returns as one JSON payload. Export writes a CSV of the current list.

---

## Plate AI

Plate AI runs on rules by default. Every command is parsed in `src/assistant/normalize.py` and stays on the machine. Greetings get a short reply. Unrecognised text can carry the support line from admin settings, when one has been set.

To use a local model for free text the rules do not cover, install Ollama and start with `ASSISTANT_LLM=ollama`:

```bash
ollama pull qwen3:14b
ASSISTANT_LLM=ollama py -3.12 -m uvicorn app:app --host 0.0.0.0 --port 8766
```

The desk falls back to `qwen3:8b`, then `qwen3-vl:8b`. Optional environment variables: `OLLAMA_URL` (default `http://127.0.0.1:11434`) and `ASSISTANT_MODEL` (default `qwen3:14b`). If Ollama is down in that mode, the panel shows offline and the rest of the desk still works.

Search from the assistant is the same exact plate match as the pages. “Containing 333” is refused. Auction strategy still allows 8 to 80 lots.

---

## Tests

```bash
py -3.12 -m pytest
```

Book lookups in tests use small frames. They do not read the full workbooks.

If estimates fail because the model file is missing:

```bash
py -3.12 train_model.py
```

That writes `models/plate_model.joblib`, `models/metrics.json`, `data/sold.parquet`, `data/unsold.parquet`, and `data/market.json`.

Rebuild the English extracts from the Arabic workbooks:

```bash
py -3.12 -m src.translate_books
py -3.12 -m src.compare_books
py -3.12 -m src.combine_books
```

---

## Layout

```
app.py                 FastAPI routes
train_model.py         Train, evaluate, write artifacts
src/
  clean.py             Load and normalise the sold book
  features.py          Digit and category features
  inventory.py         Unsold distinctive stock
  predict.py           Estimate, comps, trend, manual sale entry
  dashboard.py         Analysis and Compare aggregates
  strategy.py          Auction list builder
  queries.py           Shared sold and unsold filters
  train.py             Quantile models and time split
  translate_books.py   Arabic ADTR workbooks to English
  compare_books.py     Plate and category pairs that repeat
  combine_books.py     Joined workbooks for that check
  assistant/           Copilot: schema, tools, rule parser, optional Ollama
  mulkiya/             Ownership workflow, sample pricing, ADTR book lookup
data/                  Sold and unsold parquet, market snapshot, sample sales
models/                Fitted model and holdout metrics
static/                HTML, CSS, JS, favicon, plate face
translated_files/      Local only. Sold book, inventories, and the three ADTR extracts. Not in git.
```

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
| `GET` | `/api/market/pattern-prices` | Auction median for a pattern and category |
| `POST` | `/api/market/compare` | Compare two sides |
| `POST` | `/api/predict` | Estimate a plate |
| `GET` | `/api/sold` | Past sales. Exact plate match. |
| `GET` | `/api/available` | Unsold stock. Exact plate match. Estimated price included. |
| `POST` | `/api/admin/sales` | Record an auction sale until the ITC feed exists |
| `GET` | `/api/strategy/hint` | Historic mix for a month |
| `POST` | `/api/strategy` | Build the lot list |
| `POST` | `/api/strategy/progress` | Same build, as NDJSON stages |
| `GET` | `/api/strategy/export` | CSV of that list |
| `GET` | `/api/mulkiya/meta` | Categories, patterns, settings, roles |
| `GET` | `/api/mulkiya/lookup` | Stock, grants, and transfers for one plate and category |
| `GET` | `/api/mulkiya/example` | A plate that can be submitted for the chosen category |
| `GET` | `/api/mulkiya/activity` | Counts for the three extracts, kept separate |
| `GET` | `/api/mulkiya/moves/line` | Transfer counts by year, month, or day |
| `GET` | `/api/mulkiya/movers` | Plates that moved more than once |
| `GET` | `/api/mulkiya/movers/facets` | Filter choices for that list |
| `GET` `POST` | `/api/mulkiya/requests` | Ownership requests |
| `POST` | `/api/mulkiya/quote` | Sample-average price times the chosen percentage |
| `POST` | `/api/mulkiya/requests/{id}/evaluate` | Evaluator sets years, percentage, and price |
| `POST` | `/api/mulkiya/requests/{id}/vote` | One reviewer |
| `POST` | `/api/mulkiya/requests/{id}/decide` | Director General |
| `POST` | `/api/mulkiya/requests/{id}/itc` | Service centre: signature and payment |
| `POST` | `/api/mulkiya/requests/{id}/tamm` | Individual sample steps: open, choose, pay |
| `GET` | `/api/assistant/health` | `rules` or `ollama`, and whether Ollama answers |
| `POST` | `/api/assistant/chat` | One copilot turn |

Ownership routes take the role from `X-Mulkiya-Role`.

---

## Data

These workbooks are client data. They stay on the machine that runs the desk and are not in the repository.

| Source | Role |
| --- | --- |
| `translated_files/Premium numbers sold at auction.xlsx` | Premium sold book (private, classic, motorcycle). Current snapshot: **14 February 2023 – 21 July 2026**, 10,799 sales. |
| `translated_files/translated_Category *.xlsx` and the classic and motorcycle workbooks | Distinctive inventory. Sold plates are removed. The rest is unsold. |
| `translated_files/Ownership old categories.xlsx` | Titled stock. 25,399 plate and category pairs. No dates, no amounts. |
| `translated_files/Ownership transactions.xlsx` | Grants. 9,912 rows, 1 September 2025 – 16 September 2026. No amounts. |
| `translated_files/Distinctive plate transfers.xlsx` | Transfers. 27,143 rows, 1 January 2023 – 15 September 2026. No amounts. |

Charts and typical figures are medians and counts from the sold book. They are not forecasts. The ownership-books yearly figure is the average count of finished years. It is a count of transfers, not a price.

---

## Desk

The shell is a sidebar and a main column. Dashboard is a parent row. Its chevron opens Analysis and Ownership books.

Analysis leads with five figure cards. Each card is a number, a label, and the change against the same months last year. Filters for kind, digits, pattern, channel, price, and sold dates sit in one row under the title.

Plate faces are drawn in the page, in FE-Schrift, at the size of the row they sit in. The browser tab uses the same green **P** as the sidebar (`static/favicon.svg`).

Type is IBM Plex Sans, IBM Plex Mono, and Noto Naskh Arabic. Plate digits use [FE-Schrift](https://github.com/Gutenberg-Labo) (`static/fonts/`, see that folder’s licence).

The stack is Python, FastAPI, pandas, LightGBM, and a static front end with no build step.

---

## What this desk will not do

- It will not show a fake gauge, an invented mid-total, or an “AI score.”
- Analysis does not mix in general-lot prices, and it does not show ownership counts.
- Search does not do a contains-match. The plate on file has to equal the number typed.
- An estimate is the model’s mid and range. It is not a sale and not a bid.
- An ownership price is the sample average times the evaluator’s percentage. It is not the estimate, and it is not an ADTR amount.
- Stock, grant, transfer, and auction are separate facts about one plate and category. They are never added into one total.
- ADTR, SMS, and TAMM are recorded as sample lines and labelled as not sent. The desk does not call those systems.
