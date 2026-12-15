# Plates

A desk for Abu Dhabi distinctive number plates. It reads the premium auction book, the unsold inventory, and three ADTR extracts, and it keeps those sources apart.

The desk does three jobs:

- **Price a plate for auction** from sales that actually happened.
- **Read the market** as medians, counts, and comparisons. Nothing on those charts is a bid or a reserve.
- **Run an ownership request** whose price is a sample average, not the auction model.

The interface is English and Arabic, with a light theme and a dark theme. People sign in with their own account. A session is an HttpOnly cookie that ends after eight hours of inactivity, or after 30 days with "Keep me signed in".

**Typical** always means the **median**. Half of the sales in view were higher, and half were lower.

---

## Demo on a Mac (one click)

Everything in this repository runs on a Mac: the desk, PlateWatch (the agents that scrape plate listings live), the
models and all the data.

```bash
git clone https://github.com/YoussiefKhalifa2003/NumberPlate.git
cd NumberPlate
./start_demo.sh
```

Or download the ZIP from GitHub (Code → Download ZIP) and unzip it. **The first start has to go through Terminal:**
type `bash ` (with a space), drag `start_demo.sh` from the folder into the Terminal window, and press Return.

Double-clicking **Start Demo.command** straight after a ZIP download does not work: macOS says it "could not verify"
the file and offers **Move to Trash**, as it does for anything not signed with a paid Apple developer account. Click
**Done**. The first start through Terminal clears that mark, and double-clicking works from then on. The same steps
are in `START HERE (Mac).txt`. On Windows, double-click **Start Demo.bat**.

| | |
| --- | --- |
| First run | Installs [uv](https://docs.astral.sh/uv/), Python 3.12 and the exact package versions in `requirements-lock.txt`. A few minutes; needs internet. |
| Every run | Starts PlateWatch and the desk, checks that the models price a plate, opens both in the browser. Under a minute. |
| Desk | http://127.0.0.1:8766 |
| PlateWatch | http://127.0.0.1:8790 |
| Sign in | `demo@plates.local` / `Plates2026` (created on a machine that has no accounts yet) |
| Stop | Close the Terminal window, or press Ctrl+C in it. |

PlateWatch picks up where the office PC left off (`demo/seed/platewatch.db`) and keeps scraping live, and the
marketplace model retrains from it as new listings arrive. Options: `--lan` lets phones and other laptops on the
same Wi-Fi open the desk, `--fresh-data` restarts PlateWatch from the snapshot, `--rules` keeps Plate AI in its
built-in mode, and `--check` only sets up and tests. Logs are in `.demo/logs/`.

The agents look for new listings every 5 minutes from the first second, also while a full sweep runs in the
background. If the Wi-Fi drops or the Mac sleeps, each agent says "No connection · retrying", keeps its place, and
goes on by itself.

**All five agents are live on the Mac, one of them through the office PC.** xplate.com asks a Mac for a human check, and
the agents do not get around such checks. The office PC reads xplate live instead and passes every check on through the
branch `live-xplate` of this repository; the Mac shows it within seconds (its card says **via office**). This needs the
office PC on and online. If it is not, the card says **Saved** with the date, and the other four keep running.
**When this repository is private**, the Mac needs a key once: open PlateWatch, click the xplate card, press **Get a key**,
choose *Only select repositories → NumberPlate*, generate it, paste it and press **Connect**.

**Showing the ownership workflow:** sign in as the demo administrator, open **Ownership**, and click through
**View as** from 1 to 5 (evaluator, each committee seat, Director General, company, ITC admin). Nobody is signed out,
and **Back to admin** is always at the top. The company step asks for two PDFs: use the two in `demo/sample-papers/`.

**Not in git, on purpose:**

| What | Why | On the Mac |
| --- | --- | --- |
| `data/auth/` (accounts, sessions, mail settings) | Real people's emails, password hashes and session keys | The demo administrator above is created instead |
| The plate-ai model (8.7 GB) | GitHub's limit is 100 MB a file | Plate AI runs in its built-in mode (rules, guide, charts: the same 339/339 eval). For the fine-tuned model too, install [Ollama](https://ollama.com) and copy `%USERPROFILE%\.ollama\models\blobs\sha256-1495a29ff797f2f9dde79c9c9ccd8778f3d5a43dfe3ea78ced4cb0d42b6f0568` from the office PC to `plate_ai/plate-ai-q8_0.gguf`; the next start adds it. Needs about 10 GB of free memory. |
| `training/data`, `training/cache`, `training/out` | 5.8 GB of generated training files and checkpoints | Rebuilt by the scripts in `training/` |
| `.venv/`, `PlateWatch/build`, `PlateWatch/dist` | Rebuilt on each machine | Made by Start Demo |
| `data/uncovered_turns.jsonl`, `.specstory/`, `tmp_*` | Local chat logs and scratch | Not needed |

If the Mac says the pricing models did not load, run `brew install libomp` once (the launcher tries this itself
when Homebrew is there).

To update the Mac later: close the old demo window, `git pull`, then start again (new packages install by
themselves). Running the demo never
changes a tracked file, but trying the ownership workflow writes to `data/mulkiya/`; if `git pull` complains about
those files, run `git checkout -- data/mulkiya` first. With a ZIP, download a new one instead. If the update brings
newer listings than the Mac has, PlateWatch moves to them by itself (the old database is kept in
`.demo/platewatch/before-update/`).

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
| http://127.0.0.1:8766/signin | Sign in, create an account, or reset a password. |
| http://127.0.0.1:8766/app | The desk |

`0.0.0.0` is what makes the desk reachable from other machines on the network. `python app.py` serves the same app on port **8765**.

Static files are read from disk. HTML is sent with `Cache-Control: no-store`. After a pull, refresh the desk if a script looks old. Script URLs carry a version query so a changed file is fetched again.

---

## Accounts

Everything except the landing page, the sign-in page, and `/api/meta` needs a signed-in account. `/app` sends a visitor without a session to `/signin`; an API call without one gets `401`.

- **Create account.** Name, optional organisation, email, and a password of 8 or more characters with a letter and a number. The **first account on a fresh desk becomes the administrator.** Every later sign-up is a Company account.
- **Roles.** The administrator opens the account menu (bottom of the sidebar) → **Manage users** and sets each person's role: Company, Evaluator, Committee seat 1…N (one seat per member, so one person cannot cast every vote), Director General, or ITC admin. An account can be turned off, which signs it out at once. The desk always keeps one active administrator, and administrators cannot change their own role (they could not undo it).
- **View as.** An administrator can use the desk as any other role: **Ownership** → **View as**, or account menu → **View as another role**. It applies to that sign-in only, gives exactly that role's permissions, and ends with **Back to admin** or by signing out. The account itself stays an administrator. Ownership steps taken this way are marked in the history with the administrator's account id (`acting_admin`), since one administrator can cast every committee vote like this.
- **Forgot password.** The person enters their email and gets a 6-digit code that works once and expires in 15 minutes. Five wrong codes kill it. The form answers the same way whether or not the email has an account.
- **Email.** The administrator connects a mailbox under account menu → **Email settings**, then uses **Send test** to check a Gmail and an Outlook inbox. Codes reach any inbox; the setting only decides which mailbox sends them.
  - **Gmail / Google Workspace:** the Gmail address and a 16-character App Password (turn on 2-Step Verification, then myaccount.google.com/apppasswords). The normal password is refused.
  - **Microsoft 365 / Outlook:** an Entra app registration with the Microsoft Graph **Mail.Send** application permission and admin consent: tenant ID, client ID, client secret value, and the sending mailbox. Graph is used because Exchange Online turns password SMTP off by default from December 2026.
  - **Other SMTP:** host, port, STARTTLS / SSL / none, login, from address (for an ITC relay).
  - Settings live in the accounts database. Secrets are never sent back to the browser. `SMTP_HOST` (with `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TLS=0`) still works when nothing is chosen on the page.
  - With no mailbox, or when a send fails, the message goes to `data/auth/outbox.jsonl` and the server log, the reset screen tells the person to ask their administrator, and the Email tab shows the last error.
- **Lockout.** Five wrong passwords lock the account for 15 minutes.
- **Change password.** Account menu → Change password. Other devices on that account are signed out.
- **Storage.** `data/auth/accounts.sqlite3` is a SQLite database with four tables: `users` (scrypt password hashes), `sessions` (token hashes), `resets` (code hashes), and `settings` (the mail connection). The folder is not in git; back it up with the rest of `data/`. `PLATE_AUTH_DIR` moves it.

Operator commands, for when nobody can sign in as administrator:

```bash
py -3.12 -m src.auth users
py -3.12 -m src.auth set-role someone@example.com admin
py -3.12 -m src.auth set-password someone@example.com
```

`PLATE_AUTH=off` turns the sign-in gate off. The test suite uses it so API tests can switch roles with `X-Mulkiya-Role`; the Playwright walkthroughs in `tests/test_*_ui.py` only run against a desk started that way on :8766 (with sign-in off, `/api/auth/me` answers `{"user": null, "auth": "off"}` so the page keeps its local session). Point `PLATE_MULKIYA_DIR` at a scratch folder for those runs: the ownership walkthrough creates and deletes packs. They launch Playwright's Chromium (`playwright install chromium` once). Do not run a shared desk with it.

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
| **Marketplace** | Abu Dhabi plates listed for sale on public websites, live from PlateWatch: for sale, new today, price changes, gone. Asking prices, not sale prices. Only admins can see which website a listing came from. |
| **Compare** | Two sides: years, auctions, or live against electronic. A thin slice says there are not enough sales for that filter. |
| **Auction strategy** | A four-step list from unsold stock. Every step shows the stock and past sales it decides on. A row can be removed and the list rebuilt without it. |
| **Estimate** | Type a plate. **Your price** and **your range** lead, joined from three sources: our auction model, the marketplace, and social media (pending until another company delivers it). Each source has its own card with its figure and its range; the hero lists the three figures under your price. Our model's reasons, trend and comparable sales sit under it. |
| **Ownership** | The mulkiya workflow. This is not Estimate, and it is not Ownership books. |
| **Plate AI** | The copilot at the bottom right, or Ctrl+K anywhere. It follows the page language, repairs typos, opens pages, filters, values plates, compares, fills Auction strategy, and explains how the desk works. It does not invent plates or prices, and it does not vote or submit an ownership request. |

Signing in as a company does not hide the rest of the desk.

---

## Prices, kept apart

| Question | Answer | Source |
| --- | --- | --- |
| What would this plate sell for at auction? | The estimate. A quantile model on the premium sold book, or the general-lot figure for an ordinary 5-digit plate. | Sold book, LightGBM |
| What is the ownership figure? | The average of sample sales for the same category and pattern, over the years the evaluator picks, times a percentage from the admin list. | `data/mulkiya/sample_sales.json` |
| Has this plate been titled, granted, or transferred? | Facts from the ADTR extracts. Identity is **plate + category**. The same number in another category is a different plate. | The three workbooks below |
| What do sellers ask for it today? | The marketplace: the plate's own asking price when it is listed, else the marketplace model's figure for plates like it. An asking price is not a sale price. | PlateWatch (public listing websites), `src/market_model.py` |
| What is it worth, all told? | Your price: our model and the marketplace joined, each weighed by how sure it is. Social media joins when it is connected. | `src/price_sources.py` |

An auction sale of the same plate is labelled as an auction price. It is never stored as a grant price or a transfer price. The ADTR files have no amounts.

A plate already on the titled-stock extract, or one that already has a grant, cannot be submitted as a new ownership. Transfers alone do not block a new request. The category has to be one the ownership service allows (4 through 10), and there have to be similar sample sales so a price can be calculated.

---

## Marketplace

The desk shows plates listed for sale on public websites. It never fetches a website itself: **PlateWatch**
(a separate app, `Desktop\PlateWatch`) runs the agents and keeps their data, and the desk reads its local API
(`PLATEWATCH_URL`, default `http://127.0.0.1:8790`). When PlateWatch is not running, the page and the marketplace
price say the feed is offline; nothing else on the desk depends on it.

- **Marketplace page.** Four numbers that are also the views (for sale, new today, price changes today, gone today),
  filters (kind, category, digits, pattern, plate, asking price, sort), the table, and a *Just in* rail. Everything
  moves by itself (`/api/market/stream`, relayed from PlateWatch): on any market event the four figures count to
  their new values and the page re-reads itself and patches in place (a new plate slides in, a re-priced one glows,
  one that went fades out); every 30 seconds the figures are re-read anyway. Click a plate to estimate it.
- **Sources are for admins.** Everyone sees "Marketplace". The server removes the website and the link from every
  answer for anyone who is not an admin, so they never reach that browser. An admin gets a **Sources** switch: a
  Source column, a source line in the rail, and a link to the original listing.
- **The marketplace model.** A LightGBM model learns what sellers ask from every priced listing PlateWatch holds,
  across all the websites, with the same number features as the auction model (plus how many of each digit, pairs,
  repeated heads and tails). It is retrained in the background whenever PlateWatch reports a plate listed,
  re-priced, back or gone (at most every 10 minutes, at least every 6 hours), so the marketplace figure follows the
  websites within minutes. No medians: the target is the log of the ask with a Huber loss, asks more than about 3.3
  times off what the other listings say are left out (only for patterns with 30 or more listings, so a rare plate is
  never dropped for being rare), and the range is the 10th to 90th percentile of its own errors on listings it did
  not train on, widened for patterns it has seen fewer than 30 times. On asks it never saw, about 6 in 10 are within
  25% of its figure (the old "middle of similar listings" got under 5 in 10). The page shows when it last learnt.
  `models/market_model.joblib` is rebuilt on the machine that runs the desk and is not in git.
- **Your price on Estimate.** Our model's estimate and range; the marketplace (the plate's own ask when it is
  listed, else the model's figure); social media, pending. See *How an estimate is made*.

PlateWatch is the admin's own tool: it keeps the website names, the links and the per-site Excel tabs.

---

## Live data in Excel

Every retrain of our model writes the data it learnt from to `data/live/` (not in git):

| File | What a row is |
| --- | --- |
| `plates_live_data.csv` | One auction sale or one priced marketplace listing, side by side (*Source*), with its price, date and the market's reading of that plate. |
| `plates_live_model.csv` | One fact about the model: when it last learnt, from how many sales and listings, and how it checks out. |

`Documents\Plates\Plates live data.xlsx` reads both through Power Query, refreshes when it opens and then every
minute while it is open, so it can stay on a screen and keep up by itself. It is built by
`C:\Users\y.khalifa\PlatesServers\make_live_workbook.ps1` (run it again to rebuild). Nothing runs in a terminal: the
desk and PlateWatch are kept running by the Windows task *Plates servers*. Copies of those scripts are in
`windows_server/`, and a copy of the workbook is in `excel/` (its queries point at the office PC's folder).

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

Roles are company, evaluator, committee seat, Director General, and admin. The role comes from the signed-in account, set by the administrator under Manage users. A request header cannot change it.

Recalculate rebuilds the sample-average price for an approved request. It does not read the ADTR extracts.

---

## How an estimate is made

1. Features come from the digits: length, runs, palindrome, round zeros, sequences, pairs, and whether the number echoes its category.
2. Distinctive plates are priced with quantile LightGBM models (10th, 50th, and 90th) trained on log sale price, then shown as a mid and a range.
3. Ordinary 5-digit lots are not treated as premium. They use the general-auction figure. Category only moves that a little unless the category digits show up in the number.
   A 5-digit plate of three digits or fewer whose shape (XXYZY, XYYXY, ...) sold at least 10 times at premium auctions
   is not ordinary: the model prices it from those sales. Checked on the 1,994 auction sales of 2026 with everything
   cut at 1 January 2026, the full estimate went from 47% to 69% within 25% of the real price (5-digit plates: 20% to
   63%; with the market input, 70% and 66%). The 2026 file has premium-auction sales only, so plates that end up in a
   general auction cannot be checked this way.
4. Trend on a lot is the path of similar sold plates (same kind, length, and pattern class). If there are not enough sales, the desk says so. It does not invent a path.

The 2026 holdout, sales from a year the model did not train on, sits in `models/metrics.json`. Overall median absolute error on that split is about **AED 19,000** across 1,994 sales. Short plates are few, and the error is larger there. That figure is in the file, not smoothed away.

**Our model, kept current** (`src/live_model.py`). The quantile bank above is retrained in the background with one
more input, `mkt`: the marketplace model's reading of the plate (what plates like it ask today, learnt from every
scraped listing). The target stays the auction sale price. Checked on 2026 auction sales the model never saw, with
the listings of those very plates left out so nothing leaks: 82% within 25% of the real sale with the input, 80%
without. Adding the listings as rows, as if they were sales, made it worse (69–71%), so they never become targets.
It retrains after the marketplace model, at most every 30 minutes, and whenever sales are added; each retrain is
checked the same way, saved to `models/plate_model_live.joblib` (not in git) and used from the next estimate on.
Without a marketplace model the plain auction model (`models/plate_model.joblib`) prices every plate. The screens
call it *Our model* and do not list its inputs; admins see how it checks out at `GET /api/model/live`.

**Your price.** Each source is a centre and an 80% range. A source counts by how sure it is: inverse variance in log
(a narrow range counts more) times its trust (our model: its confidence, or a low trust for the general-lot rule;
the marketplace: how many listings like the plate it learnt from, or full trust for the plate's own ask). Your price
is the weighted average of the centres in log; your range is the 10th to 90th percentile of the weighted mix, so it
is tight when the sources agree and wide when they do not, and the page says which. A plate's own ask far from what
plates like it ask is shown, not counted. Social media has no weight until it is connected; it slots in as a third
part in `src/price_sources.py`.

Pattern names used across the desk: palindrome, all same digits, round (three or more trailing zeros), sequence, paired 4-digit, a year (1950–2030), a run of the same digit, and no special pattern. A 4-digit year wins over a palindrome. `1881` is a palindrome. `2024` is a year.

---

## Auction strategy

The builder packs unsold stock toward a sales target, using the historic mix for that month when the file is thick enough.

1. **Kind.** Private, classic, motorcycle, or all, and how many lots (8–200). With all kinds, a custom split fixes how many of each.
2. **Pattern.** One or more of the pattern names above, or any distinctive plate.
3. **Target.** The amount needed from the sale, and the auction day.
4. **Preview.** Estimated mid, the sale path, and why the plate is on the list. A row can be removed. The next build leaves it out.

Each step carries one figure per card and at most one chart, from the same saleable stock, sold book and pattern test the builder uses (`/api/strategy/context`):

- **Kind:** each card shows the plates in stock. Under the list size, a bar chart of the plates of that kind sold at the last six auctions, with your list size as a dashed line.
- **Pattern:** each card has an "in stock" badge for the chosen kind. One box says whether the picked patterns cover the list ("43 matching plates in stock · Enough for your 40 plates", or how many they cover, naming the kind that runs short when the split is fixed).
- **Target:** a bar chart of the money that kind raised at the last six auctions, with your target as a dashed line, and one sentence ("2 of the last 6 auctions reached your target"). The month's line from the sold book sits under the date.

Each step fills the panel: the charts grow with the screen and the pattern tiles share the height; on a short screen (768 px) the one-line descriptions under the kind and pattern names drop so every step still fits. The rail keeps **Your list** (kind, split, plates, patterns, target, date) up to date as the steps or Plate AI change it, and a split set by Plate AI opens on step 1. When the inputs no longer match the built list, the header reads "Last built: …". The preview shows the trend as a single pill; how it was worked out is in its tooltip.

Picked patterns fill the seats first, across lengths if one length runs short, and other plates only take the seats the stock cannot fill. The swap that moves the total toward the target never trades a matching plate for one without the pattern; when the total is still far off, a second batch of matches is priced from the side that helps (premium when under, plain when over). A fixed kind split is exact. Classic, 40 lots, palindromes and repdigits used to come back 24 of 40 matching; it is now 40 of 40, because classic stock holds 43.

Build list streams real stages: stock, score, shortlist, mix, price, pack, trend. If that stream is missing, the same plan still returns as one JSON payload. Export writes a CSV of the current list. After Plate AI builds a list it reports the real result: lots, estimate against the target and the gap, and how many lots carry a picked pattern.

---

## Plate AI

Open it with the round button at the bottom right, or press **Ctrl+K** (⌘K on a Mac). It opens as a small window over the page (384 × 600 px, wider with the expand button) and the page underneath keeps its size. On a phone it fills the screen. Esc closes it. Every reply starts with the window's mark and the name Plate AI, so it is clear which lines are its own.

**Show or draw.** The wording decides what happens.

- "Show / open / filter / take me to …" changes the page itself, and the control that changed is highlighted for a moment.
- "How did / how much / which … / compare / top 10 …" draws the answer in the chat (`src/assistant/charts_data.py`). The chart can be monthly or yearly columns, a split by kind, pattern, digits, category or live/electronic, a ranked top list, or two years side by side with a running total. Every chart has a table view, and **Show on page** opens the same view on the desk.
- After a chart or a count, a short follow-up redraws it: "and 2024?", "now for classics", "for all plates", "count instead of money", "by year instead", "split by month", "top 5 of these". The chips under an answer offer likely next steps, never what is already shown, and only years that have sales.

**Chips follow the page and the answer.** Each page has its own starter chips. After an answer they turn into next steps for that answer (another year, the same plates by month, the top 5 of them; a plate's estimate after its sales). Opening another page drops them. Asking about a page ("is this all in the Auction Dashboard?", "وش في هذي الصفحة") answers with a page card: what the page covers and its headline figures. Opening a page shows the same card. A page card never repeats the chips under it.

**Answers it draws, besides charts:**

- *Ownership books.* "Which category has the most titled plates", "transfers by year" and "كم منح في 2026" are drawn from the ADTR files, with part years and part months flagged.
- *One plate.* "Has 7777 sold before?" lists its auction sales, newest first, with the highest one. "Is 8888 still unsold?" gives how many are in stock and in which categories. "Show past sales of 7777" and "find unsold 8888" still open the page search.
- *Price bands.* "How many sold for over 1 million in 2025", "between 300k and 1 million" and "بأقل من 100 ألف" are counts or charts of those sales. An amount is never read as a plate number. A band has no Show on page, because no page filters by price from the chat.
- *Months.* For a chart, "in December" means December of every year ("how did palindromes do in December"). For a count or a page filter, it means the latest December on file, never one still to come.
- *A price against an estimate.* On Estimate, "is 500k a fair price for it?" is held against the estimate's range and drawn as a tick on it: below, inside or above. Naming another plate ("is 600k fair for 8888 private category 5?") prices that plate first.
- *A target against the last auctions.* On Auction strategy, "is 50 million a realistic target?" is held against the last six auctions of that kind, as the money chart does, with a per-plate figure once the list size is set. "50 million" on its own still fills the wizard.

Year against year always reads oldest to newest ("from 2024 to 2025, money rose 34% while sales fell 19%"), whichever order the question used, and a year that is not over yet is flagged as such.

Other questions it answers from the data: which calendar month usually sells best (every year's Mays together), two patterns or kinds set against each other ("repdigits vs palindromes, which sells for more" draws a split by pattern at average price), the top N auctions by money, and "is the market going up or down" (a year-by-year chart). When answers tie, it says so: 13 auctions ran 555 lots, so "the biggest by lots" is reported as a tie, not as one winner. A pair question answers the pair first ("All-same-digit plates sell for more on average: AED 1.8 million against AED 170,870 for palindrome plates") and highlights those two bars in the split. Chat shorthand such as "hw mny plates unsold rn" is read before anything else, and "dark mode pls" / "الوضع الداكن" switches the page's look.

Each message goes through these steps, fastest first. Each step only takes what the one before could not handle.

1. **Typo repair** (`src/assistant/fuzzy.py`). "estimat 7777 privat categry 8" is read as "estimate 7777 private category 8", swapped letters ("slaes", "prcie") are put back, and the window shows what it read. Only desk words are corrected. Real words next to a desk word ("moves", "action", "places", "picked", "slowest") and codes such as XYXY are left alone. Arabic "to the" / "with the" / "and the" forms (للمقارنة, بالمزاد, والمبيعات) read as the word itself.
2. **Rules** (`src/assistant/normalize.py`, `service.py`). These handle every command they understand in about 10 ms, with no model: filters (including pattern and category on Unsold and Past sales), estimates, Compare, Auction strategy, preferences, counts, the charts above, and the market pulse ("what's hot right now"). The desk's own Arabic names work too, for example "الطردي العكسي" and "لوحة المزاد".
3. **Guide** (`src/assistant/knowledge.py`). "How is the estimate calculated?", "why is there no price for category 4?" and about 30 other topics are answered in English or Arabic from curated text, so an explanation never invents a rule or a number.
4. **Local model** (optional, see below). It only gets messages that the rules and the guide could not read. Its JSON is checked against the same typed actions. Numbers in its reply must come from the desk, and data questions are answered from the tools, never from the model.
5. **Choices.** If nothing could read the message, the window says so and offers one-tap guesses.

The window shows each step as it runs, streamed from `/api/assistant/stream`. A line above the box shows what Enter will do before you press it (`/api/assistant/preview`), for example "Chart by month · Palindrome · 2025" or "Opens Unsold". Besides charts, answers come back as cards: an estimate with its range, the market pulse by pattern, counts, the biggest auctions, and guide entries with follow-ups. The conversation survives a reload. Thumbs up and down go to `data/assistant_feedback.jsonl`, and wording the rules missed goes to `data/uncovered_turns.jsonl`.

Charts follow the desk's look: one emerald series, a second in orange for year-against-year (a pair checked for colour-blind readers on light and dark backgrounds), 2 px lines, bars square at the baseline and rounded at the end, a hover readout, and labels on the best value only.

Search from the assistant is the same exact plate match as the pages. "Containing 333" is refused. Auction strategy allows 8 to 200 lots. The assistant cannot vote on, submit, or approve an ownership request.

### The local model: plate-ai

`plate-ai` is Qwen3-8B with a QLoRA adapter trained on this desk. Without a model, the rules, the guide, and the choices still work. To use it:

```bash
ollama pull qwen3:8b                       # fallback model; plate-ai copies its tokenizer and template
training/.venv/Scripts/python.exe training/export_ollama.py   # merge + Q8_0 GGUF + register plate-ai (~8.7 GB)
ASSISTANT_LLM=ollama py -3.12 -m uvicorn app:app --host 0.0.0.0 --port 8766
```

`ASSISTANT_MODEL` defaults to `plate-ai` and falls back to `qwen3:8b`. Other settings are `OLLAMA_URL` (default `http://127.0.0.1:11434`), `ASSISTANT_TIMEOUT` (25 s), and `ASSISTANT_NUM_PREDICT` (400 tokens). The model is loaded at startup. If Ollama is down, the panel stays online on rules and the guide.

**Measured** with `training/eval_model.py`, 2026-11-11, RTX 4090. Round 2 is the current `plate-ai`; round 1 is kept in Ollama as `plate-ai-r1`. Both were scored on the same 400 held-out rewordings (from seeds never trained on), 20 hand-written unclear turns, and 10 chart questions and follow-ups, in English and Gulf Arabic.

| | Round 2 (`plate-ai`) | Round 1 |
| --- | --- | --- |
| Valid JSON | 100% | 100% |
| Same effect as the desk's own answer (held-out 400) | **73%** | 32% |
| Right action names | **84%** | 42% |
| Right guide topic | 91% | 91% |
| Chart questions and follow-ups, model alone | **10/10** | 4/10 |
| Hard set, model alone | 15/20 | 16/20 |
| Median / p90 reply time | 0.75 s / 0.91 s | 0.80 s / 0.97 s |

"Same effect" runs both answers through the action schema before comparing, so `"plate_type": "all"` written out or left as the default counts as the same action. Strict JSON equality is 38% for round 2 and 26% for round 1. Most of the remaining misses are follow-ups where the model adds a filter nobody asked for, auction comparisons where it guesses the year (the rules look it up), and "last year" (the model is not told today's date). In the full desk the rules answer all of those before the model is asked. Round 1 against the untuned base model, on round 1's own held-out set: 70% exact against 16%, and 15/20 against 7/20 on the hard set.

**In the browser**, through the whole pipeline (typo repair, rules, guide, then plate-ai), 160 messages in five sets that were written before the work they test. The last set (40 messages, not looked at until the end) passed 38/40 (95%) on its first and only blind run. Both misses were guide wording gaps ("prices blank", "الثقة"); they are fixed, and all 160 pass now. Most turns never reach the model: rules and the guide answer in about 10 ms, and the model takes the rest in about a second. Two rules hold it back. It may not start or advance Auction strategy unless the rules saw a wizard value in the message, and its JSON goes through the same action validation and number grounding as everything else.

Use `"format": "json"` for plate-ai, not the full JSON schema. A schema grammar over the 28-way action union garbles the action names (38% right instead of 81%), and `OllamaClient` already chooses this for any `plate-ai*` model.

**Why QLoRA and not full fine-tuning.** Fully fine-tuning an 8B model needs about 130 GB of GPU memory for the weights, gradients, and optimizer state. QLoRA keeps the base frozen in 4-bit (about 6 GB) and trains about 45M adapter weights. For a narrow job like this one (a fixed list of JSON actions, two languages, desk vocabulary) it reaches the same accuracy on one 24 GB GPU in about an hour, and the trained part is a ~90 MB adapter. Because Ollama no longer loads adapters, it is merged into the weights and shipped as one 8.7 GB Q8_0 model.

**Retraining** (all scripts are in `training/`):

```bash
py -3.12 -m venv training/.venv     # once: torch (CUDA), transformers, peft, trl, bitsandbytes, datasets, gguf
py -3.12 -X utf8 training/build_dataset.py        # labels from the rules + guide; paraphrases from a larger local model
training/.venv/Scripts/python.exe training/train_qlora.py --epochs 2                   # from scratch
training/.venv/Scripts/python.exe training/train_qlora.py --init-adapter training/out/plate-ai-lora-r1 --epochs 1 --lr 1e-4 --limit 10000   # continue a round
training/.venv/Scripts/python.exe training/export_ollama.py
py -3.12 -X utf8 training/eval_model.py plate-ai qwen3:8b   # held-out seeds + hand-written hard turns
py -3.12 -X utf8 training/harvest.py               # pilot misses and thumbs-down -> training/review.csv
```

Every label comes from the desk itself: the rules and the guide run on the clean seed message, and the model learns to give that answer for messy rewordings of it. A paraphrase is kept only if it keeps every number of its seed, and replies that are just a style name ("typos", "voice_to_text") are dropped. Because the labels are the rules' own answers, a rule bug becomes a lesson: before a round, run every chart template, slice and follow-up through the rules and read the labels. In round 2 that check found a dozen wrong labels that would otherwise have been trained in.

Paraphrasing streams each request with a 40 s cap (`PARA_TIMEOUT`), because the paraphrasing model now and then stalls on one request. The trainer computes the loss on the answer tokens only (`CompletionLossTrainer`): the ~600-token prompt is masked anyway, and building its logits over the 152k-token vocabulary pushed a 24 GB card into Windows' shared system memory, where training slows to a crawl. Ollama 0.40 refuses LoRA adapters and, on Windows, cannot import or quantize safetensors, so `export_ollama.py` merges the adapter into the base weights, `training/to_gguf.py` writes the result as a Q8_0 GGUF (about 8.7 GB, metadata and tokenizer copied from the stock `qwen3:8b`), and `ollama create` imports it with qwen3's own chat template.

---

## Tests

```bash
py -3.12 -m pytest
```

Book lookups in tests use small frames. They do not read the full workbooks. Tests never reach the live PlateWatch
or the live marketplace model: `tests/conftest.py` points `PLATEWATCH_URL` at a closed port and `MARKET_MODEL_FILE`
at a file that does not exist, and the marketplace tests train on synthetic listings.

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
  marketplace.py       PlateWatch reader: listings, feed, one plate's listing (sources for admins only)
  market_model.py      The marketplace model and the trainer that keeps it current
  live_model.py        Our model kept current: the auction model with the marketplace reading as an input
  price_sources.py     Your price: our model, the marketplace and social media joined
  dashboard.py         Analysis and Compare aggregates
  strategy.py          Auction list builder
  queries.py           Shared sold and unsold filters
  train.py             Quantile models and time split
  translate_books.py   Arabic ADTR workbooks to English
  compare_books.py     Plate and category pairs that repeat
  combine_books.py     Joined workbooks for that check
  assistant/           Plate AI: schema, tools, rule parser, typo repair, guide, optional Ollama
  mulkiya/             Ownership workflow, sample pricing, ADTR book lookup
training/              Plate AI fine-tune: dataset builder, QLoRA trainer, Ollama export, eval, harvest
data/                  Sold and unsold parquet, market snapshot, sample sales, ownership workflow files
models/                Fitted model and holdout metrics
static/                HTML, CSS, JS, favicon, plate face
translated_files/      Sold book, inventories, the three ADTR extracts (English), and the joined workbooks
PlateWatch/            The listing agents: scrapers for five sites, SQLite, live page, Excel export (own README)
run_demo.py            One-click demo: PlateWatch + desk (+ plate-ai on Ollama), opened in the browser
start_demo.sh          Mac / Linux launcher ("Start Demo.command" is the double-click version)
Start Demo.bat         Windows launcher
START HERE (Mac).txt   The first start on a Mac, in four steps
requirements-lock.txt  Exact package versions the demo installs
demo/seed/             What a new machine starts from: PlateWatch's database, the current models, live data
demo/sample-papers/    Two made-up PDFs for the company step of the ownership workflow
plate_ai/              Modelfile for the plate-ai model (the 8.7 GB model file itself is not in git)
windows_server/        The office PC's keep-alive task, deploy script and Excel workbook builder
excel/                 The live Excel workbook (Power Query over data/live)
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
| `GET` | `/api/market/summary` | Marketplace numbers: for sale, new, price changes, gone (sources for admins only) |
| `GET` | `/api/market/listings` | Marketplace plates: view, filters, sort, paging |
| `GET` | `/api/market/feed` | Latest marketplace news |
| `GET` | `/api/market/plate/{key}` | One plate's listings (website and link for admins only) |
| `GET` | `/api/market/price` | The marketplace's figure for one plate: its own ask when listed, else the marketplace model's |
| `GET` | `/api/price/sources` | Your price: the three sources, their weights, and the price and range they make |
| `GET` | `/api/market/model` | The marketplace model: when it last learnt, from how many listings, how close it gets |
| `POST` | `/api/market/model/retrain` | Admin: retrain the marketplace model now |
| `GET` | `/api/model/live` | Admin: when our model last learnt and how it checks out |
| `GET` | `/api/market/status` | Is the feed running and fetching |
| `GET` | `/api/market/stream` | Live marketplace events (server-sent events) |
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
| `GET` | `/api/assistant/health` | `rules` or `ollama`, the model, and `degraded` when Ollama is down |
| `POST` | `/api/assistant/chat` | One Plate AI turn |
| `POST` | `/api/assistant/stream` | Same turn as NDJSON: stage events, then the plan |
| `POST` | `/api/assistant/preview` | What a message would do, rules only, for the line under the box |
| `GET` | `/api/assistant/topics` | Guide topics for the command bar |
| `POST` | `/api/assistant/feedback` | Thumbs up or down on a reply |

Account routes: `GET /api/auth/status`, `POST /api/auth/signup`, `/login`, `/logout`, `/forgot`, `/reset`, `/password`, `GET /api/auth/me`, and for the administrator `GET /api/auth/users`, `PATCH /api/auth/users/{id}`, `GET` `PUT /api/auth/mail`, and `POST /api/auth/mail/test`.

Ownership routes take the role from the signed-in account. A company account only sees and changes the requests it opened; admin and the Director General see all of them. Reading a list never deletes anything: deleting a pack is what removes its requests and their PDFs.

`PLATE_MULKIYA_DIR` points the ownership JSON at another folder (a staging copy), the same way `PLATE_AUTH_DIR` moves the accounts database.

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

Charts and typical figures are medians and counts from the sold book. They are not forecasts. Prices on Estimate
do not use medians: see *How an estimate is made*. The ownership-books yearly figure is the average count of finished years. It is a count of transfers, not a price.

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
- An estimate is the model’s mid and range, and your price joins it with what sellers ask. Neither is a sale or a bid.
- Asking prices never train the auction model. They train the marketplace model only.
- An ownership price is the sample average times the evaluator’s percentage. It is not the estimate, and it is not an ADTR amount.
- Stock, grant, transfer, and auction are separate facts about one plate and category. They are never added into one total.
- ADTR, SMS, and TAMM are recorded as sample lines and labelled as not sent. The desk does not call those systems.
