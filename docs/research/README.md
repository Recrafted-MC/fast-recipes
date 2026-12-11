# Research status

Minecraft 26.3, Fabric Loader 0.20.1 and Java 25 are the local development
baseline. The preferred outcome is an independent server-only mod, gated on
vanilla semantics and practical performance.

| Milestone | Status |
| --- | --- |
| [R-001 Acquisition](R-001-provenance.md) | Ten source checkouts and five release artifacts pinned |
| [R-002 Vanilla audit](R-002-vanilla-paths.md) | Initial recipe path audit on the official 26.3 server |
| [R-003 Comparative audit](R-003-comparative-audit.md) | Initial source comparison, runtime comparisons pending |
| [R-004 Baseline](R-004-baseline.md) | Two isolated runs, dedicated-server baselines and JFR diagnosis |
| [R-005 Experiments](R-005-experiments.md) | Separate runtime experiment and counterbalanced timing pilot |
| [R-006 Decision](R-006-decision.md) | Hash16 qualified and published in alpha.3 |
| [R-007 Batching qualification](R-007-batching.md) | Standalone stock CPU 6/6 qualified; packet-only 3/6; Lithium screen recovered, heavy mixed qualified, remainder A/A unresolved; no promotion |
| [R-007M Measurement design](R-007M-measurement-design.md) | Closed: focused real-menu driver and four-JVM exploratory calibration passed; 16-segment window selected |
| [R-007S Stock intensity](R-007S-focused-intensity.md) | Stock sustained benefit screen passed; short-density follow-up frozen; single-slot bypass deferred |
| R-008 Cooking | Pending R-007 decision; audit existing furnace evidence and select a density-based pilot |
| R-009 Smithing and stonecutting | Pending R-007 decision; audit existing station preview measurements and target unresolved costs |

New investigations follow the [experimental design policy](../experimental-design.md).
R-007M is a methodology milestone, not a new release prerequisite for already
qualified lookup. The targeted R-007 campaign finished under its frozen protocol;
no automatic repeat of inconclusive broad CPU campaigns.
