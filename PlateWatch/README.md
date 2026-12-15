# PlateWatch

Five agents that watch public websites for **Abu Dhabi** number plates (private, classic and motorcycle)
and keep a live, deduplicated sheet of every plate for sale: category, number, asking price, views,
how long it has been listed, price changes, and plates that disappear. Separate from the plates desk;
it never touches the desk's code or data.

| Agent | Website | What it reads |
|---|---|---|
| LP | licenseplate.ae | Abu Dhabi + Abu Dhabi Classic, every page via the site's own page buttons |
| XP | xplate.com | Abu Dhabi + Abu Dhabi Classic, with **view counts** (demand) |
| BA | buyanycar.com | Abu Dhabi newest 24, plus a re-check of every known listing |
| AT | uae.autotraders.ae | Abu Dhabi car and bike plates, with the time each was posted |
| LX | luxuryplates.ae | Abu Dhabi + Abu Dhabi Classic, page by page, with **view counts** |

Dubizzle is not included: it blocks automated visitors.

## Run it

Double-click **`run.bat`** (first run sets itself up), or:

```
.venv\Scripts\python -m platewatch            # opens http://127.0.0.1:8790
.venv\Scripts\python -m platewatch --port 8791 --no-browser
```

It only answers on this computer (127.0.0.1). Close the window to stop it.
The agents work only while it is running and the computer is awake.

On a Mac, start it with the desk from the repository root: `./start_demo.sh` (see the main README). It runs the
same way there: data in `~/Library/Application Support/PlateWatch` (or `PLATEWATCH_DATA`, which the demo sets to
`.demo/platewatch`), the workbook in `~/Documents/PlateWatch`, and "Open in Excel" opens it with the Mac's own app.

## Screens

- **Live**: agents at work, a ticker of market moves (new, price cuts, gone), the newest plates as they
  arrive, and the most watched plates with views gained today. The four numbers (for sale, new today,
  gone today, price changes today) open the matching view of the Sheet.
- **Sheet**: every plate, one row per plate across all websites. Four views (For sale, New, Price changes,
  Gone, each for today / 7 / 30 days), category, sort, a Filters panel (type, digits, website, pattern,
  price), search (press `/`). **Export** downloads exactly the rows on screen as an Excel file.
  Back from a plate returns to the same spot in the list.
- **Plate**: one plate across websites, its price and views over time, and its history.
- **Desk** switch (top bar): shows the plates desk's estimate next to asking prices. Off by default.
  Sign in once under Settings with your desk account; PlateWatch keeps only the session, never the password.

## Excel

`Documents\PlateWatch\PlateWatch.xlsx` follows the data: about a minute after a change (a new plate, a price
change, gone, back) it is rewritten, at most once a minute, so a burst of changes is one save. It is also
rewritten every 15 minutes regardless (Settings to change). Tabs:
**Summary, All plates, licenseplate.ae, xplate.com, buyanycar.com, autotraders.ae, luxuryplates.ae, Changes, Kept out**.
If the workbook is open in Excel, the save waits until you close it (it tries again every 2 minutes; nothing
is lost, the workbook is rebuilt from the database).

**Excel → Open in Excel** (top bar) saves a fresh copy and opens it. If the workbook is already open,
a dated copy (`PlateWatch 2026-11-12 09.30.xlsx`) opens next to it instead, so you always see fresh data.

For a sheet that updates inside Excel: *Data → From Web →* `http://127.0.0.1:8790/live/plates.csv`
(or `/live/xplate.csv` etc.), then set the query to refresh every minute.

## How the agents behave

- **Quick look** every 5 minutes: the newest page(s), to catch new listings and price changes.
- **Full sweep** every 1–6 hours: every page, slowly, to spot listings that disappeared
  (missing from two sweeps in a row = gone). A sweep can take over an hour; the quick looks go on during it.
- **Trouble on a page** (it broke off, the site is overloaded, the Wi-Fi dropped): the agent waits, asks for that
  same page again and carries on from there. It never starts a sweep over for one bad answer.
- **Re-posts**: sellers often re-post the same plate under a new listing (xplate, about hourly). That is
  not a new plate, and the old listing going away is not the plate going away. A plate is **new** the first
  time PlateWatch sees it, **gone** when no website lists it any more, and **back** if it returns after that.
- One request at a time per site, a 4–5 second pause between pages, robots.txt followed.
- **Abu Dhabi only**: agents open only Abu Dhabi pages, then every listing is checked again (city says
  Abu Dhabi; category 1–23 or 50, classic or motorcycle; 1–5 digits; price in AED or on request).
  Anything else is kept out with the reason (click *Abu Dhabi only* in the top bar).
- Seller names and phone numbers are never saved. (luxuryplates.ae puts the seller's phone number in every
  card; the agent never reads it and never opens a listing's own page, which adds the seller's name.)
- "1 day ago" on xplate and luxuryplates is kept as an approximate re-post time, never as the listing date.
- If a site shows a bot check, that agent **stops**. PlateWatch does not work around it. Its card then says
  **Saved** with the date of the last read.
- **xplate on a Mac goes through the office PC** (`platewatch/relay.py`). xplate.com serves Windows' own curl but asks a
  Mac for a human check. So the office PC, which reads it live, puts every check in one small file on the branch
  `live-xplate` of the project's GitHub repository (always one commit, replaced each time), and the Mac picks it up
  within seconds. The Mac never contacts xplate. The card says **via office**; if the office PC is off for 16 minutes
  it says **Saved** instead. Sending is on only where `settings.json` has `"share": {"send": true}` (the office PC).
  While the repository is public no key is needed. Once it is private, click the xplate card on the Mac and paste a
  read-only GitHub key (fine-grained, only this repository, Contents: read); it is kept in the data folder, never in git.
- If a page changes shape, the agent shows **Needs a fix** instead of saving half-read rows.
- xplate's robots.txt asks that its content is not used to train AI; PlateWatch only shows and exports it.

Asking prices are not sale prices. "Gone" usually means sold or withdrawn, never a confirmed sale.

## Files

- Database, settings, log: `%LOCALAPPDATA%\PlateWatch\` (`platewatch.db`, `settings.json`, `platewatch.log`)
- Workbook: `Documents\PlateWatch\PlateWatch.xlsx`
- Set `PLATEWATCH_DATA` to use another data folder.

## Build the .exe

Double-click **`build_exe.bat`**. It installs the build tools, runs the tests, draws the icon and
writes `dist\PlateWatch.exe` (one file). Running it opens the browser; closing its window stops it.

## Code map

```
platewatch/
  agents/        one file per website + base.py (the loop: quick looks, sweeps, back-off, stop on bot checks)
  fetch.py       every request: the computer's curl, robots.txt, polite pacing, waiting out trouble, bot-check detection
  models.py      what a listing is + the Abu Dhabi checks
  relay.py       xplate from the office PC to a Mac, through GitHub
  db.py          SQLite: listings, events (new/price/gone/back, plus listed/delisted for re-posts), views,
                 kept out, runs, desk estimates
  excel.py       the workbook, the live CSV, the auto-saver
  desk.py        optional link to the plates desk (HTTP, signed in like a user)
  server.py      local web server + live stream
static/          the web page (no build step): js/views/*.js per screen, charts.js, app.css
tests/           parsers against saved pages (phone numbers scrubbed), checks, database, API
```

Tests: `.venv\Scripts\python -m pytest -q tests`
