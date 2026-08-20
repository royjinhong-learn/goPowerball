"""Unit tests for scraper.parse_archive_html."""

import scraper

ARCHIVE_HTML = """
<html><body>
<a class="archive-box" href="/australia/results/2026-08-20" title="Draw 1579">
  August 20<sup>th</sup> 2026 - <strong>Draw 1579</strong>
  <div class="balls balls-alt small">
    <div class="ball">3</div>
    <div class="ball">9</div>
    <div class="ball">11</div>
    <div class="ball">13</div>
    <div class="ball">14</div>
    <div class="ball">22</div>
    <div class="ball">29</div>
    <div class="powerball">20</div>
  </div>
</a>
<a class="archive-box" href="/australia/results/2018-03-29" title="Draw 1141">
  March 29<sup>th</sup> 2018 - <strong>Draw 1141</strong>
  <div class="balls balls-alt small">
    <div class="ball">4</div>
    <div class="ball">7</div>
    <div class="ball">8</div>
    <div class="ball">10</div>
    <div class="ball">14</div>
    <div class="ball">16</div>
    <div class="powerball">10</div>
  </div>
</a>
<a class="archive-box" href="/australia/results/2026-08-99">
  Bogus row - <strong>Draw 9999</strong>
  <div class="ball">1</div>
</a>
</body></html>
"""


def test_parses_current_era_draw():
    draws = scraper.parse_archive_html(ARCHIVE_HTML)
    current = [d for d in draws if d["draw_number"] == 1579]
    assert len(current) == 1
    d = current[0]
    assert d["draw_date"] == "2026-08-20"
    assert d["main_balls"] == [3, 9, 11, 13, 14, 22, 29]
    assert d["powerball"] == 20


def test_parses_legacy_six_ball_draw():
    draws = scraper.parse_archive_html(ARCHIVE_HTML)
    legacy = [d for d in draws if d["draw_number"] == 1141]
    assert len(legacy) == 1
    assert legacy[0]["main_balls"] == [4, 7, 8, 10, 14, 16]
    assert legacy[0]["powerball"] == 10


def test_skips_invalid_rows():
    draws = scraper.parse_archive_html(ARCHIVE_HTML)
    assert all(d["draw_number"] != 9999 for d in draws)
    assert len(draws) == 2


def test_empty_page_returns_empty_list():
    assert scraper.parse_archive_html("<html><body></body></html>") == []
