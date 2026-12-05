import json
import os
import subprocess
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from yubi_bond.calendar import HolidayCalendar, load_calendar_json
from yubi_bond.daycount import year_fraction
from yubi_bond.models import Bond
from yubi_bond.pricing import accrued_interest, clean_price, dirty_price
from yubi_bond.risk import risk_measures
from yubi_bond.schedule import generate_schedule
from yubi_bond.solver import yield_from_dirty_price


class BondEngineTests(unittest.TestCase):
	def setUp(self):
		self.bond = Bond("T", Decimal("100"), Decimal("0.05"), "semiannual",
						 date(2024, 1, 1), date(2024, 7, 1), date(2026, 1, 1), "ACT/ACT ISDA")
		self.settlement = date(2025, 1, 1)

	def test_par_coupon_prices_at_par_on_coupon_date(self):
		par_bond = Bond("PAR", Decimal("100"), Decimal("0.05"), "semiannual",
						date(2024, 1, 1), date(2024, 7, 1), date(2026, 1, 1), "30E/360")
		price = dirty_price(par_bond, date(2025, 1, 1), Decimal("0.05"))
		self.assertLessEqual(abs(price - Decimal("100")), Decimal("1e-10"))
		icma_bond = Bond("ICMA-PAR", Decimal("100"), Decimal("0.05"), "semiannual",
						 date(2024, 1, 31), date(2024, 7, 31), date(2026, 1, 31), "ACT/ACT ICMA")
		icma_price = dirty_price(icma_bond, date(2025, 1, 31), Decimal("0.05"))
		self.assertLessEqual(abs(icma_price - Decimal("100")), Decimal("1e-10"))

	def test_zero_coupon_closed_form_and_short_long_maturity_schedules(self):
		short = Bond("SHORT", Decimal("100"), Decimal("0.05"), "semiannual",
					 date(2024, 1, 1), date(2024, 2, 1), date(2024, 2, 1), "ACT/365F")
		self.assertEqual(len(generate_schedule(short)), 1)
		short_price = dirty_price(short, date(2024, 1, 1), Decimal("0.05"))
		self.assertGreater(short_price, Decimal("100"))
		zero = Bond("ZERO", Decimal("100"), Decimal("0"), "annual", date(2024, 1, 1),
					date(2025, 1, 1), date(2026, 1, 1), "30E/360")
		price = dirty_price(zero, date(2024, 1, 1), Decimal("0.05"))
		self.assertLessEqual(abs(price - Decimal("100") / Decimal("1.05") ** 2), Decimal("1e-25"))
		long_bond = Bond("LONG", Decimal("100"), Decimal("0.04"), "semiannual",
						 date(2024, 1, 1), date(2024, 7, 1), date(2054, 1, 1), "ACT/365F")
		self.assertEqual(len(generate_schedule(long_bond)), 60)

	def test_yield_solver_fails_clearly_for_invalid_target(self):
		with self.assertRaisesRegex(ValueError, "finite and positive"):
			yield_from_dirty_price(self.bond, self.settlement, Decimal("0"))

	def test_yield_price_round_trip(self):
		for y in (Decimal("-0.01"), Decimal("0"), Decimal("0.073"), Decimal("1")):
			with self.subTest(yield_rate=y):
				p = dirty_price(self.bond, self.settlement, y)
				recovered = yield_from_dirty_price(self.bond, self.settlement, p)
				self.assertLessEqual(abs(recovered - y), Decimal("1e-10"))
				self.assertLessEqual(abs(dirty_price(self.bond, self.settlement, recovered) - p), Decimal("1e-10"))

	def test_monotonic_price_positive_convexity(self):
		p1 = dirty_price(self.bond, self.settlement, Decimal("0.04"))
		p2 = dirty_price(self.bond, self.settlement, Decimal("0.06"))
		self.assertGreater(p1, p2)
		self.assertGreater(risk_measures(self.bond, self.settlement, Decimal("0.05"))["convexity"], 0)
		self.assertGreater(dirty_price(self.bond, self.settlement, Decimal("-0.01")),
					   dirty_price(self.bond, self.settlement, Decimal("0")))
		self.assertGreater(dirty_price(self.bond, self.settlement, Decimal("10")), 0)
		self.assertGreater(dirty_price(self.bond, self.settlement, Decimal("0")), 0)

	def test_clean_dirty_and_accrual(self):
		ai = accrued_interest(self.bond, self.settlement)
		self.assertEqual(ai, 0)
		self.assertEqual(str(ai), "0")
		self.assertEqual(dirty_price(self.bond, self.settlement, Decimal("0.05")),
						 clean_price(self.bond, self.settlement, Decimal("0.05")) + ai)
		mid = accrued_interest(self.bond, date(2025, 3, 1))
		self.assertGreater(mid, 0)
		self.assertLessEqual(mid, Decimal("2.5"))

	def test_ex_coupon_date_reduces_accrued_and_removes_coupon_entitlement(self):
		ex_coupon = Bond("EX", Decimal("100"), Decimal("0.05"), "semiannual",
						 date(2024, 1, 1), date(2024, 7, 1), date(2026, 1, 1), "30E/360",
						 ex_coupon_dates=(date(2024, 6, 25), date(2024, 12, 25),
										  date(2025, 6, 25), date(2025, 12, 25)))
		settlement = date(2024, 6, 25)
		accrued = accrued_interest(ex_coupon, settlement)
		self.assertLess(accrued, 0)
		self.assertLessEqual(abs(accrued), Decimal("2.5"))
		dirty = dirty_price(ex_coupon, settlement, Decimal("0.05"))
		clean = clean_price(ex_coupon, settlement, Decimal("0.05"))
		self.assertLessEqual(abs(dirty - (clean + accrued)), Decimal("1e-24"))
		without_ex = Bond("NO-EX", Decimal("100"), Decimal("0.05"), "semiannual",
						  date(2024, 1, 1), date(2024, 7, 1), date(2026, 1, 1), "30E/360")
		self.assertLess(dirty_price(ex_coupon, settlement, Decimal("0.05")),
					dirty_price(without_ex, settlement, Decimal("0.05")))
		self.assertEqual(accrued_interest(ex_coupon, date(2024, 7, 1)), 0)

	def test_t_plus_n_settlement_skips_weekends_and_holidays(self):
		calendar = HolidayCalendar(frozenset({date(2025, 1, 6)}))
		self.assertEqual(calendar.add_business_days(date(2025, 1, 3), 2), date(2025, 1, 8))
		with self.assertRaisesRegex(ValueError, "non-negative integer"):
			calendar.add_business_days(date(2025, 1, 3), -1)

	def test_nse_calendar_template_is_loadable_but_empty(self):
		path = Path(__file__).parents[1] / "data" / "calendars" / "nse_india.json"
		calendar = load_calendar_json(path)
		self.assertEqual(calendar.holidays, frozenset())

	def test_principal_sum_and_calendar_adjustment(self):
		calendar = HolidayCalendar(frozenset({date(2025, 7, 1)}))
		flows = generate_schedule(self.bond, calendar, "Following")
		self.assertEqual(sum(f.principal for f in flows), Decimal("100"))
		self.assertEqual(len(flows), 4)
		self.assertTrue(all(calendar.is_business_day(f.payment_date) for f in flows))
		self.assertEqual(flows[2].payment_date, date(2025, 7, 2))
		self.assertEqual(calendar.adjust(date(2025, 6, 1), "Following"), date(2025, 6, 2))
		self.assertEqual(calendar.adjust(date(2025, 5, 31), "Modified Following"), date(2025, 5, 30))

	def test_amortizing_principal_reconciles_and_coupon_uses_opening_balance(self):
		amortizing = Bond("AMORT", Decimal("100"), Decimal("0.10"), "semiannual",
						  date(2024, 1, 1), date(2024, 7, 1), date(2025, 7, 1), "30E/360",
						  principal_repayments=(Decimal("25"), Decimal("25"), Decimal("50")))
		flows = generate_schedule(amortizing)
		self.assertEqual(sum(flow.principal for flow in flows), Decimal("100"))
		self.assertEqual([flow.coupon for flow in flows], [Decimal("5.00"), Decimal("3.750"), Decimal("2.5000")])

	def test_first_short_and_long_stub_schedule(self):
		short_first = Bond("SHORT-FIRST", Decimal("100"), Decimal("0.06"), "semiannual",
						   date(2024, 1, 1), date(2024, 4, 1), date(2025, 4, 1), "ACT/ACT ICMA")
		short_flows = generate_schedule(short_first)
		self.assertEqual(short_flows[0].accrual_start, date(2024, 1, 1))
		self.assertEqual(short_flows[0].accrual_end, date(2024, 4, 1))
		long_first = Bond("LONG-FIRST", Decimal("100"), Decimal("0.06"), "semiannual",
						  date(2024, 1, 1), date(2024, 10, 1), date(2025, 10, 1), "ACT/ACT ICMA",
						  first_stub="long")
		long_flows = generate_schedule(long_first)
		self.assertEqual(long_flows[0].reference_start, date(2024, 4, 1))
		self.assertGreater(long_flows[0].coupon, short_flows[0].coupon)

	def test_last_long_stub_combines_final_periods(self):
		short_last = Bond("SHORT-LAST", Decimal("100"), Decimal("0.06"), "semiannual",
						  date(2024, 1, 1), date(2024, 7, 1), date(2025, 8, 1), "ACT/ACT ICMA")
		long_last = Bond("LONG-LAST", Decimal("100"), Decimal("0.06"), "semiannual",
						 date(2024, 1, 1), date(2024, 7, 1), date(2025, 8, 1), "ACT/ACT ICMA",
						 last_stub="long")
		short_flows = generate_schedule(short_last)
		long_flows = generate_schedule(long_last)
		self.assertEqual(len(long_flows), len(short_flows) - 1)
		self.assertEqual(long_flows[-1].accrual_start, short_flows[-2].accrual_start)

	def test_floating_rate_uses_supplied_reference_rates_plus_spread(self):
		floating = Bond("FLOAT", Decimal("100"), Decimal("0.01"), "semiannual",
						date(2024, 1, 1), date(2024, 7, 1), date(2025, 7, 1), "ACT/360",
						instrument_type="floating",
						reference_rates=(Decimal("0.04"), Decimal("0.05"), Decimal("0.06")))
		flows = generate_schedule(floating)
		self.assertEqual([flow.coupon for flow in flows], [Decimal("2.527777777777777777777777778"),
											  Decimal("3.066666666666666666666666667"),
											  Decimal("3.519444444444444444444444445")])
		negative_spread = Bond("FLOAT-NEG-SPREAD", Decimal("100"), Decimal("-0.01"), "semiannual",
							date(2024, 1, 1), date(2024, 7, 1), date(2025, 1, 1), "ACT/360",
							instrument_type="floating", reference_rates=(Decimal("0.04"), Decimal("0.05")))
		self.assertGreater(generate_schedule(negative_spread)[0].coupon, 0)

	def test_day_count_known_values_and_additivity(self):
		a, b, c = date(2023, 12, 31), date(2024, 1, 1), date(2024, 2, 1)
		self.assertEqual(year_fraction(a, b, "ACT/365F"), Decimal(1) / Decimal(365))
		self.assertEqual(year_fraction(a, b, "ACT/360"), Decimal(1) / Decimal(360))
		self.assertEqual(year_fraction(a, c, "ACT/ACT ISDA"),
						 year_fraction(a, b, "ACT/ACT ISDA") + year_fraction(b, c, "ACT/ACT ISDA"))
		self.assertEqual(year_fraction(date(2024, 1, 31), date(2024, 2, 29), "30E/360"), Decimal(29) / 360)
		self.assertEqual(year_fraction(date(2024, 2, 29), date(2024, 3, 31), "30/360 US"), Decimal(30) / 360)
		ref_start, ref_end = date(2024, 7, 31), date(2025, 1, 31)
		icma_start, icma_mid, icma_end = date(2024, 1, 31), date(2024, 8, 15), date(2025, 1, 31)
		icma_year = year_fraction(icma_start, icma_end, "ACT/ACT ICMA",
								  reference_start=ref_start, reference_end=ref_end)
		self.assertEqual(icma_year, Decimal(1))
		self.assertEqual(icma_year, year_fraction(icma_start, icma_mid, "ACT/ACT ICMA",
											   reference_start=ref_start, reference_end=ref_end)
						 + year_fraction(icma_mid, icma_end, "ACT/ACT ICMA",
											 reference_start=ref_start, reference_end=ref_end))
		with self.assertRaisesRegex(ValueError, "first coupon after the regular date"):
			generate_schedule(Bond("BAD-STUB", Decimal("100"), Decimal("0.05"), "semiannual",
								  date(2024, 1, 1), date(2024, 10, 1), date(2025, 10, 1)))

	def test_risk_duration_agrees_with_finite_difference(self):
		y = Decimal("0.05")
		h = Decimal("0.00001")
		p_down = dirty_price(self.bond, self.settlement, y - h)
		p_up = dirty_price(self.bond, self.settlement, y + h)
		central_modified = (p_down - p_up) / (Decimal(2) * h * dirty_price(self.bond, self.settlement, y))
		reported = risk_measures(self.bond, self.settlement, y)["modified_duration"]
		self.assertLessEqual(abs(central_modified - reported), Decimal("1e-6"))
		p0 = dirty_price(self.bond, self.settlement, y)
		central_convexity = (p_down - Decimal(2) * p0 + p_up) / (h * h * p0)
		reported_convexity = risk_measures(self.bond, self.settlement, y)["convexity"]
		self.assertLessEqual(abs(central_convexity - reported_convexity), Decimal("1e-4"))
		bp = Decimal("0.0001")
		finite_difference_dv01 = (dirty_price(self.bond, self.settlement, y - bp)
							  - dirty_price(self.bond, self.settlement, y + bp)) / 2
		reported_dv01 = risk_measures(self.bond, self.settlement, y)["dv01"]
		self.assertLessEqual(abs(finite_difference_dv01 - reported_dv01), Decimal("1e-6"))

	def test_invalid_terms_fail_with_clear_validation(self):
		invalid_values = (Decimal("NaN"), Decimal("Infinity"), Decimal("-1"))
		for face in invalid_values:
			with self.subTest(face=face):
				with self.assertRaises(ValueError):
					Bond("BAD", face, Decimal("0.05"), "semiannual", date(2024, 1, 1),
						 date(2024, 7, 1), date(2026, 1, 1))
		with self.assertRaisesRegex(ValueError, "unsupported frequency"):
			Bond("BAD-FREQ", Decimal("100"), Decimal("0.05"), "weekly", date(2024, 1, 1),
				 date(2024, 7, 1), date(2026, 1, 1))
		with self.assertRaisesRegex(ValueError, "fixed coupon_rate must be non-negative"):
			Bond("NEG-FIXED", Decimal("100"), Decimal("-0.01"), "annual", date(2024, 1, 1),
				 date(2025, 1, 1), date(2026, 1, 1))

	def test_settlement_at_maturity_is_rejected(self):
		with self.assertRaisesRegex(ValueError, "before maturity"):
			dirty_price(self.bond, self.bond.maturity_date, Decimal("0.05"))

	def test_deterministic_sample_payload(self):
		root = Path(__file__).parents[1]
		sample = json.loads((root / "data" / "sample_bonds.json").read_text())
		self.assertEqual(sample["valuation_date"], "2026-12-01")
		env = dict(os.environ, PYTHONPATH=str(root / "src"))
		command = [sys.executable, "-m", "yubi_bond.cli", str(root / "data" / "sample_bonds.json")]
		first = subprocess.run(command, cwd=root, env=env, check=True, capture_output=True).stdout
		second = subprocess.run(command, cwd=root, env=env, check=True, capture_output=True).stdout
		parallel = subprocess.run(command + ["--workers", "2"], cwd=root, env=env,
								  check=True, capture_output=True).stdout
		self.assertEqual(first, second)
		self.assertEqual(first, parallel)
		payload = json.loads(first)
		zero = next(result for result in payload["results"] if result["bond_id"] == "ZERO-2Y")
		self.assertEqual([flow["coupon"] for flow in zero["schedule"]], ["0", "0", "0"])
		self.assertLess(Decimal(payload["price_elasticity"]["arc_estimate"]), 0)
		fit = payload["price_elasticity"]["log_log_fit"]
		self.assertEqual(fit["observations"], 3)
		self.assertLess(Decimal(fit["elasticity"]), 0)
		self.assertEqual(len(fit["confidence_interval_95_normal_approx"]), 2)


if __name__ == "__main__":
	unittest.main()
