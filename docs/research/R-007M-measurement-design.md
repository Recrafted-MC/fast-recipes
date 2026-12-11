# R-007M: Focused performance measurement design

Status: focused driver feasibility and exploratory independent-JVM calibration passed; methodology milestone closed for stock inventory screening. This milestone precedes new
R-007 performance campaigns and informs R-008 and R-009. Follow the
[experimental design policy](../experimental-design.md).

## Decision and evidence

Determine whether a concentrated real-menu benchmark can measure
marginal batching cost and benefit with substantially less unrelated
work than the protocol-driven transaction fixture. If feasible, use
it to determine the useful intensity range and inactive/packet-only
overhead before designing any further confirmation. If not, retain
the existing menu CPU probe and refine its boundary, rather than
increase the broad-CPU matrix automatically.

R-007 already established stock operation-count reductions, standalone
CPU qualification (6/6), and functional Lithium composition. The
[recovered Lithium screen](evidence/r007-lithium-screen-summaries.json)
shows large stock mixed/nine-slot menu CPU and allocation savings.
Packet-only matched menu CPU is unfavorable in all six screen cells.
Both micro-optimization candidates were abandoned. Do not reopen
these decisions without a specific new mechanism or decision need.

The original ordinary calibration measured only 3.29–4.70% menu CPU
share of broad CPU. Remainders perform eight crafts with 72 menu
clicks and repeated staging/recovery/verification commands. Larger
whole-transaction windows did not consistently improve dispersion.
The targeted Lithium campaign 48443588867 has completed calibration:
remainders A/A median +0.88%, interval [-1.36,+4.86], 380/384
accepted; heavy mixed +0.34%, interval [-0.74,+1.38], 379/384.
Only heavy mixed treatment is authorized; remainder calibration
failure is not a treatment regression. Record the final outcome
separately in R-007; do not pool its data or rerun remainders under
the old protocol merely to obtain a passing interval.

## Measurement boundary and real path

Current `MenuTimingMixin` instruments every actual inventory/crafting
menu `clicked` call. It excludes packet dispatch and idle ticks but
includes staging/recovery clicks and two clock reads per click.
The existing direct recipe-manager probe in `LookupProbeMixin`
provides a precedent for amortized timing of real server code.

Primary candidate: a companion-only command executes batches of
actual result clicks on the server thread with an existing connected
test ServerPlayer, valid prepared InventoryMenu/CraftingMenu state
and authoritative result slot. Invoke AbstractContainerMenu.clicked
with the actual result slot and pickup or QUICK_MOVE mode (verify
26.3 signatures and preconditions); do not call Slot.onTake directly
or replace the crafting algorithm. CraftingMenuBatchMixin redirects
quickMoveStack's onTake, and CraftingUpdateBatch.supports requires
exact vanilla menu/result-slot classes, a ServerPlayer on ServerLevel,
the server thread and exact RecipeManager. Packet batching additionally
depends on the real connection and player.containerMenu identity.
A dummy player, subclassed menu, detached connection or direct
onTake would not establish equivalent execution. Do not substitute
a no-op connection and call it packet-performance evidence.

Prepare inputs and clear/verify results outside the timing boundary
where possible without changing the state transition. A real menu can
only take a finite number of results before restaging. Compare bounded
prepared batches, or time result-taking segments and accumulate their
CPU with documented timer overhead; do not assume arbitrary independent
menus are equivalent to the active connected player's menu. If a dense
batch requires state-reset work inside the boundary, measure and report
that separately and retain a reset-only diagnostic control. No ticking
or task-pump reentry within a synchronous timing batch; bound duration
so a single command cannot create an unrepresentative stall. Keep
network dispatch/acknowledgement effects in the protocol integration
layer; actual packet send/flush calls should still execute if the
focused benchmark claims packet-path coverage. State IDs, synchronizer,
inventory/result slots, statistics, recipe-use accounting, remaining
items, capability history and cleanup need explicit parity checks.
Audit that no benchmark instrumentation or command ships in the
production JAR. Keep existing fixture and companion entry-point
restrictions; if a new command is needed, require the benchmark flag,
companion and isolated test install.

## Feasibility before scaling

Implement the smallest driver for one built-in stock sustained
four-slot result take and an ordinary pickup control. Use the same
adaptive-hashed16 production implementation in both arms; compare
batching off/on, with separate lookup state where the existing selector
requires it. Start with the existing connected player/active menu,
not a pool of synthetic players. First prove valid preparation,
real quick-move routing, scope eligibility, expected craft/click
counts, exact inventory/recipe/statistics/packet observations and clean
final state. Compare a matched protocol-driven fixture; direct result
counts must be interpreted with equivalent preparation and send
boundaries, not the whole-transaction counts blindly copied.
Use untimed tracing for proof of path, separate from timing.
Test both selector settings, inactive path and a failed/partial
capacity case. Verify actual direct and end-to-end paths on stock
Fabric before adding Lithium or a custom ingredient. Include a
complete live record, archived validation and negative tests for
missing/duplicate evidence. Stop after at most two fresh smoke JVMs
in the initial feasibility run; if the path is not equivalent, revise
the driver, do not launch a timed matrix.

## Calibration proposal (not yet a frozen executable protocol)

After feasibility, choose the timer and batch/reset boundary based on
the actual driver. Initial cap: four fresh JVMs, two workload classes
(ordinary and sustained four-slot) per JVM with balanced class order.
Use identical A/A arms, counterbalanced initial order, fixed work per
arm and a few predeclared candidate batch sizes. Keep warmup separate.
Measure baseline absolute ns/result take, ns/craft, bytes/craft,
timer floor, reset cost, within-run early/late drift and between-JVM
dispersion. Use Linux host quality and existing cgroup checks; short
unobservable windows are not assumed good. Compare to existing
menu/broad boundary on the same work, without treating overlapping
metrics as independent. Require demonstrable path identity, useful
signal and stable enough precision to inform the intended decision.
Set numerical screen criteria and sample sizes before execution,
using feasibility timings; do not make this proposal a release gate.
If the driver cannot concentrate meaningful work or reduce variance,
redesign or close the attempt. No automatic repeat or treatment launch.

Only after reviewing calibration, propose a screen with short/sustained
takes (e.g. 1, 4, 16, 64 crafts where valid), slot count and ordinary
negative control, initially on stock; include remainder transitions
and packet-only where they answer specific unresolved questions.
Use the smallest informative cells, initially at most six independent
blocks, not a full Cartesian product. Keep absolute CPU/operation,
allocation and counts; estimate fixed and marginal cost/break-even
only within supported workload range. Verify realistic integration
and Lithium composition separately when their risks warrant it.
Formal confirmation size and practical overhead/benefit thresholds
must be justified from this pilot; do not transplant the broad +/-3%
criterion onto a different endpoint without justification.

## Roadmap transfer

R-008 cooking: reuse the existing real furnace tick-sprint fixtures,
move loading/verification outside timed ticks where appropriate, vary
active block-entity density, steady/alternating/invalid inputs and
hit/miss rates, inspect sleeping and Lithium effects. First audit
existing 96-furnace study evidence, then choose a small density pilot
and measure CPU per active furnace tick, lookup counts and overall
tick CPU. Distinguish loaded, active and sleeping entities. No
assumption that 1024 furnaces or all feature combinations are necessary.

R-009 smithing/stonecutting: reuse the existing preview-boundary station
timing (already excludes setup, takes and verification), amplify actual
preview/selection work and distinguish inactive cases, result-taking
semantics, recipe diversity and integration. Review existing data
before selecting more measurements.

## Exit criteria

A verified concentrated real-path driver plus a reviewed calibration
report and a prospective decision about whether to screen, redesign,
or stop. A design document alone is not a completed performance
benchmark. Existing R-007 qualification and release defaults are
unchanged; no production optimization or promotion belongs in this
milestone.


## Initial implementation and feasibility run

The first companion-only driver (8dcc48a, a62669c) accepts a single
connected player with the exact InventoryMenu class and explicit
focusedCrafting and benchmarkBatching JVM flags. It calls clicked
with pickup or QUICK_MOVE and broadcasts changes after each click.
Its bounded timing wraps the whole click sequence plus broadcast, not
packet dispatch, and does not time staging/cleanup. Traced correctness
cases run without this timer; untraced timings are exploratory only.

Run 48451824955 (9c2ade2) uses two fresh stock Fabric API JVMs,
counterbalancing batching and direct/protocol order. Per JVM, each
batching state exercises eight ordinary pickups, 64 sustained
four-slot crafts, and a four-craft input with inventory capacity for
one, through both drivers. Additional untraced direct ordinary and
sustained cases yield 16 total cases per JVM. Verify authoritative
preview, grid consumption, carried stack, output, crafted statistics,
client preview, lookup and direct packet counts, stock capability,
trace completion and empty cleanup. Preserve full-content packet counts
and state IDs descriptively; do not demand identical network dispatch
from a direct command. Direct/protocol lookup or result-packet count
differences prevent the initial feasibility pass and require review.
The offline verifier consumes the downloaded artifacts, retains
differences, checks completion and identities, and records file hashes.
Standard CI includes missing-marker, duplicate-case and packet
difference regressions.

No host-quality timing gate or warmup calibration in this functional
smoke; do not compare its timing rows as performance results. Recipe-use
accounting beyond crafted statistics, exact recipe-book/state-ID
semantics and equivalence of any omitted packet-dispatch work still
require review before extending the benchmark's claims. Initial driver
uses the active 2x2 inventory only; no synthetic menu pool or repeated
restaging inside the timer. No Lithium or custom-ingredient extension
until stock feasibility is understood. No automatic calibration
workflow launch.

The preceding Lithium run 48443588867 has finished: heavy mixed
passed its original A/B CPU gate (-1.71%, interval [-3.09,-0.95],
371/384 accepted). Remainders was not calibrated and no treatment
was run. The overall decision job failed as designed because not all
cells qualified. Do not retry it automatically.


## Feasibility outcome

Run 48451824955 passed prepare, both fresh JVMs, and the offline
artifact gate. All 32 cases completed (24 traced functional and eight
untraced timing observations); no lookup/direct-result-packet differences
between direct and protocol paths. The production JAR exclusion check
and standard CI passed, including the new validator regression tests
on the later CI run 48452012845.

Per result-taking region (not whole staged transaction), both blocks
and drivers agree exactly:

| Workload | Lookups off/on | Direct result packets off/on | State ID increment off/on |
| --- | --- | --- | --- |
| Eight ordinary pickups | 16/16 | 8/8 | 16/16 |
| 64 sustained four-slot crafts | 320/128 | 256/64 | 261/69 |
| One craft into partial inventory capacity | 5/2 | 4/1 | 9/6 |

Inventory, input consumption, carried stack, crafted statistics,
observed result preview and cleanup passed. Full-content snapshots
were zero on direct cases; ordinary protocol cases observed 1–6.
Thus the direct driver is not a substitute for network dispatch or
synchronization testing. The observed state-ID increments agree for
these fixtures but this is not a general state-ID correctness proof.

Untraced sustained CPU off/on was 6.645/1.879 ms in block 0
(off first) and 3.657/4.856 ms in block 1 (on first). Ordinary timing
also favored the later batching state. The large order effect is a
reason to calibrate warmup and pairing before reading CPU effects,
not an optimization result. Sustained allocated bytes off/on were
999040/757064 and 999176/756984, approximately 24.2% fewer in both
blocks; still exploratory. The timed boundary is currently one
prepared result-taking sequence per command, not a validated dense
multi-transaction loop.

Source and projected exact rows are retained in
[evidence/r007m-focused-feasibility.json](evidence/r007m-focused-feasibility.json).
Full snapshots are in original artifacts. Next decision: design a
bounded A/A pilot with equal per-arm warmup, interleaved order, enough
timed result-taking work to resolve timer/host noise, and independently
measured setup/reset cost. Keep no more than four fresh JVMs initially,
review host observability for short segments, and complete remaining
recipe-use/dispatch-boundary review before extending claims. No automatic
treatment launch, new release gate or default change.


## Frozen bounded A/A pilot: r007m-focused-aa-v1

Decision: whether the focused result-taking boundary is sufficiently
stable to justify an intensity/overhead screen. No treatment, release
decision, Lithium or recipe-registry expansion. Feasibility timings
showed large order effects and consistent allocation, so first test
equal warmup and interleaved identical arms rather than increase
independent runs. Use both ordinary (eight pickups) and sustained
(64 four-slot crafts) in each fresh JVM; stock Fabric API, built-in
recipes, adaptive-hashed16 independent lookup arms, batching off in
both. Cross class and initial arm order across four JVMs.

The dense command directly stages valid inputs through real slots,
checks actual preview, calls the same real clicked/broadcast path
as feasibility, verifies consumed inputs, exact output, crafted stat
delta and known result-taking lookup counts (16/320), then clears
only the verified output. Each command contains four bounded segments
on the active player menu (up to 256 crafts), no tick/task-pump
reentry. Use a separate clock for setup and cleanup; their CPU and
allocation are retained, not subtracted from a broad estimate. Time
each complete prepared result-taking sequence with ThreadMXBean
and retain a back-to-back CPU-clock floor diagnostic; do not subtract
it. Validation, JSON and command transport are outside the focused
timer. Record state-ID delta, setup/reset lookup counts and aggregate
client-observed direct and full-content packets. Require equal A/A
counts, lookup conservation, valid output and clean menu after every
command. One-segment preflight per class/arm tests the new staging
method; excluded from timing summaries. This is not new proof of
on-treatment, recipe-book or dispatch equivalence.

Per class per JVM: eight warmup pairs (128 segments per arm), then
12 measured pairs (192 segments per arm). Alternate first arm each
pair. Each window consists of four commands of four segments, plus
a client fence, inside a Linux schedstat/host-quality window. Retain
nested estimates from the first 1, first 4 and all 16 segments of
each accepted pair; these are correlated, position-dependent estimates,
not independent cells. The enclosing broad window includes staging,
cleanup, command dispatch, fence and server ticking; compare its
focused fraction descriptively rather than subtract overlapping
timers as exact attribution. Pin server thread separately from JVM
workers, retain exposed SMT/quiet core gate, <=15% sibling busy,
<=25% runqueue wait, no cgroup throttling. Unobservable host samples
do not qualify. Keep all rows; use all quality-passing measured
pairs with at least four per order in each class/JVM. Record all
warmup and measured half drift, absolute CPU/bytes per craft, setup,
reset, timer floor and order medians.

Resource cap: four JVMs total, 96 measured pairs and 64 warmup pairs,
3072 measured and 2048 warmup segments across both arms, plus 16
single-segment preflight calls. Run block 0 first and verify its
complete archived evidence and observability before authorizing
the other three. No automatic repeat if unobservable. One shared
hashed build/installation, pinned tooling, server/loader/API inputs.
Offline summary validates raw evidence and reports all independent
block summaries. Exploratory resolution target: median across
blocks of within-block absolute paired CPU changes <=5% and both
cross-block order medians within +/-5%, for each nested size. Five
percent is a preliminary useful-resolution target for a future
focused screen, not a transferred broad CPU release margin or
confidence claim. Inspect individual block disagreement and drift
even if this screen passes. Choose the smallest useful size only
after review; if unsuitable, redesign or stop. No A/B authorization
or automatic next campaign.


## First calibration outcome and environment diagnostic

Run 48467100656 at c824d41 completed block 0 and stopped at the
archived preflight gate. Build, dense driver, functional checks,
cgroup checks and offline evidence validation passed. All 16 warmup
and 24 measured pairs executed, none passed combined host quality.
The remaining three JVMs were skipped as designed. Original archive
16364153962 SHA-256
f95e9f5b69a20e1aac93f29ee324849987ed89afd9a57460174d83ca8b7f004e
was downloaded and verified against the artifact digest. Original
preflight report artifact 16363219881. Standard CI passed.

Diagnostic (rejected) ordinary/sustained median sibling utilization
36.67/85.71%, individual passing arms 8/24 and 0/24, outer Linux
quality 23/24 each, median focused fraction of broad CPU 52.34/51.07%.
The 1/4/16-segment median absolute A/A differences were 18.86/49.92/19.86%
ordinary and 6.32/4.13/5.50% sustained. These are not calibrated
results. The raw timing trends show pronounced warmup drift; runtime
compilation is plausible but not established. No treatment or
production decision. See original archive for complete rows.

Hypothesis: controller/client activity on the unreserved sibling
may contribute to contention, especially during the packet-heavy
sustained workload. Process leader and server-thread affinity do
not establish isolation of every JVM thread or the Python controller.
Short /proc/stat accounting windows may also be coarse. Test these
questions with exactly one new JVM under r007m-focused-environment-v1,
not a replay of the four-JVM campaign. Pin the workflow shell,
controller and client before creating threads to the two or more
non-measured worker CPUs; retain the original separately pinned
server thread, unchanged driver, A/A configuration, stock data,
four commands of four segments per arm, twelve measured pairs per
class and first-arm alternation. Do not repin or mask unexpected
individual JVM threads during the run. Audit all observable
controller and JVM tasks before/after each arm window, including
affinity, last CPU, runtime and vanished tasks. These snapshots
surround a broader interval than the focused timer; they do not prove
continuous affinity or identify external host processes. Capture raw
/proc/stat ticks and monotonic timestamps adjacent to existing helper
counter reads; retain original helper quality labels unchanged.
Do not count guest ticks twice, treat zero/negative deltas as
unobservable and report divergence from helper values.

Extend equal interleaved warmup to 32 pairs per class (512 segments
per arm), retaining four eight-pair warmup strata and two six-pair
measured strata. Budget: 1 JVM, 64 warmup pairs, 24 measured pairs,
2816 segments plus four single-segment preflights. First warmup
stratum is comparable descriptively to original exposure, not a
randomized cross-host causal comparison. Retain all raw observations,
analyze rejected timing trends only as diagnostics, report valid
quality-passing summaries separately. Same 15% sibling, 25% runqueue
wait, quiet-core and cgroup gates; no relaxation or treatment. Review
task-affinity violations, raw tick granularity, quality acceptance
and late warmup/early/late measurement drift before considering
another calibration. No automatic expansion even if the one-JVM
diagnostic passes; neither causality nor independent replication is
established by a single host. A successful workflow means diagnostic
evidence was validated, not CPU qualification.


### Environment diagnostic launch failure (no measurement)

Run 48477223725 at 0a5b1df failed before starting the JVM. Preparation
and CI passed; the runner exposed CPUs [0,1,2,3] with sibling pairs
(0,2) and (1,3), selected CPU 3 and observed no pre-run cgroup
throttling. The shell affinity command contained a literal "$" PID
argument due to workflow generation escaping. Measure job 148916099063
reported taskset: invalid PID argument; no raw archive or measurement
JVM exists. Diagnostic artifact 16368462334, SHA-256
dfde2cd62311a2879c5f4e73b7a35fdaa5a63384165a46584a18ef47e2921f2c.
This is a launch defect, not an observability result. Correct the
shell PID to BASHPID, explicitly select Bash, and verify the inherited
affinity against the intended worker CPU list before launching the
unchanged single-JVM protocol. The shell pin and inherited child
affinity were also tested independently in a Linux container.
No additional measurement budget, quality threshold, driver,
warmup schedule or experimental endpoint is authorized.

## Environment outcome and frozen revised calibration

Run 48559841091 at dff22f1 passed preparation, measurement, archive
verification and CI. Artifact 16411517445 (raw SHA-256
a995aa7d7c03024a6c674d1368167fbaa3a8d113dfd9ac04e66df6d2d00e7337);
summary artifact 16412167950 (SHA-256
800cb308a01ad913ead166f5d8b8705027a2d6849149325216e708b48922efeb).
All 88 scheduled pairs ran; zero observed affinity violations across
176 arm windows, no cgroup throttling, median helper and raw sibling
busy 0% both workloads. Ordinary 22/24 passing arms, 10/12 accepted
pairs (5/5 by order); sustained 21/24 passing arms, 9/12 accepted
pairs (6/3 by order). Sustained failed the minimum four per order
and remains unobservable under this protocol. Ordinary 1/4/16 segment
absolute median A/A differences 8.87/6.19/4.13%; 16-segment order
medians -0.95/-5.38%. Sustained 16-segment descriptive accepted-pair
median -0.37%, absolute median 3.94%; not a passing calibration.
Early-to-late measured pooled CPU drift (including rejected samples)
ordinary -0.91%, sustained -2.40%. Longer warmup and isolation are
promising but confounded with a different runner. Do not pool this
single diagnostic into independent calibration.

Prospective protocol r007m-focused-aa-v2: reuse the same dense driver,
isolated shell/controller/client, per-thread affinity snapshots and
raw sibling ticks from the environment diagnostic. Both arms hash16
with batching disabled; stock Fabric API, original four commands of
four segments and nested 1/4/16 estimates. Four fresh independent
JVMs, crossed class and initial arm order; 32 warmup pairs per class
(512 segments per arm), 16 measured pairs per class (eight per order
scheduled). Four extra measured pairs are a fixed allowance for
rejection, not an adaptive retry; retain all passing pairs, minimum
four per order per class/JVM. All original host thresholds unchanged.
Unexpected task affinity makes the block unsuitable for calibration;
raw helper disagreement is diagnostic, never relabels quality.
First complete block must have valid archive, zero affinity violations
and adequate observability in both classes before three further JVMs.
Do not require preflight effect or precision to pass; no selection
by effect. Stop if preflight is unsuitable; no automatic repeat.
Final report separates structural validity, isolation, observability
and descriptive resolution, checks four distinct sessions and shared
input hashes. Preserve the original 5% exploratory resolution target
(median of within-block median absolute differences and both
cross-block order medians), retain all block-level drift/dispersion;
inspect individual disagreement before selecting a size. No confidence
or release claims. Budget 4 JVMs, 256 warmup pairs, 128 measured pairs,
8192 warmup and 4096 measured segments plus 16 single-segment checks.
No A/B or automatic promotion. Existing protocols keep their defaults
and evidence unchanged.


## Final calibration review and exit

Run 48620200684 (6252ff4), all four JVMs and archive gate passed;
107/128 accepted pairs (ordinary 51/64, sustained 56/64), all eight
class/JVM order gates met, no observed affinity violations, median
sibling busy zero in all cells. Exact verification rows and artifact
provenance: [evidence/r007m-focused-calibration-v2.json](evidence/r007m-focused-calibration-v2.json).
These are preserved job summaries, not a fresh raw-archive reanalysis.

Median of block median absolute A/A differences for 1/4/16 segments:
ordinary 7.39/3.54/2.68%, sustained 6.89/5.46/3.29%. Both order
medians within +/-5% for 16 segments; ordinary 4 passes too. Choose
16 for both classes as consistent and inexpensive. Ordinary block 2
has 5.14% absolute median and an order median +5.97%; ordinary block 3
has -12.6% common-mode measured half drift. Nine raw ordinary sibling
observations unobservable; helper remains authoritative. Absolute CPU
per craft varies markedly by host; preserve paired contrasts and
absolute block estimates. This is descriptive resolution, not a
guarantee of detecting a 5% effect or a release qualification.
No further calibration campaign merely to eliminate residual noise.
R-007M exit met for the calibrated stock inventory boundary; new
workload/registry extensions require their own path checks. Recipe-book,
full network dispatch and remainder semantics remain outside this
boundary. Return to R-007 intensity screening with no default change.
