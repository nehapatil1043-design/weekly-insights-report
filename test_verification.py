"""Simple tests for the number-check logic. Run: python test_verification.py"""
from weekly_report import verify_numbers

facts = {
    "period": {"start": "2026-12-06", "end": "2026-12-12"},
    "total_revenue": 123456,
    "revenue_change_percent": 12.3,
    "orders_change_percent": -5.7,
    "top_products": [{"product": "Amul Milk 1L", "revenue": 9876, "units": 140}],
}


def test_correct_numbers_pass():
    text = "Revenue was Rs. 123,456, up 12.3%. Amul Milk 1L earned Rs. 9,876 from 140 units."
    verified, unverified = verify_numbers(text, facts)
    assert unverified == [] and len(verified) == 4


def test_negative_change_matches():
    text = "Orders fell by 5.7% this week."
    verified, unverified = verify_numbers(text, facts)
    assert verified == [5.7] and unverified == []


def test_wrong_number_is_caught():
    text = "Revenue was Rs. 125,000, up 12.3%."
    verified, unverified = verify_numbers(text, facts)
    assert unverified == [125000.0]


def test_small_counts_are_ignored():
    text = "Here are 2 actions for the top 3 products."
    verified, unverified = verify_numbers(text, facts)
    assert verified == [] and unverified == []


if __name__ == "__main__":
    test_correct_numbers_pass()
    test_negative_change_matches()
    test_wrong_number_is_caught()
    test_small_counts_are_ignored()
    print("All 4 tests passed.")
