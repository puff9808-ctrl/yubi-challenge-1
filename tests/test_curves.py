import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from yubi_bond.curves import (CurvePoint, ZeroCurve, curve_from_data, dirty_price_from_curve,
								  load_curve_csv, load_curve_json)
from yubi_bond.models import Bond


class YieldCurveTests(unittest.TestCase):
	def setUp(self):
		self.as_of = date(2024, 1, 1)
		self.curve = ZeroCurve(self.as_of, (
			CurvePoint(date(2025, 1, 1), Decimal("0.04")),
			CurvePoint(date(2028, 1, 1), Decimal("0.05")),
		))

	def test_nodes_interpolation_and_asof_discount(self):
		self.assertEqual(self.curve.discount_factor(self.as_of), Decimal(1))
		first = self.curve.discount_factor(date(2025, 1, 1))
		last = self.curve.discount_factor(date(2028, 1, 1))
		linear = self.curve.discount_factor(date(2026, 1, 1), "linear_zero")
		log_linear = self.curve.discount_factor(date(2026, 1, 1), "log_linear_df")
		self.assertGreater(first, last)
		self.assertGreater(linear, last)
		self.assertGreater(linear, 0)
		self.assertGreater(log_linear, 0)
		self.assertNotEqual(linear, log_linear)

	def test_curve_rejects_stale_unsorted_duplicate_and_negative_time_nodes(self):
		with self.assertRaisesRegex(ValueError, "stale"):
			self.curve.validate_freshness(date(2024, 1, 10), max_age_days=7)
		with self.assertRaisesRegex(ValueError, "strictly increasing"):
			ZeroCurve(self.as_of, (CurvePoint(date(2025, 1, 1), Decimal("0.04")),
								   CurvePoint(date(2025, 1, 1), Decimal("0.05"))))
		with self.assertRaisesRegex(ValueError, "strictly increasing"):
			ZeroCurve(self.as_of, (CurvePoint(date(2028, 1, 1), Decimal("0.05")),
								   CurvePoint(date(2025, 1, 1), Decimal("0.04"))))
		with self.assertRaisesRegex(ValueError, "after the curve"):
			ZeroCurve(self.as_of, (CurvePoint(self.as_of, Decimal("0.04")),))

	def test_curve_loader_validates_freshness(self):
		data = {"as_of": "2024-01-01", "points": [
			{"maturity": "2025-01-01", "zero_rate": "0.04"},
			{"maturity": "2028-01-01", "zero_rate": "0.05"},
		]}
		loaded = curve_from_data(data, date(2024, 1, 5), max_age_days=7)
		self.assertEqual(loaded.as_of, self.as_of)
		with self.assertRaisesRegex(ValueError, "invalid curve input"):
			curve_from_data({"as_of": "2024-01-01", "points": [
				{"maturity": "2025-01-01", "zero_rate": "not-a-rate"}
			]}, date(2024, 1, 1))

	def test_checked_in_curve_file_loads(self):
		root = Path(__file__).parents[1]
		curve = load_curve_json(root / "data" / "sample_curve.json", date(2026, 12, 1))
		self.assertEqual(curve.as_of, date(2026, 12, 1))
		csv_curve = load_curve_csv(root / "data" / "sample_curve.csv", date(2026, 12, 1), date(2026, 12, 1))
		self.assertEqual(csv_curve.points, curve.points)

	def test_zero_coupon_curve_price_is_discount_factor_ratio(self):
		bond = Bond("ZERO", Decimal("100"), Decimal("0"), "annual", self.as_of,
					date(2025, 1, 1), date(2028, 1, 1), "ACT/365F")
		price = dirty_price_from_curve(bond, date(2025, 1, 1), self.curve)
		expected = Decimal("100") * self.curve.discount_factor(date(2028, 1, 1)) / self.curve.discount_factor(date(2025, 1, 1))
		self.assertEqual(price, expected)

	def test_extrapolation_is_rejected(self):
		with self.assertRaisesRegex(ValueError, "extrapolation is disabled"):
			self.curve.discount_factor(date(2028, 1, 2))


if __name__ == "__main__":
	unittest.main()
