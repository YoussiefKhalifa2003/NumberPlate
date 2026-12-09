import os
import pathlib
import sys
import tempfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="platewatch_test_")
os.environ["PLATEWATCH_DATA"] = _TMP

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("PLATEWATCH_DATA", str(tmp_path))
    from platewatch import db, settings

    settings.reset_cache()
    db.init(tmp_path / "test.db")
    yield db
    settings.reset_cache()
