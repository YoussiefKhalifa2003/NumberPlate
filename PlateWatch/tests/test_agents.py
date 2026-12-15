"""The agent loop on a laptop's network: quick looks stay on time during a sweep, and a lost connection is ridden out."""

from __future__ import annotations

import subprocess
from datetime import timedelta
from types import SimpleNamespace

import pytest

from platewatch import fetch
from platewatch.agents.base import Agent
from platewatch.events import EventBus
from platewatch.fetch import Blocked, Busy, FetchError, Fetcher, Offline, Response
from platewatch.models import RawListing
from platewatch.plates import now_utc


def _raw(n: int) -> RawListing:
    return RawListing(site="xplate", site_id=str(n), url=f"https://xplate.com/{n}", city="abu dhabi", plate_type="private",
                      code="8", number=str(10000 + n), price=5000 + n)


class _Agent(Agent):
    """Five sweep pages; the newest page can gain a listing at any time."""

    site = "xplate"
    home = "https://xplate.com"
    monogram = "XP"

    def __init__(self, pages=5):
        super().__init__(SimpleNamespace(bus=EventBus()))
        self.newest = [1]
        self.pages = pages
        self.log: list[str] = []
        self.on_page = lambda page: None

    def quick(self, ctx):
        self.check_stop()
        self.log.append("quick")
        ctx.pages += 1
        self.handle(ctx, [_raw(n) for n in self.newest])

    def sweep(self, ctx):
        for page in range(1, self.pages + 1):
            self.check_stop()
            self.on_page(page)
            self.log.append(f"page {page}")
            ctx.pages += 1
            self.handle(ctx, [_raw(page * 100)])
            self._set(action=f"page {page}", progress={"done": page, "total": self.pages})
        ctx.complete = True


def test_quick_looks_keep_their_rhythm_during_a_sweep(fresh_db):
    agent = _Agent()
    fresh_db.set_baseline_done("xplate")
    agent.last_quick = now_utc()
    heard = []
    agent.manager.bus.publish = lambda kind, data: heard.append((kind, data.get("site_id") or data.get("number") or data.get("mode")))

    def on_page(page):
        if page == 3:  # five minutes have gone by and a new plate was posted meanwhile
            agent.last_quick = now_utc() - timedelta(minutes=6)
            agent.newest = [7, 1]

    agent.on_page = on_page
    agent._run_mode("sweep")
    assert agent.log == ["page 1", "page 2", "page 3", "quick", "page 4", "page 5"]
    assert fresh_db.last_good_run("xplate", "quick")["new"] == 2  # saved as a quick look of its own
    sweep = fresh_db.last_good_run("xplate", "sweep")
    assert sweep["pages"] == 5 and sweep["seen"] == 5
    assert now_utc() - agent.last_quick < timedelta(seconds=30)
    assert agent.looking is False and agent.current_mode is None
    # what the look saw counts as seen by the sweep: a listing re-posted to the top is not "missing"
    missed = {r["site_id"]: r["missed"] for r in fresh_db.conn().execute("SELECT site_id, missed FROM listings")}
    assert missed["7"] == 0 and missed["1"] == 0
    # the page hears about the new plate while the sweep is still running, not after it
    assert heard.index(("run", "quick")) < heard.index(("run", "sweep"))
    assert any(kind == "new" for kind, _ in heard[: heard.index(("run", "quick"))])


def test_the_card_says_what_the_agent_is_doing(fresh_db):
    agent = _Agent()
    agent.last_quick = now_utc() - timedelta(hours=1)
    states = []
    quick = agent.quick

    def spy(ctx):
        st = agent.status()
        states.append((st["state"], st["looking"], st["mode"]))
        quick(ctx)

    agent.quick = spy
    agent._run_mode("sweep")
    assert states == [("sweep", True, "sweep")]
    assert agent.status()["looking"] is False


def test_check_now_works_in_the_middle_of_a_sweep(fresh_db):
    agent = _Agent()
    agent.last_quick = now_utc()
    agent.on_page = lambda page: agent.run_now("quick") if page == 2 else None
    agent._run_mode("sweep")
    assert agent.log == ["page 1", "page 2", "quick", "page 3", "page 4", "page 5"]
    assert agent.pending is None


def test_a_bot_check_in_the_look_stops_the_sweep_too(fresh_db):
    agent = _Agent()
    agent.last_quick = now_utc()

    def blocked(ctx):
        raise Blocked("xplate.com showed a bot check")

    agent.quick = blocked
    agent.on_page = lambda page: setattr(agent, "last_quick", None) if page == 1 else None
    agent._run_mode("sweep")
    assert agent.blocked_reason and agent.log == ["page 1"]
    assert agent.last_sweep is None and agent.looking is False


def test_a_stopped_agent_says_how_old_its_listings_are(fresh_db):
    agent = _Agent()
    agent._run_mode("quick")
    read = agent.status()["data_at"]

    def blocked(ctx):
        raise Blocked("xplate.com showed a bot check")

    agent.quick = blocked
    agent._run_mode("quick")
    assert agent.blocked_reason and read and agent.status()["data_at"] == read
    assert agent.status()["next_quick"] is None and agent.status()["next_sweep"] is None


# ---------------------------------------------------------------- the network


@pytest.fixture()
def fetcher(fresh_db, monkeypatch):
    f = Fetcher("xplate", delay_seconds=0)
    f.slept = []
    monkeypatch.setattr(f, "_pause", lambda s: f.slept.append(s))
    monkeypatch.setattr(f, "allowed", lambda url: True)
    f.told = []
    f.on_wait = lambda why, seconds: f.told.append(why)
    return f


def _answers(monkeypatch, f, items):
    items = list(items)

    def run(args, *, count=True):
        item = items.pop(0)
        if isinstance(item, Exception):
            raise item
        return Response(status=item, text="page", url="u", seconds=0)

    monkeypatch.setattr(f, "_run", run)
    return items


def test_waits_out_a_lost_connection_and_carries_on(fetcher, monkeypatch):
    left = _answers(monkeypatch, fetcher, [Offline("no")] * 6 + [200])
    assert fetcher.get("https://xplate.com/").status == 200
    assert fetcher.slept == [5, 10, 15, 30, 30, 30] and not left
    assert fetcher.told == ["offline"] * 6 + [None]


def test_gives_up_after_half_an_hour_without_a_connection(fetcher, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(fetch.time, "time", lambda: clock[0])
    monkeypatch.setattr(fetcher, "_pause", lambda s: clock.__setitem__(0, clock[0] + s))

    def run(args, *, count=True):
        raise Offline("no")

    monkeypatch.setattr(fetcher, "_run", run)
    with pytest.raises(Offline):
        fetcher.get("https://xplate.com/")
    assert clock[0] - 1000 > fetch.OFFLINE_GIVE_UP_S


def test_a_page_that_breaks_off_is_asked_for_again(fetcher, monkeypatch):
    _answers(monkeypatch, fetcher, [FetchError("timed out"), FetchError("timed out"), 200])
    assert fetcher.get("https://xplate.com/").status == 200
    assert fetcher.slept == [5, 20]
    _answers(monkeypatch, fetcher, [FetchError("a"), FetchError("b"), FetchError("c")])
    with pytest.raises(FetchError, match="c"):
        fetcher.get("https://xplate.com/")


def test_a_busy_site_is_left_alone(fetcher, monkeypatch):
    left = _answers(monkeypatch, fetcher, [522, 522, 200])  # overloaded for a moment: wait, then the same page
    assert fetcher.get("https://xplate.com/").status == 200 and fetcher.slept == [60, 180] and not left
    assert fetcher.told == ["busy", "busy", None]
    _answers(monkeypatch, fetcher, [522] * 4)
    with pytest.raises(Busy):
        fetcher.get("https://xplate.com/")
    left = _answers(monkeypatch, fetcher, [429, 200])
    with pytest.raises(Busy) as too_fast:
        fetcher.get("https://xplate.com/")
    assert too_fast.value.retry_after == 600 and left == [200]  # no second try when asked to slow down


def test_curl_results_are_read_right(fresh_db, monkeypatch):
    f = Fetcher("xplate", delay_seconds=0)

    def curl(code, out, err=b""):
        monkeypatch.setattr(fetch.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, code, out, err))

    curl(0, b"200 0.031 https://xplate.com/en?city=abu dhabi")
    r = f._run(["x"])
    assert r.status == 200 and r.url == "https://xplate.com/en?city=abu dhabi"
    curl(6, b"000 0.000000 https://xplate.com/", b"curl: (6) Could not resolve host")
    with pytest.raises(Offline):
        f._run(["x"])
    curl(28, b"000 0.000000 https://xplate.com/", b"curl: (28) Connection timed out")
    with pytest.raises(Offline):
        f._run(["x"])
    curl(28, b"200 0.040000 https://xplate.com/", b"curl: (28) Operation timed out")  # half a page is not a page
    with pytest.raises(FetchError) as slow:
        f._run(["x"])
    assert not isinstance(slow.value, Offline)


def test_robots_that_cannot_be_read_is_not_permission(fresh_db, monkeypatch):
    f = Fetcher("xplate", delay_seconds=0)
    monkeypatch.setattr(f, "_pause", lambda s: None)
    _answers(monkeypatch, f, [FetchError("x")] * 3)
    with pytest.raises(FetchError):
        f.get("https://xplate.com/")
    assert not f._robots  # and it is asked again next time


def test_agent_shows_no_connection_and_then_goes_on(fresh_db):
    agent = _Agent()
    agent._set("sweep", "page 3", {"done": 3, "total": 5})
    agent._held_up("offline", 5)
    agent._held_up("busy", 60)
    assert agent.status()["state"] == "waiting" and agent.status()["retry_at"]
    agent._held_up("offline", 5)
    assert agent.status()["state"] == "offline"
    agent._held_up(None, 0)
    st = agent.status()
    assert st["retry_at"] is None
    assert (st["state"], st["action"], st["progress"]) == ("sweep", "page 3", {"done": 3, "total": 5})
    # given up after half an hour: a short wait, not the long one for a busy site
    agent.sweep = lambda ctx: (_ for _ in ()).throw(Offline("no"))
    agent._run_mode("sweep")
    assert agent.busy_why[0] == "offline" and agent.status()["retry_at"]
    agent.run_now("quick")
    assert agent.busy_until == 0
