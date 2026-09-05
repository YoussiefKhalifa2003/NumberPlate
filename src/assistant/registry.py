"""Single catalogue of assistant tools. Frontend fetches this for executor parity."""

from __future__ import annotations

from typing import Any, Literal

from .schema import (
    DataCountSold,
    DataCountUnsold,
    DataMeta,
    EstimateValue,
    MarketFilter,
    Navigate,
    SetLanguage,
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
    _entry("market.filter", "Open Market and set kind, digits, live/electronic, pattern, year, month, grouping, or money/count", MarketFilter, risk="low", side="client", label_key="ai_act_market"),
    _entry("estimate.value", "Open Estimate and set kind, plate number, and category, or value a plate", EstimateValue, risk="low", side="client", label_key="ai_act_estimate"),
    _entry("data.count_unsold", "Count unsold plates matching filters", DataCountUnsold, risk="low", side="server", label_key="ai_count_unsold"),
    _entry("data.count_sold", "Count sold plates matching filters", DataCountSold, risk="low", side="server", label_key="ai_count_sold"),
    _entry("data.meta", "Date range and file counts", DataMeta, risk="low", side="server", label_key="ai_act_meta"),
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
