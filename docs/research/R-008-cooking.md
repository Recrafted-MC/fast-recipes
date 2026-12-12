# R-008: Cooking lookup and furnace execution

Status: real-tick attribution diagnostic implemented; live feasibility pending. Both
existing cooking cache switches remain independently opt-in. R-007
experimental work is closed. Follow the [experimental design policy](../experimental-design.md).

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
