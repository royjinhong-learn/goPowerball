"""Unit tests for the db layer."""

import db

CURRENT_START = 1144

SAMPLE_DRAWS = [
    {"draw_number": 1143, "draw_date": "2018-04-12",
     "main_balls": [14, 16, 18, 31, 32, 33], "powerball": 17},
    {"draw_number": 1144, "draw_date": "2018-04-19",
     "main_balls": [4, 5, 9, 13, 25, 32, 33], "powerball": 7},
    {"draw_number": 1579, "draw_date": "2026-08-20",
     "main_balls": [3, 9, 11, 13, 14, 22, 29], "powerball": 20},
]


def make_conn(tmp_path):
    return db.connect(str(tmp_path / "test.db"))


def test_upsert_inserts_and_is_idempotent(tmp_path):
    conn = make_conn(tmp_path)
    inserted = db.upsert_draws(conn, SAMPLE_DRAWS, CURRENT_START)
    assert inserted == 3
    again = db.upsert_draws(conn, SAMPLE_DRAWS, CURRENT_START)
    assert again == 0
    assert db.get_draw_count(conn) == 3


def test_era_classification(tmp_path):
    conn = make_conn(tmp_path)
    db.upsert_draws(conn, SAMPLE_DRAWS, CURRENT_START)
    draws = {d["draw_number"]: d for d in db.get_draws(conn)}
    assert draws[1143]["era"] == "legacy"
    assert draws[1144]["era"] == "current"
    assert draws[1579]["era"] == "current"
    assert len(db.get_draws(conn, era="current")) == 2


def test_latest_and_range(tmp_path):
    conn = make_conn(tmp_path)
    db.upsert_draws(conn, SAMPLE_DRAWS, CURRENT_START)
    latest = db.get_latest_draw(conn)
    assert latest["draw_number"] == 1579
    assert latest["main_balls"] == [3, 9, 11, 13, 14, 22, 29]
    first, last = db.get_draw_date_range(conn)
    assert (first, last) == ("2018-04-12", "2026-08-20")


def test_frequencies(tmp_path):
    conn = make_conn(tmp_path)
    db.upsert_draws(conn, SAMPLE_DRAWS, CURRENT_START)
    mb_freq, mb_max = db.main_frequencies(conn, era="current")
    assert mb_freq[13] == 2          # in draws 1144 and 1579
    assert mb_freq[14] == 1          # legacy draw excluded
    assert mb_max == 33
    pb_freq, pb_max = db.powerball_frequencies(conn, era="current")
    assert pb_freq == {7: 1, 20: 1}
    assert pb_max == 20


def test_draws_pagination(tmp_path):
    conn = make_conn(tmp_path)
    db.upsert_draws(conn, SAMPLE_DRAWS, CURRENT_START)
    page1 = db.get_draws_page(conn, limit=2, offset=0)
    page2 = db.get_draws_page(conn, limit=2, offset=2)
    assert [d["draw_number"] for d in page1] == [1579, 1144]  # newest first
    assert [d["draw_number"] for d in page2] == [1143]
    assert db.get_draws_page(conn, limit=2, offset=10) == []


def test_analysis_roundtrip_and_meta(tmp_path):
    conn = make_conn(tmp_path)
    db.save_analysis(conn, "test-model", 100, {"total_tokens": 42}, "# Result\nHello")
    latest = db.get_latest_analysis(conn)
    assert latest["model"] == "test-model"
    assert latest["draws_analyzed"] == 100
    assert "Hello" in latest["result_markdown"]

    assert db.get_meta(conn, "missing") is None
    db.set_meta(conn, "last_sync_at", "2026-08-20T10:00:00")
    assert db.get_meta(conn, "last_sync_at") == "2026-08-20T10:00:00"
    db.set_meta(conn, "last_sync_at", "2026-08-20T11:00:00")
    assert db.get_meta(conn, "last_sync_at") == "2026-08-20T11:00:00"
