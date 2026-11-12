"""Typed assistant actions. extra=forbid so the model cannot invent fields."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TABS = ("market", "odesk", "books", "book", "available", "marketplace", "pattern", "value", "compare", "own")
KINDS = ("all", "private", "classic", "motorcycle")
SEARCH_KINDS = ("private", "classic", "motorcycle")
PATTERNS = ("palindrome", "repdigit", "round", "sequence", "paired", "alternating", "year", "run", "combination", "any")
SOLD_PATTERNS = ("repdigit", "palindrome", "round", "paired", "alternating", "sequence", "year", "run", "combination", "other")
CHANNELS = ("live", "electronic")
SORTS = ("date", "price")
MIN_LOTS = 8
MAX_LOTS = 200
MIN_TARGET = 50_000
MAX_TARGET = 500_000_000


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _iso_date(v: str) -> str:
    s = str(v)[:10]
    if len(s) != 10 or s[4] != "-" or s[7] != "-":
        raise ValueError("date must be YYYY-MM-DD")
    y, m, d = int(s[0:4]), int(s[5:7]), int(s[8:10])
    if m < 1 or m > 12 or d < 1 or d > 31:
        raise ValueError("date must be YYYY-MM-DD")
    return f"{y:04d}-{m:02d}-{d:02d}"


class Navigate(Frozen):
    name: Literal["navigate"] = "navigate"
    tab: Literal["market", "odesk", "books", "book", "available", "marketplace", "pattern", "value", "compare", "own"]


class SetLanguage(Frozen):
    name: Literal["set_language"] = "set_language"
    lang: Literal["en", "ar"]


class SetTheme(Frozen):
    """The desk's Light / Dark switch."""

    name: Literal["set_theme"] = "set_theme"
    theme: Literal["paper", "night"]


class StrategySetKind(Frozen):
    name: Literal["strategy.set_kind"] = "strategy.set_kind"
    kind: Literal["all", "private", "classic", "motorcycle"]


class StrategySetKindMix(Frozen):
    name: Literal["strategy.set_kind_mix"] = "strategy.set_kind_mix"
    private: int | None = None
    classic: int | None = None
    motorcycle: int | None = None

    @field_validator("private", "classic", "motorcycle")
    @classmethod
    def _nonneg(cls, v: int | None) -> int | None:
        if v is None:
            return v
        if v < 0:
            raise ValueError("kind split cannot be negative")
        return v

    @model_validator(mode="after")
    def _one_count(self) -> "StrategySetKindMix":
        if self.private is None and self.classic is None and self.motorcycle is None:
            raise ValueError("kind split needs a number")
        return self


class StrategySetLots(Frozen):
    name: Literal["strategy.set_lots"] = "strategy.set_lots"
    n: int

    @field_validator("n")
    @classmethod
    def _lots(cls, v: int) -> int:
        if v < MIN_LOTS or v > MAX_LOTS:
            raise ValueError(f"plate count must be {MIN_LOTS} to {MAX_LOTS}")
        return v


class StrategySetPatterns(Frozen):
    name: Literal["strategy.set_patterns"] = "strategy.set_patterns"
    patterns: list[str]

    @field_validator("patterns")
    @classmethod
    def _pats(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("pick a number style")
        bad = [p for p in v if p not in PATTERNS]
        if bad:
            raise ValueError("unknown pattern")
        if "any" in v and len(v) > 1:
            raise ValueError("any cannot mix with other styles")
        return v


class StrategySetTarget(Frozen):
    name: Literal["strategy.set_target"] = "strategy.set_target"
    amount_aed: int

    @field_validator("amount_aed")
    @classmethod
    def _amt(cls, v: int) -> int:
        if v < MIN_TARGET or v > MAX_TARGET:
            raise ValueError("target must be 50,000 to 500,000,000 dirhams")
        return v


class StrategySetDate(Frozen):
    name: Literal["strategy.set_date"] = "strategy.set_date"
    date: str

    @field_validator("date")
    @classmethod
    def _iso(cls, v: str) -> str:
        return _iso_date(v)


class StrategyGoStep(Frozen):
    name: Literal["strategy.go_step"] = "strategy.go_step"
    n: int
    section: (
        Literal[
            "kind",
            "n_lots",
            "kind_mix",
            "mix_private",
            "mix_classic",
            "mix_motorcycle",
            "prefer",
            "target_aed",
            "auction_date",
        ]
        | None
    ) = None

    @field_validator("n")
    @classmethod
    def _step(cls, v: int) -> int:
        if v < 1 or v > 4:
            raise ValueError("step must be 1 to 4")
        return v


class StrategyBuildList(Frozen):
    name: Literal["strategy.build_list"] = "strategy.build_list"


class StrategyExportList(Frozen):
    name: Literal["strategy.export_list"] = "strategy.export_list"


class UnsoldSearch(Frozen):
    name: Literal["unsold.search"] = "unsold.search"
    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    digits: int | None = None
    q: str | None = None
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None
    category_id: int | None = None


class SoldSearch(Frozen):
    name: Literal["sold.search"] = "sold.search"
    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    digits: int | None = None
    q: str | None = None
    auction: str | None = None
    year: str | None = None
    channel: Literal["live", "electronic"] | None = None
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None
    sort: Literal["date", "price"] | None = None
    category_id: int | None = None


class MarketFilter(Frozen):
    name: Literal["market.filter"] = "market.filter"
    plate_type: Literal["private", "classic", "motorcycle", "all"] | None = None
    digits: int | None = None
    year: str | None = None
    month: int | None = None
    channel: Literal["live", "electronic"] | None = None
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None
    group_by: Literal["digits", "category", "channel", "pattern", "kind"] | None = None
    metric: Literal["aed", "n"] | None = None
    category_id: int | None = Field(default=None, ge=1, le=50)
    reset: bool = False

    @field_validator("month")
    @classmethod
    def _month(cls, v: int | None) -> int | None:
        if v is None:
            return None
        if v < 1 or v > 12:
            raise ValueError("month must be 1 to 12")
        return v

    @field_validator("digits")
    @classmethod
    def _digits(cls, v: int | None) -> int | None:
        if v is None:
            return None
        if v < 1 or v > 5:
            raise ValueError("digits must be 1 to 5")
        return v


class EstimateValue(Frozen):
    name: Literal["estimate.value"] = "estimate.value"
    number: str | None = None
    plate_type: Literal["private", "classic", "motorcycle"] | None = None
    category_id: int | None = None
    date: str | None = None

    @field_validator("number")
    @classmethod
    def _number(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        s = "".join(ch for ch in str(v) if ch.isdigit())
        if not s or len(s) > 5:
            raise ValueError("plate number must be 1 to 5 digits")
        return s

    @field_validator("date")
    @classmethod
    def _date(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        return _iso_date(v)


class CompareSide(Frozen):
    year: int | None = None
    auction: int | None = None
    channel: Literal["live", "electronic"] | None = None

    @model_validator(mode="after")
    def _some(self) -> "CompareSide":
        if self.year is None and self.auction is None and self.channel is None:
            raise ValueError("each side needs a year, an auction, or a channel")
        if self.auction is not None and self.year is None:
            raise ValueError("an auction needs its year")
        return self


class CompareShow(Frozen):
    name: Literal["compare.show"] = "compare.show"
    plate_type: Literal["private", "classic", "motorcycle", "all"] | None = None
    digits: int | None = None
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None
    a: CompareSide
    b: CompareSide

    @field_validator("digits")
    @classmethod
    def _digits(cls, v: int | None) -> int | None:
        if v is None:
            return None
        if v < 1 or v > 5:
            raise ValueError("digits must be 1 to 5")
        return v


class PrefsSave(Frozen):
    name: Literal["prefs.save"] = "prefs.save"
    kind: Literal["all", "private", "classic", "motorcycle"] | None = None
    digits: int | None = None
    patterns: list[str] | None = None
    category_id: int | None = None
    budget_aed: int | None = None
    target_date: str | None = None

    @field_validator("digits")
    @classmethod
    def _digits(cls, v: int | None) -> int | None:
        if v is None:
            return None
        if v < 1 or v > 5:
            raise ValueError("digits must be 1 to 5")
        return v

    @field_validator("patterns")
    @classmethod
    def _pats(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        bad = [p for p in v if p not in PATTERNS]
        if bad:
            raise ValueError("unknown pattern")
        return v

    @field_validator("budget_aed")
    @classmethod
    def _budget(cls, v: int | None) -> int | None:
        if v is None:
            return None
        if v < 1000:
            raise ValueError("budget must be at least 1,000 dirhams")
        return v

    @field_validator("target_date")
    @classmethod
    def _date(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        return _iso_date(v)

    @model_validator(mode="after")
    def _some(self) -> "PrefsSave":
        if all(
            getattr(self, k) is None
            for k in ("kind", "digits", "patterns", "category_id", "budget_aed", "target_date")
        ):
            raise ValueError("nothing to save")
        return self


class PrefsApply(Frozen):
    name: Literal["prefs.apply"] = "prefs.apply"
    tab: Literal["market", "book", "available", "pattern", "value", "compare", "own"] | None = None


class PrefsClear(Frozen):
    name: Literal["prefs.clear"] = "prefs.clear"


class DataCountUnsold(Frozen):
    name: Literal["data.count_unsold"] = "data.count_unsold"
    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    digits: int | None = None
    q: str | None = None
    category_id: int | None = None
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None


class DataCountSold(Frozen):
    name: Literal["data.count_sold"] = "data.count_sold"
    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    digits: int | None = None
    q: str | None = None
    auction: str | None = None
    year: str | None = None
    channel: Literal["live", "electronic"] | None = None
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None
    sort: Literal["date", "price"] | None = None
    category_id: int | None = None
    min_price: int | None = Field(default=None, ge=0)  # sold for more than this (AED)
    max_price: int | None = Field(default=None, ge=0)  # sold for less than this (AED)
    month: int | None = Field(default=None, ge=1, le=12)  # with year: "how many sold in December 2025"


class DataMeta(Frozen):
    name: Literal["data.meta"] = "data.meta"


class DataMarketSummary(Frozen):
    """n, total, average for one slice of the sold book. Answers 'average price' and 'how much sold'."""

    name: Literal["data.market_summary"] = "data.market_summary"
    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    digits: int | None = None
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None
    year: int | None = None
    channel: Literal["live", "electronic"] | None = None
    auction: int | None = None

    @field_validator("digits")
    @classmethod
    def _digits(cls, v: int | None) -> int | None:
        if v is None:
            return None
        if v < 1 or v > 5:
            raise ValueError("digits must be 1 to 5")
        return v


class DataCompareSummary(Frozen):
    name: Literal["data.compare_summary"] = "data.compare_summary"
    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    digits: int | None = None
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None
    a: CompareSide
    b: CompareSide


class DataAuctionCatalog(Frozen):
    name: Literal["data.auction_catalog"] = "data.auction_catalog"
    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    year: int | None = None
    limit: int | None = None  # set only when they asked for a top N ("top 3 auctions"); the tool lists 5 otherwise
    ask: Literal["biggest", "latest", "count"] | None = None  # which answer: biggest (default), the latest one, how many


class DataMarketPulse(Frozen):
    """What sells and what is rising: the last 12 months of the sold book against the 12 before."""

    name: Literal["data.market_pulse"] = "data.market_pulse"
    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    digits: int | None = Field(default=None, ge=1, le=5)


class _SliceArgs(Frozen):
    """The same slice of the sold book Auction Dashboard can show."""

    plate_type: Literal["private", "classic", "motorcycle", "all"] = "all"
    digits: int | None = Field(default=None, ge=1, le=5)
    pattern: Literal[
        "repdigit",
        "palindrome",
        "round",
        "paired",
        "alternating",
        "sequence",
        "year",
        "run",
        "combination",
        "other",
    ] | None = None
    channel: Literal["live", "electronic"] | None = None
    category_id: int | None = Field(default=None, ge=1, le=50)
    year: int | None = Field(default=None, ge=2000, le=2100)
    min_price: int | None = Field(default=None, ge=0)  # sales over this price (AED)
    max_price: int | None = Field(default=None, ge=0)  # sales under this price (AED)


class DataTrend(_SliceArgs):
    """Sales over time for a slice: by month (of one year, or every month on file) or by year. Drawn as a chart."""

    name: Literal["data.trend"] = "data.trend"
    by: Literal["month", "year"] = "month"
    metric: Literal["aed", "n", "avg"] = "aed"
    month: int | None = Field(default=None, ge=1, le=12)  # one calendar month: "how did palindromes do in December"


class DataBreakdown(_SliceArgs):
    """One bar per pattern, digit length, kind, category, channel, or calendar month for a slice. Drawn as a chart."""

    name: Literal["data.breakdown"] = "data.breakdown"
    by: Literal["pattern", "digits", "kind", "category", "channel", "month"] = "pattern"
    metric: Literal["aed", "n", "avg"] = "aed"
    focus: list[str] | None = Field(default=None, max_length=2)  # the two asked about: "repdigits vs palindromes"
    month: int | None = Field(default=None, ge=1, le=12)  # one calendar month across the years: "which pattern sells in December"


class DataTopSales(_SliceArgs):
    """The highest auction sales for a slice, highest first. Drawn as a ranked list."""

    name: Literal["data.top_sales"] = "data.top_sales"
    n: int = Field(default=10, ge=3, le=25)
    order: Literal["desc", "asc"] | None = None  # "asc": the lowest sales ("cheapest plate ever sold")


class DataEstimate(Frozen):
    """Quote a plate's value in text without opening Estimate."""

    name: Literal["data.estimate"] = "data.estimate"
    number: str
    plate_type: Literal["private", "classic", "motorcycle"] = "private"
    category_id: int | None = None
    date: str | None = None

    @field_validator("number")
    @classmethod
    def _num(cls, v: str) -> str:
        s = str(v).strip()
        if not s.isdigit() or not (1 <= len(s) <= 5):
            raise ValueError("number must be 1 to 5 digits")
        return s

    @field_validator("date")
    @classmethod
    def _date(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        return _iso_date(v)


class DataBooks(Frozen):
    """Ownership books (no prices): the titled list, grant records, or transfers, as a total, a split, or over time."""

    name: Literal["data.books"] = "data.books"
    source: Literal["stock", "grants", "transfers"] = "stock"
    by: Literal["total", "category", "digits", "pattern", "kind", "year", "month"] = "total"
    year: int | None = Field(default=None, ge=2000, le=2100)
    repeat: bool | None = None  # transfers: plates that moved more than once


class DataPrefsEcho(Frozen):
    """Read back saved preferences (from ui_state.prefs) so the bot can say them."""

    name: Literal["data.prefs_echo"] = "data.prefs_echo"
    prefs: dict[str, Any] | None = None


Action = Annotated[
    Union[
        Navigate,
        SetLanguage,
        SetTheme,
        StrategySetKind,
        StrategySetKindMix,
        StrategySetLots,
        StrategySetPatterns,
        StrategySetTarget,
        StrategySetDate,
        StrategyGoStep,
        StrategyBuildList,
        StrategyExportList,
        UnsoldSearch,
        SoldSearch,
        MarketFilter,
        EstimateValue,
        CompareShow,
        PrefsSave,
        PrefsApply,
        PrefsClear,
        DataCountUnsold,
        DataCountSold,
        DataMeta,
        DataMarketSummary,
        DataCompareSummary,
        DataAuctionCatalog,
        DataMarketPulse,
        DataTrend,
        DataBreakdown,
        DataTopSales,
        DataEstimate,
        DataPrefsEcho,
        DataBooks,
    ],
    Field(discriminator="name"),
]


class PlanOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str = ""
    actions: list[Action] = Field(default_factory=list)
    ask: str | None = None
    ask_key: str | None = None
    confirm: bool = False
    lang: Literal["en", "ar"] = "en"
    tool_results: list[dict[str, Any]] | None = None
    # What "Show on page" does for an answer drawn in the chat. Never run automatically.
    show: list[Action] | None = None
    # Presentation extras for the panel. None of these drive the page.
    cards: list[dict[str, Any]] | None = None  # curated answers (knowledge base) shown as cards
    suggest: list[dict[str, Any]] | None = None  # follow-up chips: {"label": ..., "send": ...} or {"topic": ...}
    read_as: str | None = None  # the turn after typo repair, when it changed
    source: str | None = None  # rules | kb | model | clarify | smalltalk
    ms: int | None = None  # server time for the turn


def _topic_ids() -> tuple[str, ...]:
    from .knowledge import TOPICS

    return tuple(t.id for t in TOPICS)


TOPIC_IDS = _topic_ids()


class ModelPlan(BaseModel):
    """What the local model fills in. Smaller than PlanOut: the server decides the rest."""

    model_config = ConfigDict(extra="forbid")
    reply: str = ""
    actions: list[Action] = Field(default_factory=list, max_length=10)
    ask: str | None = None
    topic: Literal[TOPIC_IDS] | None = None  # type: ignore[valid-type]


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    messages: list[dict[str, Any]] = Field(default_factory=list)
    ui_state: dict[str, Any] = Field(default_factory=dict)
    lang: Literal["en", "ar"] = "en"
    last_results: list[dict[str, Any]] | None = None


def action_from_dict(raw: dict[str, Any]) -> Action:
    """Parse one action dict. Raises ValueError on unknown name or bad args."""
    from pydantic import TypeAdapter

    if not isinstance(raw, dict) or "name" not in raw:
        raise ValueError("action needs a name")
    adapter = TypeAdapter(Action)
    return adapter.validate_python(raw)


def plan_json_schema() -> dict[str, Any]:
    """The JSON shape the local model must return (Ollama `format`)."""
    return ModelPlan.model_json_schema()
