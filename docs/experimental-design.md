# Experimental design and performance decisions

This is the prospective research policy for Fast Recipes. It complements
[benchmark instructions](benchmarking.md) and [verification](verification.md).
Historical protocols and decisions keep their original endpoints, thresholds
and evidence. A new policy does not retroactively qualify an old result.

## Start with a decision, not a matrix

Before writing or launching a campaign, record the decision it will inform:
the candidate and control, mechanism, expected affected work, plausible
failure modes, minimum practically useful effect or maximum acceptable cost,
and what evidence would change the decision. Distinguish an optimization
screen, correctness check, causal diagnostic and release qualification.
An experiment with no actionable result is not a milestone.

Specify the estimand and measurement boundary: CPU per lookup, result take,
craft, active block-entity tick, player transaction or server tick. Include
absolute costs and denominators as well as percentages. Normalize only
equivalent completed work. Measure allocations, operation counts, packet
counts, retained memory, cold/reload cost or wall time when relevant; do
not substitute one metric for another. Packet counts are not network bytes,
allocation is not GC time, and local CPU is not total server MSPT.

## Evidence layers

| Layer | Question | Typical measurement |
| --- | --- | --- |
| Correctness | Does the real path preserve semantics? | Deterministic output, precedence, state, remainder, reload and compatibility checks |
| Focused performance | What is the cost of the affected operation? | Real packaged code, concentrated work, CPU and allocation per operation |
| Subsystem integration | Do gains survive surrounding code? | Real menus, recipe manager, packet handling and block-entity state |
| Server impact | Is the feature useful or harmful in deployment? | Representative tick/player load, CPU, throughput, GC and memory |

Choose the smallest layer that answers the question; retain higher-layer
checks for plausible external costs. No focused benchmark alone establishes
release safety. Conversely, do not use a diluted whole-transaction metric
as the sole tool for diagnosing a localized optimization. An end-to-end
regression concern must be addressed, not dismissed because a local
benchmark improves. Predeclare which integration safeguards actually gate
the decision. Separate packet-only and recomputation paths where mechanisms
or benefit/cost tradeoffs differ.

## Design for signal before buying precision

- Estimate how much baseline CPU is inside the affected path, and how much
  a plausible change can move the endpoint. If a path consumes fraction f
  of the measured CPU and becomes r cheaper, the expected broad saving is
  approximately f*r, assuming other costs stay fixed.
- Amplify affected work, not merely elapsed time or repetitions of fixture
  setup. Prepare equivalent valid states before timing; validate outputs
  after timing when this does not change semantics. Use batched timing
  boundaries instead of per-operation clocks when practical. Retain an
  integration control for any excluded work that could change with the feature.
- Vary meaningful intensity (crafts per click, slots, active furnaces,
  recipe diversity, hit/miss rate) to reveal fixed cost, marginal cost,
  saturation and break-even behavior. A high-density synthetic load is not
  a claim about ordinary gameplay. Include ordinary/inactive negative
  controls and representative workloads; do not infer prevalence without data.
- Keep real production code, mixins, runtime state, predicates and
  compatibility checks in the relevant path. Confirm any direct driver
  actually reaches that path. Do not substitute a mock that bypasses it.
  Account for instrumentation, dispatch, state reset, JIT, GC, caches,
  host load and execution order; measure or control the suspected source.
- Prefer a within-host or within-JVM counterbalanced comparison where
  isolation is demonstrable; independent JVM/host blocks remain the
  inferential units. Repeated operations and windows are not independent
  JVMs. Separate warmup, timed work and correctness/profiling diagnostics.

## Stage gates and resource budgets

1. **Design and feasibility:** inspect prior evidence and source; describe
   causal path, estimand, controls, expected signal, validity threats and
   resource cap. Validate fixtures and path identity, including a real
   end-to-end smoke and artifact write/read round trip before scaling.
2. **Calibration:** a small A/A pilot (normally 2–4 fresh JVMs) explores
   useful workload density, timer floor, warmup, order effects, dispersion
   and relevant CPU share. This is exploratory, not a confidence interval.
   If the endpoint cannot resolve the decision margin, redesign first.
3. **Screen:** normally 3–6 independent blocks on the most informative
   positive and negative cases; compare absolute and relative changes,
   both orders, A/A noise and operation counts. Stop weak or redundant
   candidates. A screen selects candidates; it does not qualify them.
4. **Confirmation:** freeze a new protocol before confirmatory treatment.
   Justify sample size using pilot variability, meaningful effect/precision,
   the independent unit and intended interval/test. Specify fixed or valid
   sequential stopping, selection and exclusion rules, analysis, budget
   and gate(s); use a separate confirmation dataset. Do not count
   exploratory samples as independent confirmation.
5. **Integration/release:** choose representative and worst plausible
   cases based on mechanisms, not all combinations by default. Preserve
   functional, compatibility, artifact and memory/reload requirements;
   record residual uncertainty and a separate explicit promotion decision.

The small-pilot sizes are starting budgets, not universal statistical
thresholds. Existing frozen campaigns retain their original rules. Larger
campaigns (including factorial coverage) require a written reason for
each cell, the decision precision, an estimate of JVMs/pairs and runner
cost, and an explanation of why better isolation or a smaller design
will not answer the question. Never increase repetitions simply because
a previous interval was inconclusive. No automatic retries of a valid
inconclusive experiment or unbounded matrix expansion. Review the
remaining decision first; an engineering candidate can be closed with
uncertainty if further information is unlikely to change its disposition.

## Evidence quality and interpretation

Preflight at least one complete measurement, successful marker creation,
artifact archive/re-extraction and offline validator invocation on the
same layout. Exercise treatment as well as control when they take different
paths. Pin the shared build and fixtures, record actual runtime identity,
host gates and selection rules. Preserve raw data, rejected samples,
logs and reasons; recover valid evidence rather than rerun work when a
strictly offline error can be proven. Separate correctness failure,
infrastructure failure, calibration failure, valid non-regression failure
and an unresolved confidence interval. A failed A/A gate means the
measurement is not calibrated, not that treatment regressed. A failed
non-regression gate is not by itself proof of a regression.

For each campaign record the hypothesis, decision, protocol/version, work
units, timer boundary, baseline cost, expected signal, control/treatment,
fixture/path checks, sample-size rationale, budget, quality/exclusion
rules, analysis, stopping rule and next decision in its research entry
or checked-in plan. Record actual costs and conclusions afterwards.
Use commit messages to identify the question being answered and whether
a change is design, feasibility, measurement, analysis or promotion.
Do not silently change endpoints, margins, selection, sample size or
pooling after examining confirmatory effects; explicitly version a new
prospective design and retain the old decision.

## Adoption

The first application is [R-007M](research/R-007M-measurement-design.md),
a focused crafting benchmark feasibility milestone. R-007's frozen
Lithium qualification is allowed to finish as written; its outcome
remains valid only under that protocol. The new design applies before
further campaigns for batching, cooking, smithing or stonecutting.
