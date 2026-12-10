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

    return (mo,)


if __name__ == "__main__":
    app.run()
