################################################################################################
# program :  app.py
# Author:    Roy Liu
# Date:      20 August 2026
#
# goPowerball web UI: Flask dashboard showing the stored Australia Powerball
# draw history, frequency statistics and AI (LLM) bias analysis with a
# suggested line for the next draw.
#
# On startup the app performs an incremental sync: it fetches from the
# configured gaming site all previous draws not already stored locally.
#
################################################################################################

import logging

import markdown
from flask import Flask, flash, redirect, render_template, request, url_for

import db
import llm
import scraper

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = "goPowerball-dev-key"  # only used for flash messages

CONFIG = db.load_config()


def get_conn():
    return db.connect(CONFIG["database"])


def render_md(text):
    return markdown.markdown(text or "", extensions=["tables", "fenced_code"])


@app.template_filter("md")
def md_filter(text):
    return render_md(text)


def startup_sync():
    """Fetch all previous draws not already fetched. Runs once at app start."""
    conn = get_conn()
    try:
        new = scraper.sync_draws(conn, CONFIG, progress=lambda m: log.info("%s", m))
        log.info("Startup sync complete: %d new draw(s) stored.", new)
    finally:
        conn.close()


@app.route("/")
def index():
    conn = get_conn()
    try:
        latest = db.get_latest_draw(conn)
        count = db.get_draw_count(conn)
        first_date, last_date = db.get_draw_date_range(conn)
        last_sync = db.get_meta(conn, "last_sync_at")

        mb_freq, mb_max = db.main_frequencies(conn, era="current")
        pb_freq, pb_max = db.powerball_frequencies(conn, era="current")

        current_start = CONFIG.get("current_format_start_draw", 1144)
        current_count = conn.execute(
            "SELECT COUNT(*) FROM draws WHERE era = 'current'"
        ).fetchone()[0]

        latest_analysis = db.get_latest_analysis(conn)
        analyses = db.get_analyses(conn, limit=10)

        models = [m["name"] for m in CONFIG.get("models", [])]
        default_model = CONFIG.get("analysis", {}).get(
            "default_model", models[0] if models else None
        )
    finally:
        conn.close()

    return render_template(
        "index.html",
        latest=latest,
        count=count,
        first_date=first_date,
        last_date=last_date,
        last_sync=last_sync,
        mb_freq=mb_freq,
        mb_max=max(mb_max, 35),
        pb_freq=pb_freq,
        pb_max=max(pb_max, 20),
        current_start=current_start,
        current_count=current_count,
        latest_analysis=latest_analysis,
        analyses=analyses,
        models=models,
        default_model=default_model,
    )


@app.route("/history")
def history():
    per_page = 100
    conn = get_conn()
    try:
        total = db.get_draw_count(conn)
        pages = max((total + per_page - 1) // per_page, 1)
        page = min(max(request.args.get("page", 1, type=int), 1), pages)
        draws = db.get_draws_page(conn, per_page, (page - 1) * per_page)
    finally:
        conn.close()
    return render_template(
        "history.html", draws=draws, page=page, pages=pages, total=total
    )


@app.route("/sync", methods=["POST"])
def sync():
    conn = get_conn()
    try:
        new = scraper.sync_draws(conn, CONFIG)
        flash(f"Sync complete: {new} new draw(s) fetched.")
    except Exception as exc:  # noqa: BLE001 - surface any failure to the user
        log.exception("Sync failed")
        flash(f"Sync failed: {exc}")
    finally:
        conn.close()
    return redirect(url_for("index"))


@app.route("/analyze", methods=["POST"])
def analyze():
    model_name = request.form.get("model") or None
    conn = get_conn()
    try:
        llm.run_analysis(conn, CONFIG, model_name)
        flash(f"Analysis complete (model: {model_name or 'default'}).")
    except Exception as exc:  # noqa: BLE001 - surface any failure to the user
        log.exception("Analysis failed")
        flash(f"Analysis failed: {exc}")
    finally:
        conn.close()
    return redirect(url_for("index", _anchor="analysis"))


startup_sync()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
