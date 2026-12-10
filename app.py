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
    import marimo as mo
    import duckdb
    import polars as pl
    import altair as alt

    return alt, duckdb, mo, pl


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


if __name__ == "__main__":
    app.run()
