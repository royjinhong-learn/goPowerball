################################################################################################
# program :  llm.py
# Author:    Roy Liu
# Date:      20 August 2026
#
# Sends the stored Powerball draw history to an OpenAI-compatible LLM for
# bias/pattern analysis and a suggested line for the next draw.
#
################################################################################################

import logging

from openai import OpenAI

import db

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a lottery statistics analyst. The user provides the history of \
Australia Powerball draws (current game format: 7 main numbers drawn from 1-35, plus one \
Powerball number drawn from a separate pool of 1-20). Each line is:
  draw_number date: main1 main2 ... main7 | PB powerball

Analyse the data for any bias patterns: number frequencies (hot/cold/overdue numbers), \
odd-even balance, low-high split, sum distribution, common pairs and consecutive-number \
patterns. Then give a clear verdict on whether any statistically meaningful bias exists, \
keeping in mind that lottery draws are independent random events. Finally, suggest one line \
(7 main numbers + 1 Powerball) for the next draw with a brief rationale, and include a short \
disclaimer that this is for entertainment only and cannot improve the odds of winning.

Use markdown headings and tables where helpful. Be concise."""


def get_model_config(config, model_name=None):
    """Return the model entry from config, falling back to the default model."""
    models = config.get("models", [])
    if not models:
        raise ValueError("No LLM models configured in config.json")
    if model_name is None:
        model_name = config.get("analysis", {}).get("default_model")
    for m in models:
        if m["name"] == model_name:
            return m
    if model_name is None:
        return models[0]
    raise ValueError(f"Model '{model_name}' not found in config.json")


def format_draws(draws):
    lines = []
    for d in draws:
        mains = " ".join(str(b) for b in d["main_balls"])
        lines.append(f"{d['draw_number']} {d['draw_date']}: {mains} | PB {d['powerball']}")
    return "\n".join(lines)


def run_analysis(conn, config, model_name=None):
    """Run the analysis and persist the result. Returns the saved analysis row."""
    model_cfg = get_model_config(config, model_name)
    if not model_cfg.get("api_key"):
        raise ValueError(
            f"No API key configured for model '{model_cfg['name']}'. "
            "Set it in config.json or via the referenced environment variable."
        )

    analysis_cfg = config.get("analysis", {})
    max_draws = int(analysis_cfg.get("max_draws_in_prompt", 500))

    draws = db.get_draws(conn, era="current", ascending=False)[:max_draws]
    if not draws:
        raise ValueError("No current-era draws in the database to analyse.")
    draws.reverse()  # chronological order, oldest first

    user_prompt = (
        f"Here are {len(draws)} Australia Powerball draws (oldest to newest):\n\n"
        + format_draws(draws)
    )

    client = OpenAI(
        api_key=model_cfg["api_key"],
        base_url=model_cfg.get("base_url") or None,
    )
    log.info(
        "Requesting analysis from model %s (%d draws)",
        model_cfg["name"],
        len(draws),
    )
    resp = client.chat.completions.create(
        model=model_cfg["name"],
        temperature=float(analysis_cfg.get("temperature", 0.7)),
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    )
    result_markdown = resp.choices[0].message.content or ""
    usage = None
    if getattr(resp, "usage", None) is not None:
        usage = {
            "prompt_tokens": resp.usage.prompt_tokens,
            "completion_tokens": resp.usage.completion_tokens,
            "total_tokens": resp.usage.total_tokens,
        }

    db.save_analysis(
        conn,
        model=model_cfg["name"],
        draws_analyzed=len(draws),
        usage=usage,
        result_markdown=result_markdown,
    )
    return db.get_latest_analysis(conn)
