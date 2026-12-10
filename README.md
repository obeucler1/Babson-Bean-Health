# Babson Bean Health

## The Plan

**Who will use it:** Anyone who walks up to Babson Bean wanting a drink or snack that fits what they're trying to watch, whether or not they are a loyalty member, and the cafe manager who wants to offer healthier suggestions. No login or member picker; the product does not ask who you are. The person outside this course who will try it is my brother Zack Beucler.

**What they choose or type, and what they see:** They type one sentence about their day and goals. They see the menu items that fit, a chart of just those items' caffeine against the 400 mg daily guideline, a sentence giving the average Babson Bean member's weekly caffeine from real order history as a point of comparison, and a line saying where the nutrition numbers come from.

**Which table holds real data:** A new table called nutrition which will be the product or option, calories, sugar in grams, caffeine in mg, and serving size. A Python script in my db folder will call the USDA FoodData Central API with requests, match each menu item or option to a real food entry (for example "Coffee, brewed" or "Milk, whole"), turns the JSON into rows, and saves them to db/data. The source is https://fdc.nal.usda.gov/api-guide.

**Which tables the answer comes from:** The recommendation comes from products joined to nutrition on product_id, filtered by the limits the user set. A separate query joins members to orders on member_id, orders to order_lines on order_id, and order_lines to nutrition on product_id, totaled and averaged across every member (not just one person) to get the average weekly caffeine figure.

**What the AI step does:** The AI would read the member's sentence and pull out limits (max calories, max caffeine, avoid dairy or not, time of day). Those values go into the SQL query as a `?`. This needs AI because people describe their goals in everyday language, not in things like milligrams.

## How to use it

1. Open this folder in a terminal.
2. `uv sync`
3. `uv run marimo run <your-notebook>.py`, with the path to your notebook in place of `<your-notebook>.py`, angle brackets included.
