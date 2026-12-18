# R-008: Cooking lookup and furnace execution

Status: attribution v2 and composition/input-change count diagnostics passed. A/A v1 and v2 both failed the exploratory 5% resolution screen; v2 also exposed severe within-JVM warmup drift. V3 passed stability/stationarity for six JVMs but lost pair 2 to worker affinity; its sole bounded recovery was rejected for stationarity. Intensity feasibility v1 failed a cumulative fuel-depletion fixture check; v2 corrects the fixture and retains the diagnostic schedule. The off/on treatment remains blocked. Both existing cooking cache switches remain independently opt-in. R-007 experimental work is closed. Follow the [experimental design policy](../experimental-design.md).

## Decision and previous evidence

The principal question is whether negative cooking lookup caching can
retain its demonstrated invalid-input advantage without meaningful
ordinary-workload cost, and whether it saves useful work with Lithium
present. Positive caching is a separate candidate: vanilla already
retains its most recent successful recipe key. Do not combine the two
or optimize fuel, cooking progress, output handling or block-entity
sleep without evidence. The prior +3% ordinary broad-CPU allowance
remains a historical release guard; a new focused endpoint does not
replace that guard.

[R-005](R-005-experiments.md#furnace-miss-cache) reports a 97-furnace
fueled-invalid pilot: stock 601.70 to 444.82 ms server-thread CPU per
160 ticks, about 26% savings; one instance per arm.
The later [R-006 furnace replication](R-006-decision.md#furnace-miss-cache-replication)
reports 72 fresh JVMs and 864 measured windows, every furnace verified
and every recorded host quality check passed. Six independent blocks
per recipe set/stack, off/off-repeat/misses (hits disabled), 96 loaded
furnaces, 405 sprint ticks. Heavy adds 5,000 barrier smelting recipes.

| Stack and recipe set | Invalid CPU median and exact 96.875% interval |
| --- | --- |
| Stock built-in | -31.5% [-49.5%, -6.1%] |
| Stock heavy | -96.5% [-97.8%, -96.1%] |
| Lithium built-in | +18.8% [-6.3%, +34.0%] |
| Lithium heavy | -8.2% [-18.2%, +9.1%] |

The stock invalid-input signal is already compelling. A repeat of that
matrix has little decision value. The ordinary follow-up used 36 JVMs
and 288 verified windows with no cache reuse; all treatment intervals
span zero and allow slowdown beyond +3%. The identical stock alternating
control was +14.4% [+5.9%, +28.3%]. This is a measurement limitation,
not proven ordinary overhead. The initial hit/miss/both pilot (120
windows) left positive caching unresolved; the reported isolated
700 vs 20 ns alternating-input prototype models a hint/cache path,
not the entire real furnace tick. Valid repeated vanilla hint was
about 14 ns in the same prototype report. The docs identify historical
raw directories under results/, not tracked evidence files in the
current repository. Those raw archives were not retrieved or revalidated
in this audit. Preserve the historical decisions and reported intervals.

## Production source audit

- [CookingCacheMixin](../../src/main/java/dev/fastrecipes/experiment/mixin/CookingCacheMixin.java):
  HEAD and RETURN of the unhinted RecipeManager.getRecipeFor overload
  guard and serve/record eligible outcomes. Vanilla hinted overloads
  are deliberately left intact. Exact RecipeManager, server level,
  server thread and nonempty SingleRecipeInput required. Eligibility
  is cached per recipe type after checking exact vanilla cooking
  classes and (with Fabric API) vanilla ingredients. Unsupported
  types keep original matching.
- [CookingLookupCache](../../src/main/java/dev/fastrecipes/experiment/CookingLookupCache.java):
  separate optional hit and miss identity maps, holder identity key,
  64 entries per outcome per type, clear-on-capacity. Null means no
  cache entry; Optional.empty is a cached miss. Manager-local lifetime.
  No block-entity cache or tick sleeping. HEAD checks eligibility
  even for valid unhinted requests when only misses are enabled;
  RETURN can immediately reject a positive outcome in misses-only
  mode. No claim that all valid smelting calls reach these hooks.
- [Vanilla path audit](R-002-vanilla-paths.md): CachedCheck retains
  the last successful key; nonempty input while lit or fueled can
  trigger matching. Need to distinguish hint attempts, successful
  hint bypasses, unhinted lookups and actual block-entity tick entries.
  [Comparative audit](R-003-comparative-audit.md) records Lithium
  sleeping/wakeup hooks; old replication did not count skipped calls.
  A sleeping furnace is not an executed miss. Do not extrapolate the
  stock benefit to Lithium or claim a specific sleep frequency.
- [Verification](../verification.md#compound-recipe-prototypes) reports
  stock positive/negative reuse, reload and custom Recrafted smelting
  fallback, blasting reuse with and without Lithium. The alpha XP
  fixture checks actual player result pickup and XP. These cover
  specified cases, not every registry or modern Lithium composition.

## Existing real-tick runner audit

[scripts/run-furnace-study.py](../../scripts/run-furnace-study.py)
already has a useful real-world fixture: 96 positions in one chunk,
place/remove functions, load two input items and two coal, sprint
405 ticks, and verify all outputs or unchanged invalid input/fuel.
Reuse the fixture rather than replacing real block entities with
synthetic calls. Its broad timing includes load functions, sprint
dispatch, ticks and completion observation; output verification is
after timing. All measured windows are included in its per-JVM median,
even if a quality flag fails. The reported historical campaigns passed
all recorded gates, but this collector is not the new gated protocol.
It uses separate fixed-configuration JVMs and retries certain failed
attempts; neither is silently carried into the next design. The
stock run installs the mod only (Fabric Loader, not Fabric API);
Lithium adds its jar. The current script's input-loading and fixture
checks are not proof of actual lookup counts, per-furnace activity,
or cache-hit frequency. End-of-window output verifies completed
smelts, not the exact active tick population. Alternation between
405-tick batches is not equivalent to alternating every lookup;
valid hints can dominate the rest of the batch. Neither the legacy
world profile nor its broad timer is a concentrated ordinary
lookup cost boundary.

## Next feasibility stage (design, not yet executed)

First inspect the exact pinned 26.3 server bytecode/source for
CachedCheck, both hinted overloads, AbstractFurnaceBlockEntity.serverTick
and the pinned Lithium furnace sleep/wakeup path. Verify that the
probe can count method entry and fallthrough without perturbing
ordering, manager state or sleep. Do not guess descriptors or count
all hinted calls as unhinted work. Reuse pinned build, real tick
sprint, 96-furnace fixture, isolated controller/worker/server-thread
placement, host gates and archived verifier from R-007 where applicable.
Use a companion-only count diagnostic, with uninstrumented timing
explicitly separate. No production cache changes at this stage.

Prioritize stock miss-cache off/on for functional feasibility and
the existing Lithium-off stack for residual work. A small diagnostic
cap of three JVMs (stock off, stock misses-only, Lithium off) is
proposed, not a treatment screen; no automatic expansion. Exact
schedule must be frozen after source/fixture inspection, before
launch. Use valid steady, fueled invalid, empty idle and lit
invalid-input cases (latter two need separately verified fixture
contracts); alternate valid input only as a distinct hint-miss
transition check if useful. Use true world ticks, never directly
invoke a sleeping block entity's serverTick as a substitute for
Lithium integration. Record scheduled population/ticks, actual
furnace tick entries, hinted checks, hint successes/fallthrough,
unhinted entries, cache serves and exact completion/fuel/progress
checks. Scope counts to fixture positions or a demonstrably isolated
world and measurement interval; if not possible, report that as a
feasibility blocker. Check count conservation where boundaries
actually match. Revalidate archive layout, completion markers, inputs,
loader identities and functional equivalence before scaling.

The decision after feasibility is where to concentrate timing:
ordinary hint path, unhinted valid fallback, or residual misses
with Lithium. Use an active furnace density rather than a larger
factorial of recipe packs and feature flags; distinguish actual
executed ticks/lookups from scheduled furnace-ticks, and report
both absolute CPU per unit and broad integration CPU. Estimate
affected-work share before allocating a 2–4 JVM A/A calibration;
use calibrated density rather than another broad 36/72-JVM campaign.
If Lithium leaves negligible residual work or positive caching
mostly duplicates hints, defer those candidates. If no stable
ordinary endpoint can resolve a practical cost, retain opt-in
status and advance rather than automatically rerun. No new
release promotion or automatic A/B qualification authorized.

## Open issues and stop conditions

- Confirm exact real-call instrumentation and compatibility against
  pinned versions before choosing an implementation; no new driver
  or measurements yet.
- Retrieve historical raw results if available without rerunning,
  otherwise use documented evidence with its provenance limits.
- Need real frequency and absolute overhead, not only large savings
  in contrived fueled invalid inputs; do not infer gameplay prevalence.
- Preserve recipe priority, tag/custom predicate fallback, reload
  invalidation, fuel/progress, output/XP and sleeping/waking semantics.
- Keep R-009 separate. No automatic expansion or default change.

## Pinned bytecode audit and frozen feasibility protocol

Downloaded previous build artifact 16580974477, checked archive SHA-256
8fae1d1db149add4b163f7be60f4e639acad1b0bb712bf51a9a929ef1e85f365,
internal SHA256SUMS and official bundled server SHA-256 d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64.
Disassembled the nested 26.3 server jar with javap. RecipeManager$1
CachedCheck.getRecipeFor calls the ResourceKey overload, which resolves
the hint and calls the RecipeHolder overload. The latter calls
Recipe.matches if holder nonnull, returns the matching holder, otherwise
invokes the unhinted three-argument method. Unhinted method calls
RecipeMap.getRecipesFor then Stream.findFirst. AbstractFurnaceBlockEntity
serverTick calls CachedCheck once when input nonempty and lit (remaining
after decrement) or fueled. setItem on changed input invokes
getTotalCookTime(ServerLevel, AbstractFurnaceBlockEntity), which also
calls CachedCheck. Thus input staging can prime the hint and the miss
cache; it must not be counted as tick work. A transition is a real
input change, not deliberately invalidating vanilla's hint.

Lithium source inspected at mc26.3-0.26.6, sleeping furnace mixin
blob 080903dceb0fb7684cbfb97302c9503a5578bc3f: RETURN of serverTick
starts sleeping if litTimeRemaining <=0 and cookingTimer==0 for vanilla
furnace/blast furnace/smoker with a level; loadAdditional and setItem
wake via stopSleeping. Pin released jar SHA-256
1105ac94bed633f32e5d79de00139dd2425dca322ba6da74550aceaa889695af
(same version as R-007). Source-to-artifact correspondence is not
independently established; actual runtime counts and loader logs
are required. No direct invocation of serverTick or forced wake
inside the counted interval.

Protocol r008-furnace-attribution-v1: three separate fresh JVMs,
stock off first, then stock misses-only and Lithium off conditional
on archived stock-off validation. Fabric Loader only in stock
to match earlier furnace experiments, no Fabric API; positive caching
off throughout. Five fixed 96-furnace, 405-tick windows per JVM:
empty settled, steady raw iron, unlit fueled bedrock, preheated
lit bedrock, and preheated transition to sand. Each cell starts
with newly placed furnaces, 20 idle ticks before setup; preheat
cells additionally run 20 valid ticks before real input mutation.
Input staging outside count scope. Real freeze/sprint and forced
loaded chunk with connected protected player; full before/after
state checks of every furnace, fuel, cooking progress, LIT property
and elapsed game time. Count only within serverTick at exact
fixture positions/level; distinct separate companion jar excluded
from production and future uninstrumented timing. HEAD/RETURN
scope; holder overload entry/return and unhinted invoke point,
RecipeMap entry and CookingLookupCache.get return. Successful hint
bypasses = hinted minus fallback; present outcomes separately.
Conservation fallback = map calls + cache-served hits/misses in
the observed configurations, fail if additional paths invalidate
that equality rather than misattribute them. Cache get nonnull
is served by the inspected production HEAD hook; no independent
count of recipe predicate evaluations. Report actual vs scheduled
ticks, per-position count extrema, not prevalence or CPU time.
All five cases must pass exact stock baseline contracts and archive
verification before two remaining configurations launch. Validate
pinned hashes, loader identity, world/player survival, unchanged
cgroup throttle counters, isolated affinity at boundaries and
quiet-core preflight. This is count-only, not a CPU qualification;
no timing-window quality or timing effects asserted. Budget 15
count windows, 583,200 scheduled furnace-ticks, plus bounded setup
sprints; no retries or automatic treatment. If observed invariants
differ, inspect before any expansion. Timing remains a separate
future decision. No production source or default changes.

## First preflight failure and bounded correction

Run 48915279709 at 38b194d: preparation and CI 48915279711 passed.
Stock-off measure job 150440956041 stopped at the first empty window:
"Unexpected elapsed game ticks". No other workloads or JVMs ran.
Raw artifact 16591055608, SHA-256
caddcb8e110afa962a2e16b9ceefe6b7f4d1ce834a0aecf96cf1b9c230c4b30d
downloaded and verified. Game time 99 -> 505, elapsed 406; all 96
furnaces executed 406 ticks (38976), no hinted or fallback lookups,
all state unchanged. Incomplete v1 evidence is not a passing baseline.

Re-inspected exact pinned bytecode: ServerTickRateManager.requestGameToSprint
sets remaining and scheduled counts, saves previous frozen state, and
sets frozen=false; TickRateManager.setFrozen only updates isFrozen.
MinecraftServer.runServer calls checkShouldSprintThisTick before
processPacketsAndTick -> tickServer -> TickRateManager.tick, which
updates runGameElements from isFrozen/step state. When runGameElements
is still false after unfreezing, checkShouldSprintThisTick returns false
without decrementing the sprint count, allowing one ordinary world
tick before the counted sprint. RCON executes on the server thread via
executeBlocking. finishTickSprint restores the prior frozen flag.
This explains a possible leading tick and is consistent with v1's
observations; v1 did not record scheduling decisions, so the exact
placement of its extra tick was not independently observed.

Version the corrected protocol r008-furnace-attribution-v2. Retain
405 requested sprint ticks and all existing workload/count/state
contracts. Companion records request time/count, every true sprint
decision (assert consecutive game time), first/last decision and
finish time, and checks frozen idle boundaries. Require one request
and finish, exactly 405 decisions, first decision at observation
start or start+1, last at first+404, finish/end at last+1, no ticks
before request or after finish, both independent elapsed clocks agree.
Use actual 405/406 elapsed ticks for the scheduled population,
stock tick equality, maximum executed ticks and lit-invalid burn
decrement. Never accept a blanket +/-1 difference. Tests exercise
both leading-tick possibilities, incomplete/multiple sprint,
unmatched clocks, trailing/extra leading ticks, stock tick loss,
conservation and fuel delta. The synthetic 406 test reproduces
the old empty counts with hypothetical v2 boundary metadata;
it is not a reconstruction of unavailable v1 scheduler observations.

Remove redundant explicit -Xms2G/-Xmx2G arguments; use existing
harness defaults (previous manifest -Xms1G/-Xmx4G followed by
-Xms2G/-Xmx2G). Thus effective heap settings change in this
count-only diagnostic; no timing comparison to v1, assert exactly
one min/max pair and retain actual args. No production changes.
Correct final summary upload filename to attribution.json.
Relaunch once under the same three-JVM cap (the one failed v1 JVM
remains in actual cost accounting). No expansion before full archived
stock baseline validation, no retries or performance campaign.


## Completed attribution v2

Run 48921111693, e45bc0d, all three JVMs, 15 cases, offline
verification and CI passed (3m13s). Exact report and artifact
digests: [evidence/r008-furnace-attribution-v2.json](evidence/r008-furnace-attribution-v2.json).
All cases independently recorded one leading world tick and 405
sprint decisions: 406 elapsed, 38,976 scheduled furnace-ticks each.
Actual total scheduled 584,640; original failed JVM separate.
No independent raw reanalysis in this review.

| Workload | Stock off ticks / map | Stock misses ticks / map | Lithium off ticks / map |
| --- | --- | --- | --- |
| Empty | 38976 / 0 | 38976 / 0 | 0 / 0 |
| Steady | 38976 / 0 | 38976 / 0 | 38976 / 0 |
| Invalid | 38976 / 38976 | 38976 / 0 | 96 / 96 |
| Lit invalid | 38976 / 38976 | 38976 / 0 | 38976 / 38976 |
| Transition | 38976 / 0 | 38976 / 0 | 38976 / 0 |

All six valid tick cases each performed 38,400 successful hints and
zero fallbacks (230,400 total). Setup outside scope can prime hints
and caches. Both invalid stock misses cases served 38,976 cached
misses, zero map searches, warmed result only. Lithium removes
405/406 (99.754%) of unlit invalid ticks/searches, all settled empty
ticks, no lit-invalid ticks/searches. This explains an absence of
repeated work in the tested unlit composition, not a timing result
or causal proof for every historical noisy comparison. No positive
cache opportunity in the measured valid tick cases. No prevalence,
whole-server CPU or release claims.

Next: bounded actual Lithium+misses composition verification, then
separate uninstrumented timing design for lit-invalid. Examine actual
input-change lookups before spending on positive caching. Preserve
v2 verifier and evidence; new scope/protocol. Keep both flags opt-in.

## Composition and mutation feasibility (frozen)

Pinned server setItem bytecode: slot 0 and NOT (nonempty new stack
with same item and components as old) calls getTotalCookTime, resets
cookingTimer and marks changed. Stack count is not part of the equality
test. getTotalCookTime constructs SingleRecipeInput, calls CachedCheck
and uses recipe duration or 200 on absent result. CachedCheck retains
last successful key when a lookup misses. Thus same-item count changes
need not cause lookup; distinct valid transitions may need fallback;
returning to last valid item after a miss may reuse its hint.

Protocol r008-furnace-composition-v1, 3 fresh JVMs maximum:
stock off first, stock misses-only and Lithium misses-only gated by
archive validation. All flags except misses disabled as before.
Stock off/misses repeated only as matched controls for new mutation
scope; historical v2 remains unchanged. One lit-invalid real tick
window per JVM, same 96 positions and 405 requested ticks; use v2
exact verified interval, burn, state and count invariants even with
Lithium (all ticks must execute and no output/progress). Enabled arms
must replace every fallback with warmed cached negative outcomes.
This is the first direct composition check on that workload.

Then four mutation cases on freshly placed settled, unlit, unfueled
real furnaces. Stage initial input outside scope, preserve attached
entities, execute eight alternating rounds of 96 actual input-slot
setItem calls. The companion command invokes the real block entity
method synchronously, not a simulated container or recipe lookup.
Count only during each call with exact fixture scope. Assert every
input mutation actually takes effect, frozen idle world and zero
world-time advancement, no sprint, exact before/after input and
untouched fuel/output/burn/progress/cook duration, all count
conservation. This excludes hopper, network, command dispatch and
world ticking; no timing inference. Expected per round:

| Case | Initial and subsequent inputs | Hinted calls | Fallback |
| --- | --- | ---: | ---: |
| Same-item | raw iron x2 -> x1 -> x2 | 0 | 0 |
| Distinct valid | sand -> cobblestone -> sand | 96 | 96 |
| Distinct invalid | bedrock -> barrier -> bedrock | 96 | 96 |
| Mixed | sand -> bedrock -> sand | 96 | 96 / 0 |

Positive caching disabled throughout. For valid fallback map searches
must equal 96; potential positive cache opportunity, not actual
benefit. Miss-enabled invalid transitions may have cold first
fallback (barrier not previously staged); report actual searches
and reuse rather than assume zero cold work. For mixed returns to sand,
the existing successful hint should be retained. Count diagnostic
validates scope only, not input-transfer prevalence. Preserve complete
per-round rows, state snapshots, count extrema, task audits and
summary; same pinned inputs/loader, world and cgroup checks. Separate
companion-only flag gates mutation command. Budget 3 lit-invalid
windows (116,640 nominal scheduled furnace-ticks plus verified leading
ticks), 96 mutation rounds (9,216 actual setItem calls), setup
excluded. No automatic retries, timing or production change.

## Frozen uninstrumented CPU A/A calibration

Run 49007498696 at e04ee61. The workflow first builds and pins one
production Fast Recipes JAR, one Lithium JAR and one official Minecraft
26.3/Fabric 0.20.1 server installation. It builds no furnace probe JAR
and rejects a production artifact containing probe classes.

The calibration uses the baseline configuration that will serve as the
control in a later treatment: Lithium present, furnace hits disabled,
furnace misses disabled, general lookup and batching disabled. There
are four independent same-runner pairs. Each pair starts two fresh
server JVMs sequentially on one GitHub runner, using the same build,
server installation, CPU core, worker affinity and fixture. Pair 0 is
the preflight; only a valid preflight releases pairs 1–3. No automatic
retries are allowed.

Each fresh JVM uses 96 real furnaces. They are preheated with raw iron
and two coal blocks; after the preheat sprint, one coal block remains
in each furnace. The input is then changed to bedrock outside the
timed window. A 405-tick lit-invalid warmup precedes one 4,050-tick
measured sprint. The fuel reserve is deliberately much larger than
warmup plus measurement. No furnace probe, counting companion, Java
timer or JFR recording is present in the timed server; CPU and wall
time come from the external Linux server-thread schedstat window.

Vanilla-command checks verify all 96 positions before and after the
measured sprint: lit furnace, bedrock x2 input, one coal block in the
fuel slot, empty output, zero cooking progress, default 200-tick cook
duration and positive remaining burn time. The actual game-time
difference is recorded and must be exactly 4,050 or 4,051 ticks; the
latter permits the single leading ordinary tick observed in the
count-only sprint attribution. CPU is normalized by actual elapsed
game ticks and by 96 times actual elapsed ticks. Host quality uses a 25% maximum server-thread runqueue-wait fraction;
quiet core, thread affinity, cgroup throttling, player survival and
world state are checked independently.

The summary reports each pair's second-versus-first CPU delta, the
median and maximum absolute pair delta, and the median baseline CPU
rate. The 5% value is an exploratory resolution target borrowed from
R-007M methodology, not a release threshold. This calibration does
not authorize a treatment. If the A/A spread is too large relative to
the effect we care about, increase measurement density or stop rather
than interpreting a noisy off/on comparison.

Only after reviewing all four pairs should a separate treatment be
designed. Lithium remains enabled in both treatment arms; only
furnace miss caching changes. No positive-cache experiment is mixed
into this timing campaign. Forced valid-input alternation remains a
separate mechanism/prevalence question. No production source or
release default changes from the A/A calibration.

## Completed composition and input-change attribution

Run 48948906386 at 716935f: preparation, three fresh JVMs,
preflight verification, two gated measurement jobs, summary and
CI all passed. Total workflow duration 3m33s. Exact validated report:
[evidence/r008-furnace-composition-v1.json](evidence/r008-furnace-composition-v1.json).
The three raw ZIP archives were downloaded, their SHA-256 values
matched GitHub's artifact digests, and their contents independently
inspected. All three used identical Fast Recipes, probe and Lithium
JAR hashes. Each had one lit-invalid window and 32 mutation rounds.
World before/after snapshots and cgroup counters were identical;
player remained at 20 health with zero respawns. The summary's
offline verifier returned valid=true, errors={}.

All three lit-invalid windows independently observed 405 sprint
decisions plus one leading ordinary tick (406 elapsed ticks),
and all 96 furnaces executed all 406 ticks (38,976 furnace-ticks).

| Configuration | General searches | Cached negative outcomes | Furnace-ticks |
| --- | ---: | ---: | ---: |
| Stock, misses off | 38,976 | 0 | 38,976 |
| Stock, misses on | 0 | 38,976 | 38,976 |
| Lithium, misses on | 0 | 38,976 | 38,976 |

Thus the negative cache composes with Lithium on the lit-invalid
path: it removes all measured RecipeMap searches without suppressing
furnace ticking. This is count/functional evidence, not a CPU result.

Each JVM performed 32 mutation rounds: eight per case, 96 real
attached block entities per round, 3,072 setItem calls per JVM and
9,216 across the campaign. Aggregate lookup outcomes:

| Mutation case | Stock searches | Stock miss-cache searches | Lithium miss-cache searches |
| --- | ---: | ---: | ---: |
| Same-item quantity changes | 0 | 0 | 0 |
| Distinct valid alternation | 768 | 768 | 768 |
| Distinct invalid alternation | 768 | 1 | 1 |
| Mixed valid/invalid | 384 | 0 | 0 |

The distinct-invalid cache arms performed one cold Barrier search
across 96 furnaces (95 cached misses), then no more searches. Bedrock
had already been warmed by the preceding lit-invalid window. In the
mixed case, 384 Bedrock lookups were served from the negative cache
and 384 returns to Sand reused vanilla's retained successful hint.
Stock without caches searched for Bedrock 384 times but also reused
the Sand hint. Distinct valid alternation caused 768 successful
general searches in all arms because positive caching was disabled.
Same-item quantity changes caused no recipe lookup in any arm.

The positive cache was not enabled; no positive-cache hits or CPU
benefits are claimed. Forced alternation demonstrates a mechanism
and upper-bound candidate, not real-world transition prevalence.
The mutation diagnostic excludes hopper/player transport and
world-tick costs. No timing measurements were made, no optimization
was promoted and release defaults remain unchanged.

## A/A calibration outcome

Run 49007498696 at e04ee61 completed successfully in 6m18s. Preparation,
the gated preflight, all three remaining pair jobs, offline verification,
summary and CI passed. The four raw pair archives and the summary archive
were downloaded independently; all five SHA-256 digests matched the
GitHub artifact records. All eight raw run records matched the summary.

All eight JVMs used identical Fast Recipes, Lithium and fixture hashes,
identical JVM arguments, Lithium enabled, both furnace cache switches
disabled, and no probe or counting companion. Every measured sprint
requested 4,050 ticks and recorded 4,051 actual elapsed ticks, or 388,896
furnace-ticks per JVM. All eight CPU windows passed their quality gates,
had zero cgroup throttling, and had server-thread runqueue-wait fractions
between 0.000016 and 0.000366. All 96 furnaces passed their pre/post state
checks; players remained at 20 health with zero respawns; server diagnostic
lists were empty.

| Pair | Second vs. first CPU/tick | Absolute difference |
| --- | ---: | ---: |
| 0 | -8.36% | 8.36% |
| 1 | +11.94% | 11.94% |
| 2 | -4.08% | 4.08% |
| 3 | -7.21% | 7.21% |

The median baseline was 523,999 ns per game tick (5,458 ns per
furnace-tick). Median absolute pair difference was 7.79%, above the
predeclared exploratory 5% resolution target; maximum absolute pair
difference was 11.94%. The signed median was -5.65%, with three pairs
faster on their second JVM and one slower. The A/A resolution screen
therefore failed. These baseline CPU rates are not a cache speedup
measurement.

The three post-preflight matrix jobs started concurrently. All four pair
manifests report the same OS hostname but distinct GitHub runner names.
Runqueue wait remained very low and cgroup throttling was zero, so this
does not establish that host contention caused the spread; however,
shared-host isolation is ambiguous. The common JVM arguments also contain
`-Dterrarasa.faultInjection=true`, while TerraRasa was not among the
loaded mods. This flag was constant across all eight runs, but its source
in shared LabConfig should be traced before another timing campaign.

**Decision:** do not launch the Lithium-plus-negative-cache off/on
treatment. The current calibration cannot reliably resolve a 5% effect.
Keep all production defaults unchanged.

Before another calibration, serialize pair jobs, record boot/machine
identity and CPU-frequency observations, and increase warmup and measured
window density (candidate: 4,050 warmup ticks and 40,500 measured ticks,
with a sufficient fuel reserve). Treat that as a separately versioned
calibration protocol; do not pool it with this A/A result.

## A/A calibration v2 protocol

Protocol: `r008-furnace-aa-v2`. This is a separately versioned
calibration; v1 evidence is not pooled with it. The four same-runner pairs
still use two fresh JVMs each, one pinned production Fast Recipes JAR,
Lithium enabled, both furnace caches disabled, and 96 real furnaces.
Pair 0 remains the gated preflight. Pairs 1–3 run sequentially
(`max-parallel: 1`); workflow-level concurrency also prevents overlapping
v2 campaigns.

The longer schedule is divided into four controlled segments. Each
segment has a 4,050-tick lit-invalid warmup followed by a 10,125-tick
measured sprint, for 40,500 requested measured ticks per JVM. A 20-tick
initial preheat starts the first coal block. Because vanilla does not
consume another fuel item while the input is invalid, the fixture does
not assume that a stack of fuel blocks can sustain one uninterrupted
lit-invalid window. Between measured segments, the harness restores
valid raw-iron smelting for 2,000 ticks, verifies that the next coal
block has ignited, clears the output, and restores the bedrock input.
Each segment then receives its own lit-invalid warmup and state check.
Three such recharges sustain all four measurement windows while keeping
the furnace in a verified lit-invalid state throughout every measured
window. Per-window CPU counters are retained and summed; the individual
windows, warmups, recharges and actual tick counts remain independently
auditable.

Each run records Linux boot ID, a hash of machine ID and DMI product UUID,
hostname, vendor/product, kernel, CPU model, cgroup namespace and cgroup
membership. The measured physical CPU's frequency is sampled before,
during (once per second), and after each timed window, using cpufreq
sysfs when available and per-CPU `/proc/cpuinfo` MHz as fallback. Raw
samples and min/median/max observations are retained; unavailable
telemetry invalidates a run rather than silently omitting the requested
measurement.

The v2 runtime audit traced the v1-observed
`-Dterrarasa.faultInjection=true` option to the pinned
`mc_testkit.ServerProcess.jvmOptions()` implementation, not
`LabConfig`. The source defines
`FAULT_INJECTION_PROPERTY = "terrarasa.faultInjection"` and appends
`-D{FAULT_INJECTION_PROPERTY}=true` unconditionally to every session.
The LabConfig audit separately records that `server_options()` returns
an empty JVM-argument list. Since TerraRasa is not loaded in this
experiment, the harness removes exactly this one option using an
R-008-only per-instance override of `ServerProcess.jvmOptions()`.
The original arguments, source digest and relevant source lines are
archived, and the launched process command line is checked to confirm
the option is absent. No shared mc-tooling or production source is
modified.

The first v2 single-window preflight (run 49011465886) was rejected:
the furnace exhausted its active coal block during the long invalid
window and became unlit. It produced no accepted CPU result. The
segmented fixture above replaces that invalid fuel assumption.

The same 5% median-absolute-pair-difference value remains an exploratory
resolution screen, not a treatment or release threshold. Only a valid,
sufficiently resolved A/A v2 result can authorize designing a separate
Lithium-plus-negative-cache off/on treatment. No production source or
release default changes as part of this calibration.

## A/A calibration v2 outcome

Workflow run 49013570929 at \`a8f89369d013e59c15c4fda0e8b9a573f031a4f3\`
completed successfully. CI passed; the gated preflight, all three
serialized matrix pairs, offline evidence verification and summary
passed. The calibration validator returned \`valid: true\` with no errors.
The four raw pair archives and summary archive were independently
downloaded: their SHA-256 digests matched the GitHub artifact records,
and all eight raw run records exactly matched the records in
\`calibration.json\`.

All eight JVMs used the same Fast Recipes and Lithium artifacts and
fixture, Lithium enabled, both furnace caches disabled, and no probe.
Each requested 40,500 measured ticks across four 10,125-tick windows
and recorded 40,504 actual measured ticks. All 96 furnaces passed the
lit-invalid checks after every warmup, measurement window and recharge.
All seven recharge transitions per JVM were verified; cgroup throttling
was zero, affinity checks passed, and the maximum server-thread
runqueue-wait fraction was 0.001462. The R-008-only ServerProcess
override removed the one unloaded-mod fault-injection default, and
the actual launched command lines confirmed it was absent.

| Pair | First CPU/tick | Second CPU/tick | Second vs. first |
| --- | ---: | ---: | ---: |
| 0 | 354,551 ns | 347,654 ns | -1.95% |
| 1 | 322,270 ns | 291,976 ns | -9.40% |
| 2 | 219,228 ns | 227,396 ns | +3.73% |
| 3 | 327,859 ns | 359,046 ns | +9.51% |

The median baseline was 325,064 ns per game tick (3,386 ns per
furnace-tick). Median absolute pair difference was 6.56%, above the
predeclared exploratory 5% resolution target; maximum absolute pair
difference was 9.51%. The calibration therefore does not authorize a
treatment.

### Within-JVM stationarity failure

A post-run inspection of the four individual measurement windows found
a larger problem than the aggregate A/A deltas. CPU/tick declined
substantially from the first to the last window in every fresh JVM:

| Pair / JVM | Window 1 | Window 2 | Window 3 | Window 4 | First-to-last change |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 / first | 509k | 352k | 278k | 279k | -45.1% |
| 0 / second | 523k | 342k | 263k | 262k | -49.9% |
| 1 / first | 424k | 319k | 285k | 261k | -38.4% |
| 1 / second | 428k | 288k | 228k | 224k | -47.6% |
| 2 / first | 345k | 214k | 159k | 159k | -53.9% |
| 2 / second | 335k | 216k | 192k | 167k | -50.2% |
| 3 / first | 481k | 322k | 260k | 248k | -48.4% |
| 3 / second | 529k | 363k | 277k | 266k | -49.7% |

The median relative range across the four windows was 81.12% per JVM.
This pattern is consistent with continued JVM/runtime warmup, JIT
compilation or lazy initialization; the exact cause is not yet proven.
It is not adequately explained by CPU frequency: pairs 1 and 3 had
nearly flat per-window frequency medians while their CPU/tick values
still fell sharply. The final two windows also failed to converge
consistently across runs.

The host-identity audit found four distinct Linux boot IDs and four
distinct DMI product-UUID hashes, but the same machine-id digest and
hostname across the four runner VMs. The common machine-id therefore
does not uniquely identify a VM in this hosted-runner image. Pair 2
ran on an Intel Xeon 6973P-C; pairs 0 and 3 used AMD EPYC 7763, and
pair 1 used AMD EPYC 9V74. Each pair's two JVMs shared its boot ID,
DMI UUID hash, CPU model and runner. The pairs were serialized, but
cross-pair baseline CPU rates should not be compared as if they came
from identical hardware.

**Decision:** A/A v2 is valid evidence but is not a valid steady-state
resolution calibration. Do not run the Lithium-plus-negative-cache
off/on treatment. Keep production defaults unchanged.

### A/A calibration v3 implementation and first attempt

Replace the fixed four-window warmup with a per-JVM stability gate.
Use the same lit-invalid workload and fuel-recharge mechanism, but
collect uninstrumented stability-probe windows before the primary
measurement:

- Each probe has a 4,050-tick lit-invalid warmup and a 10,125-tick
  CPU window, followed by the verified 2,000-tick fuel recharge.
- Require the last three consecutive probe CPU/tick rates to have a
  relative range of at most 3% (max minus min, divided by their median).
- Allow up to eight probes per JVM; abort the run if stability is not
  reached. Do not count probe CPU in the primary measurement.
- After stability, collect four primary 10,125-tick windows, each with
  its own 4,050-tick warmup and verified fuel state.
- Require the four primary windows to have a relative CPU/tick range
  no greater than 5%; otherwise reject the run as non-stationary.
- Preserve all probe windows, CPU-frequency samples, warmups, recharges,
  host identity and per-window scheduler evidence.

The 3% stability gate and 5% primary-window stationarity gate are
measurement-validity criteria, not treatment or release thresholds.
Only after a valid v3 A/A calibration also passes the existing 5%
median-absolute-pair-difference screen should an off/on treatment be
designed.


The v3 runner, offline verifier, unit-test fixture and versioned workflow
were added on 2026-12-12. The first workflow attempt (run
49016567900) stopped in the `prepare` job because the synthetic
`server_process_audit.source_matches` string in the Python test fixture
was incorrectly quoted. The workflow therefore skipped preflight and
all Minecraft jobs and produced no measurement artifacts. This is a
test-fixture syntax failure, not a result from the v3 calibration.

The fixture has been corrected. The offline verifier also now checks
the stability-probe windows' scheduler quality, CPU counters, CPU
frequency observations and affinity audits, rather than trusting only
the probe's aggregate `quality_pass` flag. The next workflow run will
exercise the complete test/preflight path; the treatment remains
blocked pending valid A/A evidence.


The corrected fixture exposed one further unit-test inconsistency in workflow
run 49017760307. The test appended the fault-injection option to the JVM
argument records but not to the simulated launched process command line.
The offline verifier correctly checks the latter independently, so the
test's expected rejection did not occur. The fixture now updates the
process command line as well; the verifier has not been weakened. This
attempt also stopped in `prepare`, before preflight or Minecraft
measurement, and produced no measurement artifacts.


### V3 partial outcome and one-pair recovery

Run [49017945172](https://github.com/Recrafted-MC/fast-recipes/actions/runs/49017945172)
at `14b628d1949bce43b1ca1f6c9d152e99f6596186` passed CI, preflight and
pairs 0, 1 and 3. Pair 2 stopped during its first JVM's second stability
probe: `IO-Worker-8` had affinity [3], outside worker CPUs [0,1].
One stability probe was archived, no primary measurement and no
completed JVM. The original summary correctly rejected the incomplete
four-pair campaign. The failure is an infrastructure isolation failure,
not a stationarity or treatment result. The specific thread creator is
not proven; inheritance of the pinned server thread's affinity is a
plausible mechanism.

The three successful pair ZIPs, failed pair ZIP and summary ZIP were
downloaded and their SHA-256 digests matched the original artifact
records. All six raw run records match the original summary exactly.
All six reached the 3% stability gate in five or six probes and
passed the 5% primary stationarity gate.

| Pair | First CPU ns/tick | Second CPU ns/tick | Signed A/A difference |
| --- | ---: | ---: | ---: |
| 0 | 248885 | 225937 | -9.2206% |
| 1 | 227089 | 227275 | +0.0819% |
| 3 | 139677 | 146831 | +5.1219% |

The three-pair provisional median absolute difference is 5.1219%.
It is not the frozen four-pair decision. Preserve all three successful
pairs without selection; never replace valid data to improve resolution.

The one authorized recovery uses the exact original build ZIP and
pinned tooling, not a new build. The recovery workflow first verifies
the original ZIP digests and revalidates the three completed pairs,
including raw affinity snapshots and cgroup counters. It then runs
only pair 2 on one runner, at most two fresh JVMs, using the original
workload, probe cap, window count, clock, gates and estimator. Delay
the server pin until the world/client/furnace initialization and initial
preheat are complete, then normalize non-server JVM worker affinity
only at untimed boundaries (initialization and before each probe or
primary window). Record pre-repair snapshots and every repair, and
retain the strict post-window audit: a worker appearing on the measured
CPU during a window causes rejection, not retroactive repair. Boundary
snapshots cannot prove absence of short-lived threads within a window.
The live Linux-thread regression test exercises inherited affinity.

This is an explicitly labeled infrastructure recovery of v3, not an
unmodified replay: initialization pin timing and untimed repairs differ,
but the measured workload and frozen acceptance criteria do not.
The recovery verifier requires original input/fixture hashes, unchanged
JVM arguments, distinct sessions and runner boot IDs, the same original
three pairs and exactly one new pair 2. No threshold changes, pooling
with v1/v2, or retry of valid inconclusive data. If the replacement
fails, stop and review. If the four-pair median exceeds 5%, stop the
calibration without automatic expansion. Even a passing screen only
supports a separate treatment design; no cache defaults change.
The original complete-campaign workflow is now manual-only, so this
harness repair cannot accidentally launch another four-pair campaign.

Source provenance: [r008-furnace-aa-v3-recovery-source.json](evidence/r008-furnace-aa-v3-recovery-source.json).

### V3 targeted recovery outcome (2026-12-14)

Run [49397242734](https://github.com/Recrafted-MC/fast-recipes/actions/runs/49397242734)
at `6db5b0c78bc94d038aad69da706b65a5ad475354` passed recovery regression
tests, frozen contracts, source artifact verification, shared installation
verification and host topology qualification. Measurement failed with
`Primary measurement windows are non-stationary: 5.144%`; the combined
verifier reported `source_valid: true` but no completed replacement
run-1.json. The original three pairs remain valid.

The [replacement archive](https://github.com/Recrafted-MC/fast-recipes/actions/runs/49397242734/artifacts/16813220326)
was independently downloaded and its SHA-256
`641ab28dbe1bdf6c7a53da5f39eca6a94a300b26ca07c27c9f0ff008fed962b0`
matched the GitHub artifact digest. Both measurement-progress records
contain four windows (40,504 actual ticks per JVM). Only run-0.json
exists as a completed run; the second record is diagnostic only.

| Replicate | Probes | Accepted probe range | Primary range | Primary CPU ns/tick |
| --- | ---: | ---: | ---: | ---: |
| 0 | 6 | 1.7215% | 1.3987% | 271866.20 |
| 1 (rejected) | 6 | 1.8916% | 5.1441% | 264741.68 (diagnostic only) |

Primary window CPU ns/game tick:

| Replicate | W1 | W2 | W3 | W4 |
| --- | ---: | ---: | ---: | ---: |
| 0 | 273772.06 | 270762.34 | 272960.98 | 269969.42 |
| 1 (rejected) | 263583.10 | 272983.81 | 259441.00 | 262958.82 |

The AMD EPYC 7763 recovery host recorded no affinity violations at any
of the 20 probe/primary window boundaries, no worker affinity repairs
across the 22 untimed normalization records, no cgroup throttling events,
and maximum runqueue-wait fraction 0.0007963. Every window verified all
96 furnaces and the required fuel-slot state. Primary frequency medians
in the rejected JVM were 3242806, 3244099.5, 3243577.5 and 3243848.5 kHz
(`proc_cpuinfo_mhz`); this limited telemetry does not establish the
cause of the fluctuation. Unlike v2, the rejected windows do not show a
large monotonic warmup decline. No affinity escape was observed, but
the original thread-creation mechanism remains unproven and boundary
audits do not establish continuous isolation.

**Decision:** Stop under the predeclared one-recovery policy. V3 remains
incomplete (three valid pairs), with the 5.1219% provisional median
absolute A/A difference unchanged. Do not pool the rejected run,
retry pair 2 again, relax stationarity after observing the result, or
authorize the treatment. No production defaults change. Review the
measurement design before a separately versioned calibration, including
workload intensity, per-window duration, fresh-JVM variation and
controlled-host feasibility. These are review candidates, not approved
new protocol parameters.

### Intensity and duration feasibility v1 (2026-12-14)

Protocol `r008-furnace-intensity-v1` is a separate diagnostic study,
not v4 calibration, not another v3 recovery and not a cache treatment.
Reuse the exact archived v3 production build and tooling, with Lithium
enabled, both furnace caches disabled, lookup and batching disabled,
and no companion probe. Revalidate the original v3 evidence before
running. One hosted runner/core executes eight fresh JVMs: first block
96, 384, 192, 768 furnaces; second block 768, 192, 384, 96. The reverse
order counterbalances linear order drift, not arbitrary time effects.
The 96 fixture is byte-identical to v3; larger populations stack
identical 96-furnace layers two blocks apart inside the same chunk
(x=2..13, z=2..9, y=200..214). Every furnace must be verified; no
extra forced chunks or recipes. Reuse delayed server pinning, untimed
worker normalization, strict boundary audits, quiet-core and host
quality checks, and the 3% three-consecutive-probe gate (max eight).

Each stable JVM requests eight primary windows of 10,125 ticks,
with the existing 4,050-tick warmup and verified 2,000-tick fuel
recharge between windows. This yields 81,000 requested primary ticks.
Do not extend a single lit-invalid sprint beyond its fuel budget.
Compute disjoint groups of 1/2/4 windows from raw CPU sums divided by
actual tick sums (8/4/2 group observations), and fixed prefixes of
1/2/4/8 windows for descriptive same-host fresh-JVM differences.
These are segmented effective durations, not continuous windows.
The 5% raw-window stationarity threshold is retained over all eight
windows; the larger window count makes that screen more stringent
than v3. A stationarity rejection retains diagnostic progress but
never becomes an accepted run. A stability rejection is also retained;
continue the fixed schedule without retry for these two gate outcomes.
Unexpected infrastructure/fixture failures stop the campaign.
Independent post-run verification checks raw timing/affinity evidence,
accepted-run contracts, session identity and identical input hashes.
Any incomplete schedule is reported rather than filled with retries.

Report accepted counts, per-window and grouped relative ranges,
measured CPU seconds, and signed same-population fresh-JVM differences
at the fixed prefixes only when both JVMs pass. Rejected windows remain
diagnostic only. Population scaling is total server-thread CPU, not
isolated furnace CPU; no slope or apparent repeatability establishes
a treatment effect. A single runner and two JVMs per density are
insufficient for a new 5% resolution qualification. The longer groups
share underlying windows and are not independent experiments. Decide
on any new calibration protocol only after reviewing these results.
Do not change production defaults or authorize the negative-cache
treatment.


### Intensity v1 fixture failure (2026-12-17)

Run [49417165151](https://github.com/Recrafted-MC/fast-recipes/actions/runs/49417165151)
at `20f9e572053dccb65e9c5635951cb8970ed0dca3` passed the source/build,
topology and static fixture checks, then failed in the first 96-furnace
JVM at the fifth primary window: all furnaces failed the lit-invalid
check, with sample NBT showing zero remaining burn ticks and one coal
block still in the unused fuel slot. Seven stability probes had
converged (last-three range 0.8799%); four primary windows completed
with rates 158217.70, 157738.99, 158636.07 and 156935.84 ns/game tick
(relative range 1.0762%, weighted rate 157882.15 ns/tick). These are
partial diagnostic observations only. Zero JVMs were accepted; no
other populations ran. The eleven completed windows passed CPU quality
and affinity boundary checks.

The measured cycle used 4,051 + 10,126 + 2,001 = 16,178 actual ticks,
178 more than one coal block's 16,000-tick burn. Replacing the fuel slot
did not reset the already-burning fuel; the next block ignited when the
previous burn expired during the valid-input recharge. Burn therefore
declined by approximately 178 ticks per completed cycle, explaining the
failure after seven probes and four primary windows. This was a fixture
design error, not evidence against longer measurement or a performance
effect. The verified evidence archive
[16820996231](https://github.com/Recrafted-MC/fast-recipes/actions/runs/49417165151/artifacts/16820996231)
has SHA-256 `879ddac64b74120a93895640525b92813542a7093d8bedfe510008f88b43d773`;
the summary archive
[16822005366](https://github.com/Recrafted-MC/fast-recipes/actions/runs/49417165151/artifacts/16822005366)
has SHA-256 `ced3587e152963ea676adbee5008101048a5c95c6ef99d405fe930071a414257`.

### Intensity and duration feasibility v2 (2026-12-17)

Use the same fixed eight-cell schedule, population geometry, pinned
build/tooling, warmup and primary durations, adaptive probe policy,
quality gates and analysis as v1, with a separately versioned fuel
fixture. Preserve v1 and v3 source unchanged. Outside all measured
windows, while ticks are frozen, set each existing furnace's
`lit_time_remaining` to zero, load valid raw iron and two coal blocks,
and verify the reset against every block entity. Sprint for 20 ticks
(allow the same one-tick elapsed tolerance as the original harness)
to ignite normally, then restore invalid bedrock input and clear output.
Before initial warmup and after every recharge independently require
all furnaces to be lit with the original invalid-input/empty-output
state, cooking progress zero, one spare coal block, 16,000 total burn
ticks and 15,970–16,000 remaining burn ticks. The worst-case warmup plus
primary window consumes 14,177 ticks, leaving at least 1,793 ticks
of verified margin. Retain the existing positive-burn checks after
warmup and primary windows. No fuel modifications enter the CPU
sampling interval.

Archive the reset/ready checkpoints and game ticks for every cycle;
independently verify their count, ordering, elapsed tick bounds and
fixture hashes. The 96-furnace *unmodified* base datapack must retain
its original v3 digest; the final corrected datapack deliberately
differs. Reconstruct all final fixture digests during offline validation.
Before the fixed campaign, run a distinct, unmeasured 96-furnace
fresh-JVM smoke on worker CPUs using the shared archived build:
16 full warmup/measurement-length cycles (eight possible probes plus
eight primary windows), 15 resets, with full fuel/state checks and
world/player restoration. Abort before any measured cell if this fails.
The smoke is fixture evidence, not a ninth timing observation. Retain
the same per-JVM quiet-core gate and full campaign host-quality gates.

Only the two predeclared performance-gate rejection types may continue
the schedule; infrastructure/fixture failures stop it. Do not retry
valid inconclusive data, mix v1/v3 measurements with v2, qualify a new
A/A calibration, authorize treatment, or change production defaults.
The shorter, deterministic recharge may affect untimed JVM history, so
the new data are descriptive within v2 rather than a paired comparison
with the original pilot.
