import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.extractor import extract_pricing


class TestPricingExtractor(unittest.TestCase):
    def test_extracts_tiers_and_stable_hash(self):
        html = (
            "<html><body><p>Billed annually — Save 20%</p>"
            "<h2>Free</h2><p>$0/mo forever</p>"
            "<h2>Pro</h2><p>$19/mo billed monthly</p>"
            "<h2>Team</h2><p>$49/seat</p>"
            "<h2>Enterprise</h2><p>Contact sales for custom pricing</p></body></html>"
        )
        r1 = extract_pricing("https://example.com/pricing", fetch_fn=lambda u, t=10: (200, html))
        r2 = extract_pricing("https://example.com/pricing", fetch_fn=lambda u, t=10: (200, html))
        self.assertEqual(r1["pricingHash"], r2["pricingHash"])
        self.assertEqual(r1["minPrice"], 19.0)
        self.assertEqual(r1["maxPrice"], 49.0)
        self.assertTrue(r1["hasFreeTier"])
        self.assertTrue(r1["hasEnterpriseCustom"])
        self.assertTrue(r1["hasAnnualToggle"])
        self.assertEqual(r1["annualDiscountPct"], 20)
        self.assertEqual(r1["planCount"], 4)

        changed = html.replace("$19/mo", "$29/mo")
        r3 = extract_pricing("https://example.com/pricing", fetch_fn=lambda u, t=10: (200, changed))
        self.assertNotEqual(r1["pricingHash"], r3["pricingHash"])

    def test_ssrf_blocks_localhost(self):
        r = extract_pricing("http://127.0.0.1/pricing")
        self.assertIn("Blocked", r.get("error", ""))


if __name__ == "__main__":
    unittest.main()
