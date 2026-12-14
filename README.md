# Automated Weekly Insights Report (SQL + Python + Gemini AI + n8n)

Built with AI assistance (Claude) as a learning project.

A pipeline that turns raw sales data into a weekly business report. SQL calculates the numbers, an AI model writes the summary, and a **verification step checks every number in the AI text against the SQL results** so wrong numbers are flagged. n8n runs it automatically every Monday.

## Why this project
AI models can write fluent summaries but can also make up numbers. Managers cannot act on numbers they cannot trust. This project keeps the AI in a small role (writing), and keeps the facts in SQL (calculating), then checks the AI's work.

## How it works
```
Sales database (SQLite)
        |
   SQL queries  ->  facts (revenue, orders, top products, categories, cities, low stock)
        |
   Gemini AI   ->  short written summary using ONLY those facts
        |
   Number check -> every number in the AI text must match a SQL result
        |
   Markdown report (with a warning if any number is not verified)
        |
   n8n schedule -> runs the whole thing every Monday 9 AM
```

## What the report contains
- Revenue, orders and average order value, with change vs the previous week
- Top 5 products
- Revenue by category (with change) and by city
- Low stock items that need restocking
- AI-written summary and recommended actions
- Number check result: "X of Y numbers match the SQL results"

## Tech stack
Python, SQLite, SQL (joins, aggregation, date filtering), Gemini API (`google-genai`), n8n, python-dotenv

## Project structure
```
weekly-insights-report/
├── generate_data.py              # creates a sample sales database (zepto.db)
├── weekly_report.py              # SQL -> AI summary -> number check -> report
├── test_verification.py          # tests for the number-check logic
├── n8n/weekly_report_workflow.json   # weekly schedule workflow
├── sample_output/sample_report_no_ai.md  # example report
├── requirements.txt
├── .env.example
└── .gitignore
```

## How to run
1. Install packages:
   ```
   pip install -r requirements.txt
   ```
2. Create a `.env` file (copy `.env.example`) and add your Gemini API key and model name.
3. Create the sample database:
   ```
   python generate_data.py
   ```
4. Run the report:
   ```
   python weekly_report.py
   ```
   Use `python weekly_report.py --no-ai` to run without the AI.
5. Open the new file in the `reports/` folder.
6. Run the tests:
   ```
   python test_verification.py
   ```

If the AI call fails (for example, the free-tier daily limit), the script does not crash. It writes the report with a fixed template summary and labels it clearly.

## How the number check works
The AI is told to copy numbers exactly as given. After it answers, the script extracts every number from the AI text and compares it with the numbers from the SQL results. Any number that does not match is listed in the report as a warning. Small whole numbers (10 or less) are ignored because they are usually counts like "top 3".

## Schedule it with n8n
1. Install and open n8n (self-hosted).
2. Import `n8n/weekly_report_workflow.json` (Workflows, Import from file).
3. In the **Run Weekly Report** node, replace `/path/to/weekly-insights-report` with your real folder path.
4. Activate the workflow. It runs every Monday at 9 AM.

The workflow has two nodes: a Schedule Trigger and an Execute Command node. The Execute Command node works on self-hosted n8n.

## Use your own data
This repo uses a synthetic dataset so anyone can run it. To use real data, change `DB_PATH` and the table and column names in the SQL queries in `weekly_report.py`.

## Results
Example run: 47 of 47 numbers in the AI summary matched the SQL results. See `sample_output/sample_report_ai.md`.

## What I learned
- Writing SQL with joins and date filters to compare two weeks.
- Giving an AI model only verified facts and a strict prompt.
- Validating AI output instead of trusting it.
- Handling API failures with a fallback.
- Scheduling a data job with n8n.

## Limitations
- The sample data is synthetic, so the numbers only demonstrate the pipeline.
- The number check catches wrong numbers, not wrong reasoning or wording.
- The n8n workflow runs a local script, so n8n must run on the same machine.

## Future improvements
- Send the report by email or Slack from n8n.
- Add more checks (for example, that named products really appear in the top list).
- Connect to a PostgreSQL database instead of SQLite.
