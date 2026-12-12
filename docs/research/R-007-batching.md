# R-007 Crafting batching qualification

## Scope and decision policy

Alpha.3's adaptive-hashed capacity 16 stays enabled in both arms.
Primary release gates use public stock Fabric and public Fabric API
fixtures; Lithium composition is relevant compatibility evidence.
Recrafted-specific testing is supplementary, not a release prerequisite.
Known correctness failures must still be investigated.

Batching has two materially distinct paths: coalesce intermediate
recomputations for supported vanilla recipe sets, or retain every
recomputation and coalesce result-slot packets for mixed sets.
Historical Recrafted 64-craft results: 260 to 68 result updates
(73.85% fewer); six-block CPU effect −1.3% [−26.1%, +38.0%].
Neither path has a qualified CPU non-regression result.

## First pilot

New companion-only switch requires the benchmark JVM flag and companion,
startup batching off, no active batch and an empty inventory menu.
Both lookup arms use separate warmed hash16 caches; selection and
status checks happen outside the measured windows. Stock treatment
must actually take the recomputation path, reduce real generic lookup
calls and result updates, and complete identical work. Off/off
controls must match counts. Initial/final lookup audits remain required.
Normal startup configuration and production defaults are unchanged.

Two public datasets (built-in, synthetic heavy); fixed-config parity
with batching off/on; four fresh crossover JVMs per dataset (off/off
and off/on, each with both initial orders), two warmup and four
measured pairs per JVM. Pilot is functional only, not statistical
qualification. Retain all rows, quality flags, audits and logs.

Next: public Fabric API custom-ingredient fixture for packet-only
path, including reload from recomputation to packet-only; extend
workload coverage to ordinary-only and remainder-heavy transactions
and 3x3 menus. Then predeclare calibrated full campaign: broad CPU
A/A within ±3%, ordinary and mixed broad CPU upper bound ≤+3%,
both order medians within limits, meaningful packet reduction
(proposed ≥50% on sustained four-slot shift-click), no requirement
of 5% CPU gain for a network-oriented feature. Report actual
result-slot updates, not total network bytes; measure bytes separately
if needed. Memory, reload and cold setup remain independent-launch
diagnostics. No default change without completed qualification.

## Subsequent milestones

R-008: cooking hit/miss factorial, ordinary non-regression, targeted
benefits, vanilla hint and Lithium composition, block-entity state
isolation. R-009: independent smithing and stonecutting release
decisions using shared station crossover methodology. Recrafted
native performance is not a blocker.

## Lookup mode retention

Do not reopen the completed general-purpose hash16 decision.
Direct calibrated results show genuine tradeoffs: cyclic64 hash16
vs adaptive1 +4.54% built-in / +5.19% heavy, but fitting diverse
−42.62% / −39.02%; vs combined cyclic64 +0.04% / −2.11%,
diverse −42.90% / −40.46%. Overflow allocation vs combined is
higher. Earlier fixed-tree/index controls explain architecture
choices, not evidence of universal domination. Most historical
modes have no demonstrated distinct production use case. Consider
a future public surface of off and adaptive-hashed, with combined
as a potential no-cache specialist and adaptive-cache as a temporary
legacy migration option. Keep controls for reproducibility without
requiring all of them to be supported user-facing configurations.
No removal or migration in this pilot. Focused follow-up only if a
concrete workload (cold/unique, churn, dense pivot, memory or
compatibility) motivates an alternative.

## Public packet-only pilot

Stock functional pilot passed on both datasets in run 47966678592, attempt 2.
The next standalone pilot uses the pinned public Fabric API 0.165.0+26.3
and an ordinary shapeless recipe containing four fabric:difference
ingredients (structure block accepted, command block excluded). No
Recrafted dependency. Production parity checks positive/negative inputs,
sustained 64-craft shift-click in 2x2 and 3x3 menus, 3x3 bottle remainders,
and transition from stock to packet-only after reload. The crossover
uses eight ordinary stock crafts and 64 custom-ingredient shift crafts;
both arms hash16, exact equal lookup invocation counts and lower packet
counts in treatment, with unchanged host and isolation checks. The short
pilot remains functional only; no new performance or default claim.

### Grid-swap diagnostic

The first public pilot (47992283431) passed the heavy job, including 64-craft
2x2/3x3 parity and the reload transition, but the other job timed out while
staging the inventory grid with batching enabled. Both jobs use identical
production parity recipe sets before dataset-specific crossover trials.
The failure lacks click and packet traces for that scope; its cause remains
unclassified. A separate diagnostic runs four fresh parity sessions per
batching setting, records actual menu click entry/return snapshots and
client slot/count/state chronology without adding per-swap fences or retries,
and retains all outcomes. This is diagnostic-only, not a release gate or
performance measurement; no production change or relaxed parity assertion.

### Client acknowledgement hardening

All eight traced sessions in 48000224287 passed, with 176/176 completed
fixture clicks and empty final menus. The original timeout was not reproduced.
The public Fabric parity and packet-only crossover now opt into exact
item-ID/count staging and grid acknowledgement, sourced from the pinned
vanilla registry report. Full-content packets update the preview separately
from individual result-slot packet counts. Unknown component payloads are
not guessed: the full-snapshot parser retains only the decoded prefix and
invalidates all unobserved slots. Other historical workloads retain their
legacy acknowledgement path until separately qualified. Regression tests
exercise unrelated updates, wrong item IDs, full snapshots and opaque tails.
Repeat the original public pilot with no per-swap trace. No production
code changes; the original failure remains unclassified.

### Functional evidence and expanded screen

The hardened public pilot 48005568609 passed all six fixed-config parity
sessions and eight crossover JVMs. All 32 measured pairs passed the host
quality screen; all eight initial/final isolation audits matched. Every
A/B row, including warmup, retained 343 lookup invocations and reduced
271 direct result-slot packets to 79 (70.85%) for 72 crafts. Both reload
checks passed. Stock pilot 47966678592 previously reduced 343 lookups to
151 and the same 271 direct result packets to 79. These are functional
results, not calibrated CPU estimates; the original timeout was not
reproduced or causally classified.

Expanded functional screen: built-in dataset, public Fabric API in both
registry conditions (stock recipes versus installed custom ingredient
fixture), three workload cells per condition. Ordinary: 16 oak-log
pickup crafts (18 clicks), no quick-move, identical lookup and direct
packet counts required. Remainders: eight honey-block quick-move crafts
with four bottle recoveries each (72 clicks); verify all 32 remainders.
Table9: 64 nine-slot iron-block crafts (10 clicks); same vanilla recipe
in both registry conditions, including packet-only fallback when any
custom ingredient is present. This exercises the real 3x3 grid, not
merely four slots of the table. Require identical craft/click counts,
stock lookup reduction for shift-click, equal lookup calls in packet-only,
reduced direct packets for shift-click, at least 50% for table9.
Ordinary deliberately does not require batching-path initialization.
The companion accepts empty inventory or crafting-table menus for arm
switches; no relaxation of empty carried stack/slot or lookup isolation.
Exact client inventory tracking enabled in all expanded cells. Two warmup
and four measured pairs in each of four fresh JVMs per cell (24 JVMs,
96 measured pairs total); both initial orders and A/A controls retained.
No heavy-dataset expansion or calibrated performance decision yet.

### Expanded baseline failure and fixture diagnostics

Run 48010104421 failed all six cells in the first batching-disabled A/A
session: ordinary returned 16 crafts and 34 lookups but 17/18 measured
clicks; remainder recovery queried an empty hotbar; table9 timed out
waiting for a preview during staging. No A/B result and no new CPU evidence.
Table9 now checks iron nuggets (one input), iron bars (six inputs) and
iron blocks (nine inputs) explicitly, including result identity. Remainder
recovery requires observed source/destination stacks before the authoritative
query and clear. Ordinary still requires 18 clicks and now observes the
actual 64-plank deposit, rather than relying on /clear alone. Do not classify
the ordinary discrepancy or remainder timeout as solved before real-server
verification. New tests execute real fixture functions against a small
stateful boundary model. Separate baseline-only trace workflow: six JVMs,
one per existing workload/registry cell, one warmup and one measured A/A
pair each, no treatment. Record outgoing clicks, entry/return snapshots and
final authoritative menu state even on failure. Trace costs are diagnostic
only. Existing 24-JVM workflow is not triggered by this commit; rerun only
after baseline validity is established. No production changes.

### Nine-slot baseline follow-up

Run 48012417977 passed both ordinary and both remainder baseline cells.
Across their 16 transactions, 720/720 menu clicks completed, 512 planks
and 64 honey blocks were produced, all 256 glass bottles were verified,
and final menus were empty. Ordinary retains 18 clicks and remainder
72 clicks per transaction. Both table9 failures have authoritative
snapshots after two completed swaps: the result is a heavy weighted
pressure plate, not empty. This is a fixture expectation error, not a
batching or synchronization failure. Stage in order 1,9,3,7,5,2,4,6,8
(opposite corners first) to avoid the known intermediate iron-only
recipes, checking the nugget, seven empty previews and iron block by
identity/count. Unit model now recognizes overlapping shapes instead of
only counting occupied slots; the pinned real server remains authoritative.
Only the two table9 baseline cells are repeated; the full uninstrumented
screen remains deferred until they pass. No production changes or weaker
gates. Traced baseline results are not performance qualification.

### Expanded crossover restart

The targeted nine-slot follow-up 48014681474 passed both registry cells
with the opposite-corner staging order: eight transactions, 512 iron
blocks, 80/80 completed clicks, empty final menus. Together with the
four passing cells in 48012417977, all six baseline fixtures have
passed traced validation (24 successful transactions, 800/800 clicks).
Restart the existing untraced 24-JVM, 96-measured-pair expanded screen
on the corrected fixtures. Keep both initial orders, hash16 arms,
quality checks, exact craft/click counts and isolation audits.
Remainder recovery exercises eight separate single-result quick-moves,
not a sustained 64-result operation. Batching scopes each ResultSlot
onTake and can coalesce the multiple ingredient/remainder callbacks
within one take, so retain the predeclared strict reduction checks
(no minimum percentage for remainders). Report its actual reductions
separately; the 50% direct-packet threshold applies only to table9 in
this screen. Ordinary counts must remain equal; packet-only lookup
counts must remain equal. Do not infer calibrated CPU qualification
from this functional pilot. No production or default changes.

### Expanded uninstrumented screen and calibration plan

Run 48095087969 passed 24/24 JVMs, 95/96 measured pairs (48/48 A/B),
24 stable isolation audits; one stock table9 A/A pair exceeded the SMT
limit. Per-transaction lookup and direct result-packet counts (off/on):
ordinary 34/34 and 18/18; remainder stock 144/88, packet-only 144/144,
packets 136/80; table9 stock 650/138, packet-only 650/650, packets 585/73.
Stock menu allocation medians: remainder -25.56%, table9 -47.55%.
Stock table9 menu CPU -43.48%, whole transaction +6.16%; ordinary
packet-only whole transaction +3.35%. Four of six short A/A cell medians
outside +/-3%. Functional gates passed; CPU non-regression not qualified.

Stage 1: aggregation pilot on built-in recipes, four workloads (ordinary,
mixed, remainders, table9) by two registry conditions. A/A hash16, batching
off. Compare one versus four complete transactions per window in fresh
JVMs, both initial orders per size, four JVMs per cell (32 total). Equal
16 warmup transactions per arm, eight scheduled measured pairs per JVM.
Use hardened inventory tracking even for stock mixed. No tracing; one
CPU/menu window per arm, preserve per-unit output/remainder checks,
exact aggregate craft/click counts and A/A lookup/packet equality,
unique per-unit markers, arm isolation, existing quality thresholds.
Report all rows and independent JVM/order summaries; require >=3 accepted
pairs per order per JVM to interpret a size. Compare order medians,
absolute paired effects and broad CPU/window duration; descriptive +/-3%
screen only (two independent JVMs per size cannot qualify a CI). Prefer
the smallest stable size per workload if both registry conditions agree;
if neither qualifies, adjust warmup/window length or investigate order
bias before confirmation. No post-hoc exclusion of valid slow samples.

Stage 2: predeclare independent confirmatory A/A and A/B with selected
window lengths, equal warmup exposure, matched registry/dataset/fixture
and artifact hashes, balanced initial order, fixed selection of first
quality-passing pairs per order, independent JVM block medians and >=90%
paired intervals using mc-lab. Start from R-006's 12 JVMs per phase,
32 scheduled / 16 selected pairs (8 per order); size and resource plan
must be fixed before launching treatment. Include built-in and synthetic
heavy mixed and ordinary, plus remainder and table9 coverage. Require A/A
interval entirely inside +/-3% and both order medians within +/-3%;
A/B upper endpoint <=+3% and both order medians <=+3% for broad server
thread CPU, no required CPU gain for packet-only. Retain functional
operation/packet gates and report menu CPU, allocation and full snapshots.
If a cell fails calibration, do not interpret its treatment as qualified;
if a valid treatment fails, investigate rather than weakening the gate.

Stage 3: pin compatible Lithium version and SHA, exercise production
hash16 batching off/on, ordinary, remainders, sustained four/nine-slot,
custom ingredient and reload cases; verify actual path/operation counts
and incremental CPU non-regression against Lithium + hash16 baseline.
Any changed execution path requires explicit classification and a matched
A/A calibration. Recrafted supplementary only. No release promotion
without reviewed evidence, startup configuration/default migration and
artifact checks; decide stock and packet-only support independently if
needed. No automatic default change.

### Ordinary-cell interim decomposition (no new campaign)

While 48101928563 is still running, both ordinary cells completed with
64/64 accepted measured pairs. Neither window size passed the descriptive
+/-3% screen in either registry. Median absolute broad A/A effects fell
from 14.27% to 8.44% (stock) and 12.65% to 10.53% (packet-only).
Offline analysis of archives 16186946819 and 16187321436, using accepted
pairs and medians of independent JVM medians, gives broad CPU per
transaction (early warmup / late warmup / measured, ms): stock size 1
134.54 / 65.89 / 53.09; stock size 4 134.67 / 61.03 / 48.73;
packet-only size 1 101.63 / 55.16 / 49.54; packet-only size 4
89.05 / 38.24 / 33.25. Both broad and menu CPU continue declining;
this is evidence of incomplete stabilization, not proof of JIT causation.
Median measured menu share is only 3.29-4.70% of broad CPU (pooled
accepted arm observations within each cell/size). The residual broad
minus menu CPU is approximate because the timing boundaries differ.
Added offline decomposition to the summary script, with warmup phase
medians, broad/menu/residual/wall/allocation paired effects, and explicit
handling of invalid denominators. No changes to the running workflow or
its screening decision. Reanalyze all retained archives after completion.

Follow-up candidates (not yet a selected protocol): 64 warmup transactions
per arm and eight/sixteen transactions per measurement window for ordinary;
inspect later warmup/measurement drift and order effects. If longer warmup
and aggregation are insufficient, isolate measured result-taking work or
instrument packet handling separately, keeping whole-transaction CPU as
primary non-regression endpoint. Do not select or launch the next matrix
until the remaining mixed, remainder and table9 evidence is reviewed.

### Completed calibration pilot I and pilot II protocol

Run 48101928563 completed all eight cells (32 JVMs, 253/256 accepted
measured pairs, stable arm audits). Archived summaries: preliminary
+/-3% screen passed 7/16 cell/size combinations; only mixed size 4
passed both registry conditions. Median absolute broad A/A differences
for size 1 / size 4 (%): ordinary stock 14.27/8.44, packet-only
12.65/10.53; mixed stock 3.30/2.17, packet-only 3.34/2.90;
remainders stock 2.80/2.83, packet-only 6.40/7.67; table9 stock
7.69/4.69, packet-only 4.40/2.78. Four-transaction late-warmup to
measurement broad CPU per transaction declined in every cell, by
approximately 7-32%; this is not proof of JIT causation. Remainders
already have long windows and larger aggregation did not improve
absolute dispersion. No confirmatory qualification.

Pilot II (separate workflow, preserve pilot I reproducibility): all
cells on built-in recipes, both registry conditions, two independent
JVMs per chosen size with balanced initial order. Ordinary/table9
sizes 8 and 16; mixed size 4; remainders sizes 1 and 4. 64 warmup
transactions per arm (warmup pairs = 64 / window size); eight measured
pairs per JVM, 28 JVMs and 224 measured pairs total. A/A hash16 only,
no tracing, same fixture/host/arm/correctness gates and descriptive
+/-3% screen. Retain all raw observations. Report four consecutive
16-transaction warmup groups, early/late measurement halves, accepted
counts and per-arm normalized broad/menu CPU, with signed changes
between final two warmup quarters, final warmup to first measurement
half, and measurement halves. Missing qualified groups remain undefined;
no adaptive stopping or exclusion based on measured CPU. At size 16
a quarter contains only one pair, so interpret drift diagnostically,
not as a statistical stationarity test. Compare pilot I and II as
separate campaigns, not a randomized causal estimate of warmup effects.
No changes to production or confirmatory release thresholds. Select
window size only after review; additional calibration if necessary.

### Completed pilot II and targeted nine-slot warmup follow-up

Run 48124304256 completed 28 JVMs in eight cells, 222/224 accepted
measured pairs. Ten of fourteen window/registry combinations passed
screening, seven of eight registry/workload cells. Common candidate
window sizes (transactions per arm): ordinary 16, mixed 4, remainders 1;
packet-only table9 8. These are exploratory choices, not confirmatory
A/A qualification. Preserve them for the next protocol; do not repeat
those pilot cells. Confirmatory A/A must use independent JVMs and include
heavy dataset cells before interpreting treatment. The selected final
warmup exposure and full confirmatory resource plan remain open.

Stock table9 alone failed both settings: size 8 broad A/A median +2.52%,
order medians +3.77% / +1.32%, median absolute paired difference 4.31%;
size 16 +3.35%, order medians -0.06% / +7.57%, absolute difference 6.21%.
Packet-only table9 passed both sizes. All 64 table9 measured pairs passed
host checks. Broad CPU continues drifting even with 64 warmup transactions.
Larger windows are not an established solution. Do not weaken +/-3%.

Targeted pilot III: built-in stock table9 only, fixed eight transactions
per arm window, 64 versus 128 warmup transactions per arm (8 vs 16
warmup pairs), eight measured pairs per JVM. Four runner blocks with two
fresh JVMs on each runner, one per setting; counterbalance setting order
and initial arm order across the four blocks. Eight JVMs, 64 scheduled
measured pairs; same exact fixture, hash16 A/A, quality/cgroup/audit gates,
no tracing or treatment. Aggregate four JVM medians per warmup setting,
require >=3 accepted pairs per order per JVM and unchanged descriptive
+/-3% median/order screen. Report matched-runner absolute-difference
contrasts and existing per-arm warmup-quarter / measurement-half CPU,
menu/residual/alloc/wall diagnostics. Cache isolation is checked, but no
new cache hit/JIT counters are added, so these are not causal profiles.
Neither the four-host pilot nor its within-host contrast is a confirmatory
CI; no adaptive stopping or sample exclusion. Use only to select the
next protocol or motivate narrower diagnosis if neither setting passes.
No production changes, defaults or release gate changes.

### Pilot III outcome and frozen confirmatory protocol

Run 48143541601 completed eight fresh JVMs across four matched runner
blocks, 62/64 accepted measured pairs. Both settings passed the exploratory
screen: 64 warmup broad median -0.64%, order medians -0.33/-0.41%,
median absolute difference 3.11%; 128 warmup +1.77%, +1.42/+0.60%,
absolute difference 2.06%. Three of four matched blocks improved absolute
dispersion with longer warmup. One runner still had substantial common CPU
drift. Exploratory calibration complete, no statistical qualification.

Freeze confirmatory v1 before observing treatment: built-in all four
workloads x both registry conditions (8 cells); same-slots heavy ordinary
and mixed x both conditions (4 cells). Window size / warmup transactions
per arm: ordinary 16/128, mixed 4/128, remainders 1/64, table9 8/128.
Longer ordinary/mixed warmup is a conservative untested choice; the
confirmatory A/A must qualify the exact protocol and dataset. One fresh
JVM per independent hosted runner job, 12 jobs per cell per phase, six
initial orders each, 32 scheduled pairs per JVM; select first eight
quality-passing pairs per order, independently of CPU effects. No
adaptive stopping; incomplete or invalid cell is not qualified.

144 A/A JVMs and at most 144 conditional A/B JVMs; 4608 scheduled pairs
per full phase, 2304 selected. Separate A/A and A/B runner jobs, identical
shared built mod/probe JARs, pinned Fabric API and mc-tooling, verify
input/fixture fingerprints, raw evidence and stable separate lookup arms.
A/A cells with all required evidence and interval inside +/-3% plus both
order medians inside +/-3% authorize A/B for that cell only; no treatment
for failed/incomplete calibration. A/B upper endpoint and both order
medians <=+3%. Exact two-sided median order-statistic CI over 12
independent JVM medians (third to tenth order statistic; 96.1426% achieved
coverage, at least 90%; cellwise not simultaneous). Independently
implemented sign-test calculation with regression tests, same inferential
principle as R-006. Retain menu CPU, allocation, wall and lookup/result/
full-content packet counts, including undefined ratio at zero baseline.
Require every warmup/measured transaction correctness check, host quality
for selected observations, no throttling, exact counts and arm isolation.
Ordinary counts equal, packet-only lookup equal, stock batching lookup
reduced, direct result packets reduced for nonordinary and >=50% for
mixed/table9. Final job revalidates raw evidence, requires identical
inputs and a matching AA gate digest, reports per-cell decision. Failed
jobs retain artifacts; reruns replace their logical block artifact and
must match the current calibration evidence; no silent pooling across
changed plans. No default or release promotion. Lithium and separate
production parity/heap/reload/cold checks remain subsequent gates.

### Confirmatory v1 invalidated; isolated-world v2 preflight

Run 48151786075 ended with 114/144 successful A/A runner jobs, 30 failed;
A/B skipped. Decision archive 16226457566: five incomplete cells (four
ordinary and vanilla packet-only remainders), seven invalid cells due to
mixed input fingerprints. No calibration passed, no performance claim.
Nine reviewed ordinary failures explicitly recorded dead players (zombie,
stray, creeper) at late measured pairs. Longer fixtures exposed a world
isolation defect. Do not reuse any v1 measurements as v2 qualification.
Two archived successful mixed-stock runners (16213038748, 16212859111)
had identical mod/probe, server, API, reports, harness, Java/Python and
tooling inputs, but differing locally generated Fabric launcher SHA256s.
Do not relax fingerprints: build and archive one complete server
installation, reports and Fabric API with the shared mod/probe build;
pin the already observed Fabric installer hash. Every runner verifies
shared artifact SHA256s, extracts the installation, rewrites only the
absolute launcher properties path and retains actual input hashes.

Protocol v2 opts in to verified peaceful difficulty, disabled spawn_mobs,
spawn_phantoms, advance_time and advance_weather, noon and clear weather,
with infinite Resistance V for the survival-mode benchmark player. This
changes the environment for all arms; old exploratory and confirmatory
artifacts cannot qualify the new protocol. Check actual rules/difficulty/
clock before and after, record health 20 and zero respawns before/after
each arm, assert survival after each completed transaction (no extra
server command in the measured CPU window). Keep the exact craft/click/
lookup/packet, host, selection, artifact and statistical gates unchanged.

Before the full matrix, run seven fresh full-duration A/A validation JVMs:
all four ordinary dataset/registry cells, built-in packet-only remainders,
built-in stock table9, and heavy packet-only mixed. Require all runs to
complete and pass raw evidence/selection validation, identical shared
input fingerprint, and world/survival evidence. These are infrastructure
checks, not confidence intervals; exclude their samples from qualification.
Only upon successful preflight does the new 144-JVM A/A phase start;
existing per-cell A/A gates then govern A/B. Keep old run artifacts for
diagnosis, no reuse or pooling. No production changes or promotion.

### Confirmatory v2 offline capability-field correction

Source run 48187168990 (commit 559bdfd) passed all 144 A/A JVMs;
11/12 cells calibrated. Built-in ordinary packet-only missed the upper
bound (+3.4814%, limit +3%), so no A/B is authorized there. A/B remains
in progress when this correction is prepared. Stock mixed/remainder
jobs failed at the offline check after successful measurement, not at
crafting. CraftingUpdateBatch.benchmarkBatchingStatus reports the cached
batchRecomputations registry capability, not executed recomputation
activity. It remains true after a stock candidate first initializes it,
even with batching false. Archives 16241432894 and 16244041576 show the
first baseline false, enabled candidate true, subsequent baseline true
with unchanged expected stock lookup/packet count reductions. Ordinary
and packet-only examples 16241932103 and 16243161168 remain false.

Correct the row validator and require the chronological capability
history from a fresh JVM (false until first enabled stock nonordinary
arm, true thereafter). Preserve independent batching enablement,
operation counts, host/quality, world/arm isolation, input fingerprints,
selection, intervals and decision thresholds. No measurement/production
changes. Original A/A report must match exactly on reanalysis, preserving
all treatment authorization digests. The offline recovery workflow is
pinned to source run and commit, original attempt only; require failed
job at measurement step, original exact validator traceback, gate and
session identity, source artifact upload ID and all raw evidence. Generate
completion markers only in local recovery evidence copies, record job,
artifact and log hashes and keep the source archives unchanged. Never
recover different failure causes or incomplete evidence. Push launches
an interim snapshot; source workflow completion triggers final recovery.
Interim reports are provisional, and no release promotion occurs.
No resampling of calibrated cells or pooling with a different protocol.

The initial recovery execution 48219123453 passed regression tests but
hit GitHub's secondary rate limit in parallel artifact downloading before
any evidence analysis. Replace concurrent cross-run downloads with a
fixed source inventory, serial archive downloads (one-second pacing),
SHA256 artifact digest checks when provided, bounded transient retry
backoff, and serial source log requests. Capture source completion status
before the downloads so a mid-run snapshot cannot claim finality. The
original run and evidence remain unchanged.

### Connector provenance fallback for original failed treatment jobs

Recovery run 48219276326 downloaded 206/206 artifacts, reproduced the
original A/A report exactly, and reached the log provenance check for
all 25 then-present failed jobs. Native job-log API requests failed;
no recovered markers were authorized. Three A/B cells passed in that
snapshot (ordinary stock, mixed packet-only, remainder packet-only).

Retrieve original decoded GitHub Actions logs through the authenticated
GitHub connector in bounded batches. All 36 currently failed treatment
jobs (12 each of built-in mixed stock, remainders stock and table9 stock)
have exactly the known validator exception and original artifact upload
IDs. The six evidence files in docs/research/evidence/r007-v2-*-logs-*.json
retain the original timestamped lines, source run/head/attempt, job,
cell/block, gate, artifact ID, session, source URL and observed original
error count. These are excerpts, not copies of entire job logs. The
recovery report hashes each excerpt and its source bundle separately;
it never represents the excerpt hash as a full-log hash. Original API
retrieval remains the first choice; connector fallback is permitted
only if that API fails and the original job/artifact metadata, gate,
session and exact failure predicates all match the preserved record.
Regression tests check all 36 records and reject mismatched identities.
No source artifacts or job outcomes are changed. Future failures without
matching log provenance are not recovered automatically if native log
retrieval fails. No measurement or statistical threshold changes.

### Completed source run: final heavy-stock provenance

Source run 48187168990 finished: 144/144 A/A jobs succeeded, 132/132
A/B jobs finished (84 originally successful, 48 rejected at the original
offline assertion). Final recovery snapshot 48227216738 downloaded all
277 original artifacts and recovered the original 36 stock jobs; all 12
heavy mixed-stock jobs reached the same missing connector-provenance check.
Preserve their original timestamped log excerpts in the two additional
same-slots-mixed-stock bundles, with identical source identity requirements.
All 48 records now have exact matching failure provenance. The regression
test requires the complete four-cell, twelve-block set. Re-run the offline
recovery on the completed source; no Minecraft reruns or threshold changes.

Completed cell results before this last recovery: eight A/B gates passed,
two packet-only A/B gates missed (built-in table9 upper +3.7798%; heavy
ordinary upper +3.6053%, candidate-first median +3.5743%), one ordinary
packet-only A/A gate missed (+3.4814% upper), and heavy mixed stock awaits
provenance recovery. Investigate packet-only costs independently of the
stock path; do not pool post-hoc samples into the fixed confirmatory study.

### Packet-only overhead diagnosis (offline, frozen v2 source)

The completed-source recovery snapshot 48227216738 (artifact 16248751138)
shows nine-slot packet-only menu CPU +7.839% (interval +6.836 to +11.302),
positive in all twelve JVMs; A/A menu CPU +0.115%. Mixed packet-only menu
CPU +3.346% (built-in) and +3.794% (heavy); remainders +2.365%. Heavy
ordinary packet-only has broad CPU +1.949% but menu CPU -0.023% (interval
-0.723 to +7.660); its order medians +0.586/+3.574%. Built-in ordinary
packet-only A/A misses equivalence before treatment. Do not conflate
active scope overhead with an ordinary broad-window/order effect.

Source audit: CraftingMenuBatchMixin redirects quickMoveStack Slot.onTake
and injects slotsChanged. CraftingPreviewMixin redirects the result send
in slotChangedCraftingGrid. CraftingUpdateBatch.take creates one active
scope per supported result onTake, not per whole shift-click; defer does
an enabled check and a ThreadLocal lookup even for a packet-only scope;
sendPreview performs enabled/active/menu/connection/type checks and
buffers the already-created packet. Ordinary PICKUP does not enter the
quickMoveStack scope. Inactive hooks can still check ACTIVE when enabled.
These are candidate overhead locations, not causal measurements. Do not
substitute a global cached registry capability for a scope snapshot:
reentrant/fallback behavior and thread confinement must remain correct.

Add a strictly offline seven-group diagnostic (84 existing JVMs): built-in
ordinary packet-only A/A, heavy ordinary packet-only A/A and A/B, heavy
ordinary stock A/A and A/B control, built-in table9 packet-only A/A and
A/B. Revalidate raw archives and original completion markers; require
exact A/A results and original A/B calibration digests and fixture/input
identity. Use unchanged 16 selected balanced pairs per JVM. Decompose
each pair's broad CPU delta into menu delta and approximate non-menu
residual, both divided by that pair's baseline broad CPU (percentage
points); report absolute microseconds per transaction/click, order
contrasts, wall time, full snapshots, direct packets and lookups. Report
all accepted early/late halves by order separately as diagnostics only.
Different CPU clocks imply residual is approximate. Median contributions
need not sum to the median broad change; identity holds per pair.

The diagnostic is not a new qualification test. If the active menu cost
persists after decomposition, isolate scope entry/exit, defer and preview
hook invocation costs in a companion-only counting/profile run, then test
a minimal scope-safe alternative against the existing implementation.
For ordinary, characterize order and residual effects before attributing
cost to inactive hooks. Use a separately frozen targeted A/A and A/B
protocol for any changed implementation; no post-hoc pooling, default
change or release promotion. Lithium composition remains downstream.

### Final v2 recovery and hook attribution experiment

Recovery 48231382244: 48/48 recovered, no unrecovered failures; final
non-provisional decision. Heavy mixed stock CPU -1.9444%, interval
[-2.7186,+0.1951], order medians -2.6457/-0.8439; 376/384 accepted.
Stock 6/6 CPU cells qualified, packet-only 3/6; no release promotion.
Offline diagnostic 48231884222: all 84 archived JVMs analyzed. Heavy
ordinary packet-only broad +1.949%, menu -0.023%, paired median menu
contribution +0.008 pp, residual +1.813 pp; +0.209 us/menu click.
Nine-slot packet-only broad -0.248%, menu +7.839%, menu contribution
+1.390 pp, approximate residual -1.934 pp; +20.924 us/menu click
(interval +12.355 to +25.459). Both orders exhibit active menu cost;
512 direct result packets saved per complete nine-slot transaction,
no lookup reduction. Residual is not direct attribution, and medians
need not sum. Ordinary order/residual effect is not proven inactive-hook
regression. Avoid changing production based on that assumption.

New opt-in diagnostic JAR (separate source set; never packaged in
production mod or normal lookup companion) instruments take, vanilla
Slot.onTake, supports, defer, sendPreview, direct send, scope construction,
flush, flushPreview and actual flush send. Counts-only and nested thread
CPU timing modes in fresh JVMs. Exclusive time removes instrumented child
intervals, not all vanilla work or instrumentation overhead; take exclusive
includes setup/teardown, flush exclusive can include uninstrumented vanilla
callbacks. No per-call CPU claim from instrumented clocks alone. Keep
scope/packet conservation and ordinary inactive-path checks explicit.
Four cells: heavy ordinary packet-only, built-in table9 packet-only,
table9 stock control and mixed packet-only. Both initial orders; one
count and one timed JVM per host block, counterbalanced mode order;
16 JVMs, four warmup and four measured pairs, two complete transactions
per arm. World/arm isolation, click/craft/lookup/packet invariants and host
checks preserved. Validate count medians agree between clock modes.
Diagnostic only, no pooling or changes to production/qualification gates;
normal confirmatory validator explicitly rejects instrumented metadata/rows.
Use hook attribution to select a scope-safe optimization, then uninstrumented
paired comparison and targeted requalification. Lithium remains pending.

### Minimal thread-local lifecycle screen

Hook diagnostic 48242746178 and CI 48242746054 passed (16/16 JVMs,
64/64 measured quality pairs). Ordinary creates zero scopes, with 18
defer and preview calls per transaction. Nine-slot packet-only creates
64 scopes, 64 eligibility checks, 586 unsuccessful deferral checks,
586 previews, 576 buffered previews and 64 flush sends (74 total
hook sends vs 586). Mixed packet-only creates 64 scopes, buffers 256
of 271 previews and sends 79. Stock table9 creates 64 scopes, defers
576 of 650 grid changes and sends 74 previews. Timed hooks are heavily
instrumented; they do not establish causal uninstrumented costs.

Test only replacing ACTIVE.remove() with ACTIVE.set(null) at both
clear boundaries (nested suspension and outer finally). Retain the
Batch object lifetime, restored previous scope, exception handling,
flush order, registry checks and packet semantics. The normal production
path still removes; experimental parity flag is restricted to the
companion, crossover variant switching requires benchmark mode and an
empty menu. No active-scope widening or reuse. Original versus candidate
is a runtime-selected comparison in the same JVM, so the branch exists
in both arms; an eventual production implementation needs its own
qualification after selection. Do not interpret the screen as release
performance. Four startup/reload parity sessions for original and
candidate gate measurement. Four cells, four matched host blocks each,
fresh A/A (remove/remove, batching enabled) and A/B (remove/retain,
batching enabled), counterbalanced JVM phase order and initial arm order.
Use original calibrated window and warmup sizes, eight measured pairs,
first three quality-passing per order; 32 JVMs, 256 scheduled pairs,
192 selected. No new confidence or promotion threshold in this pilot.
Require exact established lookup/direct-packet counts, preserved arm/world
and host audits, shared artifact identities, no instrumentation, and
explicit selector readback. Report independent JVM medians and both
orders; compare A/B signal to A/A noise, then decide whether a larger
candidate qualification is worthwhile. Historical v2 validator rejects
lifecycle metadata/rows. Production release defaults unchanged.

### Detached scope-storage reuse screen

Lifecycle screen 48374188842: all 32 JVMs and four parity sessions
passed; 252/256 accepted, 192 balanced selected. A/B broad/menu/alloc
percent: table9 packet -2.687/-0.418/-0.265; table9 stock
-1.383/-2.156/-0.559; mixed packet -1.510/+0.076/-0.313; heavy ordinary
+1.746/-0.491/0. A/A broad variability includes +12.31% (table9 packet)
and +16.14% (mixed packet); order effects persist. All twelve active
scope A/B JVMs saved allocation, but CPU benefit inconclusive. Do not
promote the retained-entry-only candidate or qualify it separately yet.

Test a one-slot detached thread-local idle store. Checkout removes the
object from the idle slot; only return it after the original active scope
has been cleared and flush completes or throws. Reset menu, connection,
pending, preview and compatibility flag before storing; initialize from
current arguments and registry capability on every checkout. Reentrant
callbacks during flush cannot access the checked-out outer scope, and
may allocate a different scope; retain at most one cleared idle object.
Nested suspension/restoration in take remains unchanged. A disabled
reuse selector clears idle storage outside the measured window. Separate
startup/reload parity selector and benchmark selector, both companion
restricted; retain-entry experiment and reuse are mutually exclusive.
Both arms retain the original ACTIVE.remove() lifecycle, to isolate
object reuse (additional idle ThreadLocal operations are part of cost).
Normal production still allocates a fresh Batch. Mutable scope fields
are a source-level change even in the fresh arm; no automatic transfer
of prior qualification to a promoted implementation.

Java verification exercises the real storage checkout/finish/reset
protocol, reentrant flush, flush exception propagation, bounded idle
slot and cross-thread isolation with synthetic scopes; actual Batch
reference audit on each completed arm and Minecraft parity provide
additional coverage, not a proof of every mod-induced reentry path.
Use same four cells and four independent blocks, original warmup/window
sizes, eight measured pairs, first three quality-passing per order,
32 JVMs (256 scheduled,192 selected), both phase/initial arm orders.
Require exact historical lookup/packet counts, host/world/arm checks,
selector readback, identical fixture/input fingerprints; new protocol
r007-reuse-screen-v1 cannot qualify historical v2. Report matched
A/B minus A/A contrasts descriptively and absolute allocation bytes per
transaction. No hook profiler loaded. Functional parity must pass first.
If there is no materially useful repeatable signal, avoid further
optimization churn and consider qualification of the original stock
path separately. No release defaults changed.

Reuse status additionally audits actual idle occupancy and all five cleared
Batch fields outside the measured region: enabled reuse on nonordinary
workloads must return a cleared idle scope, ordinary and fresh arms must
have no idle scope. Startup/reload candidate parity checks empty storage
before work and cleared occupied storage after work. This is not an
allocation counter; the allocation effect is measured separately.

### Close micro-optimization investigation; restore qualified implementation

Reuse screen 48386154562 and CI 48386154674 passed: 32/32 JVMs,
four startup/reload parity sessions, 255/256 accepted, 192 selected.
A/B broad/menu/allocation percent: table9 packet -1.663/-3.467/-0.215;
table9 stock -0.690/-1.160/-0.477; mixed packet -1.683/-0.619/-0.253;
heavy ordinary -0.060/-1.855/0. Matched A/B minus A/A broad/menu
percentage points: +1.159/-1.032, -2.730/+1.061, -2.919/+1.004,
-0.696/-3.232 respectively. The ordinary negative control never enters
a scope, and A/A variation remains substantial. Median active-workload
allocation savings about 3066-3071 bytes per 64-craft transaction,
approximately 48 bytes per craft; no causal allocation-object count.
All twelve active A/B JVMs saved allocation. Neither optimization
has convincing CPU benefit and reuse adds mutable scope complexity.
Do not promote either candidate; close R-007 micro-optimization screens.

Archive exact per-cell JSON summary rows from successful summarize jobs,
original commit/run/job/artifact IDs and ZIP digests in
[evidence/r007-optimization-screen-summaries.json](evidence/r007-optimization-screen-summaries.json).
Raw artifacts remain subject to Actions retention; source and runnable
experiment workflows preserved at commits 6d3e718 and edf89d4. Restore
all experimental production/harness/build/CI edits to 350670b, remove
both experimental workflow/script sets and reuse storage/test classes.
Verified CraftingUpdateBatch.java at 350670b is byte-identical to
qualified v2 source 559bdfd. Retain the independent hook diagnostic and
historical recovery tools. No change to batching activation defaults.
Prior stock qualification is evidence for that restored implementation,
not an automatic release promotion. Lithium composition and separate
stock/packet-only policy decision remain open.

### Lithium composition screen (restored original batching)

Pinned official CaffeineMC release [mc26.3-0.26.6](https://github.com/CaffeineMC/lithium/releases/tag/mc26.3-0.26.6),
published 2026-12-08. Fabric asset SHA-256 1105ac94bed633f32e5d79de00139dd2425dca322ba6da74550aceaa889695af,
verified against release API metadata and checked before every shared
build is distributed. Minecraft 26.3, Fabric Loader 0.20.1 and pinned
Fabric API remain unchanged. Default Lithium configuration; no mixin
options overridden. No scope reuse or retained-entry variant. No
production activation changes.

Four production-mode parity sessions with Lithium: stock disabled,
packet-only disabled/enabled (public custom ingredient from startup),
stock enabled then reload to packet-only. Adaptive-hashed16 lookup is
active. Require actual Lithium loader log confirmation and existing
completion/recipe book/remainder/transition/fixture checks.

All 12 original workload/dataset/registry cells, two independent
runner blocks per cell; each block fresh A/A (batching off/off) and A/B
(off/on) JVMs, matched host and counterbalanced phase/initial arm order.
Lithium present in both arms; both lookup arms adaptive-hashed16.
Reuse the calibrated window/warmup sizes, eight measured pairs, select
first three accepted per order; 48 JVMs, 384 scheduled, 288 selected.
This isolates incremental batching with Lithium, not whole Fast Recipes
versus Lithium alone. Preserve exact original lookup and direct result
packet counts as a differential check; a count change warrants analysis
rather than automatic assertion that Lithium is incorrect. Original
world/arm/quality/registry-capability and shared input gates retained.
Require actual loader version and jar digest in evidence. No hook
profiler. Separate protocol and artifact prefix from standalone formal
qualification. Two independent blocks are a compatibility/performance
screen, not a formal confidence interval or non-regression gate.
Report both orders, raw JVM medians, allocation delta and matched
A/B-minus-A/A descriptively. Do not pool into v2. Further qualification
only where evidence warrants; stock and packet-only release decisions
remain separate and neither automatically enables by default.


### Lithium screen recovered; targeted stock qualification

Original screen 48409226394 passed all four functional parity sessions,
then rejected all 24 runner blocks because the live results root did not
contain server consoles. Recovery 48423161927 verified the archived
artifact digests, original job failures, exact session identities and
unchanged evidence gates: 24/24 blocks, 48/48 JVMs, 12/12 cells, 381/384
quality-passing measured pairs and 288 balanced selected. No new JVMs
were run. Exact per-cell summary rows and report artifact provenance:
[evidence/r007-lithium-screen-summaries.json](evidence/r007-lithium-screen-summaries.json).
All established lookup and direct result packet counts remained unchanged.
Stock A/B menu CPU: built-in mixed -13.46%, remainders -2.01%,
table9 -43.62%, heavy mixed -14.04%; allocation -26.15%, -25.44%,
-49.85%, -22.73% respectively. Ordinary allocation unchanged.
Packet-only matched menu CPU contrasts positive in all six cells;
heavy mixed matched broad CPU +19.05 pp (+21.17/+16.93 per block).
No packet-only promotion proposed. Stock matched broad CPU concerns:
remainders +1.61 pp (+2.25/+0.97), heavy mixed +2.83 pp (+0.64/+5.02).
Two blocks per cell are diagnostic only; no causal attribution to Lithium
or new confidence claims.

Target only vanilla-remainders-stock and same-slots-mixed-stock with
a fresh formal protocol r007-lithium-confirmatory-v1-isolated-world.
Use v2's fixed warmup/window sizes, 12 independent JVMs per cell/phase,
32 scheduled pairs/JVM, first eight quality-passing per order, identical
balanced initial-order schedule and exact median interval ranks 3/10
(96.1426% achieved coverage). Two full-duration A/A environment
validation JVMs (one per target) precede the 24 A/A qualification JVMs.
A/B authorized only for a cell passing the unchanged A/A ±3% interval
and both order median gates. A/B requires upper interval endpoint and
both order medians <=+3%. Maximum 48 qualification JVMs, 1536 scheduled
pairs and 768 selected, excluding the two validation JVMs. No pooling
with the composition screen or standalone campaign. Report incomplete
cells rather than replace or silently relax gates.

Pin the same Minecraft 26.3, loader 0.20.1, Fabric API and Lithium
0.26.6 digests, default Lithium config, mc-tooling revision, restored
batching source and adaptive-hashed16 lookup. Build once per campaign.
The protocol wrapper invokes the unchanged v2 collector/statistics
through an isolated module instance, then requires exact composition
lookup/packet counts and actual pinned Lithium loader-log identity,
binding the console SHA-256 into its completion marker. Keep historical
protocol untouched; artifact names scoped to the new workflow run.
Regression fixtures exercise both target cells, phases, live and
archive directory layouts, changed consoles and missing loader identity.
No automatic default activation or release promotion. The other four
stock cells retain standalone qualification and Lithium screen evidence,
not newly established formal Lithium qualification.


### Methodology review before further campaigns

Adopt the [experimental design policy](../experimental-design.md) and
[R-007M focused measurement design](R-007M-measurement-design.md).
The ongoing targeted Lithium qualification retains its frozen rules.
Calibration completed 24/24 JVMs: remainders A/A +0.88% median,
[-1.36,+4.86] interval (380/384 accepted), heavy mixed +0.34%,
[-0.74,+1.38] (379/384 accepted). Only heavy mixed A/B authorized.
Do not infer a treatment regression from the remainder A/A failure.
No automatic retry or expansion of the old broad-CPU protocol.
The next investigation is measurement feasibility, not another production
batching variant. Historical evidence, gate decisions and defaults remain
unchanged.


### Final targeted Lithium decision

Run 48443588867 finished with all 24 A/A and 12 authorized A/B JVMs
successful. Heavy mixed passed the original gate: median -1.7137%,
96.1426% interval [-3.0942,-0.9451], order medians -0.9269/-1.3168%,
371/384 accepted. Remainders treatment was not run because its A/A
calibration failed. Overall decision job 148821250524 failed as
intended; decision artifact 16356295013 (SHA256
32160a1b707f4f229ba9a9008880db89c3363dd07442ecfd3f3e69729b05d46c).
This is a precision limitation, not demonstrated remainder regression.
No automatic repeat, threshold relaxation, or release/default change.
Proceed with R-007M measurement feasibility.


### Focused stock intensity screen

R-007M closed after run 48620200684: 107/128 accepted A/A pairs,
all four JVMs observable for both classes, 16-segment resolution
2.68% ordinary/3.29% sustained. See [measurement report](R-007M-measurement-design.md)
and [stock intensity screen](R-007S-focused-intensity.md) for next
decision. Do not reopen packet-only or remainder qualification
without a distinct question and validated fixture. No release change.

## Final research disposition (closed)

R-007M and R-007S are complete. The original stock implementation is
retained as independent opt-in; the focused stock table workloads of
1/4/16/64 crafts saved 5.88/9.44/15.93/22.82% focused CPU, with
approximately 3.4–3.5 kB less allocation per craft. All four intensities
passed their respective directional screens, not a new release gate.
Ordinary pickups show no convincing cost; one-slot plank quick moves
show a small positive CPU and allocation effect below the cost screen.
See [R-007S](R-007S-focused-intensity.md) for exact evidence and limitations.
Reject lifecycle retention and detached reuse; defer the single-slot
predicate; do not promote packet-only batching. Preserve the prior
standalone qualification (stock 6/6, packet-only 3/6), separate Lithium
heavy mixed pass and remainder A/A failure. In particular, an A/A
failure is not evidence of a treatment regression. No new compatibility
or formal ordinary equivalence claim. No further campaigns authorized
by this closure. All production flags and release defaults unchanged;
any future promotion requires an explicit release decision and attention
to mixed/custom and Lithium paths. Proceed to [R-008 cooking](R-008-cooking.md).
