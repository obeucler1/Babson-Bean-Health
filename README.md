# Babson Bean Health

## The Plan

**Who will use it:** A Babson Bean loyalty member, such as a student who orders coffee all day, and the cafe manager who wants to offer healthier suggestions. The person outside this course who will try it is my brother Zack Beucler.

**What they choose or type, and what they see:** They pick their member ID and type a sentence about their day and goals. They see the menu items that fit, with the add-ons that change the numbers (oat milk, syrups, extra shot), a chart of their typical weekly caffeine against the 400 mg daily guideline, and a line saying where the nutrition numbers come from.

**Which table holds real data:** A new table called nutrition which will be the product or option, calories, sugar in grams, caffeine in mg, and serving size. A Python script in my db folder will call the USDA FoodData Central API with requests, match each menu item or option to a real food entry (for example "Coffee, brewed" or "Milk, whole"), turns the JSON into rows, and saves them to db/data. The source is https://fdc.nal.usda.gov/api-guide.

**Which tables the answer comes from:** members joins to orders on member_id, orders to order_lines on order_id, order_lines to products on product_id, and products to nutrition. Recommendations will be the reccomendations for the consumer and uses products joined to nutrition, plus line_options and options for add-ons. The query totals caffeine and sugar per member and filters the menu by the limits the user set.

**What the AI step does:** The AI would read the member's sentence and pull out limits (max calories, max caffeine, avoid dairy or not, time of day). Those values go into the SQL query as a `?`. This needs AI because people describe their goals in everyday language, not in things like milligrams.

## How to use it

1. Open this folder in a terminal.
2. `uv sync`
3. `uv run marimo run <your-notebook>.py`, with the path to your notebook in place of `<your-notebook>.py`, angle brackets included.
