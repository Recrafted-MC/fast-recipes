# R-006 Decision

Keep every optimization opt-in in the standalone Fabric experiment JAR.
The release study completed on the built-in recipe pack and two deterministic
10,000-recipe fixtures. Its built-in comparison leaves the no-regression gate
open. See [Release-study decision](#release-study-decision) for the completed
comparison.

| Candidate | Decision | Evidence |
| --- | --- | --- |
| Ordered loop | Keep as a control | It reduces heavy-fixture CPU relative to the vanilla stream. The bucket consistently does less work in that fixture. |
| Occupied-slot buckets | Retain in the experiment JAR | Heavy-pack CPU fell from 104.99–124.50 ms to 27.38–30.35 ms per 64 crafts in the dedicated pilot. Observed craft counts matched. The built-in pilot leaves ordinary-workload no-regression unestablished. |
| Selective-ingredient index | Retain in the experiment JAR | It substantially reduces same-slot late-hit and miss costs in the isolated comparison. A shared pivot can still leave many exact matches to evaluate. |
| Combined index | Retain in the experiment JAR | It helps when a pivot item is present across several slot counts. In the isolated same-slot case it is effectively tied with ingredient indexing alone. |
| Repeated-input cache | Retain in the experiment JAR | The combined filter and cache compose. Repeated lookups benefit in isolation. Mixed inputs and the cache-only server arm leave a clear unconditional win unestablished. |
| Crafting-grid update batching | Retain in the experiment JAR | Every dedicated window sent 69 result-slot updates when batching was enabled, compared with 261 in the controls. Its incremental server CPU benefit with caching remains unresolved. |
| Furnace miss cache | Retain as an independent opt-in switch | Fabric CPU fell by 31.5% with built-in recipes and 96.5% with the heavy pack for fueled invalid inputs. Ordinary smelting and incremental benefit above Lithium remain unresolved. The reload smoke passed for both stacks. |
| Ingredient hash tree | Retain as a comparison arm | It wins the targeted cold shared-pivot miss. The simpler index is faster on the sampled mixed workloads. |

The release gate also needs a workload beyond sustained shift-clicks and
dense misses, plus broader mod compatibility. The verified transaction and
client cases are listed in [verification](../verification.md).

Recipe Essentials also completed the heavy fixture with a substantially
lower observed CPU median than its dependency-only control in one run.
Lithium passed the bounded compatibility smoke. This leaves a standalone
experiment worth retaining and a same-version alternative worth comparing
under the release workload. The [comparative audit](R-003-comparative-audit.md)
records the specific stacks and limits.

## Recommended experiment order

1. Continue the comparison with a realistic mixed-slot pack containing
   frequently used pivot items and multiple recipes with the tested slot
   count. Include early hits, late hits, misses, and overlaps. Calibrate
   built-in pack variance with independent JVMs and keep the ordered loop
   as a control.
2. Prefer occupied-slot, ingredient, or combined lookup based on the
   measured workload and the correctness gate. Keep the hash-tree strategy
   for workloads where a simpler index leaves a measured gap.
3. If repeated lookups dominate once candidate selection improves, compare
   Recipe Essentials 4.7 on the same stacks. Consider caching only where
   input, world dependencies, ordering, and reload invalidation can be
   accounted for. Profile FastWorkbench-style batching only if the remaining
   cost is in the crafting transaction.
4. Consider a furnace miss cache only if a fueled invalid-input workload has
   measurable residual cost with vanilla and Lithium. The recent FastFurnace
   and Lithium strategies are the relevant references for that comparison.

These are experiment priorities. Acceptance still depends on the workload
and correctness evidence above.

The selective-ingredient prototype and combined arm passed identity, smoke,
and tag-reload checks. In the dedicated comparison, the same-slot pack left
their advantage over the ordered loop unresolved. The built-in combined arm
had the lowest median in one pass. Keep the modes opt-in until a calibrated
server campaign establishes a winner and completes the release checks.
[Selective-ingredient results](R-005-experiments.md#selective-ingredient-prototype)

The repeated-input cache and per-take update batching compose. The packet
reduction held across both lookup modes in the dedicated pilot. Keep
server CPU as a separate decision criterion. The furnace miss cache and
hash tree also completed their targeted experiments. The furnace result
supports another stock-stack comparison if that workload matters. The
tree's cold-pivot benefit merits retaining the arm, with the existing
combined index and cache as the general comparison.

## Adaptive cache decision

Keep `adaptive-cache` as the opt-in candidate for workloads that mix
ordinary and dense cold lookups. Use the measured pilot cutoff of 256
estimated indexed candidates. The dense server pilot shows a reduction
against the combined index and cache, while the isolated built-in
measurements stay close. Keep fixed lookup modes for workload comparisons.
The earlier pilot and cutoff data are in the [adaptive results](R-005-experiments.md#adaptive-lookup-with-a-shared-cache)

## Release-study decision

The checkpointed campaign completed 86 fresh JVM instances. Four took heap
diagnostics. The timing instances verified 18,432 crafts and 1,280 empty
results. All 328 measured windows passed the configured mc-lab host-quality
checks. The study pinned each server to four logical CPUs and used the same
experiment JAR in every arm. Off uses vanilla lookup with the experiment's
runtime switches disabled. Transaction and client verification ran on
separate physical cores during a portion of the study. The same-mode control
captures variation between complete server instances.

Median paired changes below are in server-thread CPU. Negative values are
faster. Parentheses contain exact paired intervals with 96.875% achieved
coverage for the six-block comparisons. Dense-pivot has two screening blocks
and 50% coverage. Batching is compared with adaptive alone. Other arms use
off as their control.

| Comparison | Built-in shift-click | Same-slot heavy shift-click | Dense-pivot misses |
| --- | ---: | ---: | ---: |
| Repeated off control | −10.0% (−29.8%, +17.5%) | −13.4% (−33.5%, +35.7%) | −17.3% |
| Combined index + cache | −6.7% (−27.0%, +21.9%) | −31.0% (−41.5%, +6.4%) | −36.9% |
| Hash tree + cache | −3.4% (−27.0%, +6.5%) | −27.5% (−48.5%, −4.6%) | −88.4% |
| Adaptive cache | −8.1% (−31.4%, +24.6%) | −21.8% (−49.6%, +23.3%) | −91.1% |
| Adaptive cache with batching | −1.1% (−20.3%, +64.5%) | +3.2% (−62.7%, +28.9%) | — |

Keep adaptive as the mixed-workload opt-in. It captures the dense lookup
gain, and the built-in interval admits a meaningful slowdown. The fixed
tree ruled out slowdown for the heavy shift-click fixture, with an upper
bound just outside the planned 5% gain threshold. That result does not
establish a broader default. The first dense adaptive tree build took
82 ms in its diagnostic instance, which can exceed a 50 ms tick budget.
See [first-use and heap measurements](R-005-experiments.md#release-study-first-use-and-heap-measurements).

Keep batching independent. It reliably cut updates from 261 to 69 per
64 crafts on both packs. The paired CPU results leave its added benefit
unresolved. Furnace miss caching stays independent and opt-in based on the
earlier focused comparison.

The final parity checks passed ordinary and partial-capacity crafting,
full inventory protection, dynamic output and recipe-book selection.
The official client passed local login. These checks support continued
opt-in experimentation. Default promotion remains deferred.

The plan, per-instance checkpoints and machine-readable paired results
are under `results/release-study.7oTdeErg/`.

## Mixed crafting and Recrafted follow-up

The follow-up completed 38 fresh JVM instances. Two captured dense setup
diagnostics. The remaining 36 verified 1,728 crafts across 144 measured
windows, all of which passed the configured mc-lab quality checks. Each
window had eight ordinary result pickups and a four-result shift-click.
Each dataset used six counterbalanced blocks with an off, repeated off,
and adaptive instance on the same pinned four CPUs.

| Comparison to off | Built-in recipes | 10,000-recipe same-slot pack |
| --- | ---: | ---: |
| Repeated off | +7.8% (−2.7%, +64.7%) | −0.3% (−17.2%, +11.5%) |
| Adaptive cache | −8.6% (−15.1%, +27.2%) | −23.2% (−32.1%, +1.4%) |

Figures are paired median changes in server-thread CPU with 96.875%
intervals. Both adaptive intervals include a slowdown, and the repeated
control varies substantially on the built-in pack. Keep adaptive lookup
opt-in. The incremental tree spreads the dense setup cost across eligible
lookups, with a 7.24 ms longest observed step and a 30.96 ms first build
of the four-slot postings. [Dense setup timings](R-005-experiments.md#incremental-adaptive-tree-construction)

Crafting parity passed with the Recrafted aggregate and Fabric API, and
the official client joined the combined server. Recrafted plus Lithium
also passed the dedicated reload smoke. [Compatibility checks](../verification.md#recrafted-parity)

The plan, checkpoints, and summary are under
`results/mixed-release-study.DCIVFWoc/`.

## Fabric batching and station menu pilot

The batching guard now checks the active crafting recipes for supported
classes and vanilla ingredients. On the tested Fabric API stack, three
measured windows each took 64 crafting tables. The control sent 260
result-slot updates per window and batching sent 68. Both preserved
remainders and saved stats. One fresh instance per arm establishes the
packet-count result for this fixture, with insufficient replication for
a CPU decision. A custom Fabric ingredient added on reload restored
vanilla update handling. The Recrafted aggregate also retained vanilla
updates for its mixed recipe set. [Batching parity](../verification.md#fabric-recipe-api-batching)

The dedicated station pilot used two counterbalanced pairs for the
built-in fixture and two for a deterministic pack adding 5,000 recipes
per station. A separate pair used the Recrafted aggregate and Fabric API.
All 100 measured windows passed the configured quality checks, with 170
verified menu results. Server CPU changes below compare each indexed
instance median with its paired control.

| Recipe set | Smithing | Stonecutting |
| --- | ---: | ---: |
| Built-in, pair 1 | +45.5% | −7.9% |
| Built-in, pair 2 | −35.1% | −34.6% |
| Heavy, pair 1 | −12.7% | −23.9% |
| Heavy, pair 2 | +35.7% | +68.4% |
| Recrafted, one pair | −57.2% | −52.7% |

The menu windows include command, inventory and menu-handling costs.
The paired results vary enough that the isolated lookup gains still
leave ordinary-workload non-regression and server impact unestablished.
Keep both indexes and batching opt-in. The raw windows and summary are
under `results/station-release.gPA60IdI/`.

## Recrafted packet batching and station preview study

On Recrafted, batching retains every intermediate crafting recomputation
and sends only the last result-slot update from each shift-click result
take. The 3×3 test measured 260 updates with batching off and 68 with it
on for 64 crafts. Both arms checked remainders and saved statistics.
The three measured windows per arm came from one JVM instance each.
Median server-thread CPU was 40.3 ms off and 56.9 ms on in that pair.
The packet reduction replicated within the fixture. The CPU comparison
leaves the ordinary-workload gate open. [Batching verification](../verification.md#fabric-recipe-api-batching)

The station follow-up measured the packets that trigger previews. Staging
items, taking results, and checking the inventory ran outside the timed
intervals. Six blocks each on the built-in and heavy packs used an off,
repeated-off, and indexed instance. The heavy pack added 5,000 recipes per
station. Across the 36 completed JVM instances, all 144 measured windows
passed the configured quality checks and verified 648 transactions.
The runner retained failed attempts and retried CPU counter sampling
failures. Completed results were carried forward from checkpoints.

| Server-thread CPU change | Built-in recipes | Heavy recipes |
| --- | ---: | ---: |
| Smithing repeated off | −13.8% (−51.7%, +41.1%) | +6.4% (−17.7%, +56.0%) |
| Smithing indexed | −1.7% (−64.7%, +152.7%) | −49.5% (−71.3%, +1.2%) |
| Stonecutting repeated off | −19.2% (−29.9%, +11.9%) | +7.6% (−20.4%, +31.8%) |
| Stonecutting indexed | −25.2% (−36.0%, +45.5%) | −23.1% (−38.1%, +30.4%) |

Figures are paired median changes versus off, with exact intervals at
96.875% coverage. Heavy smithing had the largest median savings. Each
candidate interval includes a slowdown, and the repeated controls expose
substantial variation. Keep batching and both indexes opt-in. Raw samples,
logs, and paired summaries are under
`results/station-packet-study.34wZbRVi/stock-short/` and
`results/station-packet-study.34wZbRVi/heavy-short/`.

## Recrafted batching replication

The alpha.2 JAR ran six counterbalanced blocks on Recrafted 26.3 with
Fabric API 0.165.0. Each block compared adaptive lookup, a repeated
adaptive control, and adaptive lookup with batching. All 72 measured
windows passed the host quality checks and verified 64 crafts per window.
Every JVM also verified remainders and saved crafting counts.

Batching sent 68 result-slot updates per window. Both controls sent 260.
The paired median server-thread CPU change was −1.3% with a 96.875%
interval of −26.1% to +38.0%. The repeated control changed −6.0% with
an interval of −17.9% to +7.0%. The packet reduction is reproducible.
The CPU evidence leaves batching opt-in. Raw data and checkpoints are
under `results/stable-batching-recrafted.lxdWe7B7/`.

## Furnace cache pilot

The alpha.2 release JAR ran against both stock Fabric and Lithium 0.26.4.
Each stack used five fresh JVMs: off, a repeated off control, hit caching,
miss caching, and both caches. The fixture loaded 96 furnaces for each
window and sprinted 405 ticks. It verified two smelts per furnace on steady
raw iron and alternating batches of sand and cobblestone. For invalid input,
it verified that bedrock and coal stayed in place and the output slot stayed
empty. The console confirmed hits and misses only for their respective
enabled switches. Startup, reload, and player XP parity are covered by the
[server verification suite](../verification.md#alpha-artifact).

All 120 measured windows passed the host quality checks. The heavy pack
added 5,000 smelting recipes for barrier, an input absent from all three
workloads. Negative values below mean lower server-thread CPU on the
invalid-input workload relative to the first off control.

| Recipe set and stack | Repeated off | Hit cache | Miss cache | Both caches |
| --- | ---: | ---: | ---: | ---: |
| Built-in, Fabric | −12.1% | +4.1% | −31.7% | −31.0% |
| Built-in, Lithium | +51.8% | +68.1% | +29.3% | +22.4% |
| Heavy, Fabric | −5.3% | +20.3% | −96.1% | −95.7% |
| Heavy, Lithium | +11.1% | +24.9% | −15.2% | +2.4% |

The large Fabric result establishes a promising replication target for
miss caching on heavy recipe packs. Each table row comes from one block
with two measured windows per instance. The control spread and sample
size leave the incremental benefit over Lithium unresolved. The valid-input
workloads establish parity in this fixture, with too much variation for a
default enablement decision. Keep both furnace switches opt-in.

The [furnace study runner](../benchmarking.md#furnace-cache-study) records
the plan, checkpoints, and raw windows under
`results/furnace-study-stock-pilot.3/` and `results/furnace-study-heavy-pilot/`.

## Furnace miss-cache replication

The alpha.2 JAR ran with successful-lookup caching off throughout. Each
recipe set and stack used six counterbalanced blocks with an off arm,
a repeated off arm, and a miss-cache arm. Each fresh server verified four
measured windows per workload after three warmups. The runner also checked
that only the miss-cache arms logged negative reuse for smelting.

All 864 measured windows across 72 fresh JVMs verified every furnace and
passed the recorded host quality checks. The table gives median paired
server-thread CPU changes versus off, with exact 96.875% intervals.

| Recipe set and stack | Steady smelting | Alternating smelting | Fueled invalid inputs |
| --- | ---: | ---: | ---: |
| Built-in, Fabric | +11.7% (−10.5%, +49.6%) | +6.6% (−15.4%, +33.2%) | −31.5% (−49.5%, −6.1%) |
| Built-in, Lithium | −1.5% (−17.0%, +38.0%) | +3.9% (−14.2%, +59.4%) | +18.8% (−6.3%, +34.0%) |
| Heavy, Fabric | +4.0% (−31.4%, +15.9%) | −3.1% (−33.4%, +11.2%) | −96.5% (−97.8%, −96.1%) |
| Heavy, Lithium | +5.1% (−39.9%, +18.7%) | +2.1% (−55.0%, +6.8%) | −8.2% (−18.2%, +9.1%) |

The Fabric invalid-input result clears the 5% threshold on both recipe
sets. The identical Fabric repeat control had a median change of −2.5%
on built-in invalid inputs and −2.4% on heavy invalid inputs, with both
intervals spanning zero. Lithium's furnace sleep can skip subsequent
ticks for an unlit furnace with no cooking progress. The campaign did not
measure skipped lookups. All steady and alternating intervals include a
slowdown, and the Lithium comparisons leave the incremental effect
unresolved. Keep miss caching opt-in.

The pinned plans, raw samples, attempt logs and six-block summaries are
under `results/furnace-miss-replication.pwvMnJEz/`.

## Ordinary smelting follow-up

The alpha.2 JAR ran on built-in recipes in a flat world with natural mob
spawning, time advancement, and weather advancement disabled. Six blocks
per stack compared miss caching with two off controls. Each fresh JVM
measured four steady and four alternating windows after four warmups
per workload. All 288 measured windows across 36 JVMs verified every
furnace and passed the host quality checks. No cache served a recipe result.

| Stack and workload | Repeated off | Miss cache |
| --- | ---: | ---: |
| Fabric, steady | +1.6% (−20.4%, +23.6%) | −4.2% (−9.3%, +15.6%) |
| Fabric, alternating | +14.4% (+5.9%, +28.3%) | +4.5% (−14.7%, +24.8%) |
| Lithium, steady | −8.7% (−28.5%, +7.1%) | −3.7% (−24.7%, +21.2%) |
| Lithium, alternating | −12.5% (−31.6%, +10.0%) | −1.1% (−36.2%, +10.9%) |

Values are paired median changes in server-thread CPU versus the first
off control, with exact 96.875% intervals. All four miss-cache intervals
span zero. The slower identical control on Fabric's alternating workload
also shows that these measurements can register a difference with the
same configuration. Keep miss caching opt-in. The existing Fabric
invalid-input gains support that use case, while no regression during
ordinary smelting remains unestablished.

The plan, raw windows, and summary are under
`results/furnace-ordinary.XOtt8LGs/`.

Applying the later +3% ordinary-workload allowance to these existing
data leaves the four arms unresolved. Their upper bounds range from
+10.9% to +24.8%. The data allow a slowdown larger than the allowance,
and their lower bounds also allow a change within it.

## Adaptive lookup release margins

The alpha.2 JAR completed six counterbalanced blocks per recipe set with
off, repeated off, and adaptive lookup. Each fresh server used six warmup
and eight measured windows, with eight ordinary pickups and one four-result
shift-click per window. All 288 measured windows passed host quality and
verified 3,456 crafts. The heavy pack added 10,000 same-slot recipes.

| Recipe set | Repeated off | Adaptive lookup | Predeclared CPU limit |
| --- | ---: | ---: | ---: |
| Built-in | −6.0% (−15.0%, +19.9%) | −7.1% (−12.3%, +21.6%) | +3% |
| Heavy, same slots | +6.7% (−20.7%, +25.2%) | −8.9% (−22.5%, +10.5%) | −5% |

Changes are paired medians versus the first off arm. Each exact interval
has 96.875% central coverage and supplies a 98.4375% one-sided upper bound.
The built-in bound exceeds the +3% allowance, and the heavy bound exceeds
the required −5% gain. Both intervals also include changes that would meet
their limits. Keep adaptive lookup opt-in. The repeated controls show
substantial variation despite the additional windows per JVM.

The saved plan, attempt logs, per-instance checkpoints, and summary are
under `results/adaptive-release.zBpxMVUH/`.

## Mixed crafting calibration

Six counterbalanced pairs per recipe set ran the alpha.2 JAR with lookup
off in both arms. Each server ran six warmup windows and 16 measured
windows. All 384 measured windows across 24 fresh JVMs passed host
quality checks and verified 4,608 crafts. Three attempts stopped when
the client timed out waiting for a crafting result. The runner retained
their logs and restarted those instances from scratch.

| Recipe set | First eight windows, paired change | All 16 windows, paired change | Second vs. first half within each server |
| --- | ---: | ---: | ---: |
| Built-in | −2.6% (−19.3%, +25.5%) | −8.4% (−25.6%, +12.9%) | −40.3% |
| Heavy, same slots | +12.5% (−21.6%, +28.0%) | +9.5% (−32.4%, +24.1%) | −36.4% |

Between-server estimates are paired medians with exact 96.875% central
intervals. Within-server values are descriptive medians. The 90th
percentile of absolute odd-versus-even differences was 13.9% on built-in
recipes and 17.7% on the heavy pack. No between-server interval fit the
predeclared ±3% band. The large declines from the first half to the
second show that six warmup windows leave substantial startup drift
in the measurement. The campaign did not isolate which parts of startup
caused that drift.

An exploratory comparison using only the last eight windows still put
the upper bound at +7.1% on built-in recipes and +43.5% on the heavy
pack. Adding measured windows or trimming the early sample therefore
gave insufficient precision in this campaign. A further calibration
needs a validated warmup before sampling and independent fresh-server
pairs to check the remaining variation. Keep the existing adaptive
release thresholds and opt-in status.

The plan, attempts, per-server checkpoints and summary are under
`results/crafting-calibration.w0QqRQ6o/`.

## Longer crafting warmup

The follow-up kept the same recipe sets and six counterbalanced pairs per
set. It increased warmup from six to 30 windows and retained 16 measured
windows per server. All 384 measured windows across 24 fresh JVMs passed
host quality checks and verified 4,608 crafts. An interrupted session
resumed from the saved per-server checkpoints.

| Recipe set | First eight measured vs. last eight warmup | Second vs. first measured half | Off vs. identical off, all measured windows |
| --- | ---: | ---: | ---: |
| Built-in | −7.4% | −2.2% | +11.6% (−0.2%, +36.7%) |
| Heavy, same slots | −6.5% | −6.5% | −3.2% (−9.0%, +22.2%) |

The within-server columns give descriptive median shifts. The last column
reports paired medians and exact 96.875% central intervals. The 90th
percentile of the absolute shifts between measured halves was 8.8% for
built-in recipes and 14.8% for the heavy pack. Thirty warmup windows
reduced the drift between measured halves from 40.3% to 2.2% for built-in
recipes and from 36.4% to 6.5% for the heavy pack. Both recipe sets still
missed the ±3% median stability screen at the warmup boundary. Neither
between-server interval fit inside ±3% or ±5%.

Keep the +3% ordinary-workload limit. The ±5% sensitivity check gives
the same decision, and the acceptable slowdown should come from the
release budget. A follow-up should reduce noise from mixed crafting
transactions and fresh JVM starts before repeating the adaptive comparison.
Plans, logs, checkpoints, and raw sample locations are under
`results/crafting-warmup.1Vrh1VbX/`.

## Direct lookup calibration

A local companion JAR timed calls to the packaged recipe manager on the
dedicated server thread. It prepared the inputs and checked recipe IDs
before timing. Each window replayed a fixed trace of plank and table
lookups plus an invalid grid. Inventory setup, client packets, and RCON
round trips were outside the inner CPU measurement. The heavy fixture
needed shorter commands and a pause between samples so the server tick
loop could advance. Earlier watchdog failures are retained separately.

Each recipe set completed six off-versus-off pairs after 30 warmup
windows per server. All 384 measured windows passed the recorded host
checks and validated the returned-holder checksum for 2,875,392 lookups.

| Recipe set | Paired CPU change, all windows | Second vs. first half within each server |
| --- | ---: | ---: |
| Built-in | −1.0% (−17.2%, +19.8%) | −2.0% |
| Heavy, same slots | −24.1% (−69.4%, +480.5%) | −1.9% |

Between-server values are paired medians with exact 96.875% central
intervals. Neither interval fit within ±3% or ±5%. The heavy-pack server
medians ranged from 381 ms to 3,257 ms per 1,664-lookup window, with
approximately 136 KB allocated per lookup in every arm. CPU recorded by
the enclosing Linux server-thread counter showed the same large spread.
This run shows that variation persists after removing client interaction
from the timed region. It does not isolate the cause of the remaining
variation. Profiling identical heavy-pack JVMs for compilation, garbage
collection, and CPU frequency would help localize it. The probe remains
diagnostic evidence. Default enablement still needs the end-to-end gate.

The pinned plan, attempt logs, and sample paths are under
`results/lookup-probe-calibration.tFdZjlAA/`.

## Heavy-pack JVM profiles

Three fresh alpha.2 servers ran with adaptive lookup off, the same
10,000-recipe pack, four pinned CPUs, 30 warmup windows, and 16 measured
windows per server. The probe verified 79,872 measured lookups across
48 windows. All windows passed the recorded host checks. Java Flight
Recorder started before the first lookup window. Linux frequency samples
were taken every 50 ms from the server thread's last scheduled CPU.

| JVM | Median lookup CPU per window | Median sampled frequency | Server-thread deoptimizations, warmup / measured |
| --- | ---: | ---: | ---: |
| 1 | 533 ms | 3.80 GHz | 12 / 0 |
| 2 | 446 ms | 4.30 GHz | 4 / 0 |
| 3 | 500 ms | 4.37 GHz | 10 / 0 |

Each JVM recorded six garbage collections during warmup and two during
measurement. Total observed GC pause overlap in any measured window was
at most 0.034 ms. Allocation medians were identical at 136,303 bytes per
lookup. Measured CPU and sampled frequency had a negative correlation
in all three JVMs (Pearson r from −0.69 to −0.93). The profiles also had
different top sampled frames in the vanilla matching path. Inlining can
change sample attribution, and the data do not establish that compiled
code differences caused the remaining CPU spread.

Frequency variation is a candidate contributor to the measured spread.
The pauses and recorded deoptimizations do not explain its size during
these windows. The three-JVM sample does not account for the full range
of the earlier calibration. A controlled-frequency A/A check with the
same physical core placement can test how much variance remains before
another release comparison.

The recording paths, raw CPU and frequency samples, input hashes, and
per-window analysis are indexed under `results/lookup-jvm-profile.1gJvaBmk/`.

## Fixed-core heavy lookup comparison

Three sequential pairs of identical alpha.2 servers processed the heavy
pack with adaptive lookup off. The JVM could run on CPUs 12–15 and the
server thread was pinned to CPU 12. Every recorded frequency sample in
the 96 measured windows reported CPU 12. All windows passed host checks
and verified 159,744 lookups. The host frequency policy remained dynamic.

| Pair | First median CPU | Second median CPU | Second vs. first |
| --- | ---: | ---: | ---: |
| 1 | 443.6 ms | 479.4 ms | +8.1% |
| 2 | 459.0 ms | 559.0 ms | +21.8% |
| 3 | 542.1 ms | 501.4 ms | −7.5% |

The three-pair exact interval has 75% central coverage. Core placement
alone leaves differences larger than either precision band. For the
observational frequency check, both arms needed at least four windows
within the same 100 MHz bin. Only the first pair qualified, in the 4.5
and 4.6 GHz bins. Its repeat used 13.0% and 11.4% more CPU, respectively.
These bins use sampled frequency and do not establish equal cycles,
sibling-thread load, memory stalls, or compiled code across JVMs.

A true frequency-capped comparison requires administrator access to the
host CPU policy. Hardware cycle and instruction counters were also
unavailable under the host permissions. The current data leave the
remaining variance unresolved. Keep adaptive lookup opt-in.

The input manifest, recordings, and matched-bin analysis are indexed in
`results/lookup-pinned-core.PlRBjqub/`.

## Six-pair fixed-core A/A follow-up

Three more sequential off-versus-off pairs brought the calibration to six
pairs. Before the run, the 16-CPU host was about 93% idle and CPU pressure was
low. Each new server used the same 10,000-recipe pack, 30 warmup windows, 16
measured windows, JVM affinity to CPUs 12–15, and server-thread affinity to
CPU 12. The host frequency policy remained dynamic. All six added servers
passed host-quality checks, recorded frequency samples on CPU 12, and verified
159,744 lookups across their 96 measured windows.

| Pair | First median CPU | Second median CPU | Second vs. first |
| --- | ---: | ---: | ---: |
| 4 | 454.0 ms | 511.3 ms | +12.6% |
| 5 | 408.0 ms | 399.7 ms | −2.0% |
| 6 | 404.8 ms | 505.8 ms | +25.0% |

Across all six pairs, the second server used a median 10.3% more CPU. The
exact paired interval has 96.875% central coverage and spans −7.5% to +25.0%.
That reaches the planned interval coverage but remains far wider than both
the ±3% and ±5% calibration bands. Precision is still unestablished.

Median sampled frequency was lower on the second server in five of six pairs.
Two pairs had enough windows in matching 100 MHz bins for an observational
comparison. In those bins, the second server still used 9.4% to 13.0% more
CPU. Sampled frequency bins do not control cycles, sibling-thread activity,
memory stalls, or compiled code, so they cannot isolate the cause. The A/A
baseline remains too variable for a release comparison, and adaptive lookup
remains opt-in.

This follow-up always ran the first server before its repeat, so time/order
effects are confounded with the second-run frequency drop. Its `noisy` host
flag also only turns on when one-minute load exceeds all 16 CPUs; the follow-up
did not enforce `mc-lab`'s stricter quiet-host wait. Per-window runqueue and
cgroup checks passed, but that does not make the run order or clock controlled.
Treat this as evidence that the current CPU-time baseline is unstable, not as
a causal explanation for the instability. The release-study runner already
balances arm positions across blocks, but its treatment intervals remain too
wide for the release margins.

The combined analysis and follow-up recordings are under
`results/lookup-pinned-core-followup.20261128/`.

## SMT-aware interleaved direct-lookup study

The previous direct-lookup calibration pinned the server thread to one
logical CPU but did not monitor its SMT sibling. The new probe runs both arms
inside each window on the same server thread and alternates baseline and
candidate every eight repeats. Initial chunk order is balanced across the 16
measured windows. Six fresh JVMs ran the heavy 10,000-recipe same-slots trace,
with JVM and server-thread affinity to logical CPU 8 and CPU 0 monitored as its
SMT sibling. Each JVM had 30 warmup and 16 measured windows. A window passed
only when runqueue wait was at most 25% and sibling busy time at most 15%; each
server also had to pass a pre-start gate requiring both logical CPUs under 10%
busy and CPU pressure below 5% for a single one-second sample.

| JVM block | Off vs. off median | 90th percentile absolute window difference |
| --- | ---: | ---: |
| 0 | +0.25% | 2.80% |
| 1 | −0.83% | 3.22% |
| 2 | +0.65% | 3.76% |
| 3 | +0.50% | 3.82% |
| 4 | +0.46% | 4.00% |
| 5 | −0.68% | 3.51% |

All 96 measured windows in the accepted six blocks passed the quality checks.
The median of the six JVM medians was +0.35%. The exact order-statistic
interval was −0.83% to +0.65%; at six independent JVMs, the 90% target yields
96.875% central coverage. The interval lies within both the ±3% and ±5%
screening bands.
One discarded attempt at block 3 exceeded the sibling cap in one window; the
replacement block passed all checks. This improves precision for the direct
lookup probe under this pinned, interleaved protocol. It does not overturn the
earlier full-server calibration: the probe excludes player transactions,
inventory updates, and other server work.

The adaptive-cache A/B comparison uses the same probe, trace, affinity, and
quality limits. Its first accepted JVM measured a median −99.64% paired CPU
change, with all 16 windows passing. This result is an exploratory per-lookup
signal for the synthetic 10,000-recipe trace, not a release estimate: it is
only one independent JVM and must be paired with completed blocks, a real
workload/end-to-end check, and correctness evidence. Three attempts at the
next block were rejected because monitored sibling busy time exceeded the
15% limit in one or more measured windows. During the later attempts, sampled
CPU busy time ranged from about 30% to 79% across physical cores, despite no
corresponding processes being visible in the sandbox. No threshold was relaxed
to admit these attempts.

The fixed-16-window A/B acquisition rule discarded an entire JVM block when
even one window failed a host check. The replacement rule schedules up to 32
measured windows per JVM and retains the first 16 quality-passing windows,
with eight from each initial arm order. It keeps the same 15% sibling and 25%
runqueue-wait limits; if either order has fewer than eight passing windows,
that JVM is still rejected. The original fixed-window pilot remains separate
and is not pooled with the new six-JVM campaign.

The first 32-window attempt then showed that a single quiet pre-start sample
was too weak: after waiting 301 seconds for that sample, only six of 32
measured windows passed the quality limits (three per start order). CPU 0,
the SMT sibling of CPU 8, was over the 15% cap in 26 windows. The block was
rejected and retained under
`results/lookup-adaptive-cache-interleaved-qualified.20261128/`. `mc-tooling`
now allows the gate to require consecutive quiet samples. The next campaign
uses ten consecutive one-second quiet samples before startup, then applies
the same 32 scheduled / 16 accepted balanced-window rule. If the sustained
gate cannot pass while the host is busy, no test server starts.

The A/A plan and accepted outputs are under
`results/lookup-aa-interleaved.20261128/`. The resumable A/B plan and retained
attempt logs are under `results/lookup-adaptive-cache-interleaved.20261128/`.
The 32-window replacement-rule pilot is under
`results/lookup-adaptive-cache-interleaved-qualified.20261128/`. The sustained
quiet-gate campaign is under
`results/lookup-adaptive-cache-stable-interleaved.20261128/`; its first attempt
timed out after 601 seconds without starting Minecraft because the target
core finished at 21.2% and 16.3% busy, above the 10% gate. The revised A/B
study remains incomplete; adaptive lookup stays opt-in. A retry in
`results/lookup-adaptive-cache-stable-interleaved-v2.20261128/` also timed out
without starting a server. Its final one-second sample had CPU 0 and CPU 8 at
0% busy and CPU pressure at 3.86%, but that snapshot does not show whether
earlier CPU bursts or pressure spikes interrupted the required ten-sample
streak. The timeout diagnostic now records the achieved quiet-sample streak.


## GitHub Actions heavy-pack paired lookup screening

The [hosted campaign](https://github.com/qwasdf-1/fast-recipes/actions/runs/46339324817)
completed on November 30, 2026 UTC using Fast Recipes commit
`4cfafa23dba2c1d2aacdc2a180b377a7bf1db860` and mc-tooling commit
`b8f6dac58bfc32b828037e302e8ff5a96e09bcdb`. The tooling correction makes
the ten pre-start quiet samples contiguous rather than separated by poll
delays. The hosted run is separate from the earlier local campaigns.

The runner was a KVM guest reporting an Intel Xeon 6975P-C, four logical
CPUs and two exposed cores. The JVM and server thread were pinned to CPU 3,
with exposed sibling CPU 1 monitored. Java was Temurin 25.0.5.1. Both arms
used the same deterministic 10,000-recipe same-slots pack, 30 warmup
windows, 32 scheduled measured windows, and the first eight passing
windows of each initial order (16 per JVM). Each window performed 1,664
lookups per arm, with recipe-holder identity checks. A/A and A/B each
completed six independent fresh JVMs.

| JVM block | Off vs. off CPU change | Adaptive-cache vs. off CPU change |
| --- | ---: | ---: |
| 0 | +1.232% | −99.760% |
| 1 | +0.696% | −99.760% |
| 2 | +1.677% | −99.742% |
| 3 | +1.710% | −99.752% |
| 4 | −0.321% | −99.759% |
| 5 | +0.981% | −99.724% |
| Median | +1.107% | −99.755% |
| Exact 96.875% central interval | −0.321% to +1.710% | −99.760% to −99.724% |

The A/A interval fits both precision bands, so the predeclared ±3%
screen passed before A/B. All twelve pre-start gates passed (10–22 seconds).
All 384 scheduled measured windows passed; 192 were selected under the
predeclared balanced rule. The 360 warmup windows included 32 quality
failures and were not used as measured windows. The maximum selected
runqueue-wait fraction was 3.52%, and maximum exposed sibling busy time
was 10%.

Across the 96 selected A/B windows, descriptive medians were 299.219 ms
baseline CPU and 0.740 ms candidate CPU per 1,664 lookups. Allocations
were 339,191,808 and 180,224 bytes respectively in every selected window
(203,841 and approximately 108 bytes per lookup; 99.947% fewer bytes).
The median of per-JVM paired changes implies about 409 times less lookup
CPU. This is evidence for the warmed synthetic trace, not the speedup
of a crafting transaction or server tick. It does not isolate the cache
from the index, measure retained memory or GC effects, or establish
built-in-workload overhead.

Root-cgroup throttle counters reported no increments, but the host report
placed the runner in /system.slice/hosted-compute-agent.service. Root
counters do not establish absence of throttling in descendant cgroups.
The guest also cannot establish physical-host SMT isolation. The next
hosted campaign adds a conservative campaign-wide check of throttle
counters in the runner's cgroup and its non-root ancestors. This does
not retroactively qualify the heavy campaign under that additional check.

Evidence: [artifact 15342007294](https://github.com/qwasdf-1/fast-recipes/actions/runs/46339324817/artifacts/15342007294),
`paired-lookup-46339324817-1` (ZIP SHA-256
`7353af0b88d57d3dd91afeb111d74b1bf511f669bb6c936050b3952260f8f05a`).
The artifact contains plans, summaries, checkpoints, raw windows and
console logs. Its retention is 30 days; the signed per-JVM changes and
input hashes are preserved here for long-term interpretation.

| Input | SHA-256 |
| --- | --- |
| Mod | `5bf7576766594bd8c51c5355b362946d59ce430539f9811ab70949db6a70c894` |
| Probe | `c75fd121e06c8d947878f53632048535b2ca17f6ea97b0f65de45e98839a8c6e` |
| Server harness | `3d633e06f058ac74c15f71c5c9ff0b57dcdcf1d2b1580ea46389c0bf2430261b` |
| Host gate | `5926d06d4f778faa05f1b310e3b4fbf20cbbbb9e2fbb31218d544429db639ceb` |
| Runner | `81288dda111bc342a37969e85321018eb2fb02fd19becc54083e910ae857884c` |
| Packet report | `2f0486311f18b7d3ec232028f3bff82c657d2f0240d2d65a3df40408db926886` |
| Fabric launcher | `e562103e1867edd774f37b0a9dc2d7d06379f71362bdc6850308ca75b3970af5` |

The next screening uses built-in recipes with a fresh A/A calibration
on the same runner as its A/B comparison. Adaptive lookup stays opt-in;
the end-to-end +3% built-in and −5% heavy release gates are unchanged.


## GitHub Actions built-in paired lookup screening

The [built-in hosted run](https://github.com/qwasdf-1/fast-recipes/actions/runs/46496783011)
completed on November 30, 2026 UTC at Fast Recipes commit
`0c98942a3d25c42c77cd01574e6d94d130111bfe`. The runner exposed an AMD
EPYC 7763, four logical CPUs and two guest cores; CPU 3 was pinned and
CPU 2 monitored. The same pinned mod, probe, host gate and trace were
used, with 13,312 lookups per arm per window. Six independent JVMs per
phase, 30 warmup windows and 32 scheduled measured windows with 16
balanced selections per JVM replicated the direct lookup screen.

| Block | A/A CPU change | Adaptive-cache A/B CPU change |
| --- | ---: | ---: |
| 0 | +1.099% | −92.550% |
| 1 | −1.433% | −91.402% |
| 2 | −1.487% | −92.467% |
| 3 | −1.597% | −92.593% |
| 4 | +0.473% | −92.482% |
| 5 | +0.097% | −92.228% |
| Median | −0.668% | −92.474% |
| Exact 96.875% central interval | −1.597% to +1.099% | −92.593% to −91.402% |

The ±3% A/A screen passed. All twelve pre-start gates passed. Of 384
scheduled measured windows, 337 passed and 47 failed quality (16 A/A,
31 A/B); all 192 required balanced selections were available. Maximum
selected wait fraction was 15.98%, exposed sibling activity 13.64%.
Runner service cgroup and system.slice throttle counters remained zero
throughout both phases. The guest still cannot establish physical-host
isolation.

Across the 96 selected A/B windows, median CPU was 99.238 ms off and
7.512 ms adaptive; median allocated bytes were 10,174,464 and 1,441,792
(85.83% reduction). The paired median implies a 13.29× lookup CPU
speedup. This is a warmed trace, not end-to-end crafting or a cold-cache
measurement. Different hosts prevent inferring recipe-count scaling from
absolute CPU times of the two hosted datasets.

Evidence: [artifact 15416285736](https://github.com/qwasdf-1/fast-recipes/actions/runs/46496783011/artifacts/15416285736),
SHA-256 `7910850758a4f4246fb8e3a2a0088ac4e2ed8348d51e20ffbb256e23cd9d16d1`.
Input hashes match the heavy campaign except the launcher
(`97b27471d3acdaa7fc56454934d6f2202cb3031e55a664809534947353163d21`).
Keep adaptive lookup opt-in pending broader input and release gates.

## Working-set screening design

The next hosted screening crosses built-in and same-slot heavy recipes
with two deterministic traces: 16 alternating log inputs (two distinct
keys, all hits) and 16 distinct grids (eight logs, four homogeneous
plank squares, four invalid grids; 12 hits and four misses). Recipe
identity is checked against the manager; unexpected hit/miss counts fail.
Each matrix cell uses a separate hosted runner and sequential JVMs,
six per A/A or A/B phase. A/A must meet ±3% first. The initial candidate
cells are combined index without cache and adaptive-cache with capacity
1, 4 and 16. CPU and allocation are collected from the same windows.
These are paired effects relative to off, not direct paired estimates
of the differences between candidate modes. Combined is not an exact
adaptive-tree-without-cache ablation. Capacity selection and cold setup
costs are distinct questions. No new default is approved by this screen.

Cold and reload diagnostics need separate fresh-manager or fresh-JVM
observations; forced GC, heap histograms and JFR diagnostics should not
perturb the primary unprofiled CPU windows. End-to-end release
qualification remains a counterbalanced off/off-repeat/adaptive-cache
server comparison, with the existing +3% built-in and −5% heavy margins.
Representative modded qualification should run in the private Recrafted
repository with pinned aggregate, Fabric API and optional Lithium
artifacts. Private JARs and logs must not be uploaded to this public
repository's artifacts. No evidence from those planned studies is
claimed yet.


## Hosted mixed crafting affinity pilot

The [first hosted transaction attempt](https://github.com/qwasdf-1/fast-recipes/actions/runs/46502561107)
completed 32 scheduled measured windows in its first JVM per dataset,
but neither yielded 16 quality-passing windows. The built-in run
passed 4/32 (median runqueue wait 33.55%, 28 above 25%); the heavy run
passed 13/32 (median wait 28.20%, 19 above 25%). Neither had a measured
window above the 15% sibling activity cap or a reported root-cgroup
throttle increment. No release estimate was produced. The raw attempts
are retained in artifacts 15418588158 and 15418968212.

The single-logical-CPU whole-JVM affinity may itself create scheduling
competition during player transactions. This does not establish a cause
for all the wait. The next protocol launches the JVM with worker affinity
on the other exposed physical core and migrates the server thread to the
measurement CPU after startup. JVM leader and server-thread masks are
checked and recorded; future JVM threads may inherit their creator's
affinity, so this is not a guarantee of exclusive CPU placement.
The measured wait cap, sibling cap, quiet gate, cgroup checks, warmup,
window acquisition and release thresholds stay unchanged. New plans and
artifacts keep the two affinity designs separate.


## Working-set sample-size revision

The [initial working-set campaign](https://github.com/qwasdf-1/fast-recipes/actions/runs/46502078135)
completed three of four matrix jobs. The built-in alternating cell
completed all six A/A JVMs, with all 96 required selected windows and
191 of 192 scheduled measured windows passing quality. Its six signed
JVM medians were −4.762%, −0.042%, −0.073%, +1.237%, +0.148%, and
−0.588%. The median was −0.057%; the exact 96.875% central interval
[−4.762%, +1.237%] missed the ±3% precision band. It did fit ±5%.
The first JVM was a valid observation, not a failed host-quality
block. No treatment was run for this cell. Evidence is retained in
[artifact 15417414582](https://github.com/qwasdf-1/fast-recipes/actions/runs/46502078135/artifacts/15417414582).

The next protocol fixes twelve independent fresh JVMs per phase
before collecting data, including A/A and each of the four treatment
comparisons. The existing exact order-statistic implementation targets
90% central coverage. At six JVMs its interval uses ranks 1 and 6
(96.875% coverage); at twelve it uses ranks 3 and 10 (96.142578%
coverage, or 98.071289% for either one-sided bound). This reduces
sensitivity of the median interval to one or two extreme observations
at either tail without deleting observations or changing the precision
margin. It does not prove individual-JVM repeatability or excuse a
failed quality gate. The retry starts a new campaign on one hosted
runner with no pooling, no intermediate stopping for a passing result,
and unchanged warmup, balanced selection, host limits and throttle
checks. Push execution targets only the incomplete built-in alternating
cell; manual execution can select that cell or the full matrix.
The existing successful six-JVM cells and the failed calibration remain
separate historical evidence. No release settings change.


## Working-set matrix and transaction/heap follow-up

The three successful cells from run 46502078135 and the twelve-JVM
built-in alternating retry (46510545035) establish reductions for
the warmed traces below. Entries are median paired CPU reductions
relative to off, not directly paired candidate-to-candidate effects.

| Dataset / trace | Combined | Adaptive 1 | Adaptive 4 | Adaptive 16 |
| --- | ---: | ---: | ---: | ---: |
| Built-in alternating | 91.069% | 90.544% | 93.709% | 93.011% |
| Built-in diverse | 84.794% | 87.339% | 85.394% | 91.744% |
| Heavy alternating | 99.595% | 99.585% | 99.663% | 99.672% |
| Heavy diverse | 99.769% | 99.770% | 99.743% | 99.853% |

The twelve-JVM retry's A/A median was +1.366%, with an exact central
96.143% interval of −2.025% to +2.501%. The ±3% gate passed with all
valid JVM observations retained. The other cells retained their
original six-JVM plans. Keep cache capacity one as a candidate,
not an approved default. The combined index is now an explicit
alternative candidate; capacity and indexing comparisons require
direct paired estimates.

The separate-worker transaction retry (46503372319) completed all 36
JVMs with 1,150/1,152 scheduled windows passing. Nevertheless:

| Dataset | Off-repeat vs. off | Adaptive vs. off |
| --- | --- | --- |
| Built-in | −2.88% [−11.20%, +24.87%] | +2.65% [−14.91%, +26.42%] |
| Heavy | −0.42% [−32.60%, +27.07%] | −37.48% [−52.91%, +12.22%] |

Neither identical-control precision gate nor either release bound was
established. High host-quality pass rates do not demonstrate stable
between-JVM measurement. The cold diagnostic (46502865397) recorded
whole-server paired post-GC heap differences of +1.31 / −0.79 MiB
(initial/reloaded) on built-in and +10.17 / +9.34 MiB on dense-pivot.
All cold transaction windows failed the wait criterion under the
whole-JVM single-CPU placement. Its descriptive timing differences
are not qualified effects. The setup logs and heap histograms remain
diagnostic observations, not retained-size attribution or ordinary
GC behavior.

Evidence artifacts: 15426766936, 15420719354, 15421378559, 15422766088
(working sets); 15421147421, 15420083528 (transactions);
15418289446, 15420746497 (cold/heap). Retain each campaign separately.

## Next release qualification investigations

1. Amplified mixed transactions: 8 ordinary result pickups and a
   64-result shift-click (72 verified crafts/window). Use separate
   server and worker affinities, 30 warmup windows, 32 scheduled
   measured windows and the first 16 passing windows. Predeclare 12
   counterbalanced fresh-server off/off-repeat pairs per dataset.
   Proceed to 12 fresh off/adaptive pairs on that same runner only
   after the exact ±3% A/A gate passes. Retain the calibration and
   treatment manifests and cgroup snapshots. The linked release
   decision uses the unchanged +3% built-in and −5% heavy CPU bounds.
   This amplifies the recipe-related work but weights shift-clicks
   more heavily than the earlier trace; it is not proof for all
   gameplay workloads. Run 46546042380.
2. Companion-only menu-click diagnostic: measure CPU and allocations
   around AbstractContainerMenu.clicked for InventoryMenu and
   CraftingMenu while running verified transactions. Require exact
   click counts. Six counterbalanced off/off-repeat/adaptive blocks
   measure both the outer transaction window and the inner menu work.
   These instrumented runs are diagnostic only. The first two attempts failed because the helper was inaccessible
   from transformed classes and then because Mixin forbids direct
   class loading from a defined mixin package (artifact 15438937090).
   The public timing helper is now in a separate non-mixin package.
   The new run requires live verification.
3. Cold/reload repeat: six off/adaptive pairs per built-in and
   dense-pivot dataset, now with separate worker affinity. Retain
   both heap histograms, GC phase boundaries and the first exposure
   costs. Forced collection and setup logging remain separate from
   uninstrumented release timing. Run 46546042370.
4. Direct combined/adaptive comparison: use original, alternating
   and diverse traces on each dataset. Twelve combined/combined
   JVMs calibrate the optimized baseline, then twelve
   combined/adaptive-capacity-one JVMs compare CPU and allocations
   directly, within each JVM. The first short-window pilot
   (46545926140) failed when /proc/stat did not advance for the
   sibling CPU. The new protocol uses 16,384 repeats per arm per
   window (rather than 128/1,024), retains invalid-counter samples
   as quality failures, and keeps all numerical quality limits.
   Retry 46546503050; do not pool across the window designs.

The private representative stack uses a pinned aggregate, Fabric API
and Fast Recipes revision, and verifies off, combined and adaptive
component-sensitive recipe parity. Its amplified mixed trace includes
eight packaged copper-shears crafts (80 total crafts per window) and
twelve counterbalanced off/off-repeat/adaptive blocks. It is a
native-registry transaction screen, not a diverse modpack workload
distribution. The private workflow must be authorized independently;
no private source, JAR or raw diagnostics belong in public artifacts.

Default promotion is not automatic. Require qualified broad transaction
evidence, parity, and acceptable initialization/retention for the chosen
implementation. Direct comparison informs candidate selection but cannot
substitute for an off-versus-selected-mode release gate. If combined
wins, qualify it independently against off under the same margins.
A larger capacity remains a separate decision. No new default is approved.


## Completed direct comparison and menu diagnostics

The longer-window direct combined/adaptive study
([46546503050](https://github.com/qwasdf-1/fast-recipes/actions/runs/46546503050))
completed five of six cells. Each completed A/B used twelve fresh
JVMs, with an exact 96.143% central interval for paired median CPU
change against combined. Negative changes favor adaptive capacity one.

| Dataset / trace | Median | Interval |
| --- | ---: | --- |
| Built-in original | −24.762% | [−28.110%, −24.103%] |
| Built-in alternating | +2.947% | [+1.748%, +4.407%] |
| Built-in diverse | −11.178% | [−12.019%, −9.516%] |
| Heavy original | −24.032% | [−25.053%, −22.664%] |
| Heavy diverse | −11.777% | [−13.511%, −9.649%] |

Heavy alternating stopped at calibration: +0.269% median,
[−0.912%, +3.349%]. Adaptive's single-entry cache loses on built-in
alternating; capacity one is not established as universally optimal.
Evidence artifacts 15441523148, 15442681892, 15441604444, 15441523445,
15443748974 and 15442733211 (failed A/A).

The menu probe ([46546843920](https://github.com/qwasdf-1/fast-recipes/actions/runs/46546843920))
completed both triplet datasets (18 independent JVMs each).
Median actual-menu CPU change was −61.050% [−65.420%, −55.166%]
on built-in and −89.291% [−92.120%, −83.494%] on heavy.
The identical-control menu intervals were respectively
[−11.453%, +10.603%] and [−22.796%, +7.237%], so neither meets the
strict precision criterion. Broader transaction median changes were
−1.004% [−12.309%, +12.380%] and −25.523% [−43.008%, −3.230%].
Do not treat this instrumented endpoint as a release decision.
Artifacts 15441056887 and 15440806523.

The amplified calibration ([46546042380](https://github.com/qwasdf-1/fast-recipes/actions/runs/46546042380))
completed 48 A/A JVMs across both datasets. The built-in interval
[−6.609%, +10.254%] and heavy interval [−5.217%, +8.337%] both
missed ±3%; no A/B proceeded. Artifacts 15441012228 and 15439857731.

Corrected cold diagnostics
([46546042370](https://github.com/qwasdf-1/fast-recipes/actions/runs/46546042370))
replicated the whole-server dense retained-heap differences
(+10.156 MiB initially, +10.301 MiB after one reload); built-in
differences were −0.596 and +0.594 MiB. Some first exposure and
reload windows remained unqualified. The post-GC histograms do not
attribute exact retained sizes to the index and the GC logs include
forced heap-inspection collections. Artifacts 15440265409, 15438813945.

## Targeted December qualification

* Private correctness: reproduce partial inventory capacity independently
  twice in each mode, reverse mode order in the second round, and run
  full parity independently for every mode. Record authoritative
  inventory and exact command replies. Performance requires all nine
  invocations to pass. Additional snapshots may perturb a timing-sensitive
  failure; a passing rerun is not proof of root cause. Private logs
  remain private.
* [Staged transactions, 46825133447](https://github.com/qwasdf-1/fast-recipes/actions/runs/46825133447):
  keep the broad window and separately time ordinary result takes/deposit
  and the shift-click result take. Stage ingredients and validate counts
  outside those subwindows. Twelve counterbalanced fresh-server pairs
  calibrate the narrower sum before twelve treatment pairs. Retain the
  outer and both subwindow records; require outer and subwindow quality
  (sibling activity is observed over the outer window). This endpoint
  still includes idle ticks and acknowledgement waits, and is diagnostic,
  not an automatic substitute for the previous release gate.
* [Direct capacity comparison and heavy alternating retry, 46824801387](https://github.com/qwasdf-1/fast-recipes/actions/runs/46824801387):
  use adaptive capacity one as the baseline, calibrate capacity one
  against itself, and compare capacity sixteen directly on alternating
  and diverse traces in each dataset. Twelve JVMs per phase. Retry
  only the missing heavy alternating combined/adaptive cell with
  sixteen fresh JVMs per phase, retaining the same long windows and
  ±3% calibration. No previous cells are pooled or discarded.
* [Natural GC and repeated reloads, 46825368955](https://github.com/qwasdf-1/fast-recipes/actions/runs/46825368955):
  six counterbalanced off/adaptive fresh-server pairs per built-in,
  same-slots and dense-pivot dataset. Thirty warmups then 240 fixed
  measured windows. The crafting fixtures verify 72 crafts per window;
  dense-pivot verifies 32 invalid grid swaps. Use existing 2 GiB ZGC
  heap and separate server/worker affinity. Do not force a collection
  or take a heap histogram. Count completed natural collections in
  the timestamped steady exposure, pause events and allocation stalls;
  retain all windows and report quality rather than sampling only quiet
  GC periods. Then perform three reloads and four checked exposures per
  reload, preserving readiness timestamps and setup logs. Reload
  observations within a JVM are dependent; do not count them as
  independent replicates. The dense miss trace is diagnostic, not a
  representative crafting distribution. Natural collections crossing
  phase boundaries are classified by completion timestamp.

These are predeclared diagnostic or candidate-selection studies.
The ordinary +3% and heavy −5% broader transaction release bounds
remain unchanged, and no production defaults have changed.


## December targeted results and crossover qualification

The targeted lookup run 46824801387 completed all five cells. Direct
capacity-16-versus-capacity-1 warmed paired median CPU reductions were
20.451% (built-in alternating), 34.400% (built-in diverse), 24.437%
(heavy alternating), and 33.713% (heavy diverse). Alternating median
allocation fell from 216 to 40 bytes per lookup; diverse from 306 to
48. All four capacity cells used 12 independent JVMs per phase.
The heavy alternating 16-JVM index retry measured adaptive-1 vs
combined +4.107% [2.973%, 4.800%], with A/A [−1.013%, +0.719%].
Artifacts 15579540809, 15578458278, 15579452703, 15578606946,
15581330285. Capacity 16 becomes the leading candidate, not an
approved default: the existing 16-key diverse trace fits in it.

The staged transaction run 46825133447 completed all 48 A/A JVMs
and 1530/1536 scheduled windows passed both quality checks. Neither
isolated interval ([−6.146%, +9.015%] built-in; [+0.701%, +12.367%]
heavy) fits ±3%. Broad intervals also failed. No A/B was performed.
Artifacts 15579865240, 15579121501. Further fixed-configuration
A/A replication alone is unlikely to resolve the measurement issue.

Natural GC run 46825368955 completed 36 JVMs and 108 reload episodes.
Total completed steady collections off/adaptive-1 were 16/17 built-in,
15/16 same-slots and 112/7 dense-pivot. No allocation stalls were
reported. Dense-pivot median collection rate changed −89.58%, and
collections per unit of work −94.74%; this is an invalid-grid
diagnostic, not representative gameplay. Ordinary workloads did not
establish a GC benefit or regression. Setup maxima were 1.45 ms
built-in postings, 20.06 ms same-slots postings, 28.37 ms dense
postings, 36.54 ms dense initialization, and 2.51 ms adaptive-tree
step. Artifacts 15580940317, 15579991708, 15578256837.

Private compatibility evidence is deliberately retained in its own
repository. Capacity completion assertions need a causal investigation;
no production correctness conclusion follows from a failure that is
also reproducible with lookup disabled.

### Predeclared follow-up

* Click trace: companion-only handler entry/return sequence IDs,
  menu-slot and carried-stack snapshots, state IDs and phase markers.
  The private campaign contrasts observation and exact completed
  result-click-count gating in off, combined, adaptive-1 and adaptive-16.
  Full parity for all four is gated separately. Additional observation
  changes timing; a pass does not itself explain the previous failure.
  No arbitrary fixed delay or relaxed output-count assertion.
* Real crafting crossover: actual production manager lookup path with
  an explicitly enabled internal benchmark interface and companion
  mod; arm-specific lookup instances; off uses the vanilla path.
  Server requires an empty inventory menu before switches. Each arm
  uses 72 verified crafts, 15 measured menu clicks, matched lookup
  invocation counts and separate quality checks. Twelve fresh JVMs,
  30 warmup pairs, 32 scheduled and 16 balanced selected pairs per
  phase on each dataset. A/A uses off/off; proceed to off/adaptive-16
  if at least one of broad CPU or menu CPU passes ±3%. Only calibrated
  endpoints support qualified comparisons. Both arms share JIT and
  JVM state; timing hooks and experimental dispatch affect the
  measurement. This is diagnostic, not a new release gate.
* Wider lookup traces: 32 and 64 distinct holder/dimension keys,
  half valid and half invalid, interleaved cyclically. Equal 262,144
  lookups per arm/window, 12 fresh JVMs per phase. Separate
  combined/combined and adaptive-1/adaptive-1 calibrations precede
  direct combined/adaptive-16 and adaptive-1/adaptive-16 comparisons.
  These overflow traces deliberately stress churn, not all possible
  locality distributions.
* Capacity diagnostics: six counterbalanced off/adaptive-1/adaptive-16
  blocks per built-in, same-slots and dense-pivot natural-GC dataset;
  the previous sustained workload and reload protocol remain intact.
  Separate heap diagnostics for built-in and dense-pivot expose sixteen
  distinct grids before each post-GC histogram, using the same exposure
  in all three arms. This does not prove exactly sixteen retained
  entries, nor attribute whole-server heap differences to the cache
  alone. No forced collections in natural-GC runs.

No production defaults change. Verify the benchmark companion build
and live transactions before relying on the new protocol.


## Overflow results and December 3 targeted corrections

The full wider-working-set campaign (47172926434) completed all four
cells. At 64 keys on the heavy fixture, adaptive-16 incurred +12.376%
[+12.067%, +13.367%] versus adaptive-1 and +7.841%
[+6.975%, +9.184%] versus combined, with both calibrations passing.
Median allocated bytes/lookup were 317.75 vs 341.75 for the adaptive
comparison, and 161 vs 341.75 for the combined comparison (artifact
15767485898). The larger cyclic working sets expose linear-search and
replacement overhead in the original LRU. They do not establish a
representative gameplay locality distribution.

The private click trace reproduced the earlier 68-plank failure
under observation-only tracing, while explicit completed-handler
checks passed in every tested configuration. Two intended shift
clicks executed after the test had changed inventory capacity.
This identifies a harness ordering problem in that reproduction;
it is not evidence of an incorrect recipe result. Normal parity
now requires the completion probe; observation-only is a deliberate
diagnostic policy. The private workflow uses a fixed native 80-craft
trace with twelve fresh A/A pairs before conditional capacity-16
treatment. The private stack and raw evidence remain private.

The crossover pilot originally failed on first arm selection.
Structured error capture identified a NullPointerException for the
Mixin-added arm-state array. Explicit lazy initialization fixed
this. Run 47195017254 passed four fresh-JVM functional invocations
(off/off and off/adaptive-16 per dataset), each with one warmup
pair and two measured pairs. Every arm completed 72 crafts, 15 menu
clicks, and 343 lookup invocations. Artifacts 15769351811 and
15769022547. One of eight measured pairs failed host quality in
the smoke; these are functional checks, not performance results.
Proceed with the original twelve-JVM-per-phase crossover design,
with 30 warmup and 32 scheduled measured pairs, selecting eight
passing pairs of each order. Preserve the ±3% calibration margin
and the diagnostic-only classification.

The first fixed-storage cache prototype uses fully associative
hash buckets, intrusive LRU links and reusable holder arrays,
preserving exact holder-identity comparisons and dynamic-recipe
precedence. Ordinary configuration still selects the existing
list cache. Differential verification compares result identities
and cache-key hit/miss decisions at capacities 1, 4 and 16.
The hashed-cache campaign compares the existing capacity-16 LRU
with itself for calibration and then with the hash LRU at capacity
16, across both recipe datasets and three 64-key distributions:
cyclic, four-lookup bursts, and hot keys interleaved with cold
keys. Equal 262,144 lookups per arm/window. Diagnostic hit/miss
counts come from separate untimed replay on fresh lookup objects,
after two replay warmups, not from the timed loop. Hash collision
chains and identity-hash overhead remain possible costs. No
admission policy or production cache change is selected.

The dense heap retry preserves unobservable sibling-CPU counter
samples as explicit quality failures instead of aborting or
treating them as idle. It repeats only the incomplete dense cell.
No production default or release criterion changes.


## December 4 crossover, hash-LRU and admission research

The full real-transaction crossover (47195736100, artifacts
15773184540 and 15772953855) completed 12 A/A and 12 A/B JVMs per
dataset. Both broad and menu CPU endpoints passed ±3% A/A:

| Dataset | Broad A/A interval | Menu A/A interval | Broad A/B | Menu A/B |
| --- | --- | --- | --- | --- |
| Built-in | [−2.244%, +2.674%] | [−1.263%, +0.894%] | −8.907% [−9.904%, −8.110%] | −75.490% [−75.975%, −74.872%] |
| Heavy | [−2.168%, +0.487%] | [−2.446%, +0.624%] | −27.801% [−28.909%, −25.429%] | −92.313% [−92.658%, −91.852%] |

Menu allocation fell 27.944% and 27.901%. Exact central intervals
achieve 96.143% coverage. This is calibrated diagnostic crossover
evidence with production lookup routing, not automatic promotion
under fixed-configuration release gates.

Hash LRU vs list LRU at capacity sixteen (47195207652): all six
cells passed A/A and treatment. The separate replay agreed on
cache decisions, and all CPU treatment intervals exclude zero.

| Dataset / locality | CPU change | Interval | B/lookup off-list -> hash | Replay hit rate |
| --- | --- | --- | --- | --- |
| Built-in cyclic | −7.337% | [−7.733%, −6.616%] | 341.75 -> 269.75 | 0% |
| Heavy cyclic | −7.719% | [−8.020%, −7.514%] | 341.75 -> 269.75 | 0% |
| Built-in burst | −2.635% | [−4.839%, −1.460%] | 134.4375 -> 114.4375 | 75% |
| Heavy burst | −2.564% | [−3.505%, −1.784%] | 134.4375 -> 114.4375 | 75% |
| Built-in hot/cold | −6.642% | [−7.894%, −5.005%] | 187.875 -> 147.875 | 56.25% |
| Heavy hot/cold | −6.659% | [−7.697%, −5.080%] | 187.875 -> 147.875 | 56.25% |

Artifacts 15776615547, 15774184182, 15772976182, 15772971895,
15771961386, 15771619933. These are direct comparisons against
list capacity sixteen, not against combined or capacity one.

Dense heap retry 47194581492 (artifact 15771170785) completed all
six triplets. Whole-server paired live-heap differences for
adaptive-1 versus off were +12.245/+10.916 MiB initial/reloaded;
adaptive-16 versus off +1.101/+1.827 MiB, and adaptive-16 versus
adaptive-1 −11.943/−9.777 MiB. Setup logs show substantially fewer
adaptive tree steps at capacity sixteen. Avoided construction,
rather than smaller cache storage, is a plausible explanation;
do not attribute whole-server differences to cache retained size.
Some exposure windows remain unqualified.

Private parity passed all four corrected configurations. Native
performance did not start because the private hosted runner exposed
only two sibling logical CPUs, with no separate worker core. Do
not relax the affinity gate; private workflow is manual with
parity-only and explicitly selected qualified runner options.

### New studies

* Second-touch admission (47422445296): hash LRU 16 versus identical
  hash LRU 16 for A/A, then hash LRU 16 with a fixed 64-slot direct
  mapped admission history and 32-miss recency horizon. A recent
  matching fingerprint permits insertion; otherwise return the
  authoritative uncached result without inserting. Fingerprint
  collisions affect admission only, never recipe identity. No
  change to replacement policy. Compare diverse (16 distinct),
  wide64 cyclic, four-touch bursts and hot/cold on both datasets;
  12 independent JVMs per phase, same quality and calibration gates.
  Record hit/miss/bypass counters in untimed replay, retaining
  per-JVM variation from identity-hash collisions. The second-touch
  policy may cost one additional miss on new recurring keys.
* Direct hash LRU comparisons (47422561450): on diverse and wide64
  traces in each dataset, independently calibrate combined and
  adaptive-1 before comparing each to hash LRU 16. This closes
  the indirect-comparison gap without pooling prior arms.

Both are research-only. The configured list cache and all
production defaults remain unchanged. Candidate selection depends
on both studies, followed by real-transaction, component-sensitive
parity, reload and retained-memory/GC qualification.


### Second-touch interim decision and probationary pilot

At the December 4 interim read of 47422445296, all four built-in
cells completed A/A and A/B. Relative to unconditional hash LRU 16,
second-touch CPU effects were:

| Trace | Median CPU change | Exact 96.143% interval |
| --- | ---: | --- |
| Cyclic 64 | −4.106% | [−4.602%, −3.577%] |
| Hot/cold | −3.028% | [−3.585%, −2.673%] |
| Diverse 16 | +6.195% | [+1.077%, +18.017%] |
| Burst | +14.483% | [+13.561%, +15.664%] |

Artifacts 15889079843, 15891008671, 15890009327, 15891595354.
The diverse fit regression reflects direct-mapped admission history
collisions that can repeatedly prevent insertion; bursts lose the
second lookup in each four-lookup run. The heavy diverse A/A
interval [−3.271%, +1.714%] misses ±3%; no treatment
(artifact 15892472058). Remaining heavy and direct hash comparisons
were in flight at this read. Do not retry the superseded
second-touch candidate or infer missing treatment results.

Unconditional hash LRU remains the leading candidate. The new
experimental policy (commit bca40ae) changes replacement rather
than bypassing admissions. It fills spare slots unconditionally;
on a full-cache insertion the result becomes the probationary
entry. If that exact entry receives a cache hit, promote it to
ordinary LRU state. Otherwise a subsequent miss can replace that
entry rather than evicting another resident. After sixteen such
replacements, force an ordinary LRU eviction to allow adaptation
to changing workloads. The newest-entry fast path remains. All
results are stored with the same exact dimension/holder key and
the same dynamic predicate rechecks; no admission fingerprint
is involved. Capacity is unchanged. The sixteen-replacement cap
is a candidate value, not a tuned or approved default.

Differential tests cover three capacities, dynamic precedence,
fill, immediate reuse and a disjoint 16-key phase after a burst
sequence. The functional pilot 47430624255 exercises the four
built-in locality traces with two JVMs per trace, two warmup and
eight scheduled windows (two balanced passing windows selected).
This is live wiring/result-identity/replay verification, **not**
an effect estimate or qualified A/A/A/B experiment. Report
probation-slot replacements separately from insertion bypasses.
The policy may preserve stale residents too long or incur extra
bookkeeping; the bounded periodic eviction does not guarantee a
particular adaptation time for arbitrary traces. Wait for the
direct comparisons and functional results before committing to
a full calibrated policy screen or candidate promotion.


### Completed direct hash comparisons and probationary qualification

All eight direct hash LRU comparisons in 47422561450 passed calibration
and completed treatment. Paired median CPU changes of unconditional
hash16, with exact 96.143% intervals:

| Dataset / trace | vs adaptive1 | vs combined |
| --- | --- | --- |
| Built-in diverse | −42.616% [−45.349%, −40.773%] | −42.895% [−46.664%, −42.521%] |
| Heavy diverse | −39.017% [−40.696%, −36.024%] | −40.456% [−42.790%, −38.345%] |
| Built-in cyclic64 | +4.544% [+4.121%, +5.012%] | +0.040% [−0.285%, +0.617%] |
| Heavy cyclic64 | +5.187% [+4.017%, +5.401%] | −2.108% [−2.916%, −1.006%] |

Artifacts 15894475350, 15893044937, 15893985583, 15896685017.
Typical median allocation per lookup was 48 B hash vs 266 B
adaptive1 and 124 B combined for diverse; 269.75 B hash vs
309.75 B adaptive1 and 161 B combined for cyclic64. The remaining
overflow CPU penalty versus adaptive1 is measurable. The built-in
combined interval includes zero; do not claim an established gain.

Second-touch heavy cyclic, hot/cold and burst treatments completed:
−3.472% [−3.736%, −3.081%], −2.584% [−2.925%, −2.087%], and
+14.147% [+13.059%, +15.306%], respectively (artifacts 15891074914,
15890824932, 15894805172). Heavy diverse remains unqualified. Retire
this candidate; preserve its implementation as a research control.

The probationary functional pilot 47430624255 completed all eight
JVMs. Identical replay counts across both JVMs per trace:

| Trace | Requests | Hash hits | Probation hits | Probation slot replacements |
| --- | ---: | ---: | ---: | ---: |
| Diverse | 128 | 128 | 128 | 0 |
| Cyclic64 | 512 | 0 | 104 | 384 |
| Burst | 2048 | 1536 | 1536 | 0 |
| Hot/cold | 1024 | 576 | 616 | 384 |

Artifacts 15893552375, 15893162833, 15892408031, 15893227865.
The two-JVM CPU observations (−0.301%, −8.296%, +0.609%,
−3.439% respectively) are descriptive, not calibrated effects.

Predeclared follow-up (commit 6045156):
* 47471458636: both datasets, the four pilot traces plus mixed bursts
  and changing working sets. Compare unconditional hash16 against
  itself, then against probation16. The mixed trace visits all 64
  keys with burst lengths 1, 2, 4 and 9 repeated over adjacent
  valid/invalid pairs (256 requests, half successful recipe matches).
  The phase trace visits four disjoint sets of 16 keys, with sixteen
  consecutive sweeps per set (1024 requests, half successful matches).
  State persists across phase boundaries and repeated traces. Untimed
  replay aggregates miss counts for each of 64 sweeps over eight
  repetitions after two warmups; each sweep has 128 opportunities.
  Validate the sum against total misses. This is a periodic phase
  workload, not evidence about every possible distribution or initial
  cold-start behavior.
* 47471458634: direct probation16 versus combined and adaptive1 on
  diverse and cyclic64 in both datasets; separately calibrate each
  baseline. Do not substitute chained estimates for these comparisons.
  No cache replay claim for the combined/one direct arms.
* All phases: twelve independent fresh JVMs, 30 warmup windows,
  32 scheduled measured windows, first eight passing of each order
  selected, 262144 requests per arm/window, actual recipe holder
  identity checks, ±3% A/A interval gate, same host and cgroup checks.
  No optional stopping or pooling. Full campaign size if all gates
  pass: 20 treatment comparisons and 480 JVMs across A/A and A/B.

Use the results to select a single candidate, with a preference for
unconditional hash LRU if the extra policy fails to justify its cost.
Then qualify the selected implementation in actual crafting,
component-sensitive parity, reload, retained heap and natural GC.
No production configuration or default changes.


### Final cache-policy decision (December 5)

Both probationary campaigns, 47471458636 and 47471458634, completed
all cells and their calibration gates. Probationary replacement
improved cyclic64 and hot/cold versus unconditional hash16 but
regressed sharply on periodic working-set transitions:

| Trace | Built-in CPU change | Heavy CPU change |
| --- | ---: | ---: |
| cyclic64 | −9.375% [−10.112%, −8.636%] | −8.850% [−9.040%, −8.212%] |
| hot/cold | −4.081% [−4.542%, −3.191%] | −3.211% [−3.648%, −3.007%] |
| uniform burst | +0.298% [−0.622%, +0.635%] | −0.311% [−0.627%, +0.407%] |
| mixed burst | +0.279% [−0.271%, +3.160%] | +0.054% [−0.380%, +0.471%] |
| phase | +40.516% [+36.558%, +43.099%] | +38.510% [+36.323%, +40.424%] |

For the heavy phase replay, ordinary LRU hits 7680/8192,
probation hits 2752/8192. The latter still misses seven of sixteen
requests in the final sweep. Median allocation 73.609 -> 203.578
B/lookup. Direct overflow CPU changes of probation vs adaptive1
were −3.746% built-in and −4.252% heavy; vs combined −8.212%
and −8.328%. The phase regression outweighs these synthetic
overflow advantages. Select **unconditional hash LRU 16**; do
not pursue further policy tuning in this qualification round.
Keep second-touch and probationary as research controls.

The opt-in lookup mode `adaptive-hashed` uses the same adaptive
index and unconditional hash cache selected in the probe, with
the requested cache capacity. The previous `adaptive-cache`
mode and default off/capacity1 remain unchanged. New public
qualification: off/list16/hash16 parity; real-transaction crossover
off vs hash16 after fresh calibration; off/list16/hash16 retained
heap and natural-GC triplets, with repeated reloads. Private
qualification should exercise the selected mode and retain
qualified-host requirements for performance. Crossover remains
diagnostic, not a replacement for the prior fixed-config gate.
No default enablement or release decision yet.


### Selected runtime qualification and fixed-configuration gate

Corrected public crossover 47553672560 passed all parity and smoke
checks and fresh off/off A/A (12 independent JVMs per phase and
dataset). Exact 96.143% median intervals:

| Dataset | Broad A/A | Menu A/A | Broad hash16 vs off | Menu hash16 vs off |
| --- | --- | --- | --- | --- |
| Built-in | [−1.985%, +1.168%] | [−1.042%, +0.378%] | −6.789% [−7.379%, −4.828%] | −70.935% [−71.510%, −70.205%] |
| Heavy | [−1.768%, +2.728%] | [−1.118%, +2.237%] | −22.021% [−22.879%, −20.785%] | −88.861% [−89.258%, −88.069%] |

Menu allocation −27.955% and −27.938%. Of 1536 scheduled
measured pairs, 32 failed host quality; all selected passed.
Artifacts 15949375260 and 15949101412. These are calibrated
real-transaction diagnostic effects, not independent-launch
release gates. Differences from earlier list16 crossover estimates
are not direct list/hash treatment comparisons.

Corrected diagnostic run 47553672638 completed 54 sustained
JVMs, 162 reload episodes (648 reload exposure windows), and 36
cold/heap JVMs. Counts off/list16/hash16: built-in 21/23/22,
heavy 17/18/16, dense 97/4/6; no allocation stalls. Dense median
exposure 23.940/11.996/11.995 seconds; counts compare equal work,
not equal elapsed time. Hash16 maximum steady pause 0.031 ms.
Hash16 vs off live heap initial/reloaded: built-in −0.641/+0.560
MiB, dense +0.198/+2.238 MiB; hash16 vs list16 −0.999/+2.953
and +0.824/+0.691 MiB respectively. Whole-server histograms,
not isolated cache memory or leak proof. Some cold/reload timing
windows remain unqualified; dense hash16 steady quality 1210/1440
and reload quality 36/72. Do not infer qualified cold latency.
Artifacts 15952553798, 15953816518, 15951717981, 15951411072,
15950344043. Superseded runs are not pooled.

Private compatibility 47553711140 passed off, list16 and hash16,
including all seven parity checks in each fresh server. No private
performance was performed; qualified worker/core topology remains
a blocker. Evidence retained privately.

New fixed-configuration release screen uses opt-in
adaptive-hashed at capacity sixteen without crossover or companion
timing. Predeclare 24 counterbalanced independent A/A pairs per
dataset, then 24 fresh A/B pairs only if the exact A/A interval
fits ±3%. Doubling the earlier 12-pair sample is a one-time
precision attempt, not assurance of passing; no optional stopping,
post-hoc pooling, weakened margins or repeated retries if the
method still cannot calibrate. Preserve the existing 72-craft
mixed trace, 30 warmup and 32 scheduled windows, first 16 passing,
separate worker affinity, quality and cgroup checks. The existing
treatment thresholds remain built-in upper bound +3% and heavy
upper bound −5%. Verify matching calibration/treatment manifests,
including explicit candidate mode/capacity and protocol. Private
performance requires manual qualified runner dispatch. No default
change or publishing action.


### December 7: revised warmed-performance gate

Independent-launch campaign 47610663970 completed 96 off/off JVMs,
but neither 24-pair A/A interval fit ±3%: built-in
+0.577% [−5.397%, +4.968%], heavy +1.629% [−3.843%, +3.638%].
Exact 93.61% coverage. No treatment. Do not repeat or pool it.

Decision approved in discussion: calibrated crossover is the primary
method for warmed crafting performance. Independent launches remain
appropriate for parity, startup, memory, natural GC and reloads.
The previous independent-launch timing criterion is superseded for
warmed performance, not declared passed. Private Recrafted parity is
required compatibility evidence; native performance is supplementary.

Fresh confirmation, not retrospective promotion: twelve independent
JVMs per phase per dataset, 30 warmup pairs, 32 measured pairs, first
eight passing of each AB/BA order. The broad transaction CPU interval
alone must fit ±3% for A/A; menu CPU cannot rescue failed broad
calibration. Treatment upper bound must be ≤+3% built-in and ≤−5%
heavy, with at least 90% achieved central interval coverage. As an
additional conservative order guard, both order-stratified median
effects must fit ±3% in A/A and their respective upper limits in A/B.
Report order-specific intervals and paired order differences; these
are diagnostics, not independent samples or proof of no carryover.
No pooling, optional stopping, or threshold tuning.

Untimed arm audits after warmup and measurement check that production
lookup state is unused, off arms have no optimized lookup, selected
hash storage exists and arm state identities remain stable. Frozen
arm configuration and empty-menu selection checks remain. A/A and
A/B manifests, datapack hashes, host quality and cgroup checks must
match/qualify. Shared JIT and GC state and benchmark-only routing
remain limitations; no claim of independent-launch speedup or total
server MSPT reduction. No automatic configuration changes or publishing.


#### Confirmation harness correction

Run 47885037340 passed CI, production-mode parity and short live
transactions, but both cells stopped when collecting the first A/A
JVM: the warmup audit was erroneously placed in the paired lookup
probe instead of the paired transaction function. The final audit
existed, but the initial audit did not. These are harness failures,
not calibration failures or treatment evidence. Artifacts
16090091799 and 16088688009. Restore the lookup probe to its prior
behavior, capture and retain both transaction audits, require
stable matching state in the smoke step before full measurement,
and exercise the actual two harness functions with stubbed RCON/CPU
boundaries in CI. The correction does not modify production code,
the experimental protocol or any numerical gate. Discard the
incomplete first attempts and rerun both cells from fresh JVMs.


### Confirmed warmed performance and default selection

Corrected confirmation 47906636631 and CI 47906636659 passed.
Artifacts 16101458943 (built-in), 16101639884 (heavy). All 48
independent JVMs completed, 768 selected pairs, eight of 1536
scheduled pairs rejected; isolation and cgroup gates passed.

| Dataset | A/A median [interval] | A/B broad median [interval] | Order medians AB / BA |
| --- | --- | --- | --- |
| Built-in | −0.532% [−2.620%, +0.805%] | −6.756% [−9.192%, −4.666%] | −6.559% / −6.172% |
| Heavy | +0.019% [−2.390%, +1.546%] | −22.606% [−23.571%, −21.550%] | −22.173% / −23.523% |

Exact central intervals achieved 96.143% coverage. Menu CPU
−71.734% / −91.579%, menu allocation −27.951% / −27.975%.
All predeclared broad and order median limits passed. No pooling
with the earlier campaign. These results satisfy the approved
warmed-performance gate, not independent-launch CPU precision,
cold latency or a server-wide MSPT claim. Native Recrafted
performance is not quantified; its parity has passed.

Promote only unconditional adaptive-hashed capacity 16 for new
configurations in alpha.3. Preserve explicit existing settings,
including off, without rewriting the file. Omitted lookup selects
the new mode; omitted cache size defaults to 16 for that mode and
one for legacy modes. Malformed/unreadable configuration falls
back to disabled settings before JVM overrides. Other switches
remain off. Do not change qualified cache or index algorithms:
benchmark routing is statically gated and companion-dependent,
counters disabled in ordinary use, alternate history arrays not
allocated. Keep research controls intact. Final packaged-JAR
validation and checksum-bearing publication are separate gates.
