"""Single catalogue of assistant tools. Frontend fetches this for executor parity."""

from __future__ import annotations

from typing import Any, Literal

from .schema import (
    CompareShow,
    DataAuctionCatalog,
    DataBooks,
    DataCompareSummary,
    DataCountSold,
    DataCountUnsold,
    DataEstimate,
    DataBreakdown,
    DataMarketPulse,
    DataTopSales,
    DataTrend,
    DataMarketSummary,
    DataMeta,
    DataPrefsEcho,
    EstimateValue,
    MarketFilter,
    Navigate,
    PrefsApply,
    PrefsClear,
    PrefsSave,
    SetLanguage,
    SetTheme,
    SoldSearch,
    StrategyBuildList,
    StrategyExportList,
    StrategyGoStep,
    StrategySetDate,
    StrategySetKind,
    StrategySetKindMix,
    StrategySetLots,
    StrategySetPatterns,
    StrategySetTarget,
    UnsoldSearch,
)

Risk = Literal["low", "confirm"]
Side = Literal["client", "server"]


def _entry(
    name: str,
    purpose: str,
    model: type,
    *,
    risk: Risk,
    side: Side,
    label_key: str,
) -> dict[str, Any]:
    return {
        "name": name,
        "purpose": purpose,
        "risk": risk,
        "side": side,
        "label_key": label_key,
        "schema": model.model_json_schema(),
    }


TOOLS: list[dict[str, Any]] = [
    _entry("navigate", "Open a tab", Navigate, risk="low", side="client", label_key="ai_act_navigate"),
    _entry("set_language", "Set English or Arabic", SetLanguage, risk="low", side="client", label_key="ai_act_set_language"),
    _entry("set_theme", "Light or dark look", SetTheme, risk="low", side="client", label_key="ai_act_set_theme"),
    _entry("strategy.set_kind", "Select plate kind on Auction strategy", StrategySetKind, risk="low", side="client", label_key="ai_act_set_kind"),
    _entry("strategy.set_kind_mix", "Set private/classic/motorcycle split when kind is all", StrategySetKindMix, risk="low", side="client", label_key="ai_act_set_kind_mix"),
    _entry("strategy.set_lots", "Set list size 8–80", StrategySetLots, risk="low", side="client", label_key="ai_act_set_lots"),
    _entry("strategy.set_patterns", "Select number styles", StrategySetPatterns, risk="low", side="client", label_key="ai_act_set_patterns"),
    _entry("strategy.set_target", "Set target sales in dirhams", StrategySetTarget, risk="low", side="client", label_key="ai_act_set_target"),
    _entry("strategy.set_date", "Set auction date YYYY-MM-DD", StrategySetDate, risk="low", side="client", label_key="ai_act_set_date"),
    _entry("strategy.go_step", "Show wizard step 1–4", StrategyGoStep, risk="low", side="client", label_key="ai_act_go_step"),
    _entry("strategy.build_list", "Build the auction list", StrategyBuildList, risk="confirm", side="client", label_key="ai_act_build"),
    _entry("strategy.export_list", "Download the current list as Excel", StrategyExportList, risk="confirm", side="client", label_key="ai_act_export"),
    _entry("unsold.search", "Open Unsold and apply exact-number filters", UnsoldSearch, risk="low", side="client", label_key="ai_act_unsold"),
    _entry("sold.search", "Open Past sales and apply exact-number filters", SoldSearch, risk="low", side="client", label_key="ai_act_sold"),
    _entry("market.filter", "Open Auction Dashboard and set kind, digits, live/electronic, pattern, year, month, grouping, or money/count", MarketFilter, risk="low", side="client", label_key="ai_act_market"),
    _entry("estimate.value", "Open Estimate and set kind, plate number, category, and an optional buy date YYYY-MM-DD, or value a plate", EstimateValue, risk="low", side="client", label_key="ai_act_estimate"),
    _entry("compare.show", "Open Compare with two sides: each side is a year, an auction (year + number), or a channel", CompareShow, risk="low", side="client", label_key="ai_act_compare"),
    _entry("prefs.save", "Remember the user's usual kind, digits, patterns, category, budget, or buy date", PrefsSave, risk="low", side="client", label_key="ai_act_prefs_save"),
    _entry("prefs.apply", "Apply saved preferences to a tab (current tab when omitted)", PrefsApply, risk="low", side="client", label_key="ai_act_prefs_apply"),
    _entry("prefs.clear", "Forget saved preferences", PrefsClear, risk="low", side="client", label_key="ai_act_prefs_clear"),
    _entry("data.count_unsold", "Count unsold plates matching filters", DataCountUnsold, risk="low", side="server", label_key="ai_count_unsold"),
    _entry("data.count_sold", "Count sold plates matching filters", DataCountSold, risk="low", side="server", label_key="ai_count_sold"),
    _entry("data.meta", "Date range and file counts", DataMeta, risk="low", side="server", label_key="ai_act_meta"),
    _entry("data.market_summary", "Sales count, total, and average price for a slice of the sold book (kind, digits, pattern, year, channel, auction)", DataMarketSummary, risk="low", side="server", label_key="ai_act_market_summary"),
    _entry("data.compare_summary", "Both sides of a comparison as numbers (n, total, average) with deltas", DataCompareSummary, risk="low", side="server", label_key="ai_act_compare_summary"),
    _entry("data.auction_catalog", "Auction nights on file, newest first: year, number, date, lots, total, average", DataAuctionCatalog, risk="low", side="server", label_key="ai_act_auction_catalog"),
    _entry("data.market_pulse", "What sells best and what is rising: patterns over the last 12 months against the 12 before", DataMarketPulse, risk="low", side="server", label_key="ai_act_pulse"),
    _entry("data.trend", "Draw sales over time for a slice: by month (one year, or all months) or by year; money, count, or average", DataTrend, risk="low", side="server", label_key="ai_act_trend"),
    _entry("data.breakdown", "Draw one bar per pattern, digit length, kind, category, or channel for a slice; money, count, or average", DataBreakdown, risk="low", side="server", label_key="ai_act_breakdown"),
    _entry("data.top_sales", "Draw the highest auction sales for a slice, highest first", DataTopSales, risk="low", side="server", label_key="ai_act_top"),
    _entry("data.estimate", "Value a plate in text (today and as-of a date) without opening Estimate", DataEstimate, risk="low", side="server", label_key="ai_act_data_estimate"),
    _entry("data.prefs_echo", "Read back the saved preferences from ui_state.prefs", DataPrefsEcho, risk="low", side="server", label_key="ai_act_prefs_echo"),
    _entry("data.books", "Ownership books, no prices: titled list, grants, or transfers as a total, by category/digits/pattern/kind, or by year/month", DataBooks, risk="low", side="server", label_key="ai_act_books"),
]

BY_NAME = {t["name"]: t for t in TOOLS}
CLIENT_NAMES = {t["name"] for t in TOOLS if t["side"] == "client"}
SERVER_NAMES = {t["name"] for t in TOOLS if t["side"] == "server"}
CONFIRM_NAMES = {t["name"] for t in TOOLS if t["risk"] == "confirm"}


def public_tools() -> list[dict[str, Any]]:
    """Strip JSON schema blobs for the browser parity check."""
    return [
        {"name": t["name"], "purpose": t["purpose"], "risk": t["risk"], "side": t["side"], "label_key": t["label_key"]}
        for t in TOOLS
    ]
