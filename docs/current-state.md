# Current state

Fast Recipes is a standalone dedicated-server Fabric mod for Minecraft
26.3, Java 25 and Fabric Loader 0.20.1 or later. The alpha.3 release
candidate enables adaptive-hashed crafting lookup with a 16-entry
unconditional LRU on fresh installations. Existing explicit settings
are preserved; other optimization switches remain off. See [installation](../README.md#install).

## Qualified crafting lookup

- Adaptive occupancy/ingredient index with incremental dense hash-tree setup.
- Bounded fully associative hashed LRU, exact dimension/holder checks,
  dynamic predicate precedence and recipe-manager-local state.
- Public crafting parity and Recrafted component-sensitive parity passed
  for the selected implementation. Fabric API is optional.
- Fresh confirmatory crossover passed both datasets and both order guards:
  broad CPU −6.76% built-in and −22.61% synthetic heavy, menu CPU −71.73%
  and −91.58%, menu allocations approximately −28%.
- Fixed-configuration heap/GC/reload screening completed; no allocation
  stalls observed. Some cold timing windows were unqualified.

See [R-006](research/R-006-decision.md#confirmed-warmed-performance-and-default-selection)
for the decision and retained evidence. The prior independent-JVM warmed
CPU calibration was unresolved and is superseded by the calibrated
crossover gate. Native Recrafted performance is supplementary and
remains unmeasured. These workload-specific effects are not total server
MSPT claims.

## Release candidate verification

The final packaged-JAR workflow checks clean startup, explicit legacy
settings, opt-out, JVM overrides, malformed configuration fallback,
full crafting parity, Crafter and datapack reload behavior, and a
reproducible rebuild. Publication requires a checksum-bearing annotated
tag; no tag or publication is implied by a successful build.

## Other optimizations

Crafting batching, smithing, stonecutting and furnace hit/miss caching
remain independently opt-in. Alternative cache policies remain research
controls. Historical experiments and evidence are in [research](research/README.md);
see [verification](verification.md) for compatibility coverage.

## Performance research direction

The original stock batching implementation passed standalone CPU qualification;
packet-only batching did not pass all cells. Lithium functional composition and
screen evidence are available in [R-007](research/R-007-batching.md). Defaults
remain unchanged. R-007's experimental work is closed; original stock batching is retained
as opt-in. The focused [intensity screen](research/R-007S-focused-intensity.md)
passed for four-slot quick moves of 1, 4, 16 and 64 crafts; those are
focused CPU/allocation results, not whole-server or release claims.
Lithium heavy mixed qualified under the original gate; remainder A/A
remains unresolved. Packet-only is not promoted. New research follows
the [experimental design policy](experimental-design.md), now focusing
on [R-008 cooking](research/R-008-cooking.md).
