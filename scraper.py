################################################################################################
# program :  scraper.py
# Author:    Roy Liu
# Date:      20 August 2026
#
# Fetches Australia Powerball draw results from the powerball.net year archive pages
# and stores any draws not already present in the database (incremental sync).
#
################################################################################################

import logging
import re
import time
from datetime import datetime

import requests
from bs4 import BeautifulSoup

import db

log = logging.getLogger(__name__)

_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
_DRAW_RE = re.compile(r"Draw\s+(\d+)")


def parse_archive_html(html):
    """Parse one archive page into a list of draw dicts.

    Each draw in the archive page is rendered as:
      <a class="archive-box" href="/australia/results/2026-08-20" ...>
        ... <strong>Draw 1579</strong>
        <div class="ball">3</div> ... <div class="powerball">20</div>
      </a>
    Invalid rows are skipped.
    """
    soup = BeautifulSoup(html, "html.parser")
    draws = []
    for box in soup.select("a.archive-box"):
        try:
            strong = box.find("strong")
            m = _DRAW_RE.search(strong.get_text()) if strong else None
            if not m:
                continue
            draw_number = int(m.group(1))

            href = box.get("href", "")
            dm = _DATE_RE.search(href)
            if not dm:
                continue
            draw_date = dm.group(1)

            main_balls = [int(b.get_text(strip=True)) for b in box.select("div.ball")]
            pb_el = box.select_one("div.powerball")
            if pb_el is None or not main_balls:
                continue
            powerball = int(pb_el.get_text(strip=True))

            # Basic sanity: 5-8 mains, unique, within plausible pool ranges.
            if not (5 <= len(main_balls) <= 8):
                continue
            if len(set(main_balls)) != len(main_balls):
                continue
            if any(b < 1 or b > 45 for b in main_balls):
                continue
            if powerball < 1 or powerball > 45:
                continue

            draws.append(
                {
                    "draw_number": draw_number,
                    "draw_date": draw_date,
                    "main_balls": sorted(main_balls),
                    "powerball": powerball,
                }
            )
        except (ValueError, AttributeError) as exc:
            log.warning("Skipping unparsable archive row: %s", exc)
    return draws


def fetch_year(year, source_cfg):
    """Download and parse the archive page for one year."""
    url = source_cfg["base_url"] + source_cfg["archive_path"].format(year=year)
    resp = requests.get(
        url,
        headers={"User-Agent": source_cfg.get("user_agent", "goPowerball/1.0")},
        timeout=30,
    )
    resp.raise_for_status()
    return parse_archive_html(resp.text)


def sync_draws(conn, config, progress=None):
    """Fetch all draws not already stored.

    Scans archive pages from the year of the latest stored draw (or
    source.first_year when the DB is empty) up to the current year.
    Returns the number of newly inserted draws.
    """
    source_cfg = config["source"]
    current_start = config.get("current_format_start_draw", 1144)

    latest = db.get_latest_draw(conn)
    if latest:
        start_year = int(latest["draw_date"][:4])
    else:
        start_year = int(source_cfg.get("first_year", 1996))
    current_year = datetime.now().year

    delay = float(source_cfg.get("request_delay_sec", 1.0))
    total_new = 0
    for year in range(start_year, current_year + 1):
        if progress:
            progress(f"Fetching archive {year} ...")
        try:
            draws = fetch_year(year, source_cfg)
        except requests.RequestException as exc:
            log.error("Failed to fetch archive %s: %s", year, exc)
            if progress:
                progress(f"Failed to fetch {year}: {exc}")
            continue
        inserted = db.upsert_draws(conn, draws, current_start)
        total_new += inserted
        log.info("Archive %s: %d draws found, %d new", year, len(draws), inserted)
        if year != current_year:
            time.sleep(delay)

    db.set_meta(conn, "last_sync_at", datetime.now().isoformat(timespec="seconds"))
    return total_new
