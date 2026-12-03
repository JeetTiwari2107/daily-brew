"""Validate the storefront catalog, product data, offer, and safe DOM rendering."""

import json
import re
import unittest
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REQUIRED_PRODUCT_KEYS = {
    "id", "name", "subtitle", "size", "price_inr", "mrp_inr",
    "benefits", "ingredients", "serving", "faqs", "reviews",
}


class StorefrontDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((DATA / "products.json").read_text(encoding="utf-8"))

    def test_product_slugs_match_existing_json_files(self):
        products = self.catalog["products"]
        self.assertTrue(products)
        slugs = [item["id"] for item in products]
        self.assertEqual(len(slugs), len(set(slugs)))
        for product in products:
            with self.subTest(product=product["id"]):
                self.assertRegex(product["id"], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
                self.assertEqual(product["file"], product["id"] + ".json")
                self.assertTrue((DATA / "products" / product["file"]).is_file())

    def test_product_files_have_required_keys_and_types(self):
        products = self.catalog["products"]
        for listing in products:
            product = json.loads(
                (DATA / "products" / listing["file"]).read_text(encoding="utf-8")
            )
            with self.subTest(product=product["id"]):
                self.assertEqual(product["id"], listing["id"])
                self.assertTrue(REQUIRED_PRODUCT_KEYS.issubset(product))
                self.assertIsInstance(product["name"], str)
                self.assertIsInstance(product["subtitle"], str)
                self.assertIsInstance(product["size"], str)
                self.assertIsInstance(product["price_inr"], int)
                self.assertTrue(product["mrp_inr"] is None or isinstance(product["mrp_inr"], int))
                self.assertIsInstance(product["benefits"], list)
                self.assertTrue(all(isinstance(item, str) for item in product["benefits"]))
                self.assertIsInstance(product["ingredients"], str)
                self.assertTrue(product["ingredients"].strip())
                self.assertIsInstance(product["serving"], str)
                self.assertTrue(product["serving"].strip())
                self.assertIsInstance(product["faqs"], list)
                self.assertTrue(all(
                    isinstance(item, dict)
                    and isinstance(item.get("question"), str)
                    and isinstance(item.get("answer"), str)
                    for item in product["faqs"]
                ))
                self.assertIsInstance(product["reviews"], list)
                self.assertTrue(all(
                    isinstance(item, dict)
                    and isinstance(item.get("text"), str)
                    and isinstance(item.get("author"), str)
                    for item in product["reviews"]
                ))
                if product["mrp_inr"] is not None:
                    self.assertLess(product["price_inr"], product["mrp_inr"])

    def test_classic_product_has_requested_demo_content(self):
        classic = json.loads(
            (DATA / "products" / "classic-cold-brew.json").read_text(encoding="utf-8")
        )
        self.assertEqual(classic["price_inr"], 540)
        self.assertEqual(classic["mrp_inr"], 600)
        self.assertEqual(len(classic["benefits"]), 3)
        self.assertEqual(len(classic["faqs"]), 4)
        self.assertTrue(classic["ingredients"].strip())
        self.assertTrue(classic["serving"].strip())
        self.assertGreaterEqual(len(classic["reviews"]), 1)

    def test_offer_has_real_iso_dates_in_order(self):
        offer = json.loads((DATA / "offer.json").read_text(encoding="utf-8"))
        for field in ("start_date", "end_date"):
            value = offer[field]
            self.assertRegex(value, r"^\d{4}-\d{2}-\d{2}$")
            self.assertEqual(date.fromisoformat(value).isoformat(), value)
        self.assertLessEqual(offer["start_date"], offer["end_date"])

    def test_storefront_sources_use_safe_text_rendering(self):
        forbidden = re.compile("|".join(re.escape(value) for value in ("inner" + "HTML", "outer" + "HTML", "insertAdjacent" + "HTML", "document" + ".write", "ev" + "al")))
        for path in ROOT.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.suffix.lower() not in {".html", ".js", ".css", ".py", ".json"}:
                continue
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertIsNone(forbidden.search(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()