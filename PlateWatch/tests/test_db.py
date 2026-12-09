from platewatch.models import RawListing, validate


def _row(site="xplate", site_id="1", code="8", number="11944", price=45000, views=None, plate_type="private"):
    row, reason = validate(
        RawListing(site=site, site_id=site_id, url=f"https://{site}/{site_id}", city="abu dhabi",
                   plate_type=plate_type, code=code, number=number, price=price, views=views)
    )
    assert reason is None
    return row


def test_first_sweep_is_baseline_then_new(fresh_db):
    db = fresh_db
    out = db.apply_listings("xplate", [_row(site_id="1"), _row(site_id="2", number="2206")])
    assert out["new"] == [] and out["seen"] == 2  # baseline: already listed, not "new"
    db.set_baseline_done("xplate")
    out = db.apply_listings("xplate", [_row(site_id="3", number="77017", code="17")])
    assert len(out["new"]) == 1
    s = db.summary()
    assert s["plates"] == 3 and s["new_hour"] == 1


def test_price_change_and_back(fresh_db):
    db = fresh_db
    db.set_baseline_done("xplate")
    db.apply_listings("xplate", [_row(price=45000)])
    out = db.apply_listings("xplate", [_row(price=40000)])
    assert out["price"][0]["old_price"] == 45000 and out["price"][0]["price"] == 40000
    detail = db.plate_detail("private:8:11944")
    assert [e["kind"] for e in detail["events"]] == ["new", "price"]


def test_gone_after_two_missed_sweeps(fresh_db):
    db = fresh_db
    db.set_baseline_done("xplate")
    db.apply_listings("xplate", [_row(site_id="1"), _row(site_id="2", number="2206")])
    assert db.mark_unseen("xplate", {"1"}) == []  # first miss: just a strike
    gone = db.mark_unseen("xplate", {"1"})
    assert [g["number"] for g in gone] == ["2206"]
    assert db.summary()["gone_today"] == 1
    out = db.apply_listings("xplate", [_row(site_id="2", number="2206")])
    assert len(out["back"]) == 1


def test_plates_merge_across_sites(fresh_db):
    db = fresh_db
    db.apply_listings("xplate", [_row(site="xplate", site_id="1", price=50000, views=1200)])
    db.apply_listings("autotraders", [_row(site="autotraders", site_id="9", price=45000)])
    data = db.plates({"status": "active"})
    assert data["total"] == 1
    p = data["rows"][0]
    assert p["price"] == 45000 and p["price_max"] == 50000 and p["sites"] == ["autotraders", "xplate"] and p["views"] == 1200


def test_filters_and_desk_join(fresh_db):
    db = fresh_db
    db.apply_listings("xplate", [_row(site_id="1", code="8", number="11944", price=45000), _row(site_id="2", code="50", number="76625", price=2999)])
    assert db.plates({"category": "50"})["total"] == 1
    assert db.plates({"q": "119"})["rows"][0]["number"] == "11944"
    assert db.plates({"max_price": 10000})["rows"][0]["number"] == "76625"
    db.desk_set("private:8:11944", low=2900, mid=4000, high=6100)
    rows = db.plates({"sort": "gap"}, with_desk=True)["rows"]
    assert rows[0]["number"] == "11944" and round(rows[0]["gap"], 2) == 11.25
    assert "desk_mid" not in db.plates({}, with_desk=False)["rows"][0]


def test_rejects_count_once(fresh_db):
    db = fresh_db
    assert db.add_reject("buyanycar", "571", "https://x", "category_hidden", "code '?'") is True
    assert db.add_reject("buyanycar", "571", "https://x", "category_hidden", "code '?'") is False
    rows = db.rejects()
    assert rows[0]["times"] == 2 and rows[0]["reason_label"] == "Seller hid the category"


def test_category_summary_and_most_watched(fresh_db):
    db = fresh_db
    db.apply_listings("xplate", [_row(site_id=str(i), number=str(10000 + i), price=10000 + i * 1000, views=i * 10) for i in range(1, 8)])
    cats = db.category_summary()
    assert cats[0]["category"] == "8" and cats[0]["count"] == 7 and cats[0]["median"] == 14000
    watched = db.most_watched(3)
    assert [w["views"] for w in watched] == [70, 60, 50]
    assert watched[0]["gained_today"] is None  # needs a view count from a few hours ago


def test_moved_filter_and_recent_sorts(fresh_db):
    db = fresh_db
    db.set_baseline_done("xplate")
    db.apply_listings("xplate", [_row(site_id="1", number="11944", price=45000), _row(site_id="2", number="2206", price=90000)])
    db.apply_listings("xplate", [_row(site_id="1", number="11944", price=40000)])
    moved = db.plates({"moved": "1", "sort": "changed"})
    assert moved["total"] == 1 and moved["rows"][0]["number"] == "11944" and moved["rows"][0]["last_change"]
    db.mark_unseen("xplate", {"1"})
    db.mark_unseen("xplate", {"1"})
    gone = db.plates({"status": "gone", "sort": "gone"})
    assert gone["total"] == 1 and gone["rows"][0]["number"] == "2206" and gone["rows"][0]["gone"]


def test_just_in_one_card_per_plate_and_no_bumps(fresh_db):
    db = fresh_db
    db.set_baseline_done("xplate")
    db.set_baseline_done("autotraders")
    db.apply_listings("xplate", [_row(site="xplate", site_id="1", number="11944")])
    db.apply_listings("autotraders", [_row(site="autotraders", site_id="7", number="11944")])
    db.apply_listings("xplate", [_row(site="xplate", site_id="2", number="2206")])
    keys = [r["plate_key"] for r in db.just_in(10)]
    assert keys.count("private:8:11944") == 1 and "private:8:2206" in keys


def test_days_listed_only_from_real_dates(fresh_db):
    db = fresh_db
    db.apply_listings("xplate", [_row(site_id="1"), _row(site_id="2", number="2206")])  # xplate: no listed dates
    cats = db.category_summary()
    assert cats[0]["count"] == 2 and cats[0]["median_days"] is None and cats[0]["median"] == 45000


def test_listing_that_passes_later_leaves_kept_out(fresh_db):
    db = fresh_db
    db.add_reject("licenseplate", "57119", "https://x", "bad_price", "code '11'")
    assert db.summary()["kept_out_total"] == 1
    db.clear_rejects("licenseplate", ["57119"])
    assert db.summary()["kept_out_total"] == 0 and db.rejects() == []


def test_gone_tile_counts_plates_not_listings(fresh_db):
    db = fresh_db
    db.set_baseline_done("xplate")
    db.set_baseline_done("autotraders")
    db.apply_listings("xplate", [_row(site="xplate", site_id="1", number="11944")])
    db.apply_listings("autotraders", [_row(site="autotraders", site_id="9", number="11944")])
    db.mark_unseen("xplate", set())
    db.mark_unseen("xplate", set())  # gone from xplate, still on autotraders
    assert db.summary()["gone_today"] == 0
    assert db.plates({"status": "gone"})["total"] == 0
    db.mark_unseen("autotraders", set())
    db.mark_unseen("autotraders", set())  # now gone everywhere
    assert db.summary()["gone_today"] == 1
    assert db.plates({"status": "gone"})["total"] == 1


def test_today_views_match_the_live_tiles(fresh_db):
    from datetime import timedelta

    from platewatch.plates import iso, now_utc

    db = fresh_db
    db.set_baseline_done("xplate")
    db.apply_listings("xplate", [_row(site_id="1", number="11944", price=45000), _row(site_id="2", number="2206", price=90000),
                                 _row(site_id="3", number="77017", code="17"), _row(site_id="4", number="5233", code="13")])
    db.apply_listings("xplate", [_row(site_id="1", number="11944", price=40000), _row(site_id="2", number="2206", price=80000)])
    old = iso(now_utc() - timedelta(days=3))
    with db.tx() as con:  # one change and one gone happened three days ago
        con.execute("UPDATE listings SET last_price_change = ? WHERE site_id = '2'", (old,))
        con.execute("UPDATE events SET ts = ? WHERE kind = 'price' AND listing_id = (SELECT id FROM listings WHERE site_id = '2')", (old,))
    db.mark_unseen("xplate", {"1", "2"})
    db.mark_unseen("xplate", {"1", "2"})  # 77017 and 5233 gone now
    with db.tx() as con:
        con.execute("UPDATE listings SET gone_at = ? WHERE site_id = '3'", (old,))
    s = db.summary()
    assert s["price_changes_today"] == 1 == db.plates({"moved": True, "status": "all", "days": 1})["total"]
    assert db.plates({"moved": True, "status": "all"})["total"] == 2
    assert s["gone_today"] == 1 == db.plates({"status": "gone", "days": 1})["total"]
    assert db.plates({"status": "gone"})["total"] == 2
    assert db.plates({"new": True, "days": 7})["total"] == db.plates({"new": True})["total"]


def test_repost_is_not_a_new_plate(fresh_db):
    db = fresh_db
    db.set_baseline_done("xplate")
    out = db.apply_listings("xplate", [_row(site_id="1", number="2120", code="14", price=139000)])
    assert len(out["new"]) == 1
    # an hour later the seller re-posts the same plate under a new listing id
    out = db.apply_listings("xplate", [_row(site_id="1", number="2120", code="14", price=139000), _row(site_id="2", number="2120", code="14", price=139000)])
    assert out["new"] == [] and out["back"] == []
    assert db.summary()["new_today"] == 1
    assert [r["plate_key"] for r in db.just_in(10)] == ["private:14:2120"]
    # the old listing disappears: the plate is still for sale, so nothing is "gone"
    db.mark_unseen("xplate", {"2"})
    assert db.mark_unseen("xplate", {"2"}) == []
    assert db.summary()["gone_today"] == 0
    kinds = [e["kind"] for e in db.plate_detail("private:14:2120")["events"]]
    assert kinds == ["new", "listed", "delisted"]
    assert [f["kind"] for f in db.feed(10)] == ["new"]
    # the last listing goes: now the plate is gone, once
    db.mark_unseen("xplate", set())
    gone = db.mark_unseen("xplate", set())
    assert [g["number"] for g in gone] == ["2120"] and db.summary()["gone_today"] == 1
    # and a fresh listing of the same plate later is "back", not "new"
    out = db.apply_listings("xplate", [_row(site_id="3", number="2120", code="14", price=125000)])
    assert out["new"] == [] and len(out["back"]) == 1
    assert [f["kind"] for f in db.feed(10)] == ["back"]  # one item per plate, the latest


def test_change_count_follows_what_the_workbook_shows(fresh_db):
    db = fresh_db
    start = db.change_count()
    db.apply_listings("autotraders", [_row(site="autotraders", site_id="9", number="5233", code="13")])
    assert db.change_count() == start + 1  # a first sweep's listings count too
    db.set_baseline_done("xplate")
    db.apply_listings("xplate", [_row(site_id="1", views=10), _row(site_id="2", number="2206")])
    assert db.change_count() == start + 3  # two listings added
    db.apply_listings("xplate", [_row(site_id="1", views=99), _row(site_id="2", number="2206")])
    assert db.change_count() == start + 3  # new view counts and "last seen" are not changes
    db.apply_listings("xplate", [_row(site_id="1", price=40000, views=99)])
    assert db.change_count() == start + 4  # a price change
    db.mark_unseen("xplate", {"1"})
    assert db.change_count() == start + 4  # a first miss is only a strike
    db.mark_unseen("xplate", {"1"})
    assert db.change_count() == start + 5  # gone
    db.apply_listings("xplate", [_row(site_id="2", number="2206")])
    assert db.change_count() == start + 6  # back


def test_migration_relabels_old_reposts(tmp_path):
    import sqlite3

    from platewatch import db

    path = tmp_path / "old.db"
    db.init(path)
    db.set_baseline_done("xplate")
    db.apply_listings("xplate", [_row(site_id="1", number="2120", code="14")])
    db.apply_listings("xplate", [_row(site_id="2", number="2120", code="14")])
    db.mark_unseen("xplate", {"2"})
    db.mark_unseen("xplate", {"2"})
    # rewrite history the way the old code recorded it, then reopen the database
    con = sqlite3.connect(path)
    con.execute("UPDATE events SET kind = 'new' WHERE kind = 'listed'")
    con.execute("UPDATE events SET kind = 'gone' WHERE kind = 'delisted'")
    con.execute("UPDATE listings SET fresh_at = first_seen")
    con.execute("PRAGMA user_version = 0")
    con.commit()
    con.close()
    db.init(path)
    kinds = [e["kind"] for e in db.plate_detail("private:14:2120")["events"]]
    assert kinds == ["new", "listed", "delisted"]
    assert db.summary()["new_today"] == 1 and db.summary()["gone_today"] == 0
