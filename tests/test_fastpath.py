import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from yubi_bond.fastpath import dirty_price_numpy
from yubi_bond.models import Bond
from yubi_bond.pricing import dirty_price


class FastPathTests(unittest.TestCase):
	def test_numpy_matches_decimal_across_day_count_conventions(self):
		settlement = date(2025, 1, 1)
		for convention in ("30/360 US", "30E/360", "ACT/360", "ACT/365F", "ACT/ACT ISDA", "ACT/ACT ICMA"):
			with self.subTest(convention=convention):
				bond = Bond(f"FAST-{convention}", Decimal("100"), Decimal("0.0575"), "semiannual",
							date(2023, 1, 1), date(2023, 7, 1), date(2028, 1, 1), convention)
				reference = dirty_price(bond, settlement, Decimal("0.04321"))
				fast = dirty_price_numpy(bond, settlement, Decimal("0.04321"))
				self.assertLessEqual(abs(reference - fast), Decimal("1e-10"))

	def test_numpy_matches_decimal_for_ex_coupon_and_negative_yield(self):
		bond = Bond("FAST-EX", Decimal("100"), Decimal("0.05"), "semiannual",
					date(2024, 1, 1), date(2024, 7, 1), date(2026, 1, 1), "30E/360",
					ex_coupon_dates=(date(2024, 6, 25), date(2024, 12, 25),
									 date(2025, 6, 25), date(2025, 12, 25)))
		settlement = date(2024, 6, 25)
		reference = dirty_price(bond, settlement, Decimal("-0.01"))
		fast = dirty_price_numpy(bond, settlement, Decimal("-0.01"))
		self.assertLessEqual(abs(reference - fast), Decimal("1e-10"))


if __name__ == "__main__":
	unittest.main()
