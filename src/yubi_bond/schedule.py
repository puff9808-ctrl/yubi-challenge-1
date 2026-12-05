from calendar import monthrange
from datetime import date
from decimal import Decimal
from functools import lru_cache

from .calendar import HolidayCalendar
from .daycount import year_fraction
from .models import Bond, CashFlow, FREQUENCIES


def add_months(value: date, months: int) -> date:
	month_index = value.year * 12 + value.month - 1 + months
	year, month0 = divmod(month_index, 12)
	month = month0 + 1
	last_source_day = value.day == monthrange(value.year, value.month)[1]
	day = monthrange(year, month)[1] if last_source_day else min(value.day, monthrange(year, month)[1])
	return date(year, month, day)


def generate_schedule(bond: Bond, calendar: HolidayCalendar | None = None,
					  business_day_convention: str = "Unadjusted") -> tuple[CashFlow, ...]:
	return _generate_schedule_cached(bond, calendar or HolidayCalendar(), business_day_convention)


@lru_cache(maxsize=100_000)
def _generate_schedule_cached(bond: Bond, calendar: HolidayCalendar,
							  business_day_convention: str) -> tuple[CashFlow, ...]:
	months = 12 // FREQUENCIES[bond.frequency]
	regular_first = add_months(bond.issue_date, months)
	if bond.first_coupon_date != regular_first:
		if bond.first_coupon_date < regular_first and bond.first_stub != "short":
			raise ValueError("first coupon before the regular date requires first_stub='short'")
		if bond.first_coupon_date > regular_first and bond.first_stub != "long":
			raise ValueError("first coupon after the regular date requires first_stub='long'")
	boundaries = [bond.issue_date, bond.first_coupon_date]
	while boundaries[-1] < bond.maturity_date:
		next_date = add_months(boundaries[-1], months)
		boundaries.append(min(next_date, bond.maturity_date))
	if bond.last_stub == "long" and len(boundaries) >= 3:
		previous = boundaries[-2]
		if add_months(previous, months) != bond.maturity_date:
			boundaries.pop(-2)
	flows = []
	period_count = len(boundaries) - 1
	if bond.principal_repayments and len(bond.principal_repayments) != period_count:
		raise ValueError("principal repayments must have one amount per scheduled period")
	if bond.instrument_type == "floating" and len(bond.reference_rates) != period_count:
		raise ValueError("floating reference_rates must have one rate per scheduled period")
	if bond.ex_coupon_dates and len(bond.ex_coupon_dates) != period_count:
		raise ValueError("ex_coupon_dates must have one entry per scheduled period")
	outstanding = bond.face
	for index, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
		regular = add_months(start, months) == end
		if start == bond.issue_date and end == bond.first_coupon_date and end != regular_first:
			ref_start, ref_end = add_months(end, -months), end
		elif regular:
			ref_start, ref_end = start, end
		else:
			ref_start, ref_end = start, add_months(start, months)
		fraction = year_fraction(start, end, bond.day_count,
								 reference_start=ref_start, reference_end=ref_end)
		period_rate = (bond.coupon_rate if bond.instrument_type == "fixed"
						   else bond.reference_rates[index] + bond.coupon_rate)
		coupon = outstanding * period_rate * fraction
		payment = calendar.adjust(end, business_day_convention)
		ex_coupon_date = bond.ex_coupon_dates[index] if bond.ex_coupon_dates else None
		if ex_coupon_date is not None and not start <= ex_coupon_date < payment:
			raise ValueError("ex-coupon date must be on/after accrual start and before payment date")
		if bond.principal_repayments:
			principal = bond.principal_repayments[index]
			face_repaid = principal
		else:
			principal = bond.face * bond.redemption / Decimal(100) if end == bond.maturity_date else Decimal(0)
			face_repaid = outstanding if end == bond.maturity_date else Decimal(0)
		if face_repaid > outstanding:
			raise ValueError("scheduled principal repayment exceeds outstanding face")
		outstanding -= face_repaid
		flows.append(CashFlow(start, end, ref_start, ref_end, payment, coupon, principal, ex_coupon_date))
	if outstanding != 0:
		raise ValueError("scheduled principal repayments do not fully amortize the face value")
	return tuple(flows)
