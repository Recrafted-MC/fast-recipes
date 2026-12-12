# Benchmarking

For new campaigns, follow the [experimental design policy](experimental-design.md)
before choosing a workload or sample size. The runnable instructions and
historical gates below describe established protocols, not a requirement to
repeat their large matrices. Use a concentrated real-path benchmark for
localized cost, representative integration safeguards for external costs, and
predeclare the decision, endpoint, precision and resource budget. See
[R-007M](research/R-007M-measurement-design.md) for the current methodology
redesign; no historical qualification is retroactively changed.

[Benchmark instructions](../benchmarks/README.md) cover the runnable isolated
lookup fixture and packaged-server smoke test. [The baseline
report](research/R-004-baseline.md) records the current measurements and limits.

For new dedicated-server measurements use `mc-lab` and `mc-testkit` from
sibling `mc-tooling`. Counterbalance runs on the same host with identical
world inputs, enforce correctness before reading timing, and record CPU,
elapsed time, allocations, workload completion, and reload memory. Keep raw
samples and process diagnostics in ignored `results/` directories. Preserve
completed run directories if a campaign is resumed.

## Release study

The release study compares the off control, repeated off control, three
cached lookup modes and adaptive lookup with batching. The built-in and
10,000-recipe same-slot packs use the same four-slot shift-click workload.
The dense-pivot workload alternates invalid four-slot grids and checks every
result packet. Batching applies to result takes, so the dense comparison
has no batching arm.

```sh
MC_LAB_CPUS=4 scripts/run-release-study.py results/release-study-example \
    --install run/smoke-install \
    --packets run/smoke-install/reports/reports/packets.json \
    --mod build/libs/fast-recipes-0.1.0-alpha.1.jar --accept-eula
```

Each instance contributes the median of its four timed windows after three
warmups. Built-in and same-slot packs each get six ordered blocks. Within
each block, the study compares each mode to off. The batching comparison
uses adaptive without batching as its control. The second off instance
estimates background variation. The dense workload gets two screening blocks.
The CPU improvement threshold is 5%, evaluated using the paired median
interval. A release candidate also needs ordinary-workload non-regression
and correctness evidence. All windows and host-quality flags are retained.

Reuse the same output directory and inputs to resume. Each completed arm
has its own atomic checkpoint. A failed attempt keeps its log, exits
nonzero and can be retried from the latest checkpoint.

Separate dense-pack diagnostic instances run full-GC class histograms after
warmup and again after a datapack reload and subsequent lookup. Heap totals
include the entire server. The hash-tree node histogram gives a lower bound
for tree storage because its arrays and maps use shared JVM and library
types. JVM diagnostic first-use timings cover lookup construction and,
for adaptive lookup, the separate lazy tree build. They exclude resource
reload duration and appear in the retained setup log.

The `--mixed` follow-up uses the same pairing on built-in and same-slot
packs, with off, repeated off, and adaptive lookup. A window verifies eight
ordinary log-to-plank pickups and four shift-clicked crafting tables.
CPU windows include inventory edits, the click fence, and the output checks
on the server thread. The dense diagnostics remain separate and record
lookup setup, postings setup, and each adaptive tree step independently.

### Release margins

Use the CPU cost change relative to the off control. Positive values mean
more CPU. For workloads with little opportunity to benefit, the one-sided
95% upper bound on the median paired change must be at most +3%. For a
workload the optimization should accelerate, the upper bound must be at
most −5%. If the lower bound is above the applicable threshold, the
measurements show that the threshold was missed. Bounds that straddle the
threshold leave the decision unresolved. These margins apply to the CPU
measured by the fixture and are set before collecting data.

Run `scripts/run-release-study.py --adaptive-release` with the install,
packet, and release JAR arguments above. It uses the mixed crafting
fixture with six warmup and eight measured windows per server. The built-in
pack tests the +3% overhead margin. The 10,000-recipe same-slot pack tests
the −5% improvement target. The runner saves both margins in `plan.json`,
retains both off controls, and reports exact one-sided bounds and a gate
decision for each dataset. All included windows must pass host quality
checks. Gameplay parity remains a separate requirement.

### Identical-control calibration

Use `--calibrate` with the same installation, packet report, and release
JAR. On each recipe set, six counterbalanced pairs of fresh servers both
run with lookup off. Each server uses the same six warmup windows as the
adaptive release study and measures 16 windows. The summary compares the
first eight and all 16 windows as separate estimates of the difference
between servers. The screening targets are central intervals of at least
90% coverage within ±3% and ±5%, using the same bounds as the one-sided
release tests. All measured windows must pass host checks. The ±5% band
shows how much precision a more tolerant overhead limit would require.

For each server, the summary also compares its first and second halves
and its odd and even windows. These comparisons describe drift and
shorter-term variation within a server. Fresh servers are the independent
units for the interval. The calibration can show where variation appears
and how much it shrinks with more windows per server.

Use `--calibration-warmup 30` in a new output directory for the longer
warmup comparison. Keep the 16 measured windows and six pairs per pack.
Compare the last eight warmup windows with the first eight measured windows,
then compare the two measured halves. Use a median shift within ±3% in
both comparisons as the warmup screen, and report the 90th percentile of
absolute shifts to show variation across individual servers.

### Dedicated-server lookup probe

Build the companion JAR with `./gradlew lookupProbeJar`. Run the same
calibration with `--lookup-probe` pointing to the JAR in
`build/benchmark-libs/`. The probe runs the packaged mod's recipe-manager
path directly on the dedicated server thread. A window repeats a fixed
trace of eight plank lookups, four crafting-table lookups, and one invalid
four-slot grid. It checks selected recipe IDs before timing and validates a
checksum of the returned holders. Each built-in window runs 13,312 lookups.
The heavy pack uses 1,664 lookups per window to limit each command's tick
time. The probe records
thread CPU and allocations inside the command after preparing the inputs.
The enclosing `mc-lab` window records host-quality data and command CPU.

`mc-testkit` supplies server lifecycle and RCON. `mc-lab` supplies the
measurement windows, run ordering, and paired precision decisions. The
companion JAR, lookup trace, and recipe packs belong to Fast Recipes.
The probe measures sustained, unhinted lookup with prepared inputs. The
player-transaction study remains the end-to-end release check for inventory,
packets, and crafting behavior. Keep the probe JAR in local test installs.

For direct within-JVM A/A calibration and lookup comparisons, use
`scripts/run-paired-lookup-study.py`. It runs each lookup arm on the same
server thread, alternates the first arm every eight repeats inside each
measurement window, and balances which arm starts across windows and fresh
JVMs. This reduces short-term order and clock drift. The runner pins the JVM
and server thread to one logical CPU, monitors its SMT sibling, gates each
server start on a quiet physical core, and retains every attempt. It schedules
up to 32 measured windows and keeps the first 16 that pass the declared
sibling-busy and runqueue-wait limits, balanced eight per start order. Rejected
attempts stay in raw data and do not enter a checkpoint. If either order has
fewer than eight passing windows, the block is rejected. Before each server,
the runner also requires ten consecutive one-second quiet-core samples; set
`--quiet-core-stable-samples` to change this pre-start requirement. Reuse the
same output directory and arguments to resume completed JVMs.

```sh
python3 scripts/run-paired-lookup-study.py results/paired-lookup-aa \
    --install run/smoke-install \
    --packets run/smoke-install/reports/reports/packets.json \
    --mod build/libs/fast-recipes-0.1.0-alpha.2.jar \
    --probe build/benchmark-libs/fast-recipes-0.1.0-alpha.2-lookup-probe.jar \
    --candidate-mode off --dataset same-slots --blocks 6 --trials 16 \
    --valid-trials 16 --warmup 30 \
    --benchmark-cpu 8 --quiet-core-busy-percent 10 --quiet-core-pressure 5 \
    --quiet-core-stable-samples 10 \
    --sibling-max-busy-percent 15 --max-wait-fraction 0.25 --accept-eula
```

The A/A mode measures two identical off lookups. After it calibrates the
measurement, repeat in a new directory with `--candidate-mode adaptive-cache`
to compare the adaptive index and cache against off. This probe is a direct
lookup microbenchmark, not a substitute for the end-to-end player-transaction
release gate. For the A/B comparison, schedule up to 32 windows while
retaining 16 valid samples with `--trials 32 --valid-trials 16`. See the
[latest direct-lookup calibration and comparison](research/R-006-decision.md#smt-aware-interleaved-direct-lookup-study).

For a JVM diagnostic run, invoke `benchmarks/server_baseline.py` directly
with `--lookup-probe --profile`, the probe JAR as `--extra-mod`, and the
same install, packet report and release JAR. Use `--dataset same-slots
--lookup off --warmup 30 --trials 16` to reproduce the heavy control.
The run records Java Flight Recorder data from before the first lookup
window, epoch timestamps around each command, and Linux CPU frequency
samples for the server thread's last scheduled CPU. Frequency samples are
approximate and do not measure the cycles spent executing a lookup.
Use profiled runs for diagnosis and keep them separate from release timing.
Add `--server-thread-cpu 12` to fix the game thread's placement when CPU
12 is part of `MC_LAB_CPUS`. The remaining JVM threads keep their process
affinity. Verify the frequency samples name the requested CPU. This
controls core placement while the host still selects clock speed.

Use `scripts/run-release-study.py --batching` for dedicated 3×3 shift-click
batching. Each block compares adaptive lookup, a repeated adaptive
control, and adaptive lookup with batching. The harness verifies four
glass-bottle remainders and saved crafting counts in each server instance.
Pass one `--extra-mod` per JAR to reproduce a Fabric API or Recrafted
stack. Those JAR hashes are part of the saved plan.

Dedicated station timing uses `benchmarks/station_parity.py --timings` to
measure the menu packets that trigger smithing and stonecutting previews.
Each window sums three repetitions of the relevant menu cases. Inventory
setup, result takes, and item verification occur outside the measured
intervals. `scripts/run-station-study.py` runs counterbalanced off,
repeated-off, and indexed arms across fresh JVMs and records each
completed instance. The heavy fixture adds 5,000 recipes per station.
If a short preview finishes before the OS updates the CPU counter, the
driver retains the failed attempt and retries that instance from scratch.

## Furnace cache study

The historical runner below is retained for reproduction, not as the next
qualification protocol. See [R-008](research/R-008-cooking.md) for the
source/evidence audit and decision-oriented real-tick feasibility design.

`scripts/run-furnace-study.py` compares both furnace cache switches, alone
and together, against two identical off controls. Each block uses fresh
Fabric servers with and without Lithium. Each server measures 96 furnaces
smelting a steady input, alternating between two valid inputs, or holding
an invalid input with fuel. Each window includes loading the items and
sprinting 405 ticks. The fixture then checks every furnace for the expected
output, or for untouched input and fuel with an empty output.

```sh
MC_LAB_CPUS=4 scripts/run-furnace-study.py results/furnace-study-stock \
    --install run/smoke-install \
    --packets run/smoke-install/reports/reports/packets.json \
    --mod build/libs/fast-recipes-0.1.0-alpha.2.jar \
    --lithium references/artifacts/lithium-mc26.3-0.26.4-fabric.jar --accept-eula
```

Use a second output directory with `--extra-recipes 5000` for the deterministic
heavy datapack. Add `--misses-only` to compare miss caching against two off
controls while successful lookups use the vanilla path. The default six
blocks give each arm two turns in each position on each stack. Runs retain
the fixture hash, per-window CPU and host quality, server logs, and a
checkpoint for each completed instance. Reuse the same arguments and output
directory to resume. The tick sprint measures batch smelting on a controlled
fixture. Its CPU results apply to that workload.

For the ordinary-smelting follow-up, use a fresh output directory, omit
`--extra-recipes`, and add `--misses-only --ordinary --warmup 4`. Set
`MC_LAB_WORLD=isolated` to freeze time and weather and disable natural mob
spawning. The ordinary mode uses a flat world and measures only steady
and alternating valid smelts. It verifies that neither cache serves a
result in this fixture. The comparison uses the same zero-slowdown gate
and retains the repeated off control.


## GitHub Actions screening

The [paired lookup workflow](../.github/workflows/paired-lookup.yml) prepares a
fresh official 26.3 server and a pinned mc-tooling checkout. It runs six JVMs
of A/A calibration and proceeds to six A/B JVMs only if the ±3% precision
decision passes. Both use the same runner, fixed CPU, recipe set, warmup,
balanced window acquisition, and existing numerical quality limits.
The workflow runs on changes to its definition or can be started manually
with a choice of heavy or built-in recipes. The default is built-in recipes
for the next screening.
Raw windows, plans, summaries, host information and console logs are
uploaded even on failure. No world saves or server credentials are uploaded.

The hosted virtual machine may expose no SMT sibling. In that case the
runner explicitly uses single-exposed-thread screening and records that
limitation in the plan and summary. Host-side sibling activity is not
observable, so the results are separate from the original SMT-aware
campaign. The ordinary CLI still requires two exposed threads by default.
A successful hosted calibration supports a direct lookup screening
comparison, not promotion or end-to-end non-regression. Failed host gates
or insufficient calibration stop the campaign without relaxing thresholds.
The hosted workflow also checks the runner's cgroup v2 throttle counters
and its non-root ancestors before and after each campaign phase. A missing
required counter, changed cgroup path, or any throttle increment fails
that phase. This deliberately conservative whole-phase check supplements
the existing per-window root-cgroup counter; it does not change the
shared local measurement protocol.


## Hosted follow-up campaigns

The working-set workflow crosses alternating and diverse traces with both
recipe datasets. Each job calibrates A/A and then compares the combined
index and adaptive capacities 1, 4 and 16 to off sequentially. Each
candidate collects CPU and allocation counters together. All windows
and attempts are retained. Candidate comparisons are relative to off
on the same host, not direct candidate-versus-candidate paired estimates.

The mixed crafting release workflow uses two independent hosted jobs
(one per dataset), each with six counterbalanced off/off-repeat/adaptive
blocks. Thirty warmup windows precede 32 scheduled measured windows per
server; the first 16 passing windows are selected. Both identical controls
and treatment run inside each block. The ±3% A/A check must pass before
interpreting the treatment bound against +3% built-in or −5% heavy.
Strict guest SMT/wait checks, sustained quiet gates and the campaign-wide
cgroup qualification apply. An unresolved interval is not a failed
software test and is not a promotion. Check the summary and the workflow
conclusion together. The initial single-logical-CPU transaction pilot failed its wait gate.
The retry launches the JVM on worker CPUs outside the selected physical
core, then moves only the server thread to the measured logical CPU.
The guest sibling remains monitored and the 25% wait cap is unchanged.
This is a controlled hosted transaction screen, not a multiplayer load test.

The cold/reload diagnostic workflow runs six paired off/adaptive fresh
JVMs per dataset (built-in and dense-pivot). Four transaction windows
with no warmup expose the initial build; the same number of windows
after reload exposes rebuilding. It captures initial preparation CPU
for the dense fixture, first-window CPU, wall time, setup logs, post-GC
whole-server class histograms, and GC logs with phase boundaries.
Heap histograms induce collection, so their GC events and the profiled
diagnostic timings must not be combined with primary release CPU
measurements. Initial and reloaded timings are diagnostic, not exact
single-lookup latencies; dense preparation precedes the first swap.
Quality failures remain visible, and no default is changed on this
evidence alone. Recrafted
qualification belongs in its private repository, with only approved
aggregate results copied to the public Fast Recipes research report.


The working-set follow-up predeclares twelve independent JVMs per phase
rather than six. Push-triggered runs target built-in/alternating only;
manual dispatch can choose the full matrix. The ±3% A/A gate and all
host checks remain unchanged. At twelve JVMs the exact 90%-target
median interval uses the third and tenth order statistics (96.142578%
achieved central coverage). All observations remain in the report.
Earlier six-JVM results are not pooled with the new run.


### Targeted qualification follow-up

The amplified crafting workflow uses a fixed twelve-pair A/A before
twelve treatment pairs on each qualified runner. The linked decision
is written only after both cgroup checks and matching input manifests.
The companion menu diagnostic records actual crafting menu click CPU
and allocations separately; it must not be treated as uninstrumented
release evidence. The cold repeat uses the separate worker core.
The direct combined/adaptive workflow uses twelve optimized-control
JVMs and twelve treatment JVMs per trace/dataset, with 16,384 repeats
per window to give Linux sibling counters time to advance. All
unobservable sibling samples are rejected, not treated as zero.
See [R-006](research/R-006-decision.md#next-release-qualification-investigations)
for run references and the full decision boundaries.


### Targeted December follow-up

The staged crafting workflow times two result-taking subwindows within
the broad 72-craft transaction, verifies all outputs, and calibrates
the narrower endpoint before treatment. The capacity workflow directly
pairs adaptive one against adaptive sixteen; the missing heavy
alternating cell uses a separate 16-JVM protocol. The natural-GC
workflow retains fixed exposure and three reload episodes per JVM
without forced collection, with ZGC logs and phase markers. The
private qualification independently runs capacity and full parity
checks before any performance phase. See
[R-006](research/R-006-decision.md#targeted-december-qualification)
for assumptions, limitations and exact workflow references.


### Crossover and wider capacity follow-up

The paired crafting harness alternates verified player transactions
inside one JVM through an explicitly gated benchmark interface in the
recipe-manager mixin. It keeps both broad CPU and companion-only menu
CPU and allocations; only calibrated endpoints support diagnostic
effects. Wider lookup traces exceed capacity sixteen. The capacity
diagnostics directly compare off, adaptive-1 and adaptive-16 under
the natural-GC and retained-heap protocols. See
[R-006](research/R-006-decision.md#december-targeted-results-and-crossover-qualification)
for boundaries and limitations.


Normal crafting parity requires the companion via
`--completion-probe`; `--observe-only` is for reproducing ordering
failures, not qualification. The crossover study begins with
functional smoke checks before the predeclared calibrated run.
The hash-LRU comparison uses untimed replay for cache-key counts
and measures CPU/allocations with counters disabled. See
[R-006](research/R-006-decision.md#overflow-results-and-december-3-targeted-corrections).


The second-touch study keeps the hashed LRU replacement policy and
compares insertion eligibility only. The bounded fingerprint history
is not a result cache; every miss runs the authoritative search.
Replay reports key hits, misses and eligible insertion bypasses
outside timing. See
[R-006](research/R-006-decision.md#december-4-crossover-hash-lru-and-admission-research).


The probationary pilot compares unconditional hash LRU against a
single replaceable probationary entry, preserving exact keys and
total capacity. It records replacement counts in untimed replay.
Two JVMs per trace are functional verification only; do not report
a qualified performance effect. See R-006 for the interim decision.


The calibrated probationary screen adds `wide64-mixed` (1/2/4/9
bursts) and `wide64-phase` (four disjoint 16-key sets, sixteen
sweeps per phase). Both preserve equal measured request counts.
Phase replay records per-sweep cache misses outside timing,
allowing recovery across boundaries to be assessed. The direct
probation study independently calibrates combined and adaptive1.
See R-006 for decision boundaries; no two-JVM smoke estimate is
a release result.


For the selected hash candidate use `--lookup adaptive-hashed
--cache-entries 16`; the actual configuration remains opt-in.
The final diagnostic triplets compare off, list16 and hash16
(`--hash-study`). The fixed-configuration release runner accepts
`--candidate-lookup adaptive-hashed --candidate-capacity 16`.
The crossover workflow calibrates the actual selected mode path
without changing the established diagnostic classification.


The selected fixed-configuration release workflow uses
`--candidate-lookup adaptive-hashed --candidate-capacity 16`
with 24 predeclared pairs per phase and dataset, preserving
the existing ±3% A/A calibration and treatment thresholds.
It uses no crossover or companion timing probe. Do not pool
the superseded diagnostics or substitute crossover evidence
for fixed-configuration qualification.


### Current warmed-performance release gate

The December 7 decision supersedes the independent-launch warmed CPU
requirement above. Use the hash-crossover-release workflow and
check-crossover-release.py. Broad CPU is the sole primary endpoint;
menu CPU and allocations are explanatory. Independent JVMs remain the
replication unit; select eight passing pairs per order. The untimed
arm audit and order-stratified median guards supplement the unchanged
±3% calibration and treatment limits. No automatic promotion.


The corrected crossover confirmation passed the adopted warmed gate.
For the final release candidate use the default configuration on fresh
servers; benchmark invocations that require an off control must explicitly
select `--lookup off` (and capacity one where applicable). See R-006.
