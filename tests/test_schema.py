import pytest
from pydantic import ValidationError

from src.assistant.schema import (
    StrategyGoStep,
    StrategySetKind,
    StrategySetKindMix,
    StrategySetLots,
    StrategySetTarget,
    action_from_dict,
)


def test_unknown_action():
    with pytest.raises((ValidationError, ValueError)):
        action_from_dict({"name": "explode", "path": "/"})


def test_extra_fields_forbidden():
    with pytest.raises(ValidationError):
        StrategySetKind(kind="private", extra="nope")


def test_lots_range():
    with pytest.raises(ValidationError):
        StrategySetLots(n=500)
    with pytest.raises(ValidationError):
        StrategySetLots(n=3)
    assert StrategySetLots(n=40).n == 40
    assert StrategySetLots(n=200).n == 200
    with pytest.raises(ValidationError):
        StrategySetLots(n=201)


def test_target_range():
    with pytest.raises(ValidationError):
        StrategySetTarget(amount_aed=10)
    assert StrategySetTarget(amount_aed=500_000_000).amount_aed == 500_000_000


def test_bad_kind():
    with pytest.raises(ValidationError):
        StrategySetKind(kind="taxi")


def test_kind_mix_negative():
    with pytest.raises(ValidationError):
        StrategySetKindMix(private=-1, classic=0, motorcycle=0)


def test_kind_mix_partial_ok():
    a = StrategySetKindMix(private=10)
    assert a.private == 10
    assert a.classic is None
    assert a.motorcycle is None
    with pytest.raises(ValidationError):
        StrategySetKindMix()


def test_action_from_dict_ok():
    a = action_from_dict({"name": "strategy.set_kind", "kind": "private"})
    assert a.name == "strategy.set_kind"
    assert a.kind == "private"


def test_go_step_section_optional():
    bare = action_from_dict({"name": "strategy.go_step", "n": 1})
    assert bare.n == 1
    assert bare.section is None
    tagged = action_from_dict({"name": "strategy.go_step", "n": 3, "section": "target_aed"})
    assert tagged.section == "target_aed"
    with pytest.raises(ValidationError):
        StrategyGoStep(n=1, section="nope")


def test_estimate_value_date_validator():
    from src.assistant.schema import EstimateValue

    a = action_from_dict({"name": "estimate.value", "number": "7777", "date": "2026-10-15"})
    assert a.date == "2026-10-15"
    assert action_from_dict({"name": "estimate.value", "number": "7777", "date": ""}).date is None
    for bad in ("15/10/2026", "2026-13-01", "october"):
        with pytest.raises((ValidationError, ValueError)):
            EstimateValue(number="7777", date=bad)
    with pytest.raises(ValidationError):
        EstimateValue(number="7777", extra="nope")


def test_compare_show_sides():
    from src.assistant.schema import CompareShow

    a = action_from_dict({"name": "compare.show", "a": {"year": 2025}, "b": {"channel": "live"}})
    assert a.a.year == 2025 and a.b.channel == "live"
    with pytest.raises((ValidationError, ValueError)):
        CompareShow(a={"year": 2025}, b={})  # empty side
    with pytest.raises((ValidationError, ValueError)):
        CompareShow(a={"auction": 70}, b={"year": 2025})  # auction without its year
    with pytest.raises(ValidationError):
        CompareShow(a={"year": 2025}, b={"year": 2024}, digits=7)
    with pytest.raises(ValidationError):
        CompareShow(a={"year": 2025}, b={"year": 2024}, pattern="zebra")
    with pytest.raises(ValidationError):
        CompareShow(a={"year": 2025}, b={"year": 2024}, extra="nope")


def test_prefs_actions():
    from src.assistant.schema import PrefsApply, PrefsSave

    p = action_from_dict({"name": "prefs.save", "kind": "private", "digits": 4, "patterns": ["palindrome"], "budget_aed": 150000})
    assert p.kind == "private" and p.patterns == ["palindrome"]
    with pytest.raises((ValidationError, ValueError)):
        PrefsSave()  # nothing to save
    with pytest.raises((ValidationError, ValueError)):
        PrefsSave(digits=9)
    with pytest.raises((ValidationError, ValueError)):
        PrefsSave(patterns=["zebra"])
    with pytest.raises((ValidationError, ValueError)):
        PrefsSave(budget_aed=10)
    with pytest.raises((ValidationError, ValueError)):
        PrefsSave(target_date="tomorrow")
    assert action_from_dict({"name": "prefs.apply"}).tab is None
    assert PrefsApply(tab="compare").tab == "compare"
    with pytest.raises(ValidationError):
        PrefsApply(tab="settings")
    assert action_from_dict({"name": "prefs.clear"}).name == "prefs.clear"


def test_data_tools_schema():
    from src.assistant.schema import DataEstimate, DataMarketSummary

    m = action_from_dict({"name": "data.market_summary", "plate_type": "classic", "digits": 3, "year": 2025})
    assert m.plate_type == "classic" and m.year == 2025
    with pytest.raises(ValidationError):
        DataMarketSummary(digits=6)
    e = action_from_dict({"name": "data.estimate", "number": "7777", "date": "2026-10-01"})
    assert e.number == "7777"
    with pytest.raises((ValidationError, ValueError)):
        DataEstimate(number="abc")
    with pytest.raises((ValidationError, ValueError)):
        DataEstimate(number="123456")
    c = action_from_dict({"name": "data.compare_summary", "a": {"year": 2025}, "b": {"year": 2024}})
    assert c.a.year == 2025
    assert action_from_dict({"name": "data.prefs_echo", "prefs": {"kind": "private"}}).prefs == {"kind": "private"}
