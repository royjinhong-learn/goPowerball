# goPowerball

A Flask web application that scrapes the full history of **Australia Powerball** draws from
[powerball.net](https://www.powerball.net/australia), stores them in a local SQLite database,
visualizes draw statistics, and sends the draw history to a configurable **LLM (Large Language
Model)** for bias/pattern analysis — including a suggested line for the next draw.

This project is the successor to `powerball_stats.py`, an earlier command-line script written
to learn web scraping; it keeps that script untouched as a legacy reference while adding a
database-backed, browser-based UI and AI analysis.

> **Disclaimer:** Lottery draws are independent random events. Any "patterns" or suggested
> numbers produced by this app are for education and entertainment only and **do not improve
> your odds of winning**. This project is not affiliated with The Lott or The Lottery
> Corporation. Data source: powerball.net.

---

## Features

- **Automatic incremental sync** — on startup the app fetches from the configured gaming site
  all previous draws not already stored locally (idempotent; only 1–2 HTTP requests on a
  normal startup, ~31 on the very first run).
- **Full draw history (1996 → present)** stored in SQLite with an `era` flag distinguishing
  the current game format (draw ≥ 1144, 7 mains from 1–35 + Powerball from 1–20) from the
  legacy format (6 mains).
- **Dashboard** — sync status, latest draw rendered as lottery balls, live frequency tables
  with bar charts for main balls (1–35) and Powerball (1–20), computed from the database.
- **History page** — paginated table of every past draw (100 per page), newest first.
- **AI analysis** — sends current-era draws to an OpenAI-compatible LLM for frequency/bias
  analysis, hot/cold/overdue numbers, pair/consecutive patterns, a bias verdict, and a
  suggested line for the next draw. Results are stored and shown with a markdown-rendered
  report plus a history of past analyses.
- **Configurable models** — any OpenAI-compatible endpoint works (OpenAI, DeepSeek,
  OpenRouter, local Ollama, …) via per-model `base_url` + `api_key` in `config.json`.

---

## Project structure

```
goPowerball/
├── app.py                  # Flask app: routes, startup sync
├── scraper.py              # Archive-page fetching/parsing + incremental sync
├── db.py                   # SQLite layer (draws, analyses, meta)
├── llm.py                  # OpenAI-compatible LLM client + analysis prompt
├── config.json             # Site URL, LLM models + API keys, analysis settings
├── powerball.db            # SQLite database (created/populated at runtime)
├── templates/
│   ├── index.html          # Dashboard (stats + AI analysis)
│   └── history.html        # Paginated draw history
├── static/
│   └── style.css           # Dashboard styling
├── tests/
│   ├── test_scraper.py     # Parser unit tests
│   └── test_db.py          # Database unit tests
├── requirements.txt
├── .gitignore              # excludes config.json (API keys) and *.db
├── powerball_stats.py      # legacy CLI scraper (reference, untouched)
└── goPowerball_spec.txt    # original project spec
```

---

## Technologies used

| Technology | Purpose |
|---|---|
| **Python 3.12** | Language |
| **Flask 3.1** | Web framework / routing / templating (Jinja2) |
| **SQLite** (`sqlite3`, stdlib) | Embedded database for draws, analyses, metadata |
| **requests 2.34** | HTTP fetching of archive pages |
| **BeautifulSoup4 4.15** | HTML parsing of draw results |
| **OpenAI Python SDK 3.3** | LLM client (works with any OpenAI-compatible `base_url`) |
| **Markdown 3.10** | Renders LLM analysis reports in the UI |
| **pytest 9.1** | Unit testing |
| **HTML / CSS / vanilla JS** | Frontend (no framework) |

---

## Installation

### 1. Clone / enter the project directory

```bash
cd goPowerball
```

### 2. Create and activate a virtual environment

Using conda (as used during development):

```bash
conda create -n goPowerball python=3.12 -y
conda activate goPowerball
```

Or using `venv`:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure the application

Edit `config.json`:

- **`source`** — the gaming-site URL, archive path, first year, and polite request delay.
- **`models`** — one or more LLM entries. Each needs `name`, `base_url`, and `api_key`.
  An API key can be written literally, or as `"${ENV_VAR}"` to be expanded from an
  environment variable at load time (recommended, since `config.json` may contain secrets
  and is excluded from git).
- **`analysis`** — `default_model`, `max_draws_in_prompt` (caps the prompt size), and
  `temperature`.

Example model entry:

```json
{
  "name": "deepseek-chat",
  "base_url": "https://api.deepseek.com/v1",
  "api_key": "${DEEPSEEK_API_KEY}"
}
```

Then provide the key, e.g.:

```bash
export DEEPSEEK_API_KEY="sk-..."
```

> **Note:** `config.json` is listed in `.gitignore` so your API keys are not committed.

---

## Usage

### Run the web app

```bash
python3 app.py
```

Then open **http://127.0.0.1:5000** in your browser.

- On startup the app performs an **incremental sync**: the first run downloads all year
  archives (1996 → present, ~1,579 draws) into `powerball.db`; later runs only fetch the
  current year and insert what's missing.
- **Dashboard** (`/`) — sync status, latest draw, frequency statistics, and the **AI
  Analysis** panel. Pick a model from the dropdown and click **Run AI Analysis** to send the
  current-era draws to the LLM and render the report (button shows a spinner while waiting).
- **History** (`/history`) — browse all past draws, 100 per page, newest first
  (`?page=N`, out-of-range pages are clamped).
- **Re-sync now** button (`POST /sync`) — manually fetch any missing draws on demand.

### Run the tests

```bash
python3 -m pytest tests/ -v
```

10 unit tests cover the HTML parser (current 7-ball and legacy 6-ball draws, invalid-row
skipping) and the database layer (idempotent upserts, era classification, frequencies,
pagination, analysis storage).

---

## How it works

```
Browser (HTML dashboard)
        │
   Flask app (app.py)          ← startup: incremental sync of missing draws
        ├── scraper.py         → fetch/parse powerball.net year-archive pages
        ├── db.py              → SQLite storage (draws, analyses, meta)
        └── llm.py             → OpenAI-compatible client, prompt builder
```

Each archive page renders a draw as an `<a class="archive-box">` element containing the draw
number, an ISO date in its `href`, the main balls as `<div class="ball">`, and the Powerball as
`<div class="powerball">`. `scraper.py` parses these, validates the numbers, and inserts them
with `INSERT OR IGNORE` so re-scanning a year is cheap and safe. Draws numbered ≥
`current_format_start_draw` (1144, 19 Apr 2018) are tagged `era = "current"` and are the ones
sent to the LLM, so old-format results don't skew the analysis.

---

## Contributing

Contributions are welcome! To contribute:

1. **Fork** the repository and create a feature branch (`git checkout -b feature/my-change`).
2. **Follow the existing code style** — modular, single-responsibility modules; header
   comment block at the top of each Python file; minimal, focused changes.
3. **Add or update tests** for any behavior change, and make sure the suite passes:
   ```bash
   python3 -m pytest tests/ -v
   ```
4. **Do not commit secrets.** `config.json` (API keys) and `*.db` are git-ignored — keep it
   that way. Use `${ENV_VAR}` references for keys.
5. **Be a good scraping citizen.** Keep `request_delay_sec` reasonable, don't hammer the
   source site, and don't remove the validation that guards against markup changes.
6. **Keep data integrity.** Preserve the `era` distinction and the idempotency of the sync
   (`INSERT OR IGNORE`); never fabricate draw data.
7. Open a **pull request** with a clear description of what and why.

### Reporting issues / ideas

Please open an issue describing the bug (with steps to reproduce, expected vs. actual
behavior) or the feature you'd like to see.

---

## License

This project is released under the **MIT License**.

```
MIT License

Copyright (c) 2026 Roy Liu

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
