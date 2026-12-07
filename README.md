# Fast Recipes

Fast Recipes is a standalone Fabric server mod for Minecraft Java 26.3. It
optimizes server-side crafting recipe lookup by default on fresh installations.
Crafting update, smithing, stonecutting and furnace optimizations remain opt-in.
Players can join with an unmodified Minecraft 26.3 client.

## Install

Use a dedicated Minecraft 26.3 server with Java 25 and Fabric Loader 0.20.1
or later. Put the Fast Recipes release JAR in the server's `mods` directory.
Starting with `0.1.0-alpha.2`, the server creates
`config/fast-recipes.toml` on first startup. Edit the file and restart the
server. Existing JVM flags take precedence over the corresponding TOML
settings. Put JVM flags before `-jar` in the launch command.

| TOML setting | JVM equivalent | Default and behavior |
| --- | --- | --- |
| `lookup` | `-Dfastrecipes.lookup=adaptive-hashed` | `"adaptive-hashed"`. Selects a crafting lookup mode; `"off"` disables it. |
| `crafting_cache_entries` | `-Dfastrecipes.craftingCacheEntries=16` | `16` for adaptive-hashed; 1–16 recent grids. Explicit legacy modes retain the one-entry fallback if omitted. |
| `batch_crafting` | `-Dfastrecipes.batchCrafting=true` | `false`. Coalesces shift-click crafting updates or result-slot packets. |
| `smithing_index` | `-Dfastrecipes.smithingIndex=true` | `false`. Indexes eligible smithing recipes. |
| `stonecutting_index` | `-Dfastrecipes.stonecuttingIndex=true` | `false`. Indexes the server stonecutter catalog in recipe order. |
| `furnace_hits` | `-Dfastrecipes.furnaceHits=true` | `false`. Caches eligible successful cooking lookups after vanilla's last-recipe hint. |
| `furnace_misses` | `-Dfastrecipes.furnaceMisses=true` | `false`. Caches eligible failed cooking lookups. |

Starting with alpha.3, new installations use adaptive hashed LRU with 16
entries. Existing configuration files are never rewritten: explicit `off`,
legacy modes, cache sizes, and other switches remain as configured. To opt
out of crafting lookup optimization, set:

```toml
lookup = "off"
```

Omitted settings use the documented defaults. A malformed file or an invalid
recognized value logs a warning and falls back to all optimizations off and
capacity one before applying explicit JVM overrides. Fast Recipes preserves
the file for editing.

Other lookup modes are `loop`, `occupancy`, `ingredient`, `combined`, `cache`,
`combined-cache`, `hash-tree`, `hash-tree-cache`, and the legacy list-cache
`adaptive-cache`. Choose one lookup mode.
The other switches are independent.

Fabric API is optional. Fast Recipes preserves custom crafting predicates
and intermediate crafting updates when required. Cooking types with custom
recipes or ingredients use vanilla lookup. Lithium 0.26.4 passed the
recorded compatibility checks. Fabric Loader blocks combining this JAR
with FastSuite or Recipe Essentials.

## Performance

In a calibrated, counterbalanced same-JVM benchmark with 12 independent
JVMs per phase and dataset, adaptive-hashed capacity 16 reduced median
server-thread CPU for the verified 72-craft transaction workload by
6.76% with built-in recipes and 22.61% with a synthetic heavy recipe
registry. Crafting-menu CPU fell 71.73% and 91.58%, and menu allocation
fell approximately 28%. See [the confirmation campaign](https://github.com/qwasdf-1/fast-recipes/actions/runs/47906636631).
These are warmed crafting-workload results, not whole-server MSPT or
independent-launch speedups. Native Recrafted performance has not been
quantified. Results vary by workload.

## Build and verify

Use Java 25 and the checked-in Gradle 9.9.0 wrapper. Run `./gradlew build` to
build the installable JAR and run isolated lookup parity. The
[benchmark instructions](benchmarks/README.md) cover the dedicated test
harnesses. The [research decision](docs/research/R-006-decision.md) records
performance results and the default-enablement gate.

See the [documentation index](docs/README.md) for the architecture and
project reference.
