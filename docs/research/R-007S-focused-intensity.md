# R-007S: Focused stock intensity screen

Status: frozen exploratory screen, awaiting live validation. No release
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
