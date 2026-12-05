import argparse
import platform
import random
import sys
import time
from multiprocessing import Pool
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from yubi_bond.calendar import HolidayCalendar
from yubi_bond.fastpath import dirty_price_numpy
from yubi_bond.models import Bond, FREQUENCIES
from yubi_bond.pricing import dirty_price
from yubi_bond.schedule import _generate_schedule_cached, add_months, generate_schedule
from yubi_bond.solver import yield_from_dirty_price


SEED = 20261205
DAY_COUNTS = ("30/360 US", "30E/360", "ACT/360", "ACT/365F", "ACT/ACT ISDA", "ACT/ACT ICMA")
FREQUENCY_NAMES = tuple(FREQUENCIES)
BUSINESS_DAY_CONVENTIONS = ("Unadjusted", "Following", "Modified Following", "Preceding")
BENCHMARK_CALENDAR = HolidayCalendar(frozenset(
    date(year, month, day)
    for year in range(2020, 2040)
    for month, day in ((1, 1), (5, 1), (12, 25))
))
_WORKER_CALENDAR = None


def _initialize_yield_worker(calendar: HolidayCalendar) -> None:
	global _WORKER_CALENDAR
	_WORKER_CALENDAR = calendar


def _yield_worker(task):
	index, item = task
	start = time.perf_counter()
	result = yield_from_dirty_price(item[0], item[1], item[3], calendar=_WORKER_CALENDAR,
									business_day_convention=item[4])
	return index, result, (time.perf_counter() - start) * 1_000_000


def timed_yield_portfolio(portfolio, workers: int):
	_generate_schedule_cached.cache_clear()
	if workers == 1:
		return timed_portfolio(portfolio, lambda item: yield_from_dirty_price(
			item[0], item[1], item[3], calendar=BENCHMARK_CALENDAR,
			business_day_convention=item[4]))

	start = time.perf_counter()
	results = [None] * len(portfolio)
	latencies = [0.0] * len(portfolio)
	chunksize = max(1, len(portfolio) // (workers * 8))
	with Pool(workers, initializer=_initialize_yield_worker,
			  initargs=(BENCHMARK_CALENDAR,)) as pool:
		for index, value, latency in pool.imap_unordered(
				_yield_worker, enumerate(portfolio), chunksize=chunksize):
			results[index] = value
			latencies[index] = latency
	return results, time.perf_counter() - start, latencies


def percentile(samples: list[float], quantile: float) -> float:
	ordered = sorted(samples)
	index = min(len(ordered) - 1, max(0, int((len(ordered) - 1) * quantile)))
	return ordered[index]


def make_portfolio(count: int) -> list[tuple[Bond, date, Decimal, Decimal, str]]:
	rng = random.Random(SEED)
	portfolio = []
	for index in range(count):
		year = 2020 + rng.randrange(8)
		month = rng.randrange(1, 13)
		issue = date(year, month, 1)
		frequency = FREQUENCY_NAMES[index % len(FREQUENCY_NAMES)]
		first = add_months(issue, 12 // FREQUENCIES[frequency])
		maturity = add_months(issue, 60)
		convention = DAY_COUNTS[index % len(DAY_COUNTS)]
		coupon = Decimal(rng.randrange(100, 1001)) / Decimal(10000)
		yield_rate = Decimal(rng.randrange(100, 1001)) / Decimal(10000)
		settlement = add_months(issue, 12)
		bond = Bond(f"B{index:06d}", Decimal("100"), coupon, frequency,
					issue, first, maturity, convention)
		business_day_convention = BUSINESS_DAY_CONVENTIONS[index % len(BUSINESS_DAY_CONVENTIONS)]
		portfolio.append((bond, settlement, yield_rate, Decimal(0), business_day_convention))
	return portfolio


def timed_portfolio(portfolio, function):
	result = []
	latencies = []
	start = time.perf_counter()
	for item in portfolio:
		item_start = time.perf_counter()
		result.append(function(item))
		latencies.append((time.perf_counter() - item_start) * 1_000_000)
	elapsed = time.perf_counter() - start
	return result, elapsed, latencies


def report_latency(samples: list[float]) -> dict[str, float]:
	return {f"p{quantile}": percentile(samples, quantile / 100) for quantile in (50, 95, 99)}


def main() -> None:
	parser = argparse.ArgumentParser()
	parser.add_argument("--count", type=int, default=100_000)
	parser.add_argument("--workers", type=int, default=1,
						help="worker processes for yield inversion only (default: 1)")
	args = parser.parse_args()
	if args.count <= 0:
		parser.error("--count must be positive")
	if args.workers <= 0:
		parser.error("--workers must be positive")
	portfolio = make_portfolio(args.count)
	print(f"environment: OS={platform.platform()} CPU={platform.processor() or 'unknown'} Python={platform.python_version()}")
	print(f"assumptions: count={args.count} seed={SEED} face=100 maturity=5y; mixed frequencies={','.join(FREQUENCY_NAMES)}; day-counts={','.join(DAY_COUNTS)}; business-day-conventions={','.join(BUSINESS_DAY_CONVENTIONS)}; fixed-rate bullets; synthetic Jan-1/May-1/Dec-25 holidays; settlement=issue+1y; yield_workers={args.workers}")

	schedules, elapsed, schedule_latencies = timed_portfolio(portfolio, lambda item: generate_schedule(
		item[0], BENCHMARK_CALENDAR, item[4]))
	print(f"schedule: bonds/sec={args.count / elapsed:.2f} elapsed_sec={elapsed:.3f} latency_us={report_latency(schedule_latencies)}")

	prices, elapsed, decimal_samples = timed_portfolio(portfolio, lambda item: dirty_price(
		item[0], item[1], item[2], calendar=BENCHMARK_CALENDAR, business_day_convention=item[4]))
	decimal_rate = args.count / elapsed
	decimal_latency = report_latency(decimal_samples)
	print(f"price_from_yield_decimal: bonds/sec={decimal_rate:.2f} elapsed_sec={elapsed:.3f} latency_us={decimal_latency}")
	fast_prices, fast_elapsed, fast_samples = timed_portfolio(portfolio, lambda item: dirty_price_numpy(
		item[0], item[1], item[2], calendar=BENCHMARK_CALENDAR, business_day_convention=item[4]))
	fast_rate = args.count / fast_elapsed
	fast_latency = report_latency(fast_samples)
	max_price_error = max((abs(reference - fast) for reference, fast in zip(prices, fast_prices)), default=Decimal(0))
	print(f"price_from_yield_numpy: bonds/sec={fast_rate:.2f} elapsed_sec={fast_elapsed:.3f} latency_us={fast_latency}")
	print(f"numpy_speedup={fast_rate / decimal_rate:.4f}x max_absolute_price_error={max_price_error}")
	for index, price in enumerate(prices):
		portfolio[index] = (portfolio[index][0], portfolio[index][1], portfolio[index][2], price,
							portfolio[index][4])

	yields, elapsed, yield_samples = timed_yield_portfolio(portfolio, args.workers)
	print(f"yield_from_price: bonds/sec={args.count / elapsed:.2f} elapsed_sec={elapsed:.3f} latency_us={report_latency(yield_samples)} workers={args.workers}")
	max_error = max((abs(recovered - item[2]) for recovered, item in zip(yields, portfolio)), default=Decimal(0))
	print(f"yield_round_trip_max_abs_error={max_error}")


if __name__ == "__main__":
	main()
