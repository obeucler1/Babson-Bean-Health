# Babson Bean Health

## The Plan

**Who will use it:** Anyone who walks up to Babson Bean wanting a drink or snack that fits what they're trying to watch, whether or not they are a loyalty member, and the cafe manager who wants to offer healthier suggestions. No login or member picker; the product does not ask who you are. The person outside this course who will try it is my brother Zack Beucler.

**What they choose or type, and what they see:** They type one sentence about their day and goals. They see the menu items that fit, a chart of just those items' caffeine against the 400 mg daily guideline, a sentence giving the average Babson Bean member's weekly caffeine from real order history as a point of comparison, and a line saying where the nutrition numbers come from.

**Which table holds real data:** A new table called nutrition which will be the product or option, calories, sugar in grams, caffeine in mg, and serving size. A Python script in my db folder will call the USDA FoodData Central API with requests, match each menu item or option to a real food entry (for example "Coffee, brewed" or "Milk, whole"), turns the JSON into rows, and saves them to db/data. The source is https://fdc.nal.usda.gov/api-guide.

**Which tables the answer comes from:** The recommendation comes from products joined to nutrition on product_id, filtered by the limits the user set. A separate query joins members to orders on member_id, orders to order_lines on order_id, and order_lines to nutrition on product_id, totaled and averaged across every member (not just one person) to get the average weekly caffeine figure.

**What the AI step does:** The AI would read the member's sentence and pull out limits (max calories, max caffeine, avoid dairy or not, time of day). Those values go into the SQL query as a `?`. This needs AI because people describe their goals in everyday language, not in things like milligrams.

## How to use it

**Product:** [Babson Bean Health on Render](https://babson-bean-health.onrender.com/)
**Walkthrough:** https://app.vidcast.io/share/5af9e7b7-47b6-48d3-8439-38abb172ac63 

Type a sentence about your caffeine, sugar, calorie, or dairy goals. The app
shows available menu items with nutrition data that fit those goals; nutrition
values are estimates when USDA does not list the exact recipe.

The USDA nutrition data was downloaded on 2026-12-09 from the
[FoodData Central API](https://fdc.nal.usda.gov/api-guide.html). The file
contains 32 records: 22 products and 10 options. Some items use the closest
available USDA food rather than an exact recipe match.

To run it locally from the repository root:

```bash
uv sync
uv run python db/build.py
uv run marimo run app.py
```

To refresh the USDA nutrition data, put `USDA_API_KEY` in your local `.env`
file, then run `uv run python db/fetch_nutrition.py` and rebuild the database.
Do not commit the key.

Render runs `uv sync --frozen && uv run python db/build.py` to build, then
`uv run marimo run app.py --host 0.0.0.0 --port $PORT --headless` to start the
app. `OPENROUTER_API_KEY` belongs in the Render environment settings or your
local `.env` file, never in the repository.

**Walkthrough video:** Not recorded yet. Add the WebEx recording link here
after recording it; it is due 2026-12-17.

## The person who tried it

My brother tried the app. His first time he typed “under 20 mg of sugar,” but
sugar was not yet included in the recommendations part. I added sugar to the 
table and the data. In his next time, he said he typed "one cup of coffee 
already consumed, a limit of under 20 g of sugar, and under 200 calories".
He told me the app showed the menu items within those limits and compared 
the caffeinated items with the 400 mg daily guideline.

## How I know these numbers are right

The app calculates average weekly caffeine twice. In Python, it loops over the
SQL rows, adds caffeine by member and week, and averages those weekly totals.
A separate SQL query groups by member and week, sums the same caffeine values,
and averages them. The app compares the results and displays whether they
match; the check is in the
[comparison cell](./app.py#L134).

In the current data, the check covers **598 member-weeks** and gives an average
of about **232 mg per week**. The displayed value only includes Babson Bean
orders matched to nutrition data; it excludes add-ons and anything consumed
elsewhere. The 400 mg guideline is daily, so it is not directly comparable to
the weekly total.

## Your SQL join and your AI step

The [menu query](./app.py#L322) joins product names and availability to their
nutrition values using `product_id`. There are 24 products before the join and
22 products with nutrition after it; the two merchandise products do not have
nutrition records. The availability filter then leaves **20** menu items.
This keeps unavailable items out of recommendations.

The query passes the user's numeric limits as parameters rather than inserting
their words into SQL:

```sql
SELECT p.name, p.category, n.calories, n.caffeine_mg, n.sugar_g
FROM products p
JOIN nutrition n ON n.product_id = p.product_id
WHERE p.is_available
  AND (? IS NULL OR n.calories <= ?)
  AND (? IS NULL OR n.caffeine_mg <= ?)
  AND (? IS NULL OR n.sugar_g < ?)
  AND (? = FALSE OR NOT (
      p.name ILIKE '%latte%'
      OR p.name ILIKE '%cappuccino%'
      OR p.name ILIKE '%cortado%'
      OR p.name ILIKE '%mocha%'
      OR p.name ILIKE '%yogurt%'
      OR p.name ILIKE '%cream cheese%'
  ))
ORDER BY n.caffeine_mg ASC
```

The [AI prompt and extraction function](./app.py#L189) turn the sentence into
those values. For example, sugar in milligrams is converted to grams because
the nutrition table stores `sugar_g`. The app uses AI because a person can say
“under 20 mg of sugar” instead of entering a database field by name.
The dairy preference is applied using product-name keywords; it is not based
on a full recipe or ingredient list.

## The verification question

One piece of AI output I did not accept was the way it worded the website. 
In one part, it initially said something like "tell us about your day and 
your goals, casually, as if talking to a friend behind the counter". I did 
not like the way it asked this and other parts of the website, so I went 
through and put it into my own words that aligned more with what I wanted 
the website to read like. (Commit 42ee040 "final: updated wording" and Commit 4a3b1e1 "final: updated wording on website")

## Going further

I extended the original plan by adding sugar as a recommendation limit as well. 
The model converts mg to g if needed, and the query compares that value with the 
real USDA-based sugar data. I also made recommendations respect each 
product's "is available" value so unavailable items are not suggested.


