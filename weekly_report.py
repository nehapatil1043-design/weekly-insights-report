"""
Automated Weekly Insights Report
--------------------------------
1. Runs SQL queries on the sales database (last 7 days vs the 7 days before).
2. Sends ONLY those results to a Gemini AI model and asks for a short summary.
3. CHECKS every number in the AI text against the SQL results.
4. Saves a Markdown report that says how many numbers were verified.

Run:  python weekly_report.py            (with AI)
      python weekly_report.py --no-ai    (without AI, uses a fixed template)
"""

import argparse
import json
import math
import os
import re
import sqlite3
import time
from datetime import date, timedelta

DB_PATH = "zepto.db"
REPORT_FOLDER = "reports"
LOW_STOCK_LIMIT = 15  # products with stock below this are flagged

REVENUE = "SUM(o.quantity * p.price)"
JOIN = "FROM orders o JOIN products p ON o.product_id = p.product_id"

PROMPT = """You are a data analyst writing a short weekly business summary for a quick-commerce company.

Rules:
- Use ONLY the numbers in the JSON below.
- Copy every number exactly as written. Do not round, convert, abbreviate or calculate new numbers.
- Write 4 to 6 sentences about what happened this week, then 2 short recommended actions.
- Do not mention dates.

JSON:
{facts}
"""


# ---------- Step 1: SQL queries ----------
def get_periods():
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=6)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=6)
    return start, end, prev_start, prev_end


def kpis(cur, start, end):
    cur.execute(
        f"SELECT COUNT(*), COALESCE({REVENUE}, 0) {JOIN} WHERE o.order_date BETWEEN ? AND ?",
        (start.isoformat(), end.isoformat()),
    )
    orders, revenue = cur.fetchone()
    return int(orders), round(revenue)


def percent_change(current, previous):
    if not previous:
        return None
    return round((current - previous) / previous * 100, 1)


def collect_facts(conn):
    cur = conn.cursor()
    start, end, prev_start, prev_end = get_periods()
    s, e = start.isoformat(), end.isoformat()

    orders, revenue = kpis(cur, start, end)
    prev_orders, prev_revenue = kpis(cur, prev_start, prev_end)

    cur.execute(
        f"""SELECT p.name, ROUND({REVENUE}) AS revenue, SUM(o.quantity) AS units
            {JOIN} WHERE o.order_date BETWEEN ? AND ?
            GROUP BY p.name ORDER BY revenue DESC LIMIT 5""",
        (s, e),
    )
    top_products = [
        {"product": r[0], "revenue": int(r[1]), "units": int(r[2])} for r in cur.fetchall()
    ]

    def grouped(column, a, b):
        cur.execute(
            f"""SELECT {column}, ROUND({REVENUE}) AS revenue
                {JOIN} WHERE o.order_date BETWEEN ? AND ?
                GROUP BY {column} ORDER BY revenue DESC""",
            (a.isoformat(), b.isoformat()),
        )
        return {r[0]: int(r[1]) for r in cur.fetchall()}

    cat_now = grouped("p.category", start, end)
    cat_prev = grouped("p.category", prev_start, prev_end)
    categories = [
        {
            "category": name,
            "revenue": rev,
            "change_percent": percent_change(rev, cat_prev.get(name, 0)),
        }
        for name, rev in cat_now.items()
    ]

    cities = [{"city": k, "revenue": v} for k, v in grouped("o.city", start, end).items()]

    cur.execute(
        "SELECT name, stock FROM products WHERE stock < ? ORDER BY stock", (LOW_STOCK_LIMIT,)
    )
    low_stock = [{"product": r[0], "stock": int(r[1])} for r in cur.fetchall()]

    return {
        "period": {"start": s, "end": e},
        "total_revenue": revenue,
        "revenue_change_percent": percent_change(revenue, prev_revenue),
        "total_orders": orders,
        "orders_change_percent": percent_change(orders, prev_orders),
        "average_order_value": round(revenue / orders) if orders else 0,
        "top_products": top_products,
        "categories": categories,
        "cities": cities,
        "low_stock_items": low_stock,
        "low_stock_limit": LOW_STOCK_LIMIT,
    }


# ---------- Step 2: AI summary ----------
def get_ai_summary(facts, retries=3):
    """Ask Gemini for a summary. Returns text, or None if the AI call fails."""
    from dotenv import load_dotenv
    from google import genai

    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    model = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    if not api_key:
        print("GEMINI_API_KEY not found in .env, skipping AI.")
        return None
    client = genai.Client(api_key=api_key)
    prompt = PROMPT.replace("{facts}", json.dumps(facts, indent=2))
    for attempt in range(retries):
        try:
            response = client.models.generate_content(model=model, contents=prompt)
            return response.text.strip()
        except Exception as error:
            print(f"AI attempt {attempt + 1} failed: {str(error)[:150]}")
            time.sleep(10 * (attempt + 1))
    return None


def template_summary(facts):
    """Fixed summary built from the numbers (used when AI is off or fails)."""
    top = facts["top_products"][0]
    best_cat = max(facts["categories"], key=lambda c: c["revenue"])
    text = (
        f"Revenue was Rs. {facts['total_revenue']:,} from {facts['total_orders']:,} orders "
        f"(average order value Rs. {facts['average_order_value']:,}). "
        f"Revenue changed by {facts['revenue_change_percent']}% compared with the previous week. "
        f"The top product was {top['product']} with Rs. {top['revenue']:,}. "
        f"The top category was {best_cat['category']} with Rs. {best_cat['revenue']:,}."
    )
    if facts["low_stock_items"]:
        names = ", ".join(i["product"] for i in facts["low_stock_items"])
        text += f" Low stock items to restock: {names}."
    return text


# ---------- Step 3: verify the AI numbers ----------
def flatten_numbers(value, found=None):
    """Collect every number inside the facts dictionary."""
    if found is None:
        found = []
    if isinstance(value, bool):
        return found
    if isinstance(value, (int, float)):
        found.append(float(value))
    elif isinstance(value, str):
        for part in re.findall(r"\d+", value):  # numbers inside text like dates
            found.append(float(part))
    elif isinstance(value, dict):
        for v in value.values():
            flatten_numbers(v, found)
    elif isinstance(value, list):
        for v in value:
            flatten_numbers(v, found)
    return found


def extract_numbers(text):
    numbers = []
    for raw in re.findall(r"\d[\d,]*\.?\d*", text):
        cleaned = raw.replace(",", "").rstrip(".")
        if cleaned:
            numbers.append(float(cleaned))
    return numbers


def verify_numbers(text, facts):
    """Return (verified, unverified) lists. Whole numbers up to 10 are ignored
    because they are usually counts like 'top 3' or '2 actions'."""
    # compare sizes only: text like "fell by 5.7%" matches the stored value -5.7
    allowed = [abs(a) for a in flatten_numbers(facts)]
    verified, unverified = [], []
    for number in extract_numbers(text):
        if number <= 10 and number == int(number):
            continue
        if any(math.isclose(number, a, rel_tol=0.001, abs_tol=0.05) for a in allowed):
            verified.append(number)
        else:
            unverified.append(number)
    return verified, unverified


# ---------- Step 4: write the report ----------
def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def build_report(facts, summary, source, verified, unverified):
    f = facts
    parts = [
        f"# Weekly Insights Report ({f['period']['start']} to {f['period']['end']})",
        "",
        "## Key numbers",
        table(
            ["Metric", "Value", "Change vs previous week"],
            [
                ["Revenue", f"Rs. {f['total_revenue']:,}", f"{f['revenue_change_percent']}%"],
                ["Orders", f"{f['total_orders']:,}", f"{f['orders_change_percent']}%"],
                ["Average order value", f"Rs. {f['average_order_value']:,}", "-"],
            ],
        ),
        "",
        "## Top 5 products",
        table(
            ["Product", "Revenue (Rs.)", "Units"],
            [[p["product"], f"{p['revenue']:,}", p["units"]] for p in f["top_products"]],
        ),
        "",
        "## Revenue by category",
        table(
            ["Category", "Revenue (Rs.)", "Change vs previous week"],
            [[c["category"], f"{c['revenue']:,}", f"{c['change_percent']}%"] for c in f["categories"]],
        ),
        "",
        "## Revenue by city",
        table(["City", "Revenue (Rs.)"], [[c["city"], f"{c['revenue']:,}"] for c in f["cities"]]),
        "",
        f"## Low stock items (below {f['low_stock_limit']} units)",
        table(["Product", "Stock"], [[i["product"], i["stock"]] for i in f["low_stock_items"]])
        if f["low_stock_items"]
        else "No low stock items.",
        "",
        f"## Summary ({source})",
        summary,
        "",
    ]
    if source.startswith("AI"):
        total = len(verified) + len(unverified)
        parts.append(f"**Number check:** {len(verified)} of {total} numbers in the AI text match the SQL results.")
        if unverified:
            parts.append("")
            parts.append(
                "WARNING: these numbers were NOT found in the SQL results, so do not trust them: "
                + ", ".join(str(n) for n in unverified)
            )
    return "\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-ai", action="store_true", help="skip the AI and use a fixed template")
    args = parser.parse_args()

    if not os.path.exists(DB_PATH):
        raise SystemExit(f"{DB_PATH} not found. Run: python generate_data.py")

    conn = sqlite3.connect(DB_PATH)
    facts = collect_facts(conn)
    conn.close()
    print("SQL queries done.")

    summary, source = None, "template"
    verified, unverified = [], []
    if not args.no_ai:
        summary = get_ai_summary(facts)
        if summary:
            source = "AI-generated"
            verified, unverified = verify_numbers(summary, facts)
            print(f"AI summary received. Numbers verified: {len(verified)}, not verified: {len(unverified)}")
    if summary is None:
        summary = template_summary(facts)
        source = "template, AI not used" if args.no_ai else "template, AI unavailable"

    report = build_report(facts, summary, source, verified, unverified)
    os.makedirs(REPORT_FOLDER, exist_ok=True)
    path = os.path.join(REPORT_FOLDER, f"weekly_report_{facts['period']['end']}.md")
    with open(path, "w", encoding="utf-8") as file:
        file.write(report)
    print(f"Report saved: {path}")


if __name__ == "__main__":
    main()
