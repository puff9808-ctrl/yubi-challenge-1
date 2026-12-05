import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

try:
	from hypothesis import assume, given, settings, strategies as st
except ImportError:
	raise unittest.SkipTest("hypothesis not installed; install it with `make deps` to run property tests")

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from yubi_bond.models import Bond
from yubi_bond.pricing import dirty_price


class PricingProperties(unittest.TestCase):
	@settings(max_examples=60, deadline=None)
	@given(
		coupon=st.decimals(min_value=Decimal("0"), max_value=Decimal("0.15"), places=4),
		low_yield=st.decimals(min_value=Decimal("-0.01"), max_value=Decimal("0.15"), places=4),
		high_yield=st.decimals(min_value=Decimal("-0.01"), max_value=Decimal("0.15"), places=4),
	)
	def test_price_falls_when_yield_rises(self, coupon, low_yield, high_yield):
		assume(low_yield < high_yield)
		bond = Bond("PROPERTY", Decimal("100"), coupon, "semiannual",
					date(2024, 1, 1), date(2024, 7, 1), date(2026, 1, 1), "30E/360")
		settlement = date(2025, 1, 1)
		low_price = dirty_price(bond, settlement, low_yield)
		high_price = dirty_price(bond, settlement, high_yield)
		self.assertGreater(low_price, high_price)


if __name__ == "__main__":
	unittest.main()
