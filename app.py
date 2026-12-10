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
    ## What's on your mind?

    Anyone ordering can use this, no account or member ID needed. Tell me
    about your day and your goals in a sentence, the way you'd say it to a
    friend.
    """)
    return


@app.cell
def _(mo):
    goal_sentence = mo.ui.text_area(
        placeholder="e.g. two cups of coffee already today, trying to cut back on sugar, no dairy",
        label="Tell me about your day and your goals:",
        full_width=True,
    )
    return (goal_sentence,)


@app.cell
def _(goal_sentence):
    goal_sentence
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## How much caffeine does a Babson Bean member usually have in a week?

    This is the SQL join: members to orders on `member_id`, orders to
    order_lines on `order_id`, and order_lines to nutrition on `product_id`.
    It is not filtered to one person; it totals every member's caffeine, so
    we get a real, cafe-wide number to compare a single pick against later.
    """)
    return


@app.cell
def _(ask):
    order_lines_total = ask("SELECT count(*) AS n FROM order_lines").item()

    # one row per order line that could be matched to a nutrition entry;
    # the 2 merchandise products (the mug, the bag of beans) have no
    # nutrition row, so order lines for those are dropped by this join
    caffeine_rows = ask("""
        SELECT
            o.member_id,
            date_trunc('week', o.ordered_at) AS week_start,
            ol.quantity * n.caffeine_mg AS line_caffeine_mg
        FROM members m
        JOIN orders o ON o.member_id = m.member_id
        JOIN order_lines ol ON ol.order_id = o.order_id
        JOIN nutrition n ON n.product_id = ol.product_id
    """)

    f"order_lines before the join to nutrition: {order_lines_total}. Rows after the join: {len(caffeine_rows)}."
    return caffeine_rows, order_lines_total


@app.cell
def _(caffeine_rows):
    # a plain dict keyed by (member, week), added up with a for loop: one
    # member's one week of caffeine, for every member-week that had an order
    weekly_totals = {}
    for _row in caffeine_rows.iter_rows(named=True):
        _key = (_row["member_id"], _row["week_start"])
        _mg = float(_row["line_caffeine_mg"])
        weekly_totals[_key] = weekly_totals.get(_key, 0.0) + _mg

    avg_weekly_caffeine_mg = sum(weekly_totals.values()) / len(weekly_totals)
    return avg_weekly_caffeine_mg, weekly_totals


@app.cell
def _(avg_weekly_caffeine_mg, mo, weekly_totals):
    mo.md(f"""
    Across **{len(weekly_totals)}** member-weeks that had at least one order,
    the average Babson Bean member's week comes to about
    **{avg_weekly_caffeine_mg:.0f} mg** of caffeine, under the 400 mg daily
    guideline most days. (This counts the products ordered, not milk or
    syrup add-ons.)
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### How I know that number is right

    The cell above adds up caffeine with a plain Python loop over the joined
    rows. This cell asks DuckDB to compute the same average a different way:
    group the same joined rows by member and week first, total each group's
    caffeine, then average those totals. (The `FROM (...)` is a query result
    used as a table for another query, here just to get one row per
    member-week before averaging.) If the two numbers below match, the loop
    above is trustworthy.
    """)
    return


@app.cell
def _(ask, avg_weekly_caffeine_mg):
    sql_avg_weekly_caffeine_mg = ask("""
        SELECT avg(weekly_total) AS avg_weekly_caffeine_mg
        FROM (
            SELECT
                o.member_id,
                date_trunc('week', o.ordered_at) AS week_start,
                sum(ol.quantity * n.caffeine_mg) AS weekly_total
            FROM members m
            JOIN orders o ON o.member_id = m.member_id
            JOIN order_lines ol ON ol.order_id = o.order_id
            JOIN nutrition n ON n.product_id = ol.product_id
            GROUP BY o.member_id, date_trunc('week', o.ordered_at)
        )
    """).item()
    sql_avg_weekly_caffeine_mg = float(sql_avg_weekly_caffeine_mg)

    _agrees = abs(sql_avg_weekly_caffeine_mg - avg_weekly_caffeine_mg) < 0.01
    f"loop: {avg_weekly_caffeine_mg:.4f} mg | SQL: {sql_avg_weekly_caffeine_mg:.4f} mg | agree: {_agrees}"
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
