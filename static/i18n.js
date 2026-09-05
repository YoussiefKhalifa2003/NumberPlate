/** English / Arabic copy. Arabic is Gulf-register (أبوظبي): فئة، خصوصي، حضوري، إلكتروني. */
const I18n = (() => {
  const STORAGE = "plate-lang";
  let lang = "en";

  const MONTH_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const MONTH_AR = [
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
  ];

  const en = {
    doc_title: "Plate price",
    lang: "Language",
    tab_estimate: "Estimate",
    tab_unsold: "Unsold",
    tab_sales: "Past sales",
    tab_market: "Market",
    tab_strategy: "Auction strategy",
    tab_pattern: "Auction strategy",
    lede_estimate:
      "Enter a plate. Distinctive numbers are priced from premium auctions. Ordinary 5-digit plates are priced like general lots, usually a few thousand dirhams.",
    kind: "Kind",
    category: "Category",
    estimate: "Estimate",
    plate: "Plate",
    plate_number: "Plate number",
    kind_private: "Private",
    kind_classic: "Classic",
    kind_motorcycle: "Motorcycle",
    kind_all: "All kinds",
    slip_head: "Estimate",
    slip_wait: "Type a number on the plate, then press Estimate.",
    desk_1: "Distinctive plates follow the premium auction file.",
    desk_2: "Ordinary 5-digit plates are priced like general lots, usually a few thousand dirhams.",
    desk_3: "You get a mid price and a low to high band, not a single number.",
    desk_4: "The file mixes live (in the room) and online sales.",
    desk_5: "For rare plates (1–2 digits, motorcycles), trust the range, not the mid.",
    why: "Why",
    proof_exact_title: "This plate in the auction file",
    proof_exact_lead: "This exact plate already sold. Click the card to open the auction proof.",
    file_cite: "Source: translated_files/Premium numbers sold at auction.xlsx",
    comps_title: "Similar plates sold at auction",
    unsold_title: "Unsold plates",
    all_lengths: "All lengths",
    digit_1: "1 digit",
    digit_2: "2 digits",
    digit_3: "3 digits",
    digit_4: "4 digits",
    digit_5: "5 digits",
    find_number: "Find a number",
    col_plate: "Plate",
    col_category: "Category",
    col_digits: "Digits",
    col_pattern: "Pattern",
    col_typical: "Typical sold",
    col_price: "Price paid",
    col_date: "Date sold",
    col_auction_no: "Auction no.",
    col_via: "Sold via",
    col_emirate: "Emirate",
    unsold_hint:
      "Still in the inventory files, never sold at auction. Typical sold is the middle price of premium sales of that length and category. Click a row for a full estimate.",
    prev: "Previous",
    next: "Next",
    sales_title: "Past sales",
    any: "Any",
    auction: "Auction",
    auction_year: "Auction year",
    sold_via: "Sold via",
    pattern: "Pattern",
    sort: "Sort",
    sort_newest: "Newest",
    sort_price: "Highest price",
    channel_live: "Live",
    channel_electronic: "Electronic",
    pat_repdigit: "All same digits",
    pat_palindrome: "Palindrome",
    pat_round: "Round (3+ zeros)",
    pat_paired: "Paired 4-digit",
    pat_sequence: "Sequence",
    pat_any: "Any distinctive",
    pat_pal_lead: "Same forwards and back",
    pat_rep_lead: "Every digit identical",
    pat_round_lead: "Big trailing zeros",
    pat_seq_lead: "Rising or falling",
    pat_pair_lead: "1122, 1212, or 1221",
    pat_any_lead: "No extra lean",
    pat_aabb: "Paired like 1122",
    pat_abab: "Alternating like 1212",
    pat_abba: "Mirror pair like 1221",
    pat_ascending: "Rising sequence",
    pat_descending: "Falling sequence",
    pat_year: "Looks like a year",
    pat_year_lead: "Four digits in a year range",
    pat_run: "Run of identical digits",
    pat_run_lead: "Three or more in a row",
    pat_786: "786",
    pat_786_lead: "The lucky three",
    pat_other: "No special pattern",
    sales_hint: "Click a row to estimate it. Electronic is an online sale, live is in the room.",
    market_title: "Market",
    lede_market: "Premium auction sales only. Ordinary general-lot prices are not in these charts.",
    digits: "Digits",
    money: "Money",
    usage_sub_all: "How much sold in each month across all years. Nothing carries over.",
    year: "Year",
    month: "Month",
    all_years: "All years",
    all_months: "All months",
    group_by: "Group by",
    group_digits: "Digits",
    group_category: "Category",
    group_channel: "Live / electronic",
    group_pattern: "Pattern",
    group_kind: "Kind",
    show: "Show",
    show_aed: "AED",
    show_n: "Sales",
    auctions_month: "Auctions this month",
    by_kind: "By kind",
    kinds_lead: "Share of money. The number in the middle is total AED. Click a slice to filter that kind.",
    live_vs_elec: "Live vs electronic",
    channel_lead: "Typical sale in the room versus online. Click a row to filter.",
    digit_length: "Digit length",
    digits_lead: "Typical sale by length. Click a row to filter.",
    patterns_add: "What patterns add",
    pattern_lead: "Extra paid over plates of the same length without the pattern. Click a row to filter.",
    close: "Close",
    conf_high: "Solid — enough similar sales to lean on.",
    conf_medium: "Fair — use the range, not only the mid.",
    conf_low: "Thin evidence — trust the range, not the mid.",
    range_to: "{low} to {high}",
    forecast_up: "Rising",
    forecast_down: "Falling",
    forecast_steady: "Steady",
    forecast_unclear: "Not enough sales",
    forecast_pool_pattern: "{kind} plates that are {pattern} and {digits}",
    forecast_pool_family: "A wider set of patterned {digits} {kind} plates (this one is {pattern})",
    forecast_pool_sig: "{kind} {digits} plates with template {signature}",
    forecast_pool_length: "{digits} {kind} plates with no special pattern",
    forecast_note_up:
      "{pool} sold {pct}% higher in the last {months} months ({n_recent} sales, typical {recent}) than in the {months} months before that ({n_prior} sales, typical {prior}).",
    forecast_note_down:
      "{pool} sold {pct}% lower in the last {months} months ({n_recent} sales, typical {recent}) than in the {months} months before that ({n_prior} sales, typical {prior}).",
    forecast_note_up_cat:
      "In this category, similar {kind} plates of this length sold {pct}% higher in the last {months} months than in the {months} months before that.",
    forecast_note_down_cat:
      "In this category, similar {kind} plates of this length sold {pct}% lower in the last {months} months than in the {months} months before that.",
    forecast_note_steady:
      "{pool} sold about the same in the last {months} months ({n_recent} sales, typical {recent}) as in the {months} months before that ({n_prior} sales, typical {prior}).",
    forecast_note_unclear:
      "Not enough sales to read a trend for {pool} ({n_recent} vs {n_prior} in the last {months} months and the {months} months before).",
    forecast_note_general:
      "Ordinary lots are not in the premium file, so there is no price path to read.",
    trend_basis_family: "Wider patterned set · {counts}",
    trend_basis_sig: "Template {signature} · {counts}",
    trend_basis_general: "No path in the premium file",
    trend_counts: "{n_recent} vs {n_prior} sales",
    trend_counts_thin: "not enough ({n_recent} vs {n_prior})",
    err_value: "Could not value this plate",
    err_market: "Could not load market.",
    err_auction: "Could not load that auction.",
    err_boot: "{msg}. Train the model first: python train_model.py",
    empty_sales: "No sales match that search. Try another plate or auction number.",
    empty_unsold: "No unsold plates match that search.",
    empty_chart: "Not enough sales for these filters.",
    empty_window: "No sales in this window.",
    empty_month: "No auctions opened this month.",
    no_sales: "No sales",
    none: "None",
    dash: "—",
    yes: "Yes",
    no: "No",
    not_pal: "Not palindrome",
    not_rep: "Not all same",
    wd_mon: "Mon",
    wd_tue: "Tue",
    wd_wed: "Wed",
    wd_thu: "Thu",
    wd_fri: "Fri",
    wd_sat: "Sat",
    wd_sun: "Sun",
    zero_0: "No trailing zero",
    zero_1: "One zero",
    zero_2: "Two zeros",
    zero_3: "Three or more",
    mixed_digits: "Mixed digits",
    not_786: "Not 786",
    not_year: "Not a year",
    uniq_1: "1 unique digit",
    uniq_2: "2 unique",
    uniq_3: "3 unique",
    uniq_4: "4 unique",
    uniq_5: "5 unique",
    run_0: "No run",
    run_2: "Run of 2",
    run_3: "Run of 3",
    run_4: "Run of 4",
    run_5: "Run of 5",
    page_of: "{from} to {to} of {total}",
    sales_in_file: "{n} {kind} sales in the file{extra}",
    sales_none: "No {kind} sales for these filters",
    unsold_in_file: "{n} {kind} plates still unsold",
    unsold_none: "No unsold {kind} plates for these filters",
    extra_cat: "category {n}",
    book_cite: "{n} sales in Premium numbers sold at auction.xlsx, {min} to {max}.",
    footer_count: "{unsold} unsold · {sold} sold",
    holdout: "On 2026 sales held out from training, typical error was {err}.",
    kpi_sales: "Sales in view",
    clear_filters: "Clear filters",
    kpi_typical: "Typical sale",
    kpi_typical_sub: "Middle price of those sales",
    kpi_last: "Last sale",
    kpi_unsold: "Unsold in inventory",
    kpi_unsold_sub: "Matching kind and digits",
    n_digits: "{n} digit",
    n_digits_pl: "{n} digits",
    eg: "e.g. {list}",
    usage_title_month: "{month} {year}",
    usage_all_months: "Every month on record",
    usage_day_n: "Number of sales on each day, grouped by {group}.",
    usage_day_aed: "How much sold on each day, grouped by {group}.",
    usage_all_n: "Number of sales in each month across all years, grouped by {group}. Click a month to open its days.",
    usage_all_aed: "How much sold in each month across all years, grouped by {group}. Click a month to open its days.",
    usage_year_n: "Number of sales in each month of {year}, grouped by {group}. Click a month to open its days.",
    usage_year_aed: "How much sold in each month of {year}, grouped by {group}. Click a month to open its days.",
    usage_showing: " Showing {name} only.",
    timeline_lead: "Auctions that opened in {month} {year}. Click a row for the highest sales.",
    n_auctions: "{n} auction",
    n_auctions_pl: "{n} auctions",
    n_sales: "{n} sales",
    aed_total: "{money} total",
    typical_money: "typical {money}",
    no_number: "No number",
    live_elec_split: "{live} live / {elec} electronic",
    loading_high: "Loading the highest sales…",
    highest_night: "The highest sales that night.",
    open_past: "Open in Past sales",
    sold_kicker: "Previous sold price",
    open_hint: "Click to open proof",
    auction_proof: "Auction proof",
    estimate_this: "Estimate this plate",
    field_category: "Category",
    field_date: "Date sold",
    field_auction: "Auction no.",
    field_via: "Sold via",
    field_emirate: "Emirate",
    field_source: "Source file",
    workbook_sheet: "Workbook sheet",
    why_this_sale: "Why this sale",
    sheet_of: "{sheet} sheet",
    source_xlsx: "Premium numbers sold at auction.xlsx",
    abu_dhabi: "Abu Dhabi",
    hist_auction: "auction #{n}",
    hist_auction_bare: "auction",
    hist_line: "{price} on {date} · {auc} · {via} · {sheet} · {source}",
    similar_unsold: "{n} unsold plates of this length in this category",
    category_n: "Category {n}",
    golden: "Golden Jubilee",
    not_private: "Not private",
    other: "Other",
    million: "million",
    billion: "billion",
    aed: "AED",
    aed_million: "million AED",
    aed_billion: "billion AED",
    money_aed: "AED {n}",
    money_scale: "AED {n} {unit}",
    sale_1: "1 sale",
    sale_n: "{n} sales",
    sold_n: "{n} sold",
    unsold_n: "{n} unsold",
    typical_short: "typical {money}",
    chart_typical: "↑ typical sale",
    chart_volume: "volume →",
    starts_with: "Starts with {r} · {c} digits",
    file_typical: "Typical sale of the whole file {money}",
    ring_top1: "Most expensive 1%",
    ring_top10: "Most expensive 10%",
    ring_million: "Lots of AED 1m+",
    ring_private: "Private plates",
    conc_note: "{top10}% · top 1% {top1}%",
    typical: "Typical",
    average: "Average",
    typical_by_year: "Typical sale by year",
    of_aed: "{n}% of AED",
    head_sold_listed:
      "Estimated current market value. This plate also appears in past auctions; that old sale price is shown below.",
    head_sold_recent:
      "This exact plate already sold. The estimate is based on that sale, not on more expensive similar plates in the same category.",
    head_sold_old: "This exact plate sold before. The estimate starts from that sale, not something to ignore.",
    head_not_transferable: "This number is in stock but marked not transferable, so it may not be issuable.",
    head_available: "Estimated market value for this plate.",
    head_not_listed:
      "Estimated market value. Not in the unsold stock file; 1 to 4 digit plates are still distinguished under Abu Dhabi rules.",
    head_ordinary:
      "Ordinary 5-digit plate, not a distinctive premium number. Priced like a general live auction, which usually stays in the low thousands.",
    head_not_premium:
      "This is not a premium-auction number. Priced like a general 5-digit live lot, usually a few thousand dirhams.",
    caveat_mix: "The file mixes live (in the room) and online sales.",
    caveat_rare: "Few similar sales for this kind of plate. Trust the range, not the mid price.",
    caveat_ordinary:
      "Ordinary plates are not in the premium file. The band is a thousands rule, not a sale of this number.",
    reason_d1: "Single digit",
    reason_d2: "Two digits",
    reason_d3: "Three digits",
    reason_d4: "Four digits",
    reason_d5: "Five digits",
    reason_classic: "Classic red plate",
    reason_mc: "Motorcycle",
    reason_own: "This plate's own past sale is the main proof",
    reason_not_stock: "Not in the distinctive stock list",
    reason_general: "General auction lot, not a premium sale",
    reason_repdigit: "Every digit is the same",
    reason_same_several: "The same digit appears several times",
    reason_round: "Round number (lots of trailing zeros)",
    reason_two_zeros: "Ends with two zeros",
    reason_pal: "Reads the same forwards and backwards",
    reason_aabb: "Paired pattern like 1122",
    reason_abab: "Alternating pair like 1212",
    reason_abba: "Mirror pair like 1221",
    reason_asc: "Rising sequence",
    reason_desc: "Falling sequence",
    reason_year: "Looks like a year",
    reason_786: "786",
    reason_mod: "Moderate category (11 to 20)",
    reason_std: "Standard category (21 to 50)",
    reason_elite: "Elite category (1 to 10): pedigree and scarcity",
    reason_c1_short: "Category 1 premium: often 2x to 4x the same number in category 20 or higher",
    reason_c1_long: "Category 1 still carries a premium, smaller than on 1 to 3 digit plates",
    reason_c50: "Category 50 is a common commemorative series",
    reason_beat_c1: "Category digits match the plate, so this series can outprice Category 1",
    reason_5d_little: "On a 5-digit plate, category only shifts the price a little",
    reason_official: "Official pattern {grade}",
    reason_is_cat: "The number is the category ({n})",
    reason_mirrors: "The number mirrors category {n}",
    reason_repeat: "The category {n} is repeated in the number",
    reason_fold: "The number folds category {n} into a mirror pair",
    reason_around: "The number is built around category {n}",
    reason_lines: "The number lines up with category {n}",
    reason_run: "{n} identical digits in a row",
    reason_is_cat2: "The number is category {n}",
    reason_zeros_cat: "The number is category {n} with trailing zeros",
    reason_starts_cat: "Starts with category {n}",
    reason_ends_cat: "Ends with category {n}",
    reason_opens_twice: "Opens with category {n} twice",
    reason_cat_in: "Category {n} appears in the number",
    blend_few: "Few comparable sales, so the range is wide.",
    blend_weighted: "Weighted toward {n} recent similar sales.",
    blend_mid: "Midpoint from the model and {n} comparable sales.",
    blend_shift: "Shifted toward {n} comparable sales.",
    blend_only: "Only {n} close sales, so this leans on the model.",
    blend_own:
      "Based on this plate's own sale of {price} on {date}. Other plates are context, not a reason to ignore that sale.",
    blend_1d:
      "One-digit sales are too scarce to use as comps. The figure follows the category band from a mid-series baseline.",
    blend_band:
      "Category band: {tier} (1 to 10 elite, 11 to 20 moderate, 21 to 50 standard). Shorter plates move much more with category than 5-digit plates.",
    blend_ordinary:
      "This number is not a distinctive premium lot. Priced like a general 5-digit auction. Category only shifts that by a little unless the category digits show up in the number.",
    tier_elite: "elite",
    tier_moderate: "moderate",
    tier_standard: "standard",
    tier_na: "n/a",
    proof_word: "Proof",
    proof_sale: "{plate} {cat} sold for {price} on {date}",
    proof_sale_auc: "{plate} {cat} sold for {price} on {date} (auction #{n})",
    match_same_num: "same number in another category",
    match_echo: "same category + category echo",
    match_pattern: "same pattern {sig}",
    match_cat_pattern: "same category + pattern {sig}",
    match_pal: "same category + palindrome",
    match_rep_cat: "same category + same repetition",
    match_rep: "same repetition",
    match_len: "same digit length",
    match_similar: "similar plate",
    col_why: "Why",
    col_kind: "Kind",
    col_mid: "Estimated value",
    col_trend: "Trend",
    strategy_title: "Auction strategy",
    strategy_lede: "One page at a time. Next continues. Back returns.",
    strategy_kind: "Kind",
    strategy_kind_lead: "What goes in the auction.",
    strategy_kind_all_lead: "Every kind together",
    strategy_kind_private_lead: "White private plates",
    strategy_kind_classic_lead: "Red classic plates",
    strategy_kind_motorcycle_lead: "Motorcycle plates",
    strategy_date: "Auction date",
    strategy_when: "When",
    strategy_when_lead: "Day of the auction.",
    strategy_pick_date: "Pick a day",
    strategy_year_prev: "Previous year",
    strategy_year_next: "Next year",
    strategy_month: "Month",
    strategy_target: "Target sales",
    strategy_target_lead: "How much you need from the sale.",
    strategy_target_placeholder: "Amount",
    strategy_lots: "List size",
    strategy_lots_title: "How many plates on the list",
    strategy_lots_lead: "The builder fills the auction sheet with this many lots. Eight is a short list; eighty is a full one.",
    strategy_lots_range: "8 to 80 lots",
    strategy_lots_less: "Fewer plates",
    strategy_lots_more: "More plates",
    strategy_prefer: "Pattern",
    strategy_preview: "List builder preview",
    strategy_nudge_kind: "Select a kind and the next card opens.",
    strategy_nudge_when: "Pick the day, then the amount.",
    strategy_split: "Split",
    strategy_split_hint: "Blank = automatic mix. Filled counts set the list size.",
    strategy_split_sum: "The split must add up to {n} plates.",
    strategy_need_kind: "Choose a kind first.",
    strategy_need_month: "Pick the auction day.",
    strategy_need_target: "Enter how much you need from the sale.",
    strategy_target_low: "Target must be at least {min}.",
    strategy_target_high: "Target cannot be more than {max}.",
    strategy_next: "Next",
    strategy_back: "Back",
    strategy_go: "Build list",
    strategy_go_wait: "Building…",
    strategy_build_kicker: "Building the list",
    strategy_build_step: "Step {n} of {of}",
    strategy_build_nowtag: "Now",
    strategy_build_wait: "This can take a minute or two. The list opens when it is ready.",
    strategy_build_stock: "Opening unsold stock",
    strategy_build_stock_n: "Opening unsold stock ({n} plates)",
    strategy_build_score: "Scoring for the styles you picked",
    strategy_build_short: "Holding {n} candidates",
    strategy_build_hold: "Holding candidates",
    strategy_build_mix: "Matching this month's historic mix",
    strategy_build_price: "Pricing candidates",
    strategy_build_price_n: "Pricing candidates ({done} of {of})",
    strategy_build_price_plate: "Pricing {plate} ({done} of {of})",
    strategy_build_pack: "Packing to the target",
    strategy_build_pack_n: "Packed {n} lots",
    strategy_build_trend: "Reading recent sale paths",
    strategy_build_trend_n: "Reading recent sale paths ({done} of {of})",
    strategy_build_trend_plate: "Reading {plate} ({done} of {of})",
    strategy_again: "Another set",
    strategy_change: "Change",
    strategy_recap: "{kind} · {month} {year} · {target} · {n} plates",
    strategy_export: "Export",
    csv_yes: "YES",
    csv_no: "NO",
    csv_lot: "Lot",
    csv_share: "Share %",
    csv_premium: "Premium",
    csv_pat_palindrome: "Palindrome",
    csv_pat_repdigit: "Same digits",
    csv_pat_round: "Round",
    csv_pat_sequence: "Sequence",
    csv_pat_paired: "Paired",
    csv_pat_year: "Year",
    csv_pat_run: "Run",
    csv_sheet_lots: "Lots",
    csv_sheet_brief: "Brief",
    csv_none: "None",
    csv_report: "Auction strategy",
    csv_lots_n: "Lots",
    csv_target_aed: "Target (AED)",
    csv_list_est: "List estimated value (AED)",
    csv_vs: "Versus target",
    csv_below: "Below target",
    csv_on: "On target",
    csv_above: "Above target",
    csv_requested: "Patterns requested",
    csv_change: "Change %",
    csv_basis: "Trend basis",
    csv_digits: "Digits",
    strategy_export_empty: "Build a list first, then export.",
    strategy_export_fail: "Could not save the CSV.",
    strategy_empty: "Choose kind, day, and the amount, then build the list.",
    strategy_hint: "{month} in the file: {n} sales, typical {money}",
    strategy_hint_thin: "{month} has few sales in the file ({n} sales). The mix is taken from the whole file.",
    strategy_tally: "{n} lots · estimated value {mid} · target {target}",
    strategy_short:
      "This list's estimated value is {mid}, below the {target} target. Add more plates, or this size of list cannot cover that amount.",
    strategy_over: "This list's estimated value is {mid}, above the {target} target.",
    strategy_honest:
      "Estimated value is the Estimate price. Ordinary 5-digit lots use the general-auction figure, usually a few thousand. It is not a sale price, and it is not a bid.",
    strategy_bad_input: "Check the day, target, and plate count.",
    strategy_build_unreachable: "The list builder did not respond. Use the app at http://127.0.0.1:8766/ and try Build list again.",
    pattern_title: "Auction strategy",
    pattern_lede: "One page at a time. Next continues. Back returns.",
    pattern_step1: "Which numbers",
    pattern_step1_lead:
      "Optional. Palindrome, all same digits, round (3+ zeros), sequence, paired 4-digit, a year, a run, or any distinctive. Next skips.",
    pattern_step3: "Kind and how many",
    pattern_step3_lead: "Who is in the sale, and how many plates.",
    pattern_nudge: "Optional. Pick a style, or Next to skip.",
    pattern_nudge_sale: "Set the amount, then the day.",
    pattern_need: "Pick a number style first.",
    theme: "Theme",
    theme_light: "Light",
    theme_dark: "Dark",
    theme_night: "Dark",
    theme_paper: "Light",
    dash_kicker: "Abu Dhabi distinctive numbers",
    dash_search: "Value a plate",
    dash_search_lead: "Opens Estimate. This is not a bid.",
    dash_top: "Highest sales",
    dash_top_lead: "From the premium file, with the current filters. Click a row to estimate it.",
    dash_yoy: "Same months in {year} vs {vs}, through {month}",
    kpi_total: "Total sales",
    kpi_record: "Highest sold",
    kpi_auctions: "Auctions",
    kpi_auctions_sub: "Distinct auction nights in view",
    kind_private_lo: "private",
    kind_classic_lo: "classic",
    kind_motorcycle_lo: "motorcycle",
    ai_title: "Plate AI",
    ai_name: "Plate AI",
    ai_role: "Copilot",
    ai_open: "Open Plate AI",
    ai_close: "Close",
    ai_ack_done: "Done.",
    ai_hello: "Hey, I'm Plate AI.",
    ai_greeting: "Tell me what you're after and I'll fill the forms and move around the site for you.",
    ai_here_market: "You're on Market. Ask me for a year, a month, a kind, or a different grouping.",
    ai_here_pattern: "You're on Auction strategy. Tell me the kind, how many plates, the patterns, the date, and the target — I'll fill it in as we go.",
    ai_here_value: "You're on Estimate. Give me a plate number and I'll value it.",
    ai_here_book: "You're on Past sales. I can filter by plate, auction, year, live or electronic, and sort the results.",
    ai_here_available: "You're on Unsold. I can filter by kind, digit length, or an exact plate number.",
    ai_now_market: "You're on Market now. Ask me for a year, a month, a kind, or a different grouping.",
    ai_now_pattern: "You're on Auction strategy now. Tell me the kind, how many plates, the patterns, the date, and the target.",
    ai_now_value: "You're on Estimate now. Give me a plate number and I'll value it.",
    ai_now_book: "You're on Past sales now. I can filter by plate, auction, year, live or electronic, and sort the results.",
    ai_now_available: "You're on Unsold now. I can filter by kind, digit length, or an exact plate number.",
    ai_lang_switched: "I'll keep going in English.",
    ai_lang_prompt: "Before we start — English or Arabic?",
    ai_placeholder: "Tell me what to do…",
    ai_send: "Send",
    ai_thinking: "Thinking…",
    ai_think_1: "Reading what you said",
    ai_think_2: "Working out what you need",
    ai_think_3: "Checking what's available",
    ai_think_4: "Getting it ready",
    ai_executing: "Working in the app…",
    ai_done: "Done",
    ai_online: "Online",
    ai_offline_chip: "Offline",
    ai_failed: "Couldn't complete that.",
    ai_err_generic: "Couldn't complete that. Try again.",
    ai_err_lots: "Couldn't set the number of plates. Please choose between 8 and 80.",
    ai_err_split: "Couldn't set the kind split. Private, classic, and motorcycle must add up to the total.",
    ai_err_search: "Couldn't apply that search.",
    ai_search_n: "{n} matching plates.",
    ai_search_zero: "No matching plates in the file.",
    ai_offline: "Plate AI is offline. Ollama is not running. Manual mode still works.",
    ai_offline_hint: "Start Ollama, then open this panel again.",
    ai_unsupported: "That action is not available.",
    ai_not_found: "I could not find that in the file.",
    ai_exact_only: "Search is an exact plate number. 333 finds plate 333, not plates that contain 333.",
    ai_lot_range: "The list can hold 8 to 80 plates, not {n}.",
    ai_target_range: "Target sales must be 50,000 to 500,000,000 dirhams.",
    ai_lots_locked: "The plate count follows the kind split. Change private / classic / motorcycle instead.",
    ai_split_only_all: "A kind split is only used when the list is all kinds.",
    ai_need_kind: "Which kind — private, classic, motorcycle, or all?",
    ai_need_lots: "How many number plates would you like to sell?",
    ai_need_patterns: "Which patterns would you like?",
    ai_need_date: "What date should the auction target?",
    ai_need_target: "What are the target sales in dirhams?",
    ai_need_split: "How many private, then classic, then motorcycle? I'll add them up.",
    ai_confirm_title: "Does this look good, or do you want to change something?",
    ai_confirm_yes: "Yes",
    ai_confirm_no: "Change",
    ai_confirm_kind: "Kind: {value}",
    ai_confirm_lots: "Plates: {value}",
    ai_confirm_date: "Date: {value}",
    ai_confirm_target: "Target sales: {value}",
    ai_confirm_patterns: "Patterns: {value}",
    ai_confirm_split: "Split: {value}",
    ai_confirm_kind_label: "Kind",
    ai_confirm_lots_label: "Plates",
    ai_confirm_date_label: "Date",
    ai_confirm_target_label: "Target",
    ai_confirm_patterns_label: "Patterns",
    ai_confirm_split_label: "Split",
    ai_change_cmd: "I want to change something",
    ai_change_what: "What would you like to change — kind, how many plates, pattern, date, or target sales?",
    ai_change_pick_kind: "Kind",
    ai_change_pick_lots: "How many plates",
    ai_change_pick_pattern: "Pattern",
    ai_change_pick_date: "Date",
    ai_change_pick_target: "Target sales",
    ai_did_navigate: "{value}",
    ai_did_set_language: "Language",
    ai_did_set_kind: "{value}",
    ai_did_set_kind_mix: "{value}",
    ai_did_set_lots: "{value} plates",
    ai_did_set_patterns: "Patterns",
    ai_did_set_target: "{value}",
    ai_did_set_date: "{value}",
    ai_did_go_step: "Step {value}",
    ai_did_build: "List built",
    ai_did_export: "Exported",
    ai_did_unsold: "Unsold filtered",
    ai_did_sold: "Past sales filtered",
    ai_did_market: "Market updated",
    ai_did_estimate: "Estimate",
    ai_did_meta: "File read",
    ai_act_market: "Updating the market view…",
    ai_market_now: "Showing {view}.",
    ai_market_by: "by {value}",
    ai_market_money: "money",
    ai_market_count: "number of sales",
    ai_err_market_year: "That year isn't in the file. Pick one of the years on the chart.",
    ai_err_market_month: "Pick a year first, then a month.",
    ai_err_market_group: "That grouping isn't available for this kind.",
    ai_tips_label: "Try one of these",
    ai_tip_market_1: "Show me 2025",
    ai_tip_market_2: "Group the chart by category",
    ai_tip_market_3: "Show the number of sales instead of money",
    ai_tip_strategy_1: "I want to sell 30 private plates",
    ai_tip_strategy_2: "Target 60 million",
    ai_tip_strategy_3: "Build the list",
    ai_tip_estimate_1: "Estimate plate 500",
    ai_tip_estimate_2: "What is plate 7777 worth",
    ai_tip_estimate_3: "Estimate a classic plate 12",
    ai_tip_sold_1: "Show plate 500 sorted by highest price",
    ai_tip_sold_2: "Past sales in auction 69",
    ai_tip_sold_3: "Only electronic sales in 2025",
    ai_tip_unsold_1: "Show unsold 4 digit plates",
    ai_tip_unsold_2: "Find unsold plate 777",
    ai_tip_unsold_3: "How many unsold plates are there",
    ai_act_navigate: "Opening {value}…",
    ai_act_set_language: "Switching language…",
    ai_act_set_kind: "Selecting {value}…",
    ai_act_set_kind_mix: "Setting the kind split…",
    ai_act_set_lots: "Setting list size to {value}…",
    ai_act_set_patterns: "Selecting number styles…",
    ai_act_set_target: "Setting target sales to {value}…",
    ai_act_set_date: "Setting the date to {value}…",
    ai_act_go_step: "Showing step {value}…",
    ai_act_build: "Building the list…",
    ai_act_export: "Exporting the list…",
    ai_act_unsold: "Searching unsold plates…",
    ai_act_sold: "Searching past sales…",
    ai_act_estimate: "Opening Estimate…",
    ai_act_meta: "Reading the file…",
    ai_count_unsold: "Unsold matching: {n}",
    ai_count_sold: "Sales matching: {n}",
    ai_count_line: "{n} in the file",
  };

  const ar = {
    doc_title: "سعر اللوحة",
    lang: "اللغة",
    tab_estimate: "تقدير السعر",
    tab_unsold: "غير مباعة",
    tab_sales: "البيوع السابقة",
    tab_market: "السوق",
    tab_strategy: "استراتيجية المزاد",
    tab_pattern: "استراتيجية المزاد",
    lede_estimate:
      "أدخل رقم اللوحة. الأرقام المميّزة تُسعَّر من ملف المزاد المميّز. اللوحة الخماسية العادية تُسعَّر مثل اللوحات العامة، عادةً بضعة آلاف من الدراهم.",
    kind: "النوع",
    category: "الفئة",
    estimate: "قدّر السعر",
    plate: "اللوحة",
    plate_number: "رقم اللوحة",
    kind_private: "خصوصي",
    kind_classic: "كلاسيك",
    kind_motorcycle: "دراجة نارية",
    kind_all: "كل الأنواع",
    slip_head: "التقدير",
    slip_wait: "اكتب الرقم على اللوحة، ثم اضغط «قدّر السعر».",
    desk_1: "اللوحات المميّزة تُسعَّر من ملف المزاد المميّز.",
    desk_2: "اللوحة الخماسية العادية تُسعَّر مثل اللوحات العامة، عادةً بضعة آلاف من الدراهم.",
    desk_3: "يعطيك سعراً وسطاً ومدى من الأدنى إلى الأعلى، لا رقماً واحداً.",
    desk_4: "الملف يجمع البيع الحضوري (في القاعة) والبيع الإلكتروني.",
    desk_5: "للوحات النادرة (أحادية وثنائية، والدراجات)، خذ المدى لا السعر الوسط.",
    why: "لماذا هذا السعر",
    proof_exact_title: "هذه اللوحة في ملف المزاد",
    proof_exact_lead: "هذه اللوحة نفسها بيعت سابقاً. اضغط البطاقة لفتح إثبات المزاد.",
    file_cite: "المصدر: translated_files/Premium numbers sold at auction.xlsx",
    comps_title: "لوحات مشابهة بيعت في المزاد",
    unsold_title: "لوحات غير مباعة",
    all_lengths: "كل الأطوال",
    digit_1: "أحادي",
    digit_2: "ثنائي",
    digit_3: "ثلاثي",
    digit_4: "رباعي",
    digit_5: "خماسي",
    find_number: "ابحث عن رقم",
    col_plate: "اللوحة",
    col_category: "الفئة",
    col_digits: "الخانات",
    col_pattern: "النمط",
    col_typical: "البيع الوسط",
    col_price: "السعر المدفوع",
    col_date: "تاريخ البيع",
    col_auction_no: "رقم المزاد",
    col_via: "طريقة البيع",
    col_emirate: "الإمارة",
    unsold_hint:
      "ما زالت في ملفات المخزون، ولم تُبع في المزاد. البيع الوسط هو السعر الوسط لبيوع مميّزة بنفس الطول والفئة. اضغط الصف لتقدير كامل.",
    prev: "السابق",
    next: "التالي",
    sales_title: "البيوع السابقة",
    any: "الكل",
    auction: "المزاد",
    auction_year: "سنة المزاد",
    sold_via: "طريقة البيع",
    pattern: "النمط",
    sort: "الترتيب",
    sort_newest: "الأحدث",
    sort_price: "الأعلى سعراً",
    channel_live: "حضوري",
    channel_electronic: "إلكتروني",
    pat_repdigit: "كل الأرقام واحدة",
    pat_palindrome: "يُقرأ من الجهتين",
    pat_round: "رقم مستدير (ثلاثة أصفار فأكثر)",
    pat_paired: "أزواج رباعية",
    pat_sequence: "تسلسل",
    pat_any: "أي مميّز",
    pat_pal_lead: "يُقرأ من الجهتين",
    pat_rep_lead: "كل الأرقام واحدة",
    pat_round_lead: "أصفار في الآخر",
    pat_seq_lead: "صاعد أو هابط",
    pat_pair_lead: "1122 أو 1212 أو 1221",
    pat_any_lead: "بلا ميل إضافي",
    pat_aabb: "أزواج مثل 1122",
    pat_abab: "تبادل مثل 1212",
    pat_abba: "مرآة مثل 1221",
    pat_ascending: "تسلسل صاعد",
    pat_descending: "تسلسل هابط",
    pat_year: "يشبه سنة",
    pat_year_lead: "أربع خانات في مدى السنوات",
    pat_run: "تكرار متتالٍ",
    pat_run_lead: "ثلاثة أرقام واحدة فأكثر في صف",
    pat_786: "٧٨٦",
    pat_786_lead: "الثلاثة الميمونة",
    pat_other: "بلا نمط خاص",
    sales_hint: "اضغط الصف لتقدير السعر. الإلكتروني بيع عبر الإنترنت، والحضوري في القاعة.",
    market_title: "السوق",
    lede_market: "بيوع المزاد المميّز فقط. أسعار اللوحات العامة ليست في هذه الرسوم.",
    digits: "الخانات",
    money: "المبالغ",
    usage_sub_all: "كم بيع في كل شهر عبر كل السنوات. لا يُرحَّل شيء من شهر إلى آخر.",
    year: "السنة",
    month: "الشهر",
    all_years: "كل السنوات",
    all_months: "كل الأشهر",
    group_by: "التجميع",
    group_digits: "الخانات",
    group_category: "الفئة",
    group_channel: "حضوري / إلكتروني",
    group_pattern: "النمط",
    group_kind: "النوع",
    show: "العرض",
    show_aed: "درهم",
    show_n: "البيوع",
    auctions_month: "مزادات هذا الشهر",
    by_kind: "حسب النوع",
    kinds_lead: "حصة المبالغ. الرقم في الوسط مجموع الدراهم. اضغط القطعة لتصفية ذلك النوع.",
    live_vs_elec: "حضوري مقابل إلكتروني",
    channel_lead: "البيع الوسط في القاعة مقابل البيع عبر الإنترنت. اضغط الصف لتصفية البيانات.",
    digit_length: "طول الرقم",
    digits_lead: "البيع الوسط حسب الطول. اضغط الصف لتصفية البيانات.",
    patterns_add: "ماذا يضيف النمط",
    pattern_lead: "الزيادة المدفوعة فوق لوحات بنفس الطول بلا هذا النمط. اضغط الصف لتصفية البيانات.",
    close: "إغلاق",
    conf_high: "ثابت — بيوع مشابهة كافية للاعتماد عليها.",
    conf_medium: "مقبول — خذ المدى، لا الوسط وحده.",
    conf_low: "الدليل ضعيف — خذ المدى، لا السعر الوسط.",
    range_to: "{low} إلى {high}",
    forecast_up: "صاعدة",
    forecast_down: "هابطة",
    forecast_steady: "ثابتة",
    forecast_unclear: "بيوع غير كافية",
    forecast_pool_pattern: "لوحات {kind} من نمط {pattern} و{digits}",
    forecast_pool_family: "مجموعة أوسع من اللوحات المنمّطة {kind} ذات {digits} (هذه {pattern})",
    forecast_pool_sig: "لوحات {kind} ذات {digits} بقالب {signature}",
    forecast_pool_length: "لوحات {kind} ذات {digits} بلا نمط خاص",
    forecast_note_up:
      "{pool} بيعت أعلى بنسبة {pct}% في آخر {months} شهراً ({n_recent} بيوعاً، الوسط {recent}) مقارنة بالفترة نفسها قبلها ({n_prior} بيوعاً، الوسط {prior}).",
    forecast_note_down:
      "{pool} بيعت أقل بنسبة {pct}% في آخر {months} شهراً ({n_recent} بيوعاً، الوسط {recent}) مقارنة بالفترة نفسها قبلها ({n_prior} بيوعاً، الوسط {prior}).",
    forecast_note_up_cat:
      "في هذه الفئة، اللوحات المشابهة من نوع {kind} بهذا الطول بيعت أعلى بنسبة {pct}% في آخر {months} شهراً مقارنة بالفترة نفسها قبلها.",
    forecast_note_down_cat:
      "في هذه الفئة، اللوحات المشابهة من نوع {kind} بهذا الطول بيعت أقل بنسبة {pct}% في آخر {months} شهراً مقارنة بالفترة نفسها قبلها.",
    forecast_note_steady:
      "{pool} بيعت بمستوى مقارب في آخر {months} شهراً ({n_recent} بيوعاً، الوسط {recent}) مقارنة بالفترة نفسها قبلها ({n_prior} بيوعاً، الوسط {prior}).",
    forecast_note_unclear:
      "البيوع غير كافية لقراءة اتجاه {pool} ({n_recent} مقابل {n_prior} في آخر {months} شهراً وفي الفترة نفسها قبلها).",
    forecast_note_general:
      "اللوحات العامة ليست في ملف المزاد المميز، فلا مسار سعر يُقرأ.",
    trend_basis_family: "مجموعة أنماط أوسع · {counts}",
    trend_basis_sig: "قالب {signature} · {counts}",
    trend_basis_general: "لا مسار في ملف المزاد المميز",
    trend_counts: "{n_recent} مقابل {n_prior} بيوعاً",
    trend_counts_thin: "غير كافٍ ({n_recent} مقابل {n_prior})",
    err_value: "تعذّر تقدير هذه اللوحة",
    err_market: "تعذّر تحميل السوق.",
    err_auction: "تعذّر تحميل ذلك المزاد.",
    err_boot: "{msg}. درّب النموذج أولاً: python train_model.py",
    empty_sales: "لا بيوع تطابق هذا البحث. جرّب لوحة أخرى أو رقم مزاد آخر.",
    empty_unsold: "لا لوحات غير مباعة تطابق هذا البحث.",
    empty_chart: "البيوع غير كافية لهذه التصفية.",
    empty_window: "لا بيوع في هذه الفترة.",
    empty_month: "لم يُفتح مزاد في هذا الشهر.",
    no_sales: "لا بيوع",
    none: "لا يوجد",
    dash: "—",
    yes: "نعم",
    no: "لا",
    not_pal: "ليس من الجهتين",
    not_rep: "ليست أرقاماً واحدة",
    wd_mon: "الاثنين",
    wd_tue: "الثلاثاء",
    wd_wed: "الأربعاء",
    wd_thu: "الخميس",
    wd_fri: "الجمعة",
    wd_sat: "السبت",
    wd_sun: "الأحد",
    zero_0: "بلا صفر في الآخر",
    zero_1: "صفر واحد",
    zero_2: "صفران",
    zero_3: "ثلاثة أصفار فأكثر",
    mixed_digits: "أرقام مختلطة",
    not_786: "ليس ٧٨٦",
    not_year: "ليس سنة",
    uniq_1: "رقم واحد مختلف",
    uniq_2: "رقمان مختلفان",
    uniq_3: "ثلاثة أرقام مختلفة",
    uniq_4: "أربعة أرقام مختلفة",
    uniq_5: "خمسة أرقام مختلفة",
    run_0: "بلا تكرار متتالٍ",
    run_2: "تكرار اثنين",
    run_3: "تكرار ثلاثة",
    run_4: "تكرار أربعة",
    run_5: "تكرار خمسة",
    page_of: "{from} إلى {to} من {total}",
    sales_in_file: "{n} من بيوع {kind} في الملف{extra}",
    sales_none: "لا بيوع {kind} لهذه التصفية",
    unsold_in_file: "{n} لوحة {kind} ما زالت غير مباعة",
    unsold_none: "لا لوحات {kind} غير مباعة لهذه التصفية",
    extra_cat: "الفئة {n}",
    book_cite: "{n} بيعاً في Premium numbers sold at auction.xlsx، من {min} إلى {max}.",
    footer_count: "{unsold} غير مباعة · {sold} مباعة",
    holdout: "في بيوع ٢٠٢٦ التي أُخرجت من التدريب، الخطأ الوسط كان {err}.",
    kpi_sales: "البيوع المعروضة",
    clear_filters: "مسح التصفية",
    kpi_typical: "البيع الوسط",
    kpi_typical_sub: "السعر الوسط لتلك البيوع",
    kpi_last: "آخر بيع",
    kpi_unsold: "غير مباعة في المخزون",
    kpi_unsold_sub: "نفس النوع وعدد الخانات",
    n_digits: "خانة واحدة",
    n_digits_pl: "{n} خانات",
    eg: "مثل {list}",
    usage_title_month: "{month} {year}",
    usage_all_months: "كل شهر في السجل",
    usage_day_n: "عدد البيوع في كل يوم، مجمّعة حسب {group}.",
    usage_day_aed: "كم بيع في كل يوم، مجمّعاً حسب {group}.",
    usage_all_n: "عدد البيوع في كل شهر عبر كل السنوات، مجمّعة حسب {group}. اضغط شهراً لفتح أيامه.",
    usage_all_aed: "كم بيع في كل شهر عبر كل السنوات، مجمّعاً حسب {group}. اضغط شهراً لفتح أيامه.",
    usage_year_n: "عدد البيوع في كل شهر من {year}، مجمّعة حسب {group}. اضغط شهراً لفتح أيامه.",
    usage_year_aed: "كم بيع في كل شهر من {year}، مجمّعاً حسب {group}. اضغط شهراً لفتح أيامه.",
    usage_showing: " يُعرض {name} فقط.",
    timeline_lead: "مزادات فُتحت في {month} {year}. اضغط صفاً لأعلى البيوع.",
    n_auctions: "مزاد واحد",
    n_auctions_pl: "{n} مزادات",
    n_sales: "{n} بيعة",
    aed_total: "{money} مجموعاً",
    typical_money: "الوسط {money}",
    no_number: "بلا رقم",
    live_elec_split: "{live} حضوري / {elec} إلكتروني",
    loading_high: "جاري تحميل أعلى البيوع…",
    highest_night: "أعلى البيوع في تلك الليلة.",
    open_past: "افتح في البيوع السابقة",
    sold_kicker: "سعر البيع السابق",
    open_hint: "اضغط لفتح الإثبات",
    auction_proof: "إثبات المزاد",
    estimate_this: "قدّر هذه اللوحة",
    field_category: "الفئة",
    field_date: "تاريخ البيع",
    field_auction: "رقم المزاد",
    field_via: "طريقة البيع",
    field_emirate: "الإمارة",
    field_source: "ملف المصدر",
    workbook_sheet: "ورقة المصنف",
    why_this_sale: "لماذا هذا البيع",
    sheet_of: "ورقة {sheet}",
    source_xlsx: "Premium numbers sold at auction.xlsx",
    abu_dhabi: "أبوظبي",
    hist_auction: "مزاد رقم {n}",
    hist_auction_bare: "مزاد",
    hist_line: "{price} في {date} · {auc} · {via} · {sheet} · {source}",
    similar_unsold: "{n} لوحة غير مباعة بهذا الطول في هذه الفئة",
    category_n: "الفئة {n}",
    golden: "اليوبيل الذهبي",
    not_private: "ليس خصوصياً",
    other: "أخرى",
    million: "مليون",
    billion: "مليار",
    aed: "درهم",
    aed_million: "مليون درهم",
    aed_billion: "مليار درهم",
    money_aed: "{n} درهم",
    money_scale: "{n} {unit} درهم",
    sale_1: "بيعة واحدة",
    sale_n: "{n} بيعة",
    sold_n: "{n} مباعة",
    unsold_n: "{n} غير مباعة",
    typical_short: "الوسط {money}",
    chart_typical: "↑ البيع الوسط",
    chart_volume: "الحجم ←",
    starts_with: "يبدأ بـ {r} · {c} خانات",
    file_typical: "البيع الوسط للملف كله {money}",
    ring_top1: "أغلى ١٪",
    ring_top10: "أغلى ١٠٪",
    ring_million: "بيوع مليون درهم فأكثر",
    ring_private: "لوحات خصوصي",
    conc_note: "{top10}٪ · أعلى ١٪ {top1}٪",
    typical: "الوسط",
    average: "المتوسط",
    typical_by_year: "البيع الوسط حسب السنة",
    of_aed: "{n}٪ من الدراهم",
    head_sold_listed: "تقدير سعر السوق الحالي. هذه اللوحة ظهرت أيضاً في مزادات سابقة؛ سعر ذلك البيع ظاهر أدناه.",
    head_sold_recent: "هذه اللوحة نفسها بيعت. التقدير مبني على ذلك البيع، لا على لوحات مشابهة أغلى في الفئة نفسها.",
    head_sold_old: "هذه اللوحة بيعت من قبل. التقدير يبدأ من ذلك البيع، وليس شيئاً يُتجاهل.",
    head_not_transferable: "هذا الرقم في المخزون لكنه معلَّم غير قابل للنقل، فقد لا يُصدر.",
    head_available: "تقدير سعر السوق لهذه اللوحة.",
    head_not_listed:
      "تقدير سعر السوق. ليست في ملف المخزون غير المباع؛ الأرقام من خانة إلى أربع ما زالت مميّزة حسب أنظمة أبوظبي.",
    head_ordinary: "لوحة خماسية عادية، ليست رقماً مميّزاً. تُسعَّر مثل المزاد العام الحضوري، وعادةً تبقى في حدود آلاف قليلة.",
    head_not_premium: "هذا ليس رقم مزاد مميّز. يُسعَّر مثل لوحة خماسية عامة حضورية، عادةً بضعة آلاف دراهم.",
    caveat_mix: "الملف يجمع البيع الحضوري (في القاعة) والبيع الإلكتروني.",
    caveat_rare: "البيوع المشابهة لهذا النوع قليلة. خذ المدى، لا السعر الوسط.",
    caveat_ordinary: "اللوحات العادية ليست في الملف المميّز. المدى قاعدة بالآلاف، لا بيعاً لهذا الرقم.",
    reason_d1: "رقم أحادي",
    reason_d2: "رقم ثنائي",
    reason_d3: "رقم ثلاثي",
    reason_d4: "رقم رباعي",
    reason_d5: "رقم خماسي",
    reason_classic: "لوحة كلاسيك حمراء",
    reason_mc: "دراجة نارية",
    reason_own: "بيع هذه اللوحة نفسها هو الدليل الأساس",
    reason_not_stock: "ليست في قائمة المخزون المميّز",
    reason_general: "لوحة مزاد عام، ليست بيعاً مميّزاً",
    reason_repdigit: "كل الأرقام واحدة",
    reason_same_several: "الرقم نفسه يتكرر عدة مرات",
    reason_round: "رقم مستدير (أصفار كثيرة في الآخر)",
    reason_two_zeros: "ينتهي بصفرين",
    reason_pal: "يُقرأ طرداً وعكساً سواء",
    reason_aabb: "نمط أزواج مثل ١١٢٢",
    reason_abab: "تبادل زوجي مثل ١٢١٢",
    reason_abba: "زوج مرآة مثل ١٢٢١",
    reason_asc: "تسلسل صاعد",
    reason_desc: "تسلسل نازل",
    reason_year: "يشبه سنة",
    reason_786: "٧٨٦",
    reason_mod: "فئة متوسطة (١١ إلى ٢٠)",
    reason_std: "فئة عادية (٢١ إلى ٥٠)",
    reason_elite: "فئة نادرة (١ إلى ١٠): قِدم وندرة",
    reason_c1_short: "علاوة الفئة ١: غالباً ضعفين إلى أربعة أضعاف الرقم نفسه في الفئة ٢٠ فأعلى",
    reason_c1_long: "الفئة ١ ما زالت تحمل علاوة، أصغر منها على الأحادية إلى الثلاثية",
    reason_c50: "الفئة ٥٠ سلسلة تذكارية شائعة",
    reason_beat_c1: "أرقام الفئة تطابق اللوحة، فقد تتفوّق هذه السلسلة على الفئة ١",
    reason_5d_little: "على لوحة خماسية، الفئة لا تحرّك السعر إلا قليلاً",
    reason_official: "النمط الرسمي {grade}",
    reason_is_cat: "الرقم هو الفئة ({n})",
    reason_mirrors: "الرقم يعكس الفئة {n}",
    reason_repeat: "الفئة {n} مكررة في الرقم",
    reason_fold: "الرقم يطوي الفئة {n} في زوج مرآة",
    reason_around: "الرقم مبني حول الفئة {n}",
    reason_lines: "الرقم يتطابق مع الفئة {n}",
    reason_run: "{n} أرقام متماثلة متتالية",
    reason_is_cat2: "الرقم هو الفئة {n}",
    reason_zeros_cat: "الرقم هو الفئة {n} مع أصفار في الآخر",
    reason_starts_cat: "يبدأ بالفئة {n}",
    reason_ends_cat: "ينتهي بالفئة {n}",
    reason_opens_twice: "يفتح بالفئة {n} مرتين",
    reason_cat_in: "الفئة {n} تظهر في الرقم",
    blend_few: "البيوع المقارنة قليلة، لذلك المدى واسع.",
    blend_weighted: "مُرجَّح نحو {n} بيوع مشابهة حديثة.",
    blend_mid: "منتصف بين النموذج و{n} بيوع مقارنة.",
    blend_shift: "مُزاح نحو {n} بيوع مقارنة.",
    blend_only: "فقط {n} بيوع قريبة، لذلك يعتمد أكثر على النموذج.",
    blend_own: "مبني على بيع هذه اللوحة نفسها بـ {price} في {date}. اللوحات الأخرى سياق، لا سبب لتجاهل ذلك البيع.",
    blend_1d: "بيوع الأحادية نادرة جداً للمقارنة. الرقم يتبع نطاق الفئة من أساس فئة وسط.",
    blend_band: "نطاق الفئة: {tier} (١–١٠ نادرة، ١١–٢٠ متوسطة، ٢١–٥٠ عادية). اللوحات الأقصر تتحرّك مع الفئة أكثر بكثير من الخماسية.",
    blend_ordinary:
      "هذا الرقم ليس لوحة مميّزة. يُسعَّر مثل مزاد خماسي عام. الفئة لا تحرّك ذلك إلا قليلاً ما لم تظهر أرقام الفئة في الرقم.",
    tier_elite: "نادرة",
    tier_moderate: "متوسطة",
    tier_standard: "عادية",
    tier_na: "غير منطبق",
    proof_word: "الدليل",
    proof_sale: "{plate} {cat} بيعت بـ {price} في {date}",
    proof_sale_auc: "{plate} {cat} بيعت بـ {price} في {date} (مزاد رقم {n})",
    match_same_num: "نفس الرقم في فئة أخرى",
    match_echo: "نفس الفئة + صدى الفئة",
    match_pattern: "نفس النمط {sig}",
    match_cat_pattern: "نفس الفئة + النمط {sig}",
    match_pal: "نفس الفئة + قراءة من الجهتين",
    match_rep_cat: "نفس الفئة + نفس التكرار",
    match_rep: "نفس التكرار",
    match_len: "نفس عدد الخانات",
    match_similar: "لوحة مشابهة",
    col_why: "السبب",
    col_kind: "النوع",
    col_mid: "القيمة التقديرية",
    col_trend: "الاتجاه",
    strategy_title: "استراتيجية المزاد",
    strategy_lede: "صفحة واحدة في كل مرة. التالي للمتابعة. رجوع للعودة.",
    strategy_kind: "النوع",
    strategy_kind_lead: "ما يدخل المزاد.",
    strategy_kind_all_lead: "كل الأنواع معاً",
    strategy_kind_private_lead: "لوحات خصوصي بيضاء",
    strategy_kind_classic_lead: "لوحات كلاسيك حمراء",
    strategy_kind_motorcycle_lead: "لوحات دراجة نارية",
    strategy_date: "تاريخ المزاد",
    strategy_when: "متى",
    strategy_when_lead: "يوم المزاد.",
    strategy_pick_date: "اختر يوماً",
    strategy_year_prev: "السنة السابقة",
    strategy_year_next: "السنة التالية",
    strategy_month: "الشهر",
    strategy_target: "المبيعات المستهدفة",
    strategy_target_lead: "كم تحتاج من البيع.",
    strategy_target_placeholder: "المبلغ",
    strategy_lots: "حجم القائمة",
    strategy_lots_title: "كم لوحة في القائمة",
    strategy_lots_lead: "يملأ النظام ورقة المزاد بهذا العدد. ثمان لوحات قائمة قصيرة؛ ثمانون قائمة كاملة.",
    strategy_lots_range: "من ٨ إلى ٨٠ لوحة",
    strategy_lots_less: "لوحات أقل",
    strategy_lots_more: "لوحات أكثر",
    strategy_prefer: "النمط",
    strategy_preview: "معاينة القائمة",
    strategy_nudge_kind: "اختر نوعاً وتفتح البطاقة التالية.",
    strategy_nudge_when: "اختر اليوم، ثم المبلغ.",
    strategy_split: "التوزيع",
    strategy_split_hint: "فارغ = توزيع تلقائي. الأعداد المعبأة تحدد عدد اللوحات.",
    strategy_split_sum: "يجب أن يجمع التوزيع {n} لوحة.",
    strategy_need_kind: "اختر النوع أولاً.",
    strategy_need_month: "اختر يوم المزاد.",
    strategy_need_target: "أدخل المبلغ المطلوب من البيع.",
    strategy_target_low: "المستهدف يجب ألا يقل عن {min}.",
    strategy_target_high: "المستهدف لا يزيد على {max}.",
    strategy_next: "التالي",
    strategy_back: "رجوع",
    strategy_go: "كوّن القائمة",
    strategy_go_wait: "جاري التكوين…",
    strategy_build_kicker: "تكوين القائمة",
    strategy_build_step: "الخطوة {n} من {of}",
    strategy_build_nowtag: "الآن",
    strategy_build_wait: "قد يستغرق دقيقة أو دقيقتين. تُفتح القائمة عندما تجهز.",
    strategy_build_stock: "فتح مخزون غير المباع",
    strategy_build_stock_n: "فتح مخزون غير المباع ({n} لوحة)",
    strategy_build_score: "تقييم الأنماط التي اخترتها",
    strategy_build_short: "الإبقاء على {n} مرشحاً",
    strategy_build_hold: "الإبقاء على المرشحين",
    strategy_build_mix: "مطابقة خليط هذا الشهر في الملف",
    strategy_build_price: "تسعير المرشحين",
    strategy_build_price_n: "تسعير المرشحين ({done} من {of})",
    strategy_build_price_plate: "تسعير {plate} ({done} من {of})",
    strategy_build_pack: "تعبئة القائمة حتى الهدف",
    strategy_build_pack_n: "عُبئت {n} لوحات",
    strategy_build_trend: "قراءة مسار البيع الأخير",
    strategy_build_trend_n: "قراءة مسار البيع الأخير ({done} من {of})",
    strategy_build_trend_plate: "قراءة {plate} ({done} من {of})",
    strategy_again: "قائمة أخرى",
    strategy_change: "تغيير",
    strategy_recap: "{kind} · {month} {year} · {target} · {n} لوحة",
    strategy_export: "تصدير",
    csv_yes: "نعم",
    csv_no: "لا",
    csv_lot: "رقم",
    csv_share: "النصيب %",
    csv_premium: "مميز",
    csv_pat_palindrome: "طردي عكسي",
    csv_pat_repdigit: "متماثل",
    csv_pat_round: "دائري",
    csv_pat_sequence: "تسلسل",
    csv_pat_paired: "أزواج",
    csv_pat_year: "سنة",
    csv_pat_run: "تكرار",
    csv_sheet_lots: "اللوحات",
    csv_sheet_brief: "الملخص",
    csv_none: "لا شيء",
    csv_report: "استراتيجية المزاد",
    csv_lots_n: "عدد اللوحات",
    csv_target_aed: "المستهدف (درهم)",
    csv_list_est: "القيمة التقديرية للقائمة (درهم)",
    csv_vs: "مقابل المستهدف",
    csv_below: "أقل من المستهدف",
    csv_on: "على المستهدف",
    csv_above: "أعلى من المستهدف",
    csv_requested: "الأنماط المطلوبة",
    csv_change: "التغير %",
    csv_basis: "أساس الاتجاه",
    csv_digits: "الخانات",
    strategy_export_empty: "كوّن القائمة أولاً، ثم صدّر.",
    strategy_export_fail: "تعذر حفظ ملف CSV.",
    strategy_empty: "اختر النوع واليوم والمبلغ، ثم كوّن القائمة.",
    strategy_hint: "في {month} بالملف: {n} بيعة، البيع الوسط {money}",
    strategy_hint_thin: "شهر {month} فيه بيوع قليلة في الملف ({n} بيعة). التوزيع مأخوذ من كل الملف.",
    strategy_tally: "{n} لوحة · القيمة التقديرية {mid} · المستهدف {target}",
    strategy_short:
      "القيمة التقديرية لهذه القائمة {mid}، أقل من المستهدف {target}. زد عدد اللوحات، أو هذا الحجم لا يغطي هذا المبلغ.",
    strategy_over: "القيمة التقديرية لهذه القائمة {mid}، أعلى من المستهدف {target}.",
    strategy_honest:
      "القيمة التقديرية هي سعر التقدير. اللوحات الخماسية العادية تستخدم سعر المزاد العام، عادة بضعة آلاف. ليست سعر بيع وليست مزايدة.",
    strategy_bad_input: "راجع اليوم والمبلغ وعدد اللوحات.",
    strategy_build_unreachable: "منشئ القائمة لم يستجب. افتح التطبيق على http://127.0.0.1:8766/ ثم أعد تكوين القائمة.",
    pattern_title: "استراتيجية المزاد",
    pattern_lede: "صفحة واحدة في كل مرة. التالي للمتابعة. رجوع للعودة.",
    pattern_step1: "أي أرقام",
    pattern_step1_lead:
      "اختياري. يُقرأ من الجهتين، كل الأرقام واحدة، رقم مستدير، تسلسل، أزواج رباعية، يشبه سنة، تكرار متتالٍ، أو أي مميّز. التالي للتخطي.",
    pattern_step3: "النوع والعدد",
    pattern_step3_lead: "من يدخل البيع، وكم لوحة.",
    pattern_nudge: "اختياري. اختر نمطاً، أو التالي للتخطي.",
    pattern_nudge_sale: "حدد المبلغ، ثم اليوم.",
    pattern_need: "اختر نمط الرقم أولاً.",
    theme: "المظهر",
    theme_light: "فاتح",
    theme_dark: "داكن",
    theme_night: "داكن",
    theme_paper: "فاتح",
    dash_kicker: "أرقام أبوظبي المميّزة",
    dash_search: "قدّر لوحة",
    dash_search_lead: "يفتح تقدير السعر. هذا ليس عرضاً.",
    dash_top: "أعلى البيوع",
    dash_top_lead: "من ملف المزاد المميّز، بنفس التصفية الحالية. اضغط صفاً لتقديره.",
    dash_yoy: "نفس الأشهر في {year} مقابل {vs}، حتى {month}",
    kpi_total: "إجمالي البيوع",
    kpi_record: "أعلى بيع",
    kpi_auctions: "المزادات",
    kpi_auctions_sub: "ليالي المزاد المعروضة",
    kind_private_lo: "خصوصي",
    kind_classic_lo: "كلاسيك",
    kind_motorcycle_lo: "دراجة نارية",
    ai_title: "Plate AI",
    ai_name: "Plate AI",
    ai_role: "مساعد",
    ai_open: "فتح Plate AI",
    ai_close: "إغلاق",
    ai_ack_done: "تم.",
    ai_hello: "مرحبًا، أنا Plate AI.",
    ai_greeting: "قل لي ما تريد، وأنا أعبّئ النماذج وأتنقل في الموقع بدلًا عنك.",
    ai_here_market: "أنت في السوق. اطلب سنة أو شهرًا أو نوعًا أو تجميعًا مختلفًا.",
    ai_here_pattern: "أنت في استراتيجية المزاد. قل لي النوع وعدد اللوحات والأنماط والتاريخ والمستهدف، وأعبّئها معك.",
    ai_here_value: "أنت في التقدير. أعطني رقم لوحة وأقدّر قيمتها.",
    ai_here_book: "أنت في البيوع السابقة. أستطيع التصفية بالرقم أو المزاد أو السنة أو حضوري/إلكتروني، وترتيب النتائج.",
    ai_here_available: "أنت في غير المباعة. أستطيع التصفية بالنوع أو عدد الخانات أو رقم لوحة محدد.",
    ai_now_market: "أنت في السوق الآن. اطلب سنة أو شهرًا أو نوعًا أو تجميعًا مختلفًا.",
    ai_now_pattern: "أنت في استراتيجية المزاد الآن. قل لي النوع وعدد اللوحات والأنماط والتاريخ والمستهدف.",
    ai_now_value: "أنت في التقدير الآن. أعطني رقم لوحة وأقدّر قيمتها.",
    ai_now_book: "أنت في البيوع السابقة الآن. أستطيع التصفية بالرقم أو المزاد أو السنة أو حضوري/إلكتروني، وترتيب النتائج.",
    ai_now_available: "أنت في غير المباعة الآن. أستطيع التصفية بالنوع أو عدد الخانات أو رقم لوحة محدد.",
    ai_lang_switched: "سأكمل بالعربي.",
    ai_lang_prompt: "قبل أن نبدأ — إنجليزي أم عربي؟",
    ai_placeholder: "قل ماذا تريد…",
    ai_send: "إرسال",
    ai_thinking: "جارٍ التفكير…",
    ai_think_1: "أقرأ ما كتبته",
    ai_think_2: "أفهم ما تحتاجه",
    ai_think_3: "أراجع المتاح",
    ai_think_4: "أجهّز الأمر",
    ai_executing: "جارٍ العمل في التطبيق…",
    ai_done: "تم",
    ai_online: "متصل",
    ai_offline_chip: "غير متصل",
    ai_failed: "تعذّر إكمال ذلك.",
    ai_err_generic: "تعذّر إكمال ذلك. حاول مرة أخرى.",
    ai_err_lots: "تعذّر ضبط عدد اللوحات. اختر بين ٨ و٨٠.",
    ai_err_split: "تعذّر ضبط توزيع الأنواع. الخصوصي والكلاسيك والدراجة يجب أن يجمعوا إلى الإجمالي.",
    ai_err_search: "تعذّر تطبيق هذا البحث.",
    ai_search_n: "{n} لوحة مطابقة.",
    ai_search_zero: "لا توجد لوحات مطابقة في الملف.",
    ai_offline: "Plate AI غير متصل. Ollama لا يعمل. الوضع اليدوي ما زال متاحاً.",
    ai_offline_hint: "شغّل Ollama ثم افتح هذه اللوحة مجدداً.",
    ai_unsupported: "هذا الإجراء غير متاح.",
    ai_not_found: "لم أجد ذلك في الملف.",
    ai_exact_only: "البحث رقم لوحة مطابق بالكامل. ٣٣٣ يجد اللوحة ٣٣٣، لا اللوحات التي تحتوي ٣٣٣.",
    ai_lot_range: "القائمة تتسع من ٨ إلى ٨٠ لوحة، ليس {n}.",
    ai_target_range: "المبيعات المستهدفة من ٥٠٬٠٠٠ إلى ٥٠٠٬٠٠٠٬٠٠٠ درهم.",
    ai_lots_locked: "عدد اللوحات يتبع توزيع الأنواع. غيّر الخصوصي / الكلاسيك / الدراجة بدلاً من ذلك.",
    ai_split_only_all: "توزيع الأنواع يُستخدم فقط عندما تكون القائمة لكل الأنواع.",
    ai_need_kind: "أي نوع — خصوصي، كلاسيك، دراجة نارية، أم الكل؟",
    ai_need_lots: "كم لوحة تريد أن تبيع؟",
    ai_need_patterns: "أي أنماط تريد؟",
    ai_need_date: "ما تاريخ المزاد المستهدف؟",
    ai_need_target: "كم المبيعات المستهدفة بالدراهم؟",
    ai_need_split: "كم خصوصي، ثم كلاسيك، ثم دراجة؟ أجمعها لك.",
    ai_confirm_title: "هل هذا مناسب، أم تريد تعديل شيء؟",
    ai_confirm_yes: "نعم",
    ai_confirm_no: "تعديل",
    ai_confirm_kind: "النوع: {value}",
    ai_confirm_lots: "اللوحات: {value}",
    ai_confirm_date: "التاريخ: {value}",
    ai_confirm_target: "المبيعات المستهدفة: {value}",
    ai_confirm_patterns: "الأنماط: {value}",
    ai_confirm_split: "التوزيع: {value}",
    ai_confirm_kind_label: "النوع",
    ai_confirm_lots_label: "اللوحات",
    ai_confirm_date_label: "التاريخ",
    ai_confirm_target_label: "المستهدف",
    ai_confirm_patterns_label: "الأنماط",
    ai_confirm_split_label: "التوزيع",
    ai_change_cmd: "أريد تعديل شيء",
    ai_change_what: "ماذا تريد أن تعدّل — النوع، عدد اللوحات، الأنماط، التاريخ، أم المبيعات المستهدفة؟",
    ai_change_pick_kind: "النوع",
    ai_change_pick_lots: "عدد اللوحات",
    ai_change_pick_pattern: "الأنماط",
    ai_change_pick_date: "التاريخ",
    ai_change_pick_target: "المبيعات المستهدفة",
    ai_did_navigate: "{value}",
    ai_did_set_language: "اللغة",
    ai_did_set_kind: "{value}",
    ai_did_set_kind_mix: "{value}",
    ai_did_set_lots: "{value} لوحة",
    ai_did_set_patterns: "الأنماط",
    ai_did_set_target: "{value}",
    ai_did_set_date: "{value}",
    ai_did_go_step: "الخطوة {value}",
    ai_did_build: "تم تكوين القائمة",
    ai_did_export: "تم التصدير",
    ai_did_unsold: "تمت تصفية غير المباعة",
    ai_did_sold: "تمت تصفية البيوع",
    ai_did_market: "تم تحديث السوق",
    ai_did_estimate: "التقدير",
    ai_did_meta: "قراءة الملف",
    ai_act_market: "جارٍ تحديث عرض السوق…",
    ai_market_now: "المعروض: {view}.",
    ai_market_by: "حسب {value}",
    ai_market_money: "المال",
    ai_market_count: "عدد البيوع",
    ai_err_market_year: "هذه السنة ليست في الملف. اختر سنة من الرسم.",
    ai_err_market_month: "اختر السنة أولاً ثم الشهر.",
    ai_err_market_group: "هذا التجميع غير متاح لهذا النوع.",
    ai_tips_label: "جرّب واحدة من هذه",
    ai_tip_market_1: "اعرض 2025",
    ai_tip_market_2: "اجمع الرسم حسب الفئة",
    ai_tip_market_3: "اعرض عدد البيوع بدل المال",
    ai_tip_strategy_1: "أريد بيع 30 لوحة خصوصي",
    ai_tip_strategy_2: "المستهدف 60 مليون",
    ai_tip_strategy_3: "كوّن القائمة",
    ai_tip_estimate_1: "قدّر اللوحة 500",
    ai_tip_estimate_2: "كم تساوي اللوحة 7777",
    ai_tip_estimate_3: "قدّر لوحة كلاسيك 12",
    ai_tip_sold_1: "اعرض اللوحة 500 مرتبة من الأغلى",
    ai_tip_sold_2: "البيوع في مزاد 69",
    ai_tip_sold_3: "البيوع الإلكترونية في 2025 فقط",
    ai_tip_unsold_1: "اعرض غير المباعة رباعية الخانات",
    ai_tip_unsold_2: "ابحث عن اللوحة 777 في غير المباعة",
    ai_tip_unsold_3: "كم عدد اللوحات غير المباعة",
    ai_act_navigate: "فتح {value}…",
    ai_act_set_language: "تغيير اللغة…",
    ai_act_set_kind: "اختيار {value}…",
    ai_act_set_kind_mix: "ضبط توزيع الأنواع…",
    ai_act_set_lots: "ضبط حجم القائمة إلى {value}…",
    ai_act_set_patterns: "اختيار أنماط الأرقام…",
    ai_act_set_target: "ضبط المبيعات المستهدفة إلى {value}…",
    ai_act_set_date: "ضبط التاريخ إلى {value}…",
    ai_act_go_step: "عرض الخطوة {value}…",
    ai_act_build: "تكوين القائمة…",
    ai_act_export: "تصدير القائمة…",
    ai_act_unsold: "البحث في غير المباعة…",
    ai_act_sold: "البحث في البيوع السابقة…",
    ai_act_estimate: "فتح التقدير…",
    ai_act_meta: "قراءة الملف…",
    ai_count_unsold: "غير المباعة المطابقة: {n}",
    ai_count_sold: "البيوع المطابقة: {n}",
    ai_count_line: "{n} في الملف",
  };

  const dict = { en, ar };

  const EXACT = {
    Private: "kind_private",
    Classic: "kind_classic",
    Motorcycle: "kind_motorcycle",
    Live: "channel_live",
    Electronic: "channel_electronic",
    "All same digits": "pat_repdigit",
    Palindrome: "pat_palindrome",
    "Round (3+ zeros)": "pat_round",
    "Paired 4-digit": "pat_paired",
    786: "pat_786",
    "No special pattern": "pat_other",
    "Golden Jubilee": "golden",
    "Not private": "not_private",
    Other: "other",
    Typical: "typical",
    Average: "average",
    "Abu Dhabi": "abu_dhabi",
    "Premium numbers sold at auction.xlsx": "source_xlsx",
    Motorcycles: "kind_motorcycle",
    Mon: "wd_mon",
    Tue: "wd_tue",
    Wed: "wd_wed",
    Thu: "wd_thu",
    Fri: "wd_fri",
    Sat: "wd_sat",
    Sun: "wd_sun",
    Palindrome: "pat_palindrome",
    "Not palindrome": "not_pal",
    "Not a palindrome": "not_pal",
    "All same": "pat_repdigit",
    "Not all same": "not_rep",
    Yes: "yes",
    No: "no",
    "No trailing zero": "zero_0",
    "One zero": "zero_1",
    "Two zeros": "zero_2",
    "Three or more": "zero_3",
    "Mixed digits": "mixed_digits",
    "Not 786": "not_786",
    "Not a year": "not_year",
    "Looks like a year": "st_looks_year",
    "1 unique digit": "uniq_1",
    "2 unique": "uniq_2",
    "3 unique": "uniq_3",
    "4 unique": "uniq_4",
    "5 unique": "uniq_5",
    "No run": "run_0",
    "Run of 2": "run_2",
    "Run of 3": "run_3",
    "Run of 4": "run_4",
    "Run of 5": "run_5",
  };

  function format(str, vars) {
    if (!vars) return str;
    return String(str).replace(/\{(\w+)\}/g, (_, k) => (vars[k] == null ? "" : String(vars[k])));
  }

  function t(key, vars) {
    const table = dict[lang] || en;
    const raw = table[key] != null ? table[key] : en[key] != null ? en[key] : key;
    return format(raw, vars);
  }

  function isAr() {
    return lang === "ar";
  }

  function kind(id) {
    if (id === "all") return t("kind_all");
    if (id === "private") return t("kind_private");
    if (id === "classic") return t("kind_classic");
    if (id === "motorcycle") return t("kind_motorcycle");
    return id || "";
  }

  function kindLo(id) {
    if (id === "private") return t("kind_private_lo");
    if (id === "classic") return t("kind_classic_lo");
    if (id === "motorcycle") return t("kind_motorcycle_lo");
    return kind(id).toLowerCase();
  }

  function pattern(id) {
    return (
      {
        repdigit: t("pat_repdigit"),
        palindrome: t("pat_palindrome"),
        round: t("pat_round"),
        paired: t("pat_paired"),
        sequence: t("pat_sequence"),
        any: t("pat_any"),
        aabb: t("pat_aabb"),
        abab: t("pat_abab"),
        abba: t("pat_abba"),
        ascending: t("pat_ascending"),
        descending: t("pat_descending"),
        year: t("pat_year"),
        run: t("pat_run"),
        786: t("pat_786"),
        none: t("pat_other"),
        other: t("pat_other"),
      }[id] || id || ""
    );
  }

  function channel(id) {
    if (id === "live") return t("channel_live");
    if (id === "electronic") return t("channel_electronic");
    return id || "";
  }

  function categoryTitle(id, fallback) {
    const n = Number(id);
    if (n === 0) return t("kind_classic");
    if (n === 50 && fallback && /jubilee/i.test(String(fallback))) return t("golden");
    if (Number.isFinite(n) && n > 0) return t("category_n", { n });
    if (fallback) return tx(fallback);
    return "";
  }

  function digitsLabel(n) {
    const v = Number(n);
    if (!isAr()) return v === 1 ? t("n_digits", { n: v }) : t("n_digits_pl", { n: v });
    if (v === 1) return "خانة واحدة";
    if (v === 2) return "خانتان";
    if (v >= 3 && v <= 10) return `${v} خانات`;
    return `${v} خانة`;
  }

  function monthName(i) {
    const idx = Number(i) - 1;
    if (idx < 0 || idx > 11) return String(i);
    return isAr() ? MONTH_AR[idx] : MONTH_EN[idx];
  }

  function locMonthLabel(s) {
    const raw = String(s || "");
    const m = raw.match(/^([A-Za-z]{3})(?:[ \-](\d{1,4}))?$/);
    if (!m) return raw;
    const idx = MONTH_EN.findIndex((x) => x.toLowerCase() === m[1].toLowerCase());
    if (idx < 0) return raw;
    const name = monthName(idx + 1);
    return m[2] ? `${name} ${m[2]}` : name;
  }

  function saleCount(n) {
    const v = Number(n) || 0;
    const num = v.toLocaleString("en-AE");
    if (!isAr()) return v === 1 ? t("sale_1") : t("sale_n", { n: num });
    if (v === 0) return t("no_sales");
    if (v === 1) return "بيعة واحدة";
    if (v === 2) return "بيعتان";
    if (v >= 3 && v <= 10) return `${num} بيوعات`;
    return `${num} بيعة`;
  }

  function auctionCount(n) {
    const v = Number(n) || 0;
    const num = String(v);
    if (!isAr()) return v === 1 ? t("n_auctions", { n: num }) : t("n_auctions_pl", { n: num });
    if (v === 0) return "لا مزادات";
    if (v === 1) return "مزاد واحد";
    if (v === 2) return "مزادان";
    if (v >= 3 && v <= 10) return `${num} مزادات`;
    return `${num} مزاداً`;
  }

  function moneyUnit(word) {
    if (word === "billion") return t("billion");
    if (word === "million") return t("million");
    return word || "";
  }

  function tx(s) {
    if (s == null || s === "") return s;
    const str = String(s);
    if (!isAr() && EXACT[str]) return t(EXACT[str]);
    if (EXACT[str]) return t(EXACT[str]);
    if (!isAr()) return str;

    if (str === "Classic") return t("kind_classic");
    if (str === "Motorcycle" || str === "Motorcycles") return t("kind_motorcycle");

    let m = str.match(/^Cat(?:egory)? (\d+)$/);
    if (m) return t("category_n", { n: m[1] });
    m = str.match(/^(\d+) digit$/);
    if (m) return digitsLabel(m[1]);
    m = str.match(/^(\d+) digits$/);
    if (m) return digitsLabel(m[1]);

    const phrases = {
      "The file mixes live (in the room) and online sales.": "caveat_mix",
      "Few similar sales for this kind of plate. Trust the range, not the mid price.": "caveat_rare",
      "Ordinary plates are not in the premium file. The band is a thousands rule, not a sale of this number.":
        "caveat_ordinary",
      "Single digit": "reason_d1",
      "Two digits": "reason_d2",
      "Three digits": "reason_d3",
      "Four digits": "reason_d4",
      "Five digits": "reason_d5",
      "Classic red plate": "reason_classic",
      Motorcycle: "reason_mc",
      "This plate's own past sale is the main proof": "reason_own",
      "Not in the distinctive stock list": "reason_not_stock",
      "General auction lot, not a premium sale": "reason_general",
      "Every digit is the same": "reason_repdigit",
      "The same digit appears several times": "reason_same_several",
      "Round number (lots of trailing zeros)": "reason_round",
      "Ends with two zeros": "reason_two_zeros",
      "Reads the same forwards and backwards": "reason_pal",
      "Paired pattern like 1122": "reason_aabb",
      "Alternating pair like 1212": "reason_abab",
      "Mirror pair like 1221": "reason_abba",
      "Rising sequence": "reason_asc",
      "Falling sequence": "reason_desc",
      "Looks like a year": "reason_year",
      786: "reason_786",
      "Moderate category (11 to 20)": "reason_mod",
      "Standard category (21 to 50)": "reason_std",
      "Elite category (1 to 10): pedigree and scarcity": "reason_elite",
      "Category 1 premium: often 2x to 4x the same number in category 20 or higher": "reason_c1_short",
      "Category 1 still carries a premium, smaller than on 1 to 3 digit plates": "reason_c1_long",
      "Category 50 is a common commemorative series": "reason_c50",
      "Category digits match the plate, so this series can outprice Category 1": "reason_beat_c1",
      "On a 5-digit plate, category only shifts the price a little": "reason_5d_little",
      "Few comparable sales, so the range is wide.": "blend_few",
      "One-digit sales are too scarce to use as comps. The figure follows the category band from a mid-series baseline.":
        "blend_1d",
      "This number is not a distinctive premium lot. Priced like a general 5-digit auction. Category only shifts that by a little unless the category digits show up in the number.":
        "blend_ordinary",
      "same number in another category": "match_same_num",
      "same category + category echo": "match_echo",
      "same category + palindrome": "match_pal",
      "same category + same repetition": "match_rep_cat",
      "same repetition": "match_rep",
      "same digit length": "match_len",
      "similar plate": "match_similar",
    };
    if (phrases[str]) return t(phrases[str]);

    m = str.match(/^Official pattern (.+)$/);
    if (m) return t("reason_official", { grade: m[1] });
    m = str.match(/^The number is the category \((\d+)\)$/);
    if (m) return t("reason_is_cat", { n: m[1] });
    m = str.match(/^The number mirrors category (\d+)$/);
    if (m) return t("reason_mirrors", { n: m[1] });
    m = str.match(/^The category (\d+) is repeated in the number$/);
    if (m) return t("reason_repeat", { n: m[1] });
    m = str.match(/^The number folds category (\d+) into a mirror pair$/);
    if (m) return t("reason_fold", { n: m[1] });
    m = str.match(/^The number is built around category (\d+)$/);
    if (m) return t("reason_around", { n: m[1] });
    m = str.match(/^The number lines up with category (\d+)$/);
    if (m) return t("reason_lines", { n: m[1] });
    m = str.match(/^(\d+) identical digits in a row$/);
    if (m) return t("reason_run", { n: m[1] });
    m = str.match(/^The number is category (\d+)$/);
    if (m) return t("reason_is_cat2", { n: m[1] });
    m = str.match(/^The number is category (\d+) with trailing zeros$/);
    if (m) return t("reason_zeros_cat", { n: m[1] });
    m = str.match(/^Starts with category (\d+)$/);
    if (m) return t("reason_starts_cat", { n: m[1] });
    m = str.match(/^Ends with category (\d+)$/);
    if (m) return t("reason_ends_cat", { n: m[1] });
    m = str.match(/^Opens with category (\d+) twice$/);
    if (m) return t("reason_opens_twice", { n: m[1] });
    m = str.match(/^Category (\d+) appears in the number$/);
    if (m) return t("reason_cat_in", { n: m[1] });
    m = str.match(/^Weighted toward (\d+) recent similar sales\.$/);
    if (m) return t("blend_weighted", { n: m[1] });
    m = str.match(/^Midpoint from the model and (\d+) comparable sales\.$/);
    if (m) return t("blend_mid", { n: m[1] });
    m = str.match(/^Shifted toward (\d+) comparable sales\.$/);
    if (m) return t("blend_shift", { n: m[1] });
    m = str.match(/^Only (\d+) close sales, so this leans on the model\.$/);
    if (m) return t("blend_only", { n: m[1] });
    m = str.match(/^same pattern (.+)$/);
    if (m) return t("match_pattern", { sig: m[1] });
    m = str.match(/^same category \+ pattern (.+)$/);
    if (m) return t("match_cat_pattern", { sig: m[1] });
    m = str.match(/^Based on this plate's own sale of AED ([\d,]+) on ([0-9-]+)\. Other plates are context, not a reason to ignore that sale\.$/);
    if (m) return t("blend_own", { price: "AED " + m[1], date: m[2] });

    if (str.includes("Category band:")) {
      return str
        .split(/(?<=\.)\s+/)
        .map((bit) => {
          const b = bit.trim();
          if (!b) return "";
          const band = b.match(/^Category band: (\w+|n\/a) \(1 to 10 elite, 11 to 20 moderate, 21 to 50 standard\)\.$/);
          if (band) {
            const tierKey = { elite: "tier_elite", moderate: "tier_moderate", standard: "tier_standard" }[band[1]];
            return t("blend_band", { tier: tierKey ? t(tierKey) : t("tier_na") });
          }
          if (b === "Shorter plates move much more with category than 5-digit plates.") return "";
          return tx(b);
        })
        .filter(Boolean)
        .join(" ");
    }

    m = str.match(/^(\d+) (.+) sold for AED ([\d,]+) on ([0-9-]+)(?: \(auction #(\d+)\))?$/);
    if (m) {
      const vars = { plate: m[1], cat: tx(m[2]), price: "AED " + m[3], date: m[4], n: m[5] };
      return m[5] ? t("proof_sale_auc", vars) : t("proof_sale", vars);
    }

    if (str.startsWith("Proof: ")) {
      const rest = str.slice(7).replace(/\.$/, "");
      const bits = rest.split("; ").map((bit) => tx(bit));
      return t("proof_word") + ": " + bits.join("؛ ") + ".";
    }

    // Compound blend notes glued with spaces.
    if (str.includes(". ")) {
      const parts = str.split(/(?<=\.)\s+/);
      if (parts.length > 1) {
        const out = parts.map((p) => tx(p.trim())).filter(Boolean);
        if (out.some((p, i) => p !== parts[i].trim())) return out.join(" ");
      }
    }
    return str;
  }

  function locLabel(s) {
    if (s == null || s === "") return s;
    const str = String(s);
    if (EXACT[str]) return t(EXACT[str]);
    return tx(str);
  }

  function applyDom() {
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = t(el.getAttribute("data-i18n"));
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      el.setAttribute("placeholder", t(el.getAttribute("data-i18n-placeholder")));
    });
    document.querySelectorAll("[data-i18n-aria]").forEach((el) => {
      el.setAttribute("aria-label", t(el.getAttribute("data-i18n-aria")));
    });
    document.title = t("doc_title");
  }

  function applyDir() {
    document.documentElement.lang = isAr() ? "ar" : "en";
    document.documentElement.dir = isAr() ? "rtl" : "ltr";
    document.body.classList.toggle("is-ar", isAr());
    document.querySelectorAll("[data-set-lang]").forEach((btn) => {
      btn.classList.toggle("is-on", btn.getAttribute("data-set-lang") === lang);
    });
  }

  function get() {
    return lang;
  }

  const listeners = [];

  function set(next) {
    const prev = lang;
    lang = next === "ar" ? "ar" : "en";
    try {
      localStorage.setItem(STORAGE, lang);
    } catch (e) {
      /* ignore */
    }
    applyDir();
    applyDom();
    if (prev === lang) return;
    listeners.forEach((fn) => {
      try {
        fn(lang);
      } catch (e) {
        /* ignore */
      }
    });
  }

  function onChange(fn) {
    if (typeof fn === "function") listeners.push(fn);
  }

  function init() {
    let stored = "";
    try {
      stored = localStorage.getItem(STORAGE) || "";
    } catch (e) {
      stored = "";
    }
    lang = stored === "ar" ? "ar" : "en";
    applyDir();
    applyDom();
  }

  return {
    t,
    tx,
    locLabel,
    kind,
    kindLo,
    pattern,
    channel,
    categoryTitle,
    digitsLabel,
    monthName,
    locMonthLabel,
    saleCount,
    auctionCount,
    moneyUnit,
    applyDom,
    applyDir,
    get,
    set,
    onChange,
    init,
    isAr,
    MONTH_EN,
  };
})();
