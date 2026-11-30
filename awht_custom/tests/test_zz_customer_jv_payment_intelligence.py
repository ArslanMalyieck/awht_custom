import unittest
from datetime import date
from types import SimpleNamespace

from awht_custom.awht_custom.report.customer_jv_payment_intelligence import (
    customer_jv_payment_intelligence as report,
)


def jv(name, customer, amount, posting_date, branch="B1"):
    return {
        "name": name, "customer": customer, "company": "C1", "branch": branch,
        "date": date.fromisoformat(posting_date), "amount": amount,
    }


def payment(name, customer, amount, posting_date, branch="B1"):
    return {
        "name": name, "customer": customer, "company": "C1", "branch": branch,
        "date": date.fromisoformat(posting_date), "amount": amount,
    }


class TestCustomerJVPaymentIntelligence(unittest.TestCase):
    def test_single_exact_payment_near_date_is_matched(self):
        matches, unmatched = report._match_payments(
            [jv("JV-1", "CUST-1", 100, "2026-11-01")],
            [payment("PE-1", "CUST-1", 100, "2026-11-03")],
            SimpleNamespace(date_window=30, tolerance=1),
        )
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["kind"], "Single")
        self.assertEqual(len(matches[0]["payments"]), 1)
        self.assertEqual(unmatched, [])

    def test_group_of_payments_can_match_one_jv(self):
        matches, unmatched = report._match_payments(
            [jv("JV-1", "CUST-1", 100, "2026-11-01")],
            [
                payment("PE-1", "CUST-1", 40, "2026-11-02"),
                payment("PE-2", "CUST-1", 60, "2026-11-05"),
            ],
            SimpleNamespace(date_window=30, tolerance=1),
        )
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["kind"], "Group")
        self.assertEqual({p["name"] for p in matches[0]["payments"]}, {"PE-1", "PE-2"})
        self.assertEqual(unmatched, [])

    def test_payment_outside_date_window_is_not_matched(self):
        matches, unmatched = report._match_payments(
            [jv("JV-1", "CUST-1", 100, "2026-11-01")],
            [payment("PE-1", "CUST-1", 100, "2026-12-15")],
            SimpleNamespace(date_window=30, tolerance=1),
        )
        self.assertEqual(matches, [])
        self.assertEqual([row["name"] for row in unmatched], ["PE-1"])

    def test_unmatched_payments_become_payable_rows(self):
        matches, unmatched = report._match_payments(
            [jv("JV-1", "CUST-1", 100, "2026-11-01")],
            [payment("PE-1", "CUST-1", 25, "2026-11-02")],
            SimpleNamespace(date_window=30, tolerance=1),
        )
        rows = report._rows(matches, [jv("JV-1", "CUST-1", 100, "2026-11-01")], unmatched)
        payment_rows = [row for row in rows if not row["jv_name"]]
        self.assertEqual(len(payment_rows), 1)
        self.assertTrue(payment_rows[0]["balance_status"].startswith("Payable"))


if __name__ == "__main__":
    unittest.main()
