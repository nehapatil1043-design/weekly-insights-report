"""
Creates a sample quick-commerce database (zepto.db) with products and 8 weeks of orders.
The data is synthetic (random but realistic), so the project runs on any computer.
To use real data, skip this file and point DB_PATH in weekly_report.py to your own database.
"""

import random
import sqlite3
from datetime import date, timedelta

random.seed(42)
DB_PATH = "zepto.db"

PRODUCTS = [
    # name, category, price (Rs), stock
    ("Amul Milk 1L", "Dairy", 68, 220),
    ("Amul Butter 100g", "Dairy", 58, 12),
    ("Curd 400g", "Dairy", 45, 140),
    ("Paneer 200g", "Dairy", 95, 9),
    ("Banana 6 pcs", "Fruits & Vegetables", 40, 300),
    ("Tomato 1kg", "Fruits & Vegetables", 35, 18),
    ("Onion 1kg", "Fruits & Vegetables", 42, 260),
    ("Apple 4 pcs", "Fruits & Vegetables", 150, 75),
    ("Lays Classic 52g", "Snacks", 20, 400),
    ("Kurkure 90g", "Snacks", 30, 14),
    ("Oreo Biscuits", "Snacks", 35, 180),
    ("Maggi Noodles 4 pack", "Snacks", 56, 210),
    ("Coca-Cola 750ml", "Beverages", 45, 160),
    ("Real Juice 1L", "Beverages", 110, 90),
    ("Bisleri Water 1L", "Beverages", 20, 11),
    ("Red Bull 250ml", "Beverages", 125, 60),
    ("Aashirvaad Atta 5kg", "Staples", 265, 85),
    ("Basmati Rice 1kg", "Staples", 120, 100),
    ("Toor Dal 1kg", "Staples", 165, 16),
    ("Dove Soap 3 pack", "Personal Care", 185, 70),
    ("Colgate Toothpaste", "Personal Care", 95, 130),
]
CITIES = ["Pune", "Mumbai", "Bengaluru", "Delhi", "Hyderabad"]
PAYMENTS = ["UPI", "Card", "COD", "Wallet"]
DAYS = 56  # 8 weeks


def main():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript(
        """
        DROP TABLE IF EXISTS orders;
        DROP TABLE IF EXISTS products;
        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            name TEXT, category TEXT, price REAL, stock INTEGER
        );
        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY,
            order_date TEXT, product_id INTEGER, quantity INTEGER,
            city TEXT, payment_mode TEXT
        );
        """
    )
    cur.executemany(
        "INSERT INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)", PRODUCTS
    )

    end = date.today() - timedelta(days=1)  # yesterday
    rows = []
    for d in range(DAYS):
        day = end - timedelta(days=DAYS - 1 - d)
        is_last_week = d >= DAYS - 7
        n_orders = random.randint(60, 100) + (25 if day.weekday() >= 5 else 0)
        weights = []
        for _, category, _, _ in PRODUCTS:
            w = 1.0
            if category == "Beverages" and is_last_week:
                w = 1.6  # a visible change in the latest week
            if category == "Personal Care":
                w = 0.5
            weights.append(w)
        for _ in range(n_orders):
            product_id = random.choices(range(1, len(PRODUCTS) + 1), weights=weights)[0]
            rows.append(
                (
                    day.isoformat(),
                    product_id,
                    random.randint(1, 4),
                    random.choice(CITIES),
                    random.choice(PAYMENTS),
                )
            )
    cur.executemany(
        "INSERT INTO orders (order_date, product_id, quantity, city, payment_mode) VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()
    print(f"Created {DB_PATH}: {len(PRODUCTS)} products, {len(rows)} orders over {DAYS} days.")


if __name__ == "__main__":
    main()
