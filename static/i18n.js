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
    tab_studio: "Studio",
    tab_strategy: "Auction strategy",
    tab_pattern: "By pattern",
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
    pat_aabb: "Paired like 1122",
    pat_abab: "Alternating like 1212",
    pat_abba: "Mirror pair like 1221",
    pat_ascending: "Rising sequence",
    pat_descending: "Falling sequence",
    pat_year: "Looks like a year",
    pat_run: "Run of identical digits",
    pat_786: "786",
    pat_other: "No special pattern",
    sales_hint: "Click a row to estimate it. Electronic is an online sale, live is in the room.",
    market_title: "Market",
    lede_market: "Premium auction sales only. Ordinary general-lot prices are not in these charts.",
    dash_kicker: "Abu Dhabi distinctive numbers",
    dash_search: "Value a plate",
    dash_search_lead: "Opens Estimate. This is not a bid.",
    dash_q_ph: "00000",
    dash_trend: "Sales trend",
    dash_mix: "Share by length",
    dash_mix_lead: "Share of money. Click a slice to open those sales.",
    dash_top: "Highest sales",
    dash_top_lead: "From the premium file, with the current filters. Click a row to estimate it.",
    dash_years: "By year",
    dash_years_lead: "What the file actually sold. This is not a forecast.",
    dash_yoy: "{year} vs {vs}, through {month}",
    dash_record_sub: "Plate {plate}",
    kpi_total: "Total sales",
    kpi_record: "Highest sale",
    kpi_auctions: "Auctions",
    kpi_auctions_sub: "Nights in the file",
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
    kinds_lead: "Share of money. The number in the middle is total AED. Click a slice to open that kind.",
    live_vs_elec: "Live vs electronic",
    channel_lead: "Typical sale in the room versus online. Click a row to open those sales.",
    digit_length: "Digit length",
    digits_lead: "Typical sale by length. Click a row to open those sales.",
    patterns_add: "What patterns add",
    pattern_lead: "Extra paid over plates of the same length without the pattern. Click a row to open those sales.",
    close: "Close",
    studio_kicker: "Scratch gallery · not part of the live product",
    studio_title: "Studio",
    lede_studio: "Every chart the auction file can support, laid out as a story. Walk it, then keep only what belongs on Market.",
    st_toc_room: "The whole file",
    st_toc_kinds: "Who sells",
    st_toc_digits: "Shorter costs more",
    st_toc_time: "When it sells",
    st_toc_channel: "Room vs online",
    st_toc_shape: "The number itself",
    st_toc_series: "Series",
    st_toc_tail: "A few plates",
    st_toc_years: "Four years",
    st_toc_shelf: "Still unsold",
    st_toc_pile: "Where prices sit",
    st_toc_cut: "Length and first digit",
    st_toc_marks: "Marks on the number",
    st_h_room: "1. The whole file",
    st_h_kinds: "2. Almost all of it is private",
    st_kinds_prose:
      "Count and dirhams tell the same story, just at different volumes. Motorcycle and classic are real markets, not rounding error, but they do not move the yearly total.",
    st_share_sales: "Share of sales",
    st_waffle_lead: "Each square is 1% of sales.",
    st_share_money: "Share of money",
    st_kinds_value_lead: "Same kinds, sized by dirhams instead of how many sold.",
    st_kind_mix_year: "Kind mix each year",
    st_kind_mix_lead: "Each column is 100%. Click a colour in the key to isolate it.",
    st_mid80_kind: "The middle 80% by kind",
    st_mid80_kind_lead: "The bar covers most sales. The dot is the typical (middle) sale.",
    st_h_digits: "3. Shorter plates cost more",
    st_digits_prose:
      "Length is the first thing people price. Two-digit plates sit far above five-digit ones. Most sales are the cheap, longer numbers.",
    st_typical_len: "Typical sale by length",
    st_how_many: "How many sold",
    st_mid80: "The middle 80%",
    st_mid80_lead: "The bar covers most sales of that length. The dot is the typical sale.",
    st_first_last: "First year vs last year",
    st_first_last_lead: "Did each length get more expensive or cheaper.",
    st_where_prices: "Where prices land",
    st_where_lead: "Buckets of the raw sale price, not log scale.",
    st_len_mix: "Length mix each year",
    st_len_mix_lead: "Share of money, not count. Five-digit plates can dominate volume and still lose the column.",
    st_funnel: "Volume funnel",
    st_funnel_lead: "How many sold, not how much they cost. Width is count.",
    st_share_len: "Share of sales by length",
    st_len_vs_all: "Each length against the overall typical sale",
    st_len_vs_all_lead: "The black tick is the typical sale for the whole file. Bars are the typical sale for that length.",
    st_h_time: "4. Sales happen on auction nights",
    st_time_prose:
      "Most months have no sales. Then an auction week puts tens of millions through at once. A calendar of empty months with a few dark cells is the real picture.",
    st_every_month: "Every month on record",
    st_heat_lead: "Darker is more AED. Click a month to hold it.",
    st_same_months: "The same months as bars",
    st_same_months_lead: "Grouped by digits. Same months, shown as bars.",
    st_kind_same: "Kind mix on the same months",
    st_collapsed: "Collapsed into a year",
    st_collapsed_lead: "Every January stacked, every February, and so on. Auction calendar, not a season.",
    st_running: "Running total",
    st_running_lead: "Cumulative AED from the first sale to the last.",
    st_typical_year: "Typical sale by year",
    st_weekday: "Sales by weekday",
    st_weekday_lead: "Auction calendar, not demand by day.",
    st_h_channel: "5. Almost everything is electronic",
    st_channel_prose:
      "Live auctions are rare. When they happen, the typical sale sits in a different price range. Mixing the two without a split hides that.",
    st_typical_sale: "Typical sale",
    st_how_many_sales: "How many sales",
    st_channel_year: "Channel mix each year",
    st_channel_len: "Typical sale by length, live vs electronic",
    st_h_shape: "6. What the digits look like",
    st_shape_prose:
      "Bidders pay extra for a shape they can read from across the room. Same-digit, round, paired, palindrome. First digit and trailing zeros are weaker, but they still leave a fingerprint.",
    st_shape_worth: "How much extra the shape is worth",
    st_shape_worth_lead: "Compared with plates of the same length that do not have this pattern.",
    st_first_digit: "First digit",
    st_typical_dot: "Typical sale.",
    st_last_digit: "Last digit",
    st_trailing: "Trailing zeros",
    st_h_series: "7. The category number still matters",
    st_series_prose:
      "Private plates carry a series. Sorted by typical sale, not by series order, so the expensive ones rise. Tile size below is total AED, not the typical price.",
    st_typical_series: "Typical sale by series",
    st_who_money: "Who takes the money",
    st_vol_vs_typ: "Volume against typical sale",
    st_vol_vs_typ_lead: "X is how many sold. Y is typical sale. Dot size is total AED.",
    st_golden: "Golden Jubilee against the rest",
    st_h_tail: "8. A few plates take most of the money",
    st_money_pile: "How the money piles up",
    st_lorenz_lead:
      "If every sale took the same share of money, the line would follow the dash. It bows away because the expensive plates take more than their share.",
    st_ten_high: "The ten highest prices",
    st_share_all: "Share of all the money",
    st_rings_lead: "Each ring is a share of the file. Most expensive 1% and 10% are share of dirhams. Private is share of sales.",
    st_top10_year: "Top 10% share each year",
    st_top10_lead: "Did the most expensive sales take more or less of the total.",
    st_h_years: "9. Four years, not one market",
    st_years_prose:
      "Putting 2023 with 2025 hides a jump in the typical sale. Kind-by-kind lines show whether the jump is private-only.",
    st_year_totals: "Year totals",
    st_yoy: "Year to year",
    st_yoy_lead: "Change in total money sold. 2026 is a partial year.",
    st_avg_vs_typ: "Average against typical",
    st_avg_vs_typ_lead: "Average is pulled up by a few huge lots. Typical is the middle sale.",
    st_kind_len: "Prices drop as plates get longer, inside each kind",
    st_kind_len_lead: "Typical sale by digit length, one panel per kind.",
    st_h_shelf: "10. The shelf is five digits",
    st_shelf_prose:
      "Inventory still for sale, against how many already sold. Short plates are scarce in both files. Five-digit plates are the warehouse.",
    st_sold_vs_unsold: "Sold vs still unsold",
    st_split_kind: "The same split by kind",
    st_emirate_file: "Emirate in the file",
    st_h_pile: "11. Most sales are small. Most money is not.",
    st_pile_prose:
      "The typical sale sits far below the average. A million-dirham sale is rare in count and large in the total. The first chart is where most prices sit. The rest is the expensive end.",
    st_where_count: "Where prices land",
    st_where_count_lead: "Count of sales in each bucket. Not log scale.",
    st_same_aed: "The same buckets by dirhams",
    st_million_year: "Million-plus share by year",
    st_million_lead: "Share of AED, not of lots.",
    st_count_buckets: "Count in those buckets",
    st_h_cut: "12. Length and the first digit together",
    st_cut_prose:
      "A one-digit 5 and a five-digit 5 are not the same object. The grid counts how often each pairing sold. Rank over years shows whether short plates kept the money.",
    st_matrix: "First digit × length",
    st_matrix_lead: "Darker is more sales. Click a cell to hold it.",
    st_bump: "Which length led the money each year",
    st_bump_lead: "Rank 1 is the top. Lines that climb got cheaper relative to the rest.",
    st_h_marks: "13. Marks on the number",
    st_marks_prose:
      "Palindrome, all-same, 786, a year, how many distinct digits, a run of the same digit. Each pair is the trait against everything else. Weak traits still belong in the pile so you can see they are weak.",
    st_looks_year: "Looks like a year",
    st_distinct: "How many distinct digits",
    st_longest_run: "Longest run of one digit",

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
    trend_basis: "{pattern} · {digits} · {kind} · {counts}",
    trend_basis_family: "Wider pattern family · {digits} · {kind} · {counts}",
    trend_basis_sig: "Template {signature} · {digits} · {kind} · {counts}",
    trend_basis_length: "No special pattern · {digits} · {kind} · {counts}",
    trend_basis_general: "Ordinary lot, no premium trend",
    trend_counts: "{n_recent} vs {n_prior} sales",
    trend_counts_thin: "not enough ({n_recent} vs {n_prior})",
    err_value: "Could not value this plate",
    err_market: "Could not load market.",
    err_studio: "Could not load studio.",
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
    loading_studio: "Loading the gallery…",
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
    kpi_st_sales: "Sales",
    kpi_st_money: "All money",
    kpi_st_money_sub: "every dirham in the file",
    kpi_st_typical: "Typical sale",
    kpi_st_typical_sub: "the middle sale. Average is {mean} because a few plates went huge.",
    kpi_st_unsold: "Still unsold",
    kpi_st_unsold_sub: "plates still listed for sale",
    st_room_prose:
      "{n} premium sales from {min} to {max}, {total} in all, across {auctions} auction numbers. Every row is a different plate.",
    st_tail_prose:
      "The most expensive 1% of sales took {top1}% of all the money. The most expensive 10% took {top10}%. The cheaper half of sales took only {cheap}%. Unevenness score: {gini} out of 1. Zero would mean every plate sold for the same price. One would mean a single plate took everything.",
    ring_top1: "Most expensive 1%",
    ring_top10: "Most expensive 10%",
    ring_million: "Lots of AED 1m+",
    ring_private: "Private plates",
    conc_note: "{top10}% · top 1% {top1}%",
    typical: "Typical",
    average: "Average",
    typical_by_year: "Typical sale by year",
    st_pile_dyn:
      "{n} sales cleared a million dirhams — {share_n}% of lots and {share_aed}% of all money. Average {mean} sits above the typical sale {median} because a few plates went huge.",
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
    col_mid: "Mid",
    col_trend: "Trend",
    strategy_title: "Auction strategy",
    strategy_lede:
      "One step at a time: the kind, then the month, then how much you need to raise.",
    strategy_kind: "Kind",
    strategy_kind_lead: "What goes in the auction.",
    strategy_kind_all_lead: "Every kind together",
    strategy_kind_private_lead: "White private plates",
    strategy_kind_classic_lead: "Red classic plates",
    strategy_kind_motorcycle_lead: "Motorcycle plates",
    strategy_date: "Auction date",
    strategy_when: "When",
    strategy_when_lead: "Month and year of the auction.",
    strategy_year_prev: "Previous year",
    strategy_year_next: "Next year",
    strategy_month: "Month",
    strategy_target: "Target sales",
    strategy_target_lead: "How much you need from the sale.",
    strategy_lots: "Plates",
    strategy_lots_less: "Fewer plates",
    strategy_lots_more: "More plates",
    strategy_next: "Next",
    strategy_back: "Back",
    strategy_go: "Build list",
    strategy_go_wait: "Building…",
    strategy_again: "Another set",
    strategy_change: "Change",
    strategy_recap: "{kind} · {month} {year} · {target} · {n} plates",
    strategy_export: "Export",
    strategy_empty: "Choose kind, month, and the amount, then build the list.",
    strategy_hint: "{month} in the file: {n} sales, typical {money}",
    strategy_hint_thin: "{month} has few sales in the file ({n} sales). The mix is taken from the whole file.",
    strategy_tally: "{n} lots · mid {mid} · target {target}",
    strategy_short:
      "This list's mid is {mid}, below the {target} target. Add more plates, or this size of list cannot cover that amount.",
    strategy_honest:
      "The mid is the Estimate price. It is not a sale price, and it is not a bid.",
    strategy_bad_input: "Check the month, year, target, and plate count.",
    kind_private_lo: "private",
    kind_classic_lo: "classic",
    kind_motorcycle_lo: "motorcycle",
  };

  const ar = {
    doc_title: "سعر اللوحة",
    lang: "اللغة",
    tab_estimate: "تقدير السعر",
    tab_unsold: "غير مباعة",
    tab_sales: "البيوع السابقة",
    tab_market: "السوق",
    tab_studio: "الاستوديو",
    tab_strategy: "استراتيجية المزاد",
    tab_pattern: "حسب النمط",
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
    pat_aabb: "أزواج مثل 1122",
    pat_abab: "تبادل مثل 1212",
    pat_abba: "مرآة مثل 1221",
    pat_ascending: "تسلسل صاعد",
    pat_descending: "تسلسل هابط",
    pat_year: "يشبه سنة",
    pat_run: "تكرار متتالٍ",
    pat_786: "٧٨٦",
    pat_other: "بلا نمط خاص",
    sales_hint: "اضغط الصف لتقدير السعر. الإلكتروني بيع عبر الإنترنت، والحضوري في القاعة.",
    market_title: "السوق",
    lede_market: "بيوع المزاد المميّز فقط. أسعار اللوحات العامة ليست في هذه الرسوم.",
    dash_kicker: "أرقام أبوظبي المميّزة",
    dash_search: "قدّر لوحة",
    dash_search_lead: "يفتح التقدير. ليست مزايدة.",
    dash_q_ph: "٠٠٠٠٠",
    dash_trend: "اتجاه البيوع",
    dash_mix: "الحصة حسب الطول",
    dash_mix_lead: "حصة المال. اضغط شريحة لفتح تلك البيوع.",
    dash_top: "أعلى البيوع",
    dash_top_lead: "من الملف المميّز، بالتصفية الحالية. اضغط صفاً للتقدير.",
    dash_years: "حسب السنة",
    dash_years_lead: "ما بيع فعلياً في الملف. ليس توقعاً.",
    dash_yoy: "{year} مقابل {vs}، حتى {month}",
    dash_record_sub: "لوحة {plate}",
    kpi_total: "إجمالي البيوع",
    kpi_record: "أعلى بيعة",
    kpi_auctions: "المزادات",
    kpi_auctions_sub: "ليالي في الملف",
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
    kinds_lead: "حصة المبالغ. الرقم في الوسط مجموع الدراهم. اضغط القطعة لفتح ذلك النوع.",
    live_vs_elec: "حضوري مقابل إلكتروني",
    channel_lead: "البيع الوسط في القاعة مقابل البيع عبر الإنترنت. اضغط الصف لفتح تلك البيوع.",
    digit_length: "طول الرقم",
    digits_lead: "البيع الوسط حسب الطول. اضغط الصف لفتح تلك البيوع.",
    patterns_add: "ماذا يضيف النمط",
    pattern_lead: "الزيادة المدفوعة فوق لوحات بنفس الطول بلا هذا النمط. اضغط الصف لفتح تلك البيوع.",
    close: "إغلاق",
    studio_kicker: "معرض تجريبي · ليس من المنتج الحي",
    studio_title: "الاستوديو",
    lede_studio: "كل رسم يمكن أن يخرجه ملف المزاد، مرتّباً كقصة. امشِه، ثم أبقِ في «السوق» ما يستحق البقاء.",
    st_toc_room: "الملف كله",
    st_toc_kinds: "من يبيع",
    st_toc_digits: "الأقصر أغلى",
    st_toc_time: "متى يُباع",
    st_toc_channel: "القاعة مقابل الإنترنت",
    st_toc_shape: "شكل الرقم",
    st_toc_series: "الفئات",
    st_toc_tail: "لوحات قليلة",
    st_toc_years: "أربع سنوات",
    st_toc_shelf: "ما زال غير مباع",
    st_toc_pile: "أين تقع الأسعار",
    st_toc_cut: "الطول وأول رقم",
    st_toc_marks: "علامات على الرقم",
    st_h_room: "١. الملف كله",
    st_h_kinds: "٢. غالبه خصوصي",
    st_kinds_prose:
      "العدد والدراهم يقولان القصة نفسها، بحجم مختلف. الدراجة النارية والكلاسيك سوقان حقيقيان، ليسا خطأ تقريب، لكنهما لا يحرّكان المجموع السنوي.",
    st_share_sales: "حصة البيوع",
    st_waffle_lead: "كل مربع = ١٪ من البيوع.",
    st_share_money: "حصة المبالغ",
    st_kinds_value_lead: "الأنواع نفسها، بحجم الدراهم لا بعدد البيوع.",
    st_kind_mix_year: "خليط النوع في كل سنة",
    st_kind_mix_lead: "كل عمود = ١٠٠٪. اضغط لوناً في المفتاح لعزله.",
    st_mid80_kind: "الوسط ٨٠٪ حسب النوع",
    st_mid80_kind_lead: "العارضة تغطي معظم البيوع. النقطة هي البيع الوسط.",
    st_h_digits: "٣. اللوحة الأقصر أغلى",
    st_digits_prose:
      "الطول أول ما يُسعَّر. الثنائي أعلى بكثير من الخماسي. أغلب البيوع هي الأرقام الأطول الأرخص.",
    st_typical_len: "البيع الوسط حسب الطول",
    st_how_many: "كم بيع",
    st_mid80: "الوسط ٨٠٪",
    st_mid80_lead: "العارضة تغطي معظم بيوع ذلك الطول. النقطة هي البيع الوسط.",
    st_first_last: "أول سنة مقابل آخر سنة",
    st_first_last_lead: "هل غلا كل طول أم رخص.",
    st_where_prices: "أين تقع الأسعار",
    st_where_lead: "شرائح سعر البيع كما هو، لا مقياس لوغاريتمي.",
    st_len_mix: "خليط الطول في كل سنة",
    st_len_mix_lead: "حصة المبالغ لا العدد. الخماسي قد يغلب العدّ ويخسر العمود.",
    st_funnel: "قمع الحجم",
    st_funnel_lead: "كم بيع، لا بكم بيع. العرض هو العدد.",
    st_share_len: "حصة البيوع حسب الطول",
    st_len_vs_all: "كل طول مقابل البيع الوسط للملف كله",
    st_len_vs_all_lead: "الخط الأسود هو البيع الوسط للملف. العارضات هي البيع الوسط لذلك الطول.",
    st_h_time: "٤. البيع يقع في ليالي المزاد",
    st_time_prose:
      "أغلب الأشهر بلا بيوع. ثم أسبوع مزاد يمرّر عشرات الملايين دفعة واحدة. تقويم أشهر فارغة مع خلايا داكنة قليلة: هذه هي الصورة.",
    st_every_month: "كل شهر في السجل",
    st_heat_lead: "الأغمق أكثر دراهم. اضغط شهراً لتثبيته.",
    st_same_months: "الأشهر نفسها كعارضات",
    st_same_months_lead: "مجمّعة حسب الخانات. الأشهر نفسها، معروضة كعارضات.",
    st_kind_same: "خليط النوع في الأشهر نفسها",
    st_collapsed: "مطوية في سنة",
    st_collapsed_lead: "كل يناير فوق بعضه، ثم فبراير، وهكذا. تقويم مزاد، لا موسم.",
    st_running: "المجموع المتراكم",
    st_running_lead: "الدراهم المتراكمة من أول بيع إلى آخره.",
    st_typical_year: "البيع الوسط حسب السنة",
    st_weekday: "البيوع حسب يوم الأسبوع",
    st_weekday_lead: "تقويم المزاد، لا طلب حسب اليوم.",
    st_h_channel: "٥. غالبه إلكتروني",
    st_channel_prose:
      "المزاد الحضوري نادر. إن وقع، يقع البيع الوسط في مدى سعر مختلف. خلط الاثنين بلا فصل يُخفي ذلك.",
    st_typical_sale: "البيع الوسط",
    st_how_many_sales: "عدد البيوع",
    st_channel_year: "خليط الطريقة في كل سنة",
    st_channel_len: "البيع الوسط حسب الطول، حضوري مقابل إلكتروني",
    st_h_shape: "٦. كيف يبدو الرقم",
    st_shape_prose:
      "المزايد يدفع زيادة على شكل يُقرأ من آخر القاعة: أرقام واحدة، رقم مستدير، أزواج، قراءة من الجهتين. أول رقم والأصفار في الآخر أضعف، لكن لهما أثر.",
    st_shape_worth: "كم يستحق الشكل زيادة",
    st_shape_worth_lead: "مقارنة بلوحات بنفس الطول بلا هذا النمط.",
    st_first_digit: "أول رقم",
    st_typical_dot: "البيع الوسط.",
    st_last_digit: "آخر رقم",
    st_trailing: "أصفار في الآخر",
    st_h_series: "٧. رقم الفئة ما زال يهم",
    st_series_prose:
      "اللوحة الخصوصية تحمل فئة. مرتّبة حسب البيع الوسط لا ترتيب الفئة، فترتفع الغالية. حجم البلاطة أدناه مجموع الدراهم، لا السعر الوسط.",
    st_typical_series: "البيع الوسط حسب الفئة",
    st_who_money: "من يأخذ المبالغ",
    st_vol_vs_typ: "الحجم مقابل البيع الوسط",
    st_vol_vs_typ_lead: "س = كم بيع. ص = البيع الوسط. حجم النقطة = مجموع الدراهم.",
    st_golden: "اليوبيل الذهبي مقابل الباقي",
    st_h_tail: "٨. لوحات قليلة تأخذ معظم المبالغ",
    st_money_pile: "كيف تتراكم المبالغ",
    st_lorenz_lead:
      "لو أخذ كل بيع الحصة نفسها، لاتبع الخط الشرطات. ينحني بعيداً لأن اللوحات الغالية تأخذ أكثر من حصتها.",
    st_ten_high: "أعلى عشرة أسعار",
    st_share_all: "حصة كل المبالغ",
    st_rings_lead: "كل حلقة حصة من الملف. أغلى ١٪ و١٠٪ حصة دراهم. الخصوصي حصة بيوع.",
    st_top10_year: "حصة أعلى ١٠٪ في كل سنة",
    st_top10_lead: "هل أخذت أغلى البيوع أكثر من المجموع أم أقل.",
    st_h_years: "٩. أربع سنوات، لا سوق واحد",
    st_years_prose:
      "جمع ٢٠٢٣ مع ٢٠٢٥ يُخفي قفزة في البيع الوسط. الخطوط حسب النوع تبيّن إن كانت القفزة في الخصوصي فقط.",
    st_year_totals: "مجاميع السنوات",
    st_yoy: "من سنة إلى سنة",
    st_yoy_lead: "التغيّر في مجموع المبالغ المباعة. ٢٠٢٦ سنة ناقصة.",
    st_avg_vs_typ: "المتوسط مقابل الوسط",
    st_avg_vs_typ_lead: "المتوسط يرتفع بسبب بيوع ضخمة قليلة. الوسط هو البيع الذي في المنتصف.",
    st_kind_len: "الأسعار تهبط كلما طال الرقم، داخل كل نوع",
    st_kind_len_lead: "البيع الوسط حسب طول الرقم، لوحة لكل نوع.",
    st_h_shelf: "١٠. الرف خماسي",
    st_shelf_prose:
      "المخزون المعروض للبيع، مقابل كم بيع أصلاً. القصير نادر في الملفين. الخماسي هو المستودع.",
    st_sold_vs_unsold: "المباع مقابل غير المباع",
    st_split_kind: "التقسيم نفسه حسب النوع",
    st_emirate_file: "الإمارة في الملف",
    st_h_pile: "١١. أغلب البيوع صغيرة. أغلب المبالغ ليست كذلك.",
    st_pile_prose:
      "البيع الوسط بعيد تحت المتوسط. بيع بمليون درهم نادر في العدد وكبير في المجموع. الرسم الأول أين تقع أغلب الأسعار. الباقي هو الطرف الغالي.",
    st_where_count: "أين تقع الأسعار",
    st_where_count_lead: "عدد البيوع في كل شريحة. لا مقياس لوغاريتمي.",
    st_same_aed: "الشرائح نفسها بالدراهم",
    st_million_year: "حصة المليون فأكثر حسب السنة",
    st_million_lead: "حصة الدراهم، لا عدد اللوحات.",
    st_count_buckets: "العدد في تلك الشرائح",
    st_h_cut: "١٢. الطول وأول رقم معاً",
    st_cut_prose:
      "٥ أحادي و٥ خماسي ليسا الشيء نفسه. الشبكة تعدّ كم مرة بيع كل اقتران. الترتيب عبر السنوات يبيّن إن بقي القصير ممسكاً بالمبالغ.",
    st_matrix: "أول رقم × الطول",
    st_matrix_lead: "الأغمق أكثر بيوعاً. اضغط خلية لتثبيتها.",
    st_bump: "أي طول قاد المبالغ في كل سنة",
    st_bump_lead: "الرتبة ١ هي الأعلى. الخطوط التي تصعد رخصت نسبةً إلى الباقي.",
    st_h_marks: "١٣. علامات على الرقم",
    st_marks_prose:
      "قراءة من الجهتين، أرقام واحدة، ٧٨٦، سنة، كم رقماً مختلفاً، تكرار متتالٍ. كل زوج هو السمة مقابل الباقي. السمة الضعيفة تبقى في الكومة حتى تراها ضعيفة.",
    st_looks_year: "يشبه سنة",
    st_distinct: "كم رقماً مختلفاً",
    st_longest_run: "أطول تكرار لرقم واحد",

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
    trend_basis: "{pattern} · {digits} · {kind} · {counts}",
    trend_basis_family: "عائلة أنماط أوسع · {digits} · {kind} · {counts}",
    trend_basis_sig: "قالب {signature} · {digits} · {kind} · {counts}",
    trend_basis_length: "بلا نمط خاص · {digits} · {kind} · {counts}",
    trend_basis_general: "لوحة عامة، لا اتجاه في الملف المميز",
    trend_counts: "{n_recent} مقابل {n_prior} بيوعاً",
    trend_counts_thin: "غير كافٍ ({n_recent} مقابل {n_prior})",
    err_value: "تعذّر تقدير هذه اللوحة",
    err_market: "تعذّر تحميل السوق.",
    err_studio: "تعذّر تحميل الاستوديو.",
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
    loading_studio: "جاري تحميل المعرض…",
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
    kpi_st_sales: "البيوع",
    kpi_st_money: "كل المبالغ",
    kpi_st_money_sub: "كل درهم في الملف",
    kpi_st_typical: "البيع الوسط",
    kpi_st_typical_sub: "البيع الذي في المنتصف. المتوسط {mean} لأن لوحات قليلة ارتفعت جداً.",
    kpi_st_unsold: "ما زال غير مباع",
    kpi_st_unsold_sub: "لوحات ما زالت معروضة للبيع",
    st_room_prose:
      "{n} بيعاً مميّزاً من {min} إلى {max}، مجموعها {total}، عبر {auctions} رقم مزاد. كل صف لوحة مختلفة.",
    st_tail_prose:
      "أغلى ١٪ من البيوع أخذت {top1}٪ من كل المبالغ. أغلى ١٠٪ أخذت {top10}٪. النصف الأرخص أخذ {cheap}٪ فقط. درجة التفاوت: {gini} من ١. صفر يعني أن كل لوحة بيعت بنفس السعر. واحد يعني أن لوحة واحدة أخذت الكل.",
    ring_top1: "أغلى ١٪",
    ring_top10: "أغلى ١٠٪",
    ring_million: "بيوع مليون درهم فأكثر",
    ring_private: "لوحات خصوصي",
    conc_note: "{top10}٪ · أعلى ١٪ {top1}٪",
    typical: "الوسط",
    average: "المتوسط",
    typical_by_year: "البيع الوسط حسب السنة",
    st_pile_dyn:
      "{n} بيعاً تجاوزت مليون درهم — {share_n}٪ من اللوحات و{share_aed}٪ من كل المبالغ. المتوسط {mean} فوق البيع الوسط {median} لأن لوحات قليلة ارتفعت جداً.",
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
    col_mid: "الوسط",
    col_trend: "الاتجاه",
    strategy_title: "استراتيجية المزاد",
    strategy_lede:
      "خطوة خطوة: النوع، ثم الشهر، ثم المبلغ الذي تحتاجه من البيع.",
    strategy_kind: "النوع",
    strategy_kind_lead: "ما يدخل المزاد.",
    strategy_kind_all_lead: "كل الأنواع معاً",
    strategy_kind_private_lead: "لوحات خصوصي بيضاء",
    strategy_kind_classic_lead: "لوحات كلاسيك حمراء",
    strategy_kind_motorcycle_lead: "لوحات دراجة نارية",
    strategy_date: "تاريخ المزاد",
    strategy_when: "متى",
    strategy_when_lead: "شهر وسنة المزاد.",
    strategy_year_prev: "السنة السابقة",
    strategy_year_next: "السنة التالية",
    strategy_month: "الشهر",
    strategy_target: "المبيعات المستهدفة",
    strategy_target_lead: "كم تحتاج من البيع.",
    strategy_lots: "اللوحات",
    strategy_lots_less: "لوحات أقل",
    strategy_lots_more: "لوحات أكثر",
    strategy_next: "التالي",
    strategy_back: "رجوع",
    strategy_go: "كوّن القائمة",
    strategy_go_wait: "جاري التكوين…",
    strategy_again: "قائمة أخرى",
    strategy_change: "تغيير",
    strategy_recap: "{kind} · {month} {year} · {target} · {n} لوحة",
    strategy_export: "تصدير",
    strategy_empty: "اختر النوع والشهر والمبلغ، ثم كوّن القائمة.",
    strategy_hint: "في {month} بالملف: {n} بيعة، البيع الوسط {money}",
    strategy_hint_thin: "شهر {month} فيه بيوع قليلة في الملف ({n} بيعة). التوزيع مأخوذ من كل الملف.",
    strategy_tally: "{n} لوحة · وسط {mid} · المستهدف {target}",
    strategy_short:
      "وسط هذه القائمة {mid}، أقل من المستهدف {target}. زد عدد اللوحات، أو هذا الحجم لا يغطي هذا المبلغ.",
    strategy_honest:
      "الوسط هو سعر التقدير. ليس سعر بيع، وليس مزايدة.",
    strategy_bad_input: "راجع الشهر والسنة والمبلغ وعدد اللوحات.",
    kind_private_lo: "خصوصي",
    kind_classic_lo: "كلاسيك",
    kind_motorcycle_lo: "دراجة نارية",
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

  function set(next) {
    lang = next === "ar" ? "ar" : "en";
    try {
      localStorage.setItem(STORAGE, lang);
    } catch (e) {
      /* ignore */
    }
    applyDir();
    applyDom();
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
    init,
    isAr,
    MONTH_EN,
  };
})();
