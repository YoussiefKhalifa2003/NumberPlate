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
