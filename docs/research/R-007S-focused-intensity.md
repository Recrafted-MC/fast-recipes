# R-007S: Focused stock intensity screen

Status: closed; stock intensity and short-density screens completed. No release
gate or default change. R-007M closed for stock inventory measurement
after four observable A/A JVMs (107/128 accepted), 16-segment median
absolute A/A differences 2.68% ordinary and 3.29% sustained.
[Exact calibration evidence](evidence/r007m-focused-calibration-v2.json).

## Decision and cells

Determine whether the original stock batching mechanism has a useful
intensity regime and whether its inactive and no-recomputation-saving
controls suggest a cost. Use the exact original production batching
implementation; no new production optimization. Both arms hash16,
arm 0 batching off, arm 1 on. Stock Fabric API, built-in recipes,
real connected player, 2x2 inventory menu. Six non-factorial cells:

| Cell | Prepared take | Question |
| --- | --- | --- |
| ordinary | Eight oak-log pickups | Inactive path overhead |
| table1 | One four-slot table craft | Shortest active scope |
| table4 | Four table crafts | Short quick move |
| table16 | Sixteen table crafts | Intermediate quick move |
| table64 | Sixty-four table crafts | Sustained reference |
| planks64 | Sixty-four one-slot quick-move crafts | Active scope without lookup savings |

One-slot and four-slot recipes differ in product, output count and
inventory behavior; their contrast is not a pure causal slot-count
effect. Do not fit a universal per-slot model. Break-even is a sampled
regime, not an interpolated exact threshold. Ordinary eight pickups are
not eight shift-clicks. The earlier A/A covered ordinary and table64
only; new short/one-slot cells are exploratory and may have poorer
precision. A/B differences cannot calibrate their A/A noise.

## Protocol and cap

Four independent fresh JVMs maximum, each with all six cells, two
rotations and their reversals, alternating initial arm order by block
and pair. Exactly 32 warmup pairs and 16 measured pairs per cell/JVM;
16 segments per arm window (four commands of four), preserve isolated
shell/controller/client and JVM workers, per-thread audit and raw
sibling counters, original host gates and minimum four accepted pairs
per order. Retain all observations, use all quality-passing measured
pairs, no adaptive retries. One single-segment preflight per cell/arm
checks exact state, craft stats, lookup and observed packet counts,
capability and cleanup before cell warmup. Capability initialization is
outside measured windows; the cached stock capability can remain true
while batching is disabled. Companion-only explicit intensity flag.
Driver retains the old A/A entry point and separate setup, result and
cleanup clocks. No network dispatch or full recipe-book proof; no
claims for packet-only, remainder or Lithium paths.

Budget: four measurement JVMs, 768 warmup and 384 measured pairs,
24,576 warmup and 12,288 measured segments, 48 single-segment
preflights. First block's entire archive must validate, all thread
affinity audits must pass, and ordinary/table64 must meet existing
observability gates before launching remaining three. Short cells
can be unobservable; retain and report them without restarting or
blocking reference investigation. Any incorrect functional/count
contract blocks expansion. No selection based on observed effects.
Pinned shared inputs and tooling unchanged.

## Analysis and stop rule

For each cell report independent block median paired CPU percent,
absolute CPU delta per prepared take and per craft, allocation delta
per craft, both order medians, setup/reset costs, focused share,
timer floor, drift, quality and raw observability. Primary result is
16 segments; nested 1/4 estimates diagnostic only. Distinguish
recipe invocations from output units. Ordinary take is an eight-click
sequence. Expected result-region lookup counts per craft: ordinary
2/2, four-slot off/on 5/2, one-slot off/on 2/2. Expected direct result
packets per craft: ordinary 1/1, four-slot 4/1, one-slot 1/1.
Full prepared windows add one preview per staged slot per segment;
these are prospective contracts to verify, not assumed evidence.
State-ID increments retained; ordinary parity required; active
state-ID changes expected. No subtraction of overlapping CPU clocks.

A descriptive repeatable-benefit screen requires all four blocks
observable, all four CPU medians negative, median across blocks <=-5%,
and both cross-block order medians negative. Cost counterpart >=+5%
and positive signs. Anything else unresolved/no clear signal, not
equivalence. This deliberately conservative directional screen uses
the exploratory A/A resolution target, not a formal confidence
interval or release threshold. Consider absolute savings, allocations,
drift, noise and prior broad/compatibility evidence before deciding
whether any further work is justified. In particular, prior packet-only
and remainder findings already exist; do not reopen automatically.
No further A/A or treatment campaign automatically, no promotion,
and no production source change. Review results, then decide whether
to close stock batching research, pursue a specific missing regime,
or advance R-008.


## First screen outcome and source review

Run 48715947954 (6b57ba5) passed all four JVMs, functional checks,
archive verification and CI. Exact summaries and artifact digests:
[evidence/r007s-stock-intensity-v1.json](evidence/r007s-stock-intensity-v1.json).
280/384 accepted measured pairs; 19/24 observable cells, no observed
affinity violations. table64 passes the repeatable-benefit criterion:
median -22.82% focused CPU, -84.49 us per take, -3530 B allocation per
craft; all four blocks -22.64 to -24.48% CPU. Ordinary -0.52%, zero
allocation delta, no directional cost signal. planks64 +1.68% CPU,
+8.58 us per take, +104 B per craft; all four CPU medians positive
but below the predefined repeatable-cost threshold. table1/4/16
observable in 2/2/3 of four blocks; negative CPU medians in every
observable block, descriptive partial medians -5.32/-10.15/-15.10%.
Do not infer an exact break-even threshold.

Raw archives for blocks 1 and 2 downloaded and SHA-256 verified.
Measured 16-segment arm wall median (ms) respectively:
table1 3.325/3.923, table4 4.881/5.488, table16 11.857/27.528.
Helper null sibling observations per 32 arms: table1 19/19,
table4 14/15, table16 6/0. Outer quality failures 0/0, 0/0, 0/1.
Busy above 15% when observable: table1 2/1, table4 0/2,
table16 3/3. This supports coarse host-counter accounting as the
principal short-cell limitation, not proof that all rejected
observations are contention-free.

Source audit: CraftingMenuBatchMixin redirects quickMoveStack's
Slot.onTake invocation to CraftingUpdateBatch.take(menu,slot,player,
stack). That hook receives no CraftingInput, recipe holder or occupied
count. CraftingLookup.findCombined obtains ingredientCount from an
already-created CraftingInput, but that is a different callback,
not a count supplied to the scope-entry hook. No maintained current
grid-occupancy field was found in the project's batching path.
A live scan of the 2x2/3x3 grid (early exit on second occupied slot)
or added accessor/state tracking would be new work on every eligible
take, including multi-slot workloads. A cached input/count from
a previous lookup would require a correctness proof of freshness
across grid changes, reloads and mod callbacks. One occupied slot
does not prove only one preview callback for remainder/custom paths.
The existing nested-scope flush/restoration must not be bypassed.
Given +0.134 us/craft median observed CPU cost and +104 B allocation
for one stock plank recipe, not a formal regression, defer adding
a single-slot predicate. No production change or new variant.

## Targeted short-density follow-up (frozen)

Protocol r007s-short-density-v1; only table1, table4, table16.
Keep four independent JVMs maximum, stock off/on hash16, unchanged
Java result-taking timer and four segments per RCON command.
Same 32 warmup pairs of 16 segments per arm (512 segments/arm/cell)
and 16 measured pairs per cell with alternating first arm.
For measured windows use 64 commands (256 segments) for table1 and
table4, 32 commands (128 segments) for table16. Chosen from observed
short wall durations: roughly 16x/16x/8x exposure, not a guaranteed
minimum wall duration. No idle padding or adaptive length. Aggregate
all focused segment clocks in each arm; normalize CPU and allocation
per take/craft by actual segment count; first 1/4/16 segment estimates
are nested diagnostics only. Preserve same fences, helper threshold,
raw counters, affinity, cgroup, runqueue and minimum four accepted
pairs per order. Archive exact per-phase command count schedule,
validate it offline. Four blocks use reversed workload order pairs;
no historical pooling or A/A noise claim for new short cells.

First JVM must pass structural, functional, isolation and all three
observability gates before three further JVMs launch. No gate on
effect direction/size. Same directional +/-5% descriptive screen as
v1. Stop after fixed budget, even if unobservable or inconclusive.
No automatic retry or promotion. Budget: 4 JVMs, 384 warmup pairs
(12288 segments), 192 measured pairs (81920 segments), 24 one-segment
preflights. Increased actual crafting work, not more JVM launches.
New short-cell precision remains exploratory; a reproducible
negative effect is not a formal release qualification. No new
packet-only/remainder/Lithium campaign or single-slot variant.

## Final short-density outcome

Run 48899965282 at 92e2651 and CI 48899965287 passed. All four JVMs,
12/12 workload/JVM combinations observable, 160/192 accepted measured
pairs, zero observed affinity violations and zero unobservable measured
raw sibling windows (median raw ticks 5–26.5). Exact summary rows and
artifact digests: [evidence/r007s-short-density-v1.json](evidence/r007s-short-density-v1.json).
These are archived verifier summaries, not a new independent raw analysis.

| Crafts per four-slot quick move | Median block CPU change | Paired median CPU delta/take (us) | Median allocation delta/craft (B) |
| --- | ---: | ---: | ---: |
| 1 | -5.8787% | -4.7830 | -3400 |
| 4 | -9.4417% | -6.7395 | -3482.02 |
| 16 | -15.9343% | -20.3076 | -3524.64 |
| 64 (prior v1, not pooled) | -22.8227% | -84.4902 | -3530.27 |

All three short-density cells meet the predefined benefit screen:
negative median in every block, aggregate <=-5%, both order medians
negative. The smallest sampled four-slot table quick move benefits;
no general exact break-even for every recipe. Single-craft CPU includes
the fixed result take and broadcast boundary, not only matching.
Block 2 table4 early/late drift -22.45% off and -16.92% on;
short-cell independent A/A calibration absent. These remain exploratory
focused effects, not equivalence or server-wide/release claims.
The observed 4m19s workflow completed the full fixed budget; no automatic
retry or further intensity screen. Defer single-slot bypass. Close
R-007S and return to the final R-007 decision.
