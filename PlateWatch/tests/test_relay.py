"""xplate, read by the office PC and shown live on a Mac: what one sends is what the other shows."""

from __future__ import annotations

import gzip
import json
import shutil
import subprocess
from datetime import timedelta
from types import SimpleNamespace

import pytest

from platewatch import db, relay, settings
from platewatch.agents.base import Agent
from platewatch.events import EventBus
from platewatch.fetch import Blocked
from platewatch.models import RawListing, validate
from platewatch.plates import iso, now_utc


def _rows(*specs):
    out = []
    for n, price in specs:
        row, why = validate(RawListing(site="xplate", site_id=str(n), url=f"https://xplate.com/{n}", city="abu dhabi", plate_type="private",
                                       code="8", number=str(10000 + n), price=price, views=100 + n))
        assert row, why
        out.append(row)
    return out


def _table(sql):
    return [tuple(r) for r in db.conn().execute(sql)]


LISTINGS = f"SELECT site, {', '.join(db._SHARED)} FROM listings ORDER BY site_id"
EVENTS = "SELECT e.ts, e.site, l.site_id, e.plate_key, e.kind, e.old_value, e.new_value FROM events e JOIN listings l ON l.id = e.listing_id ORDER BY e.id"


class _Mac(Agent):
    site, home, monogram = "xplate", "https://xplate.com", "XP"

    def __init__(self):
        super().__init__(SimpleNamespace(bus=EventBus()))
        self.heard = []
        self.manager.bus.publish = lambda kind, data: self.heard.append((kind, data.get("number")))

    def quick(self, ctx):
        raise AssertionError("the Mac must never ask xplate itself")

    sweep = quick


@pytest.fixture()
def two(tmp_path, monkeypatch):
    """Two databases that start the same: the office's, and the Mac's copy of it (the snapshot in demo/seed)."""
    monkeypatch.setenv("PLATEWATCH_DATA", str(tmp_path))
    settings.reset_cache()
    office, mac = tmp_path / "office.db", tmp_path / "mac.db"
    db.init(office)
    db.set_baseline_done("xplate")
    db.apply_listings("xplate", _rows((1, 5000), (2, 6000), (3, 7000)))
    db.conn().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    shutil.copy(office, mac)
    yield SimpleNamespace(office=lambda: db.init(office), mac=lambda: db.init(mac))
    settings.reset_cache()


def _sent(status=None, hours=48):
    now = now_utc()
    status = {"last_quick": iso(now), "next_quick": iso(now + timedelta(minutes=5)), "data_at": iso(now), **(status or {})}
    return json.loads(gzip.decompress(relay.pack(status)))


def test_the_mac_ends_up_with_exactly_what_the_office_has(two):
    two.office()
    db.apply_listings("xplate", _rows((4, 8000), (1, 4500)))  # a new plate, a price cut
    db.mark_unseen("xplate", {"1", "3", "4"}), db.mark_unseen("xplate", {"1", "3", "4"})  # plate 2 is gone
    db.run_finish(db.run_start("xplate", "quick"), status="ok", pages=2, seen=2, new=1, changed=1, rejected=0, errors=0)
    sent, listings, events = _sent(), _table(LISTINGS), _table(EVENTS)
    two.mac()
    news = db.share_in("xplate", sent)
    assert [(n["kind"], n["number"]) for n in news] == [("new", "10004"), ("price", "10001"), ("gone", "10002")]
    assert news[1]["old_price"] == 5000 and news[1]["price"] == 4500
    assert _table(LISTINGS) == listings and _table(EVENTS) == events
    assert db.last_good_run("xplate", "quick")["seen"] == 2
    assert db.share_in("xplate", sent) == [] and _table(EVENTS) == events  # the same file again changes nothing


def test_other_sites_are_never_touched(two):
    two.mac()
    row = _rows((9, 9000))[0]
    db.apply_listings("licenseplate", [row | {"url": "https://licenseplate.ae/9"}])
    before = _table("SELECT * FROM listings WHERE site = 'licenseplate'")
    two.office()
    db.apply_listings("xplate", _rows((9, 3000)))
    sent = _sent()
    two.mac()
    db.share_in("xplate", sent)
    assert _table("SELECT * FROM listings WHERE site = 'licenseplate'") == before


def test_the_mac_shows_the_office_look_as_live(two, monkeypatch):
    two.office()
    db.apply_listings("xplate", _rows((4, 8000)))
    sent = _sent()
    two.mac()
    mac = _Mac()
    monkeypatch.setattr(mac.receiver, "fetch", lambda: sent)
    mac._through_the_office()
    st = mac.status()
    assert st["state"] == "idle" and st["office"] == {"why": None, "key": False} and st["blocked"] is None
    assert st["last_quick"] == sent["agent"]["last_quick"] and st["next_quick"] == sent["agent"]["next_quick"]
    assert ("new", "10004") in mac.heard


def test_old_news_is_not_called_live(two, monkeypatch):
    two.office()
    old = iso(now_utc() - timedelta(minutes=40))
    sent = _sent({"last_quick": old, "data_at": old})
    two.mac()
    mac = _Mac()
    monkeypatch.setattr(mac.receiver, "fetch", lambda: sent)
    mac._through_the_office()
    st = mac.status()
    assert st["state"] == "away" and st["office"]["why"] == relay.NOTHING and st["next_quick"] is None and st["data_at"] == old


def test_one_missed_answer_is_not_an_outage_but_a_missing_key_is(two, monkeypatch):
    two.office()
    sent = _sent()
    two.mac()
    mac = _Mac()
    monkeypatch.setattr(mac.receiver, "fetch", lambda: sent)
    mac._through_the_office()

    def off(why):
        def fetch():
            raise relay.RelayOff(why)
        return fetch

    monkeypatch.setattr(mac.receiver, "fetch", off(relay.NO_LINK))
    mac._through_the_office()
    assert mac.state == "idle"
    mac.office["agent"]["last_quick"] = iso(now_utc() - timedelta(hours=1))
    mac._through_the_office()
    assert mac.state == "offline"
    monkeypatch.setattr(mac.receiver, "fetch", off(relay.NO_KEY))
    mac._through_the_office()
    assert mac.state == "away" and mac.status()["office"]["why"] == "key"


def test_who_goes_through_the_office(two, monkeypatch):
    two.mac()
    monkeypatch.setattr(relay.sys, "platform", "win32")
    assert not relay.from_office("xplate")
    mac = _Mac()

    def refused(ctx):
        raise Blocked("xplate.com showed a bot check")

    monkeypatch.setattr(mac, "quick", refused, raising=False)
    mac._run_mode("quick")
    assert relay.from_office("xplate") and not relay.from_office("licenseplate")
    settings.update({"share": {"send": True}})  # the office PC itself always reads the site
    assert not relay.from_office("xplate")
    settings.update({"share": {"send": False}})
    db.meta_set("from_office:xplate", None)
    monkeypatch.setattr(relay.sys, "platform", "darwin")
    assert relay.from_office("xplate") and not relay.from_office("autotraders")


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_sending_replaces_one_commit_on_its_own_branch(two, tmp_path):
    there = tmp_path / "github.git"
    subprocess.run(["git", "init", "--bare", "-q", str(there)], check=True)
    relay.publish(b"first", str(there))
    newest = relay.publish(b"second", str(there))
    git = lambda *a: subprocess.run(["git", f"--git-dir={there}", *a], capture_output=True, text=True, check=True).stdout  # noqa: E731
    assert git("for-each-ref", "--format=%(refname)").split() == [f"refs/heads/{relay.BRANCH}"]
    assert git("rev-list", "--count", relay.BRANCH).strip() == "1" and git("rev-parse", relay.BRANCH).strip() == newest
    assert git("show", f"{relay.BRANCH}:{relay.FILE}") == "second"


def test_asking_github_with_and_without_a_key(two, monkeypatch):
    two.office()
    blob, sha, asked = relay.pack({"last_quick": iso(now_utc())}), "a" * 40, []

    def github(private):
        def ask(url, headers):
            asked.append((url, headers))
            if "api.github.com" in url:
                if headers.get("Authorization") != "Bearer github_pat_good":
                    return 401, {}, b""
                return (304, {}, b"") if headers.get("If-None-Match") else (200, {"etag": 'W/"abc"'}, blob)
            if private:
                return 401, {}, b""
            if "info/refs" in url:
                return 200, {}, f"003f{'b' * 40} refs/heads/main\n0045{sha} refs/heads/{relay.BRANCH}\n0000".encode()
            return (200, {}, blob) if sha in url else (404, {}, b"")
        return ask

    monkeypatch.setattr(relay, "_ask", github(private=False))
    r = relay.Receiver()
    assert r.fetch()["site"] == "xplate" and r.fetch() is None
    monkeypatch.setattr(relay, "_ask", github(private=True))  # made private later on
    r.forget()
    with pytest.raises(relay.RelayOff) as off:
        r.fetch()
    assert off.value.why == relay.NO_KEY
    relay.save_key("github_pat_bad")
    with pytest.raises(relay.RelayOff) as off:
        r.fetch()
    assert off.value.why == relay.NO_KEY
    monkeypatch.setattr(relay, "_ask", github(private=False))
    assert r.fetch()["site"] == "xplate"  # an expired key does not get in the way while the project is public
    monkeypatch.setattr(relay, "_ask", github(private=True))
    r.forget()
    relay.save_key("github_pat_good")
    assert r.fetch()["site"] == "xplate" and r.fetch() is None
    assert asked[-1][1]["If-None-Match"] == 'W/\\"abc\\"'


def test_nothing_private_is_sent(two):
    two.office()
    sent = _sent()
    assert set(sent) == {"version", "site", "sent_at", "agent", "rows", "events", "runs"}
    assert set(sent["rows"][0]) == set(db._SHARED)
