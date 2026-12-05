import argparse
import json
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from multiprocessing import Pool
from pathlib import Path

from .calendar import HolidayCalendar, load_calendar_json
from .curves import (clean_price_from_curve, curve_from_data, dirty_price_from_curve,
					 load_curve_csv, load_curve_json)
from .elasticity import arc_price_elasticity, fit_log_log_elasticity, load_demand_observations
from .market_data import load_quotes
from .models import Bond
from .pricing import accrued_interest, clean_price, dirty_price
from .risk import risk_measures
from .schedule import generate_schedule
from .solver import yield_from_dirty_price


def _decimal(value: str, field: str) -> Decimal:
	try:
		return Decimal(value)
	except (InvalidOperation, TypeError, ValueError) as exc:
		raise ValueError(f"{field} must be a decimal string") from exc


def _date(value: str, field: str) -> date:
	try:
		return date.fromisoformat(value)
	except ValueError as exc:
		raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD)") from exc


def _bond_from_data(item: dict) -> Bond:
	return Bond(
		bond_id=item["bond_id"], face=_decimal(item["face"], "face"),
		coupon_rate=_decimal(item["coupon_rate"], "coupon_rate"), frequency=item["frequency"],
		issue_date=_date(item["issue_date"], "issue_date"),
		first_coupon_date=_date(item["first_coupon_date"], "first_coupon_date"),
		maturity_date=_date(item["maturity_date"], "maturity_date"),
		day_count=item.get("day_count", "ACT/ACT ISDA"),
		redemption=_decimal(item.get("redemption", "100"), "redemption"),
		principal_repayments=tuple(_decimal(value, "principal_repayments")
							  for value in item.get("principal_repayments", [])),
		instrument_type=item.get("instrument_type", "fixed"),
		reference_rates=tuple(_decimal(value, "reference_rates")
						  for value in item.get("reference_rates", [])),
		first_stub=item.get("first_stub", "short"),
		last_stub=item.get("last_stub", "short"),
		ex_coupon_dates=tuple(_date(value, "ex_coupon_dates") if value is not None else None
						  for value in item.get("ex_coupon_dates", [])),
	)


def _evaluate_bond(task: tuple) -> dict:
	bond, item, settlement, calendar, quote_by_id, curve, interpolation, yield_rate = task
	convention = item.get("business_day_convention", "Unadjusted")
	flows = generate_schedule(bond, calendar, convention)
	dirty = dirty_price(bond, settlement, yield_rate, calendar=calendar,
						business_day_convention=convention)
	clean = clean_price(bond, settlement, yield_rate, calendar=calendar,
						business_day_convention=convention)
	result = {
		"bond_id": bond.bond_id,
		"schedule": [{"accrual_start": flow.accrual_start.isoformat(),
					  "accrual_end": flow.accrual_end.isoformat(),
					  "reference_start": flow.reference_start.isoformat(),
					  "reference_end": flow.reference_end.isoformat(),
					  "payment_date": flow.payment_date.isoformat(),
					  "coupon": str(flow.coupon.normalize()),
					  "principal": str(flow.principal),
					  "ex_coupon_date": flow.ex_coupon_date.isoformat() if flow.ex_coupon_date else None}
					 for flow in flows],
		"accrued_interest": str(accrued_interest(bond, settlement, calendar=calendar,
											business_day_convention=convention)),
		"clean_price": str(clean), "dirty_price": str(dirty),
		"yield_from_dirty_price": str(yield_from_dirty_price(
			bond, settlement, dirty, calendar=calendar, business_day_convention=convention)),
		"risk": {key: str(value) for key, value in risk_measures(
			bond, settlement, yield_rate, calendar=calendar,
			business_day_convention=convention).items()},
	}
	if bond.bond_id in quote_by_id:
		result["market_clean_quote"] = str(quote_by_id[bond.bond_id].clean_price)
	if curve is not None:
		curve_kwargs = {"interpolation": interpolation, "calendar": calendar,
						"business_day_convention": convention}
		result["curve_dirty_price"] = str(dirty_price_from_curve(bond, settlement, curve, **curve_kwargs))
		result["curve_clean_price"] = str(clean_price_from_curve(bond, settlement, curve, **curve_kwargs))
	return result


def evaluate(input_data: dict, *, workers: int = 1) -> dict:
	if workers <= 0:
		raise ValueError("workers must be a positive integer")
	valuation_date = _date(input_data["valuation_date"], "valuation_date")
	if "calendar_file" in input_data and "holidays" in input_data:
		raise ValueError("provide calendar_file or inline holidays, not both")
	calendar = (load_calendar_json(input_data["calendar_file"]) if "calendar_file" in input_data else
				HolidayCalendar(frozenset(_date(d, "holiday") for d in input_data.get("holidays", []))))
	if "settlement_date" in input_data and "settlement_lag" in input_data:
		raise ValueError("provide settlement_date or settlement_lag, not both")
	if "settlement_date" in input_data:
		settlement = _date(input_data["settlement_date"], "settlement_date")
	elif "settlement_lag" in input_data:
		settlement = calendar.add_business_days(valuation_date, input_data["settlement_lag"])
	else:
		raise ValueError("provide settlement_date or settlement_lag")
	if "curve" in input_data and "curve_file" in input_data:
		raise ValueError("provide curve or curve_file, not both")
	max_curve_age = input_data.get("curve_max_age_days", 7)
	if "curve_file" in input_data:
		curve_path = Path(input_data["curve_file"])
		if curve_path.suffix.lower() == ".csv":
			curve = load_curve_csv(curve_path, _date(input_data["curve_as_of"], "curve_as_of"),
							   valuation_date, max_age_days=max_curve_age)
		else:
			curve = load_curve_json(curve_path, valuation_date, max_age_days=max_curve_age)
	elif "curve" in input_data:
		curve = curve_from_data(input_data["curve"], valuation_date, max_age_days=max_curve_age)
	else:
		curve = None
	interpolation = input_data.get("curve_interpolation", "linear_zero")
	quotes = (load_quotes(input_data["quotes_file"], valuation_date,
					  max_age_days=input_data.get("quote_max_age_days", 1))
		  if "quotes_file" in input_data else ())
	quote_by_id = {quote.bond_id: quote for quote in quotes}
	tasks = [(_bond_from_data(item), item, settlement, calendar, quote_by_id, curve, interpolation,
			  _decimal(item["yield"], "yield")) for item in input_data["bonds"]]
	if workers == 1 or len(tasks) < 2:
		results = [_evaluate_bond(task) for task in tasks]
	else:
		with Pool(processes=workers) as pool:
			results = pool.map(_evaluate_bond, tasks)
	output = {"valuation_date": valuation_date.isoformat(), "settlement_date": settlement.isoformat(),
			  "results": results}
	if "demand_file" in input_data:
		observations = load_demand_observations(input_data["demand_file"])
		arc = arc_price_elasticity(observations[0], observations[1])
		fit = fit_log_log_elasticity(observations)
		output["price_elasticity"] = {
			"method": "signed midpoint arc between first two observations",
			"arc_estimate": str(arc),
			"log_log_fit": {
				"elasticity": str(fit["elasticity"]),
				"confidence_interval_95_normal_approx": [str(value) for value in fit["confidence_interval_95_normal_approx"]],
				"observations": fit["observations"],
			},
		}
	return output


def main() -> int:
	parser = argparse.ArgumentParser(prog="yubi-bond")
	parser.add_argument("input", help="JSON portfolio input")
	parser.add_argument("--workers", type=int, default=1,
					help="worker processes for independent bonds (default: 1)")
	args = parser.parse_args()
	if args.workers <= 0:
		parser.error("--workers must be positive")
	try:
		payload = json.loads(Path(args.input).read_text(encoding="utf-8"), parse_float=Decimal)
		result = evaluate(payload, workers=args.workers)
	except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
		print(f"input/pricing error: {exc}", file=sys.stderr)
		return 1
	print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=True))
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
