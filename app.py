import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # ☕ Babson Bean Health 🫘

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
    # set in the service's environment, so this line just does nothing there.
    # assigning the result to _loaded keeps marimo from displaying it
    _loaded = load_dotenv()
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
    ## 💭 What are your goals (caffeine, sugar, calories, dairy), and what have you already consumed?

    Tell us about yourself, and we'll figure out
     what on the menu fits your goals.
    """)
    return


@app.cell
def _(mo):
    goal_sentence = mo.ui.text_area(
        placeholder="e.g. two cups of coffee today, no dairy, under 200 calories, less than 200mg of sugar",
        label="📝 Type below about your day and your goals:",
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
    ## ⚡ A typical week at Babson Bean

    Most people don't realize how much caffeine adds up over a week. Here's
    what a real week looks like for Babson Bean regulars, so you have
    something to measure your own day against.
    """)
    return


@app.cell
def _(ask):
    # one row per order that could be matched to its caffeine content;
    # orders for the 2 merchandise items (the mug, the bag of beans) have
    # no caffeine info and are left out, which is expected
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
    return (caffeine_rows,)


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
    mo.callout(
        mo.md(f"""
        Across **{len(weekly_totals)}** member-weeks with at least one order
        matched to nutrition data, a Babson Bean regular ordered about
        **{avg_weekly_caffeine_mg:.0f} mg** ☕ of caffeine from menu items per
        week. This excludes milk or syrup add-ons and anything consumed
        elsewhere. The 400 mg guideline is daily, so it is not directly
        comparable to this weekly total.
        """),
        kind="info",
    )
    return


@app.cell
def _(ask, avg_weekly_caffeine_mg, mo):
    # the same average, computed a completely different way, as a check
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

    mo.callout(
        "✅ We double-checked that number a second way, and it matched."
        if _agrees
        else "⚠️ Our second check did not match. Something needs a closer look.",
        kind="success" if _agrees else "danger",
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(
        "Nutrition estimates use USDA FoodData Central. Some Babson Bean items "
        "do not have an exact USDA entry, so the closest available food was used. "
        "[USDA source](https://fdc.nal.usda.gov/api-guide.html)."
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 🔍 Here's what we picked up on

    We read what you typed and figured out calorie, caffeine, and sugar
    limits, whether you'd like to skip dairy, and the time of day, so we can
    point you to menu items that actually fit.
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
    - max_sugar_g: a number in grams, or null if the sentence gives no sugar limit
    - avoid_dairy: true or false
    - time_of_day: one of "morning", "afternoon", "evening", or null if unclear

    Convert sugar amounts to grams (for example, 200 mg is 0.2 g).
    If the sentence mentions caffeine already had today (like "two cups of \
    coffee"), estimate roughly 95 mg per cup of coffee and use that estimate as \
    part of a sensible max_caffeine_mg, keeping the daily guideline of 400 mg in \
    mind. Do not explain your answer."""

    def extract_goal_limits(sentence):
        """Ask the model to turn one sentence into menu search limits.

        Returns a dict with keys max_calories, max_caffeine_mg, max_sugar_g,
        avoid_dairy, time_of_day, and error (a message, or None if the call worked).
        """
        empty_limits = {
            "max_calories": None,
            "max_caffeine_mg": None,
            "max_sugar_g": None,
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
            "max_sugar_g": limits.get("max_sugar_g"),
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
            "max_sugar_g": None,
            "avoid_dairy": False,
            "time_of_day": None,
            "error": None,
        }

    _calories_text = (
        f"{goal_limits['max_calories']} calories" if goal_limits["max_calories"] else "no limit given"
    )
    _caffeine_text = (
        f"{goal_limits['max_caffeine_mg']} mg" if goal_limits["max_caffeine_mg"] else "no limit given"
    )
    _sugar_text = (
        f"{goal_limits['max_sugar_g']} g ({goal_limits['max_sugar_g'] * 1000:g} mg)"
        if goal_limits["max_sugar_g"] is not None
        else "no limit given"
    )

    mo.md(f"""
    **Here's what we understood:**

    | | |
    | --- | --- |
    | 🔥 Calorie limit | {_calories_text} |
    | ⚡ Caffeine limit | {_caffeine_text} |
    | 🍬 Sugar limit | {_sugar_text} |
    | 🥛 Skip dairy? | {"Yes" if goal_limits["avoid_dairy"] else "No"} |
    | 🕐 Time of day | {goal_limits["time_of_day"] or "not mentioned"} |

    {"⚠️ " + goal_limits["error"] if goal_limits["error"] else ""}
    """)
    return (goal_limits,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 🍵 What fits on the menu

    Here's what we found for you.
    """)
    return


@app.cell
def _():
    # a product's name is checked against each of these; any match means
    # "has dairy by default", since the menu has no dairy/no-dairy column
    DAIRY_KEYWORDS = [
        "latte",
        "cappuccino",
        "cortado",
        "mocha",
        "yogurt",
        "cream cheese",
    ]
    return (DAIRY_KEYWORDS,)


@app.cell
def _(DAIRY_KEYWORDS, ask, goal_limits):
    menu_total = ask(
        """
        SELECT count(*) AS n
        FROM products p
        JOIN nutrition n ON n.product_id = p.product_id
        WHERE p.is_available
        """
    ).item()

    _dairy_clause = " OR ".join(f"p.name ILIKE '%{_kw}%'" for _kw in DAIRY_KEYWORDS)
    matches = ask(
        f"""
        SELECT p.name, p.category, n.calories, n.caffeine_mg, n.sugar_g
        FROM products p
        JOIN nutrition n ON n.product_id = p.product_id
        WHERE p.is_available
          AND (? IS NULL OR n.calories <= ?)
          AND (? IS NULL OR n.caffeine_mg <= ?)
          AND (? IS NULL OR n.sugar_g < ?)
          AND (? = FALSE OR NOT ({_dairy_clause}))
        ORDER BY n.caffeine_mg ASC
        """,
        [
            goal_limits["max_calories"],
            goal_limits["max_calories"],
            goal_limits["max_caffeine_mg"],
            goal_limits["max_caffeine_mg"],
            goal_limits["max_sugar_g"],
            goal_limits["max_sugar_g"],
            goal_limits["avoid_dairy"],
        ],
    )
    return matches, menu_total


@app.cell
def _(matches, menu_total, mo):
    mo.callout(
        mo.md(f"🎉 **{len(matches)} of {menu_total} menu items** fit what you told us."),
        kind="success",
    )
    return


@app.cell
def _(matches):
    matches.rename(
        {
            "name": "🥤 Item",
            "category": "Category",
            "calories": "🔥 Calories",
            "caffeine_mg": "⚡ Caffeine (mg)",
            "sugar_g": "🍬 Sugar (g)",
        }
    )
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## ⚡ See it at a glance

    Here's the caffeine in each item that fits, next to the 400 mg
    guideline most people are told to stay under in a day.
    """)
    return


@app.cell
def _(alt, matches, mo, pl):
    if len(matches) > 0:
        _bars = (
            alt.Chart(matches)
            .mark_bar(color="#6f4e37")
            .encode(
                x=alt.X("name:N", sort="-y", title=None, axis=alt.Axis(labelAngle=-40)),
                y=alt.Y("caffeine_mg:Q", title="Caffeine (mg)"),
                tooltip=["name", "caffeine_mg"],
            )
        )
        _guideline = (
            alt.Chart(pl.DataFrame({"y": [400]}))
            .mark_rule(color="#c0392b", strokeDash=[6, 4])
            .encode(y="y:Q")
        )
        caffeine_chart = (_bars + _guideline).properties(
            title="☕ Caffeine in what fits",
            width="container",
        )
    else:
        caffeine_chart = mo.md("No items fit your limits right now — try loosening them a bit.")

    caffeine_chart
    return


if __name__ == "__main__":
    app.run()
