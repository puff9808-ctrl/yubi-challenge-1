# Problem 1 — High-Precision Bond Pricing Engine

Candidate Name: [Full Name]  
Institution & Roll Identifier: [College | Roll Number]  
GitHub Repository Link: [URL]  
Target Commit Hash: [SHA]

## 1. Problem Definition
Compute deterministic bond cash flows, accrued interest, clean/dirty prices from yield, yield from dirty price, and standard interest-rate risk measures using explicit conventions and dates.

## 2. Solution Approach with use case
A user supplies JSON bond terms, explicit valuation/settlement dates, and a yield. The engine validates terms, generates and adjusts cash-flow schedules, computes prices and risk, and emits sorted deterministic JSON. The reference path uses Python `Decimal` and the standard library. Newton steps are accepted only inside a maintained yield bracket; otherwise the solver bisects. Scope includes fixed-rate bullets, zeros, scheduled-principal amortizing bonds, and floating coupons with supplied per-period reference rates; stub rules, day counts, payment adjustments, and ex-coupon dates are explicit inputs. Demand elasticity is excluded pending confirmation of its ambiguous definition.

## 3. User Interface
Command-line JSON input; `make run` builds and runs the sample portfolio.

## 4. System Architecture & Technical Approach
Yield cash flows are discounted as `Σ CF_i / (1 + y/f)^(f*t_i)`. Six day-count conventions and four business-day conventions are implemented. An optional zero curve supports CSV/JSON input and linear-zero or log-linear-discount-factor interpolation without extrapolation. Market quotes load from CSV/JSON with validation. Schedule, accrual, pricing, solver, curves, risk, and CLI are separate modules. Risk reports Macaulay/modified duration, convexity, and DV01. An optional NumPy float64 path is benchmarked against Decimal; it is not the reference valuation path.

## 5. Invariants, Concurrency & Edge Conditions
Tests cover par pricing on coupon dates, yield-price round trips, Hypothesis monotonicity, finite-difference risk, clean/dirty/accrued identity, principal reconciliation including amortization, adjusted payment dates, textbook day counts, ICMA/ISDA, stubs, zero/negative/high yields, malformed terms, and settlement at maturity. Invalid inputs fail explicitly. Decimal output is serialized as strings and JSON keys are sorted. This implementation does not add concurrency.

## 6. Empirical Benchmarks & Performance Metrics
A 1,000-bond smoke run (seed 20261205; synthetic Jan-1/May-1/Dec-25 holidays; mixed frequencies/day counts/business-day conventions) ran on Windows 11, AMD64 Family 25 Model 68 Stepping 1, Python 3.14.7. Schedule generation: 4,427.37 bonds/s, p50/p95/p99 145.6/754.9/836.8 µs. Decimal pricing: 1,030.07 bonds/s, p50/p95/p99 345.9/6,966.7/7,173.1 µs. NumPy pricing: 1,803.17 bonds/s, p50/p95/p99 51.7/5,796.0/5,897.0 µs; observed speedup 1.7505x and maximum absolute price error 5.634975371392E-13. Yield inversion: 67.88 bonds/s, p50/p95/p99 5,104.0/103,120.5/136,101.6 µs; round-trip maximum absolute yield error 3.34665506560803E-15. These are smoke-run measurements, not representative 100k results; the required 100k run remains outstanding.

## 7. Trade-Off Analysis & Scalability Limits
The Decimal reference prioritizes explainability and determinism over peak throughput. NumPy may improve price-only throughput but converts to binary floats; compare its observed error against Decimal and keep it optional. Schedule generation, Decimal exponentiation, and safeguarded yield inversion are expected bottlenecks. The benchmark measures them at 100k bonds; further scale should follow profiling rather than speculative optimization.

## 8. AI Assistance Audit Log
GitHub Copilot in Visual Studio assisted with implementation and review; the model identifier was not exposed. See `AI_LOG.md` for diagnosed issues and fixes. Candidate details and repository metadata must be filled before submission.
