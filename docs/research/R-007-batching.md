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
