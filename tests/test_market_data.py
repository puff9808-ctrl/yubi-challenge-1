import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from yubi_bond.market_data import load_quotes


class MarketDataTests(unittest.TestCase):
	def test_csv_quotes_are_loaded_and_sorted(self):
		path = Path(__file__).parents[1] / "data" / "sample_quotes.csv"
		quotes = load_quotes(path, date(2026, 12, 1))
		self.assertEqual([quote.bond_id for quote in quotes], ["DEMO-7Y", "ZERO-2Y"])

	def test_json_quote_loader_and_bad_prices(self):
		with tempfile.TemporaryDirectory() as directory:
			path = Path(directory) / "quotes.json"
			path.write_text(json.dumps({"quotes": [
				{"bond_id": "B", "quote_date": "2026-01-01", "clean_price": "101.25"}
			]}), encoding="utf-8")
			quotes = load_quotes(path, date(2026, 1, 1))
			self.assertEqual(str(quotes[0].clean_price), "101.25")
			path.write_text(json.dumps({"quotes": [
				{"bond_id": "B", "quote_date": "2026-01-01", "clean_price": "NaN"}
			]}), encoding="utf-8")
			with self.assertRaisesRegex(ValueError, "finite and positive"):
				load_quotes(path, date(2026, 1, 1))

	def test_stale_duplicate_and_future_quotes_are_rejected(self):
		with tempfile.TemporaryDirectory() as directory:
			path = Path(directory) / "quotes.csv"
			path.write_text("bond_id,quote_date,clean_price\nA,2026-01-01,100\n", encoding="utf-8")
			with self.assertRaisesRegex(ValueError, "stale"):
				load_quotes(path, date(2026, 1, 5), max_age_days=1)
			path.write_text("bond_id,quote_date,clean_price\nA,2026-01-01,100\nA,2026-01-01,101\n", encoding="utf-8")
			with self.assertRaisesRegex(ValueError, "duplicate"):
				load_quotes(path, date(2026, 1, 1))
			path.write_text("bond_id,quote_date,clean_price\nA,2026-01-02,100\n", encoding="utf-8")
			with self.assertRaisesRegex(ValueError, "after valuation"):
				load_quotes(path, date(2026, 1, 1))


if __name__ == "__main__":
	unittest.main()
