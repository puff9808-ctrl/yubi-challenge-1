from datetime import date
from decimal import Decimal

import numpy as np

from .calendar import HolidayCalendar
from .daycount import year_fraction
from .models import Bond, FREQUENCIES
from .schedule import generate_schedule


def dirty_price_numpy(bond: Bond, settlement: date, yield_rate: Decimal, *,
					  calendar: HolidayCalendar | None = None,
					  business_day_convention: str = "Unadjusted") -> Decimal:
	"""Approximate dirty price using NumPy float64; Decimal pricing remains authoritative."""
	if settlement < bond.issue_date:
		raise ValueError("settlement must not precede bond issue date")
	if settlement >= bond.maturity_date:
		raise ValueError("settlement must be before bond maturity")
	if not yield_rate.is_finite():
		raise ValueError("yield must be a finite Decimal")
	frequency = FREQUENCIES[bond.frequency]
	base = 1.0 + float(yield_rate) / frequency
	if base <= 0:
		raise ValueError("yield must be greater than negative coupon frequency")
	flows = [flow for flow in generate_schedule(bond, calendar, business_day_convention)
			 if flow.payment_date > settlement]
	amounts = np.fromiter((float(flow.amount_at(settlement)) for flow in flows), dtype=np.float64)
	exponents = np.fromiter((frequency * float(year_fraction(
		settlement, flow.payment_date, bond.day_count,
		reference_start=flow.reference_start, reference_end=flow.reference_end)) for flow in flows),
		dtype=np.float64)
	result = np.sum(amounts / np.power(base, exponents), dtype=np.float64)
	if not np.isfinite(result) or result <= 0:
		raise ValueError("NumPy pricing produced a non-finite or non-positive price")
	return Decimal(str(float(result)))
