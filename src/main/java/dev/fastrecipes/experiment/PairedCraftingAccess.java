package dev.fastrecipes.experiment;

/** Internal benchmark companion interface; unavailable unless explicitly enabled. */
public interface PairedCraftingAccess {
    void fastrecipes$selectBenchmarkArm(int arm, CraftingLookup.Mode mode, int capacity);
    String fastrecipes$benchmarkArmStatus();
    String fastrecipes$benchmarkIsolationAudit();
}
