# Current state

Fast Recipes builds a standalone Minecraft 26.3 Fabric alpha JAR for
dedicated servers. Runtime switches default to off. The regular build
includes the optimization hooks and the Apache-2.0 license.

The benchmark source set contains a runnable isolated lookup fixture and a
prototype that filters crafting recipes by occupied slot count. It uses the
actual 26.3 built-in server data pack and five synthetic registry sizes.
The recorded run passed the isolated identity checks and validated 864 timing
samples. See [the baseline report](research/R-004-baseline.md).

Ten upstream checkouts and five published artifacts are pinned. The vanilla
audit confirmed existing furnace and Crafter caches and identified ordinary
crafting and remainder lookup as the first profiling targets. Subsequent reports cover dedicated-server timing, differential gameplay, and
Lithium compatibility. See [research status](research/README.md).

## Dedicated-server smoke result

The packaged JAR loaded on Fabric Loader 0.20.1. A headless client completed
the vanilla 26.3 protocol handshake, joined, and received a recipe award.
The server smelted cobblestone into stone, routed four planks from a powered
Crafter into a chest, and turned a cached Crafter miss into a hit after
datapack reload. These checks exercise the research scaffold and the vanilla
baseline. The full console is retained under
`run/smoke-install/sessions/fast-recipes-995bfec955db/console.log`.

## Experiment status

The initial occupied-slot, ingredient and combined modes passed the
server and reload smoke checks.
In the first dedicated pilot, it reduced server-thread CPU in the
10,000-recipe fixture. The built-in case is inconclusive. See the
[experiment report](research/R-005-experiments.md).

The selective-ingredient and combined modes pass the recipe-identity and
dedicated-server checks, including a tag-only reload. The combined mode's
Lithium smoke passed. An early Fabric API smoke verified the whole-lookup
fallback, which the Recrafted interoperability work narrowed to custom recipes.
The isolated benchmark found a benefit from combining the filters on
mixed slot counts. The dedicated comparison leaves the advantage over
the ordered loop unresolved for the four-slot heavy pack.
[Selective-ingredient results](research/R-005-experiments.md#selective-ingredient-prototype)


The experiment JAR also contains repeated-input caching and optional
shift-click grid-update batching. In the four-slot dedicated comparison,
batching dropped result-slot updates from 261 to 69 per 64 crafts. The
prototypes passed checks for remainders and persisted crafting statistics
in the player's grid. The CPU comparison is a pilot.
[Cache and batching results](research/R-005-experiments.md#repeated-input-cache-and-crafting-update-batches)

The experiment JAR also contains the bounded furnace miss cache and two
hash-tree lookup modes. The furnace reload test passed with and without
Lithium. The hash tree passed identity, overlap, and tag-reload checks.
Its dedicated comparison needs repetition. All remain opt-in.
[Latest experiments](research/R-005-experiments.md#furnace-miss-cache)

The opt-in `adaptive-cache` mode shares the repeated-input cache and
chooses between the occupied-slot ingredient index and a lazily built hash
tree. It passed priority and reload checks, a dedicated dense-miss pilot,
and a 3×3 composition with Lithium and batching.
[Adaptive experiment](research/R-005-experiments.md#adaptive-lookup-with-a-shared-cache)

The latest experiment supports Recrafted's custom recipe classes and Fabric
ingredients through ordered per-recipe fallback. It continues to optimize
ordinary crafting recipes on the same server. Dense adaptive tree setup is
spread across multiple lookups. [Implementation and compatibility checks](research/R-005-experiments.md#recrafted-interoperability)

## Release study

The 86-instance dedicated-server study completed. Adaptive lookup had
large savings on the dense-pivot screening fixture. The built-in paired
comparison leaves no-regression unestablished. Batching's update-count
reduction replicated, with inconclusive CPU results. All switches remain
opt-in. [Release-study decision](research/R-006-decision.md#release-study-decision)

The follow-up mixed crafting study measured lower median CPU for adaptive
lookup on both the built-in and same-slot heavy packs. Both paired
intervals still include a slowdown, so adaptive lookup remains opt-in.
[Mixed workload results](research/R-006-decision.md#mixed-crafting-and-recrafted-follow-up)

The next mixed crafting campaign used a +3% CPU allowance for built-in
recipes and a 5% minimum CPU gain on the heavy pack. Adaptive lookup had
lower median CPU on both packs. Both release decisions remain unresolved.
[Adaptive lookup release margins](research/R-006-decision.md#adaptive-lookup-release-margins)

Identical off controls remained too variable for the ±3% calibration
band. Increasing warmup to 30 windows reduced startup drift, with
between-server intervals still wider than ±5%.
[Longer crafting warmup](research/R-006-decision.md#longer-crafting-warmup)

A dedicated-server probe times the recipe manager directly and uses
`mc-lab` for the paired precision checks. Its identical-control intervals
still exceed both precision bands.
[Direct lookup calibration](research/R-006-decision.md#direct-lookup-calibration)

Adding three fixed-core A/A pairs raised the exact interval coverage to
96.875%, but the combined six-pair interval remains −7.5% to +25.0%, outside
the ±3% and ±5% calibration bands. Adaptive lookup remains opt-in while the
baseline variance is unresolved.
[Six-pair fixed-core follow-up](research/R-006-decision.md#six-pair-fixed-core-aa-follow-up)

A new same-server-thread A/A probe alternates arms every eight repeats and
balances start order. All 96 measured windows across six JVMs passed the
SMT-aware quality gates; the exact interval for the per-JVM median difference
was −0.83% to +0.65%. This calibrates the direct lookup probe, not full-server
crafting performance. The local adaptive-cache comparison had one valid exploratory JVM
and was not a release result. A replacement block had only six passing windows
out of 32 because CPU 0, the monitored SMT sibling, stayed busy. `mc-tooling`
now supports a sustained pre-start quiet gate; the next campaign requires ten
consecutive quiet seconds and retains 16 passing windows balanced across start
order. Its first attempt did time out after 601 seconds without starting a
server because the selected physical core still exceeded the pre-start limit.
[Interleaved lookup study](research/R-006-decision.md#smt-aware-interleaved-direct-lookup-study)

The hosted heavy-pack screening completed six A/A and six adaptive-cache
A/B JVMs. The A/A interval was −0.321% to +1.710%; the A/B median paired
lookup CPU change was −99.755% (−99.760% to −99.724%). All 384 scheduled
measured windows passed the recorded checks. This is direct warmed-trace
lookup evidence, not end-to-end release evidence; guest isolation and
non-root cgroup throttling remain limitations. Built-in screening is next.
[Hosted results](research/R-006-decision.md#github-actions-heavy-pack-paired-lookup-screening)

The experiment JAR also offers an optional larger crafting cache, smithing
and stonecutting indexes, and a successful furnace lookup cache.
Furnace hit and miss caching can run together on eligible cooking types.
The new switches remain opt-in and the default capacity of a selected
crafting cache is one. [Compound prototype results](research/R-005-experiments.md#compound-cache-and-station-prototypes)

The six-block furnace study replicated lower CPU for fueled invalid
inputs on Fabric with built-in and heavy recipes. A separate flat-world
campaign verified valid smelting on Fabric and Lithium. The CPU intervals
still allow a slowdown during ordinary smelting, so miss caching is opt-in.
[Furnace miss-cache replication](research/R-006-decision.md#furnace-miss-cache-replication)

Batching coalesces result recomputations on supported crafting recipe sets.
On Recrafted, it preserves the intermediate callbacks and coalesces
the result-slot packets per take. [Batching verification](verification.md#fabric-recipe-api-batching)


The built-in hosted direct lookup campaign passed the ±3% A/A screen
(−1.597% to +1.099%) and measured −92.474% paired adaptive-cache CPU
change (−92.593% to −91.402%) and 85.83% fewer allocated bytes on the
warmed trace. All required balanced windows and the additional runner
cgroup throttle qualification passed. The working-set matrix tests
alternating and distinct grids at several cache capacities. Adaptive
lookup and capacity changes remain opt-in pending release qualification.
[Built-in hosted screening](research/R-006-decision.md#github-actions-built-in-paired-lookup-screening)


The warmed working-set matrix established substantial lookup reductions
for both the combined index and adaptive-cache. The hosted mixed
transaction retry retained high host-quality pass rates but failed
A/A precision and both release margins. The cold transaction pilot
failed its wait criterion. Follow-up workflows now qualify amplified
transactions, measure menu clicks separately, repeat cold diagnostics
with separate workers and directly compare combined versus adaptive.
No production switch has been promoted.
[Qualification follow-up](research/R-006-decision.md#next-release-qualification-investigations)


Direct paired comparison favors adaptive capacity one on four of five
completed cells, but combined is faster on built-in alternating.
The amplified A/A gates remain unestablished. Menu CPU reductions
are strong diagnostic evidence, not release qualification. Targeted
follow-ups now isolate result-taking, directly compare cache capacity,
reproduce private correctness checks, and observe natural GC and
repeated reloads. Keep production switches opt-in.
[Targeted qualification](research/R-006-decision.md#targeted-december-qualification)


Capacity sixteen outperformed capacity one in all four paired
alternating/diverse comparisons. The staged transaction calibration
remains unresolved, while natural GC improves substantially on the
dense invalid-grid diagnostic. The next qualification uses actual
click traces, same-JVM real crafting crossover, 32/64-key traces and
capacity-specific heap/GC triplets. Capacity sixteen is a candidate,
not a default.


The 64-key overflow cell completed and confirms that the original
capacity-16 LRU regresses versus adaptive-1 and combined in cyclic
overflow. Explicit handler completion resolves the reproduced
private parity timing race. The same-JVM crossover smoke passes
after lazy arm-state initialization. A fixed-storage hash LRU
prototype and locality screen are underway; the ordinary configured
cache remains unchanged. The dense heap retry and private native
qualification are separate gated studies.


The same-JVM real crafting crossover now passes both CPU calibration
endpoints on both datasets; broad CPU reductions are 8.91% built-in
and 27.80% heavy for the existing adaptive-16 implementation.
Hash LRU reduces CPU and allocation versus list LRU across cyclic,
bursty and hot/cold traces. Direct hash-vs-combined/adaptive-one and
second-touch admission studies are underway. Private parity passes;
private runner topology blocks qualified performance. No defaults
change.


Interim second-touch evidence is unfavorable on fitting and bursty
traces, despite modest gains on cyclic and hot/cold traces.
Unconditional hashed LRU remains the lead. A research-only
probationary replacement alternative is in a short functional
pilot; full policy screening depends on the outstanding direct
comparisons. No configuration or default changes.


The direct hash16 studies completed: large benefits on fitting
traces, near parity with combined on overflow, and a residual
4–5% penalty versus adaptive1. The probationary pilot passed all
four traces; its higher overflow/hot-cold hit counts justify
calibrated screening. The new qualified and direct studies cover
mixed bursts and phase transitions as well as the previous traces.
Second-touch is retired from candidate selection.


Selected cache candidate: unconditional hash LRU at capacity 16.
Probationary replacement's 38–41% CPU regression on changing
working sets rules it out for general use. The new opt-in
`adaptive-hashed` mode is undergoing real-runtime qualification;
defaults are unchanged.


Selected hash16 runtime passed calibrated crossover on both
datasets (−6.79%/−22.02% whole-transaction CPU) and public/private
parity. GC/heap diagnostics completed without allocation stalls;
some cold/reload timings remain unqualified. Final public
fixed-configuration gate is a predeclared 24-pair A/A then
conditional A/B study. Private performance remains blocked
on runner topology. No promotion.


Independent-launch warmed CPU calibration failed again at 24 pairs.
Calibrated crossover is now the approved primary warmed-performance
gate; a fresh confirmation with arm isolation and order diagnostics
is underway. Independent-launch correctness, memory, GC and reload
evidence remains required. Defaults remain unchanged.


The first confirmatory crossover stopped on a missing warmup audit
in the harness, before statistical calibration. The audit was placed
in the wrong measurement function. Corrected harness and smoke audit
validation are being verified; no treatment evidence from the failed
run is used. Release gates and production defaults remain unchanged.
