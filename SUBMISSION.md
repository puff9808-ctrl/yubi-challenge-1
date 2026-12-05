# Problem 1 — High-Precision Bond Pricing Engine

Candidate Name: Not provided (fill before final submission)<br>
Institution & Roll Identifier: Not provided (fill before final submission)<br>
GitHub Repository Link: https://github.com/puff9808-ctrl/yubi-challenge-1<br>
Target Commit Hash: d86d06eca5766a935b34c8eb39f81215349467f2 (implementation and benchmark)

## 1. Problem Definition
Compute deterministic bond cash flows, accrued interest, clean/dirty prices from yield, yield from dirty price, and standard interest-rate risk measures using explicit conventions and dates.

## 2. Solution Approach with use case
A user supplies JSON bond terms, explicit valuation/settlement dates, and a yield. The engine validates terms, generates and adjusts cash flows, computes prices and risk, and emits sorted deterministic JSON. The reference path uses Python `Decimal`. The safeguarded solver maintains a yield bracket and uses Newton steps only inside it, falling back to bisection. Scope includes bullets, zeros, scheduled-principal amortizing bonds, and floating coupons with supplied reference rates. Stubs, day counts, payment adjustments, and ex-coupon dates are explicit. Price elasticity is defined as signed midpoint-arc elasticity between two supplied price/quantity observations; this small descriptive estimator does not claim causality or a demand-curve fit.

## 3. User Interface
Command-line JSON input; `make run` runs the sample, and `python -m yubi_bond.cli data/sample_bonds.json --workers 4` prices portfolio bonds in parallel.

## 4. System Architecture & Technical Approach
Yield cash flows are discounted as `Σ CF_i / (1 + y/f)^(f*t_i)`. Six day-count conventions and four business-day conventions are implemented. An optional zero curve supports CSV/JSON input and linear-zero or log-linear-discount-factor interpolation without extrapolation. Market quotes load from CSV/JSON with validation. Schedule, accrual, pricing, solver, curves, risk, and CLI are separate modules. Risk reports Macaulay/modified duration, convexity, and DV01. An optional NumPy float64 path is benchmarked against Decimal; it is not the reference valuation path.

## 5. Invariants, Concurrency & Edge Conditions
Tests cover par pricing, yield-price round trips, Hypothesis monotonicity, finite-difference risk, accrual/principal reconciliation, day counts, stubs, negative/zero/high yields, malformed terms, and deterministic output. Elasticity tests verify the midpoint formula and reject invalid/unidentifiable data. CLI portfolio pricing supports optional multiprocessing; ordered results remain byte-identical to serial output.

## 6. Empirical Benchmarks & Performance Metrics
Windows 11-10.0.26200 / AMD64 Family 25 Model 68 Stepping 1 / Python 3.14.7; command `python benchmarks/run_benchmark.py --count 100000 --workers 4`; seed 20261205, 100,000 fixed-rate bullets, five-year maturity, mixed frequencies/day counts/business-day conventions, synthetic holidays. Schedule: 4,153.12 bonds/s, p50/p95/p99 132.6/683.9/743.6 µs. Decimal price: 1,139.88 bonds/s, 87.729s. NumPy price: 1,929.76 bonds/s, 51.820s, 1.6930x; max absolute price error 6.308907508145E-13. Four-worker yield inversion: 1,006.03 bonds/s, 99.400s, p50/p95/p99 2,110.5/15,432.3/16,545.0 µs; round-trip max yield error 3.51061344854731E-15. The measured stages totaled 263.027s. This is the completed 100k benchmark on Windows/Python 3.14.7, not inside the pinned container. Docker is unavailable here, so Python 3.12.8 container validation remains outstanding. A separate 1,000-bond run measured cold-cache serial yield at 297.78 bonds/s (3.358s) versus four workers at 775.99 bonds/s (1.289s, 2.61x). Benchmark output includes OS, CPU, interpreter, seed, p50/p95/p99, throughput, and round-trip error. The reviewer-reported 120 bonds/s implies about 13.9 minutes for 100k serial inversions alone; the measured four-worker run was 99.400s on this different Windows machine, so neither result should be substituted for a target deployment measurement.

## 7. Trade-Off Analysis & Scalability Limits
Decimal exponentiation remains the pricing cost; the former solver loop also repeated schedule access and day-count calculations. It now precomputes each future cash flow and its exponent once per bond. At 10x load, batch bonds across processes (benchmark worker counts first), reuse immutable prepared cash flows, and only then consider a compiled/vectorized discount kernel validated against Decimal. Multiprocessing overhead can erase gains for small batches. Floating spreads may be negative; the model applies supplied reference rate plus spread without an implicit floor, so the caller must provide floor conventions if required.

## 8. AI Assistance Audit Log
GitHub Copilot assisted with implementation; the model identifier was unavailable. Example of a flawed suggestion: the first par invariant expected ACT/ACT ISDA coupon periods to price exactly at par at yield equal to coupon under nominal frequency compounding. The test failed by about 0.000495 per 100 face because ISDA year fractions vary around leap years, so `f*t` is not an integer coupon count. I diagnosed the mismatch by checking the period fractions and corrected the invariant to regular 30E/360, retaining the pricing formula and documenting its convention dependency. Further diagnosed issues and fixes are in `AI_LOG.md`.
