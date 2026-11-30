import unittest
from datetime import date

from awht_custom.awht_custom.report.customer_jv_payment_intelligence import customer_jv_payment_intelligence as report


def jv(name, customer, amount, posting_date, branch="B1"):
    return {
        "name": name, "customer": customer, "company": "C1", "branch": branch,
        "date": date.fromisoformat(posting_date), "total": amount, "open": amount,
        "debit": amount, "credit": 0, "matched_amount": 0, "matches": [],
        "text": name,
    }


def payment(name, customer, amount, posting_date, branch="B1"):
    return {
        "name": name, "customer": customer, "company": "C1", "branch": branch,
        "date": date.fromisoformat(posting_date), "amount": amount, "unallocated": amount,
        "other_allocated": 0, "matched_jv": 0, "matches": [], "references": [],
        "reference_no": name, "text": name,
    }


class TestCustomerJVPaymentIntelligence(unittest.TestCase):
    def test_exact_amount_same_branch_is_suggested_with_high_confidence(self):
        jv_row = jv("JV-1", "CUST-1", 100, "2026-11-01")
        payment_row = payment("PE-1", "CUST-1", 100, "2026-11-02")
        report._match_suggestions([jv_row], [payment_row], type("F", (), {
            "match_window_days": 30, "amount_tolerance": 1,
        })())
        self.assertEqual(len(payment_row["matches"]), 1)
        self.assertEqual(payment_row["matches"][0]["match_type"], "AI Suggested")
        self.assertGreaterEqual(payment_row["matches"][0]["confidence"], 90)
        self.assertAlmostEqual(jv_row["open"], 0)
        self.assertAlmostEqual(payment_row["unallocated"], 0)

    def test_branch_mismatch_is_not_matched(self):
        jv_row = jv("JV-1", "CUST-1", 100, "2026-11-01", branch="B1")
        payment_row = payment("PE-1", "CUST-1", 100, "2026-11-02", branch="B2")
        report._match_suggestions([jv_row], [payment_row], type("F", (), {
            "match_window_days": 30, "amount_tolerance": 1,
        })())
        self.assertEqual(payment_row["matches"], [])
        self.assertEqual(jv_row["open"], 100)

    def test_partial_payment_keeps_jv_open_and_payment_matched(self):
        jv_row = jv("JV-1", "CUST-1", 100, "2026-11-01")
        payment_row = payment("PE-1", "CUST-1", 40, "2026-11-02")
        report._match_suggestions([jv_row], [payment_row], type("F", (), {
            "match_window_days": 30, "amount_tolerance": 1,
        })())
        self.assertAlmostEqual(jv_row["open"], 60)
        self.assertAlmostEqual(payment_row["unallocated"], 0)
        self.assertEqual(payment_row["matches"][0]["amount"], 40)

    def test_payment_already_allocated_elsewhere_is_not_suggested(self):
        jv_row = jv("JV-1", "CUST-1", 100, "2026-11-01")
        payment_row = payment("PE-1", "CUST-1", 100, "2026-11-02")
        payment_row["other_allocated"] = 100
        payment_row["unallocated"] = 0
        report._match_suggestions([jv_row], [payment_row], type("F", (), {
            "match_window_days": 30, "amount_tolerance": 1,
        })())
        self.assertEqual(payment_row["matches"], [])
        self.assertEqual(jv_row["open"], 100)


if __name__ == "__main__":
    unittest.main()
