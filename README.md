# Yubi Challenge — Problem 1: Bond Pricing Engine

A deterministic, standard-library-only Python `Decimal` reference implementation for fixed-rate bullets, zeros, scheduled-principal amortizing bonds, and floating-rate bonds with supplied per-period reference rates. It supports annual/semiannual/quarterly/monthly frequency, short/long first and last stubs, six named day-count conventions, weekend/holiday calendars, explicit or T+n settlement, JSON zero curves, CSV/JSON quote ingestion, ex-coupon handling, yield inversion, accrued/clean/dirty price, duration, convexity and DV01. Demand elasticity remains separate and awaits confirmation of its ambiguous definition.

## Architecture flow

`JSON input + explicit settlement date` → validated typed bond → schedule (unadjusted accrual periods, optionally adjusted payment dates) → day-count fractions → Decimal discounted cash flows → clean/dirty price and safeguarded yield inversion → risk metrics → sorted deterministic JSON output.

The runtime pricing path uses Python's standard library only. Dependency/test versions are exact in `requirements.lock`; the container uses the exact Python `3.12.8-slim-bookworm` tag. The container command runs the same sample end-to-end.

## Run

From the repository root, run **`make run`**. The Makefile adds `src` to the module path for the sample command, without requiring an editable install. In a Python shell, the equivalent is `python -c "import runpy, sys; sys.path.insert(0, 'src'); sys.argv = ['yubi-bond', 'data/sample_bonds.json']; runpy.run_module('yubi_bond.cli', run_name='__main__')"`.

Tests: `make test` (standard-library `unittest` plus a Hypothesis monotonicity property test). Test/build dependencies, including transitive dependencies, are pinned in `requirements.lock`.

## Financial conventions and limitations

Yields are nominal annual rates compounded at the bond's coupon frequency. Prices are currency units for the stated face amount; redemption is a percentage of face. Coupon cash flows use outstanding principal × (fixed coupon or supplied reference rate plus spread) × the selected accrual fraction. The yield reference formula is `P = Σ CF_i / (1 + y/f)^(f*t_i)`, where `t_i` is the selected year fraction from settlement to payment. Accrued interest prorates the current scheduled coupon by the convention fraction elapsed over the full coupon period; on the coupon date it is zero. When an optional ex-coupon date is reached before payment, the buyer loses coupon entitlement and accrued interest is reduced by the full coupon. Payment date adjustments do not change accrual boundaries. ACT/ACT ICMA requires explicit regular reference periods, which the schedule carries across the full settlement-to-payment interval; stub periods use adjacent regular reference intervals and first/last stub length is selected explicitly as short or long. Ex-coupon dates are supplied explicitly for each scheduled period; no market-standard ex-date lag is assumed.

Yield inversion uses Newton iterations only when the proposed step remains within the current bracket; otherwise it falls back to bisection. The bracket is maintained throughout, and the solver raises a clear error if it cannot bracket or converge. Output Decimal values are serialized as strings to preserve exact decimal representation. The optional NumPy float64 path is for comparison only; Decimal remains authoritative. The seeded benchmark reports latency percentiles, throughput, speedup, and maximum observed price error. It has not yet been run to completion at 100k bonds.

An optional JSON curve file, CSV curve file (with `curve_as_of`), or inline `curve` object contains an `as_of` date and strictly increasing maturity/zero-rate nodes. The loader rejects stale curves (default maximum age seven days), non-monotone dates, negative-time nodes, and non-finite rates. Rates are interpreted as continuously compounded zero rates. Interpolation options are linear zero rates and log-linear discount factors; extrapolation is rejected. The sample curve is synthetic. CSV/JSON market quotes are validated for duplicate identifiers, future dates, stale ages, and positive prices. Holiday calendars can be loaded from JSON files; `data/calendars/nse_india.json` is an intentionally empty schema template, not an authoritative NSE calendar. Replace it with verified year-specific exchange dates before using it for settlement or payment adjustment.
