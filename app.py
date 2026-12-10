import marimo

app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Babson Bean Health

    **The question:** Given what I feel like ordering and what I'm trying to watch (caffeine, sugar, calories, dairy), what on the Babson Bean menu fits, and how does it compare to my usual week?
    """)
    return


@app.cell
def _():
    import json
    import os

    import altair as alt
    import duckdb
    import marimo as mo
    import polars as pl
    import requests
    from dotenv import load_dotenv

    # reads .env on my own computer; on Render, OPENROUTER_API_KEY is already
    # set in the service's environment, so this line just does nothing there
    load_dotenv()

    return alt, duckdb, json, mo, os, pl, requests


@app.cell
def _(duckdb, mo):
    database = mo.notebook_dir() / "db" / "database.duckdb"

    def ask(sql, params=None):
        with duckdb.connect(database, read_only=True) as _con:
            return _con.execute(sql, params).pl()

    return (ask,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Who are you, and what's on your mind?

    Pick your member profile, then tell me about your day and your goals in a
    sentence, the way you'd say it to a friend.
    """)
    return


@app.cell
def _(ask, mo):
    _members = ask("SELECT member_id, first_name FROM members ORDER BY first_name")

    # a dict of "Name (id)" -> member_id, so members who share a first name
    # (there are two Roberts) still show up as two different choices
    _member_options = {}
    for _row in _members.iter_rows(named=True):
        _label = f"{_row['first_name']} ({_row['member_id']})"
        _member_options[_label] = _row["member_id"]

    member_picker = mo.ui.dropdown(
        options=_member_options,
        value=list(_member_options.keys())[0],
        label="Your member profile:",
    )
    return (member_picker,)


@app.cell
def _(mo):
    goal_sentence = mo.ui.text_area(
        placeholder="e.g. two cups of coffee already today, trying to cut back on sugar, no dairy",
        label="Tell me about your day and your goals:",
        full_width=True,
    )
    return (goal_sentence,)


@app.cell
def _(goal_sentence, member_picker, mo):
    mo.hstack([member_picker, goal_sentence])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## The AI step

    The person typed a sentence, not a form. A model reads that sentence and
    pulls four values out of it: a calorie ceiling, a caffeine ceiling, whether
    to avoid dairy, and the time of day. Those four values become the `?`
    parameters of the SQL query below, so "no dairy, trying to cut back on
    sugar" turns into something a `WHERE` clause can actually filter on.
    """)
    return


@app.cell
def _(json, os, requests):
    # the model only ever sees this instruction plus the person's one sentence,
    # and must answer with nothing but a JSON object shaped like this
    GOAL_LIMITS_SYSTEM_PROMPT = """You read one sentence from a cafe customer \
and pull out limits for a menu search. Reply with only a JSON object, no \
other text, with exactly these keys:
- max_calories: a number, or null if the sentence gives no calorie limit
- max_caffeine_mg: a number, or null if the sentence gives no caffeine limit
- avoid_dairy: true or false
- time_of_day: one of "morning", "afternoon", "evening", or null if unclear

If the sentence mentions caffeine already had today (like "two cups of \
coffee"), estimate roughly 95 mg per cup of coffee and use that estimate as \
part of a sensible max_caffeine_mg, keeping the daily guideline of 400 mg in \
mind. Do not explain your answer."""

    def extract_goal_limits(sentence):
        """Ask the model to turn one sentence into calorie/caffeine/dairy/time limits.

        Returns a dict with keys max_calories, max_caffeine_mg, avoid_dairy,
        time_of_day, and error (a message, or None if the call worked).
        """
        empty_limits = {
            "max_calories": None,
            "max_caffeine_mg": None,
            "avoid_dairy": False,
            "time_of_day": None,
        }

        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            return {**empty_limits, "error": "No OPENROUTER_API_KEY is set."}

        try:
            reply = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "deepseek/deepseek-v4.1-flash-1017",
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": GOAL_LIMITS_SYSTEM_PROMPT},
                        {"role": "user", "content": sentence},
                    ],
                },
                timeout=20,
            )
            reply.raise_for_status()
            content = reply.json()["choices"][0]["message"]["content"]
            limits = json.loads(content)
        except (requests.RequestException, KeyError, json.JSONDecodeError) as e:
            return {**empty_limits, "error": f"The model call failed: {e}"}

        return {
            "max_calories": limits.get("max_calories"),
            "max_caffeine_mg": limits.get("max_caffeine_mg"),
            "avoid_dairy": bool(limits.get("avoid_dairy", False)),
            "time_of_day": limits.get("time_of_day"),
            "error": None,
        }

    return (extract_goal_limits,)


@app.cell
def _(extract_goal_limits, goal_sentence, mo):
    # only spend a model call once the person has actually typed something
    if goal_sentence.value.strip():
        goal_limits = extract_goal_limits(goal_sentence.value)
    else:
        goal_limits = {
            "max_calories": None,
            "max_caffeine_mg": None,
            "avoid_dairy": False,
            "time_of_day": None,
            "error": None,
        }

    mo.md(f"""
    **What the model pulled out of that sentence:**

    | limit | value |
    | --- | --- |
    | max calories | {goal_limits["max_calories"]} |
    | max caffeine (mg) | {goal_limits["max_caffeine_mg"]} |
    | avoid dairy | {goal_limits["avoid_dairy"]} |
    | time of day | {goal_limits["time_of_day"]} |

    {"⚠️ " + goal_limits["error"] if goal_limits["error"] else ""}
    """)
    return (goal_limits,)


if __name__ == "__main__":
    app.run()
