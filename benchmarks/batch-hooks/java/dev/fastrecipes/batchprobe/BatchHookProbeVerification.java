package dev.fastrecipes.batchprobe;

import static dev.fastrecipes.batchprobe.BatchHookProbe.Hook.*;

public final class BatchHookProbeVerification {
    private static void require(boolean value) {
        if (!value) throw new AssertionError("Hook probe invariant");
    }
    public static void main(String[] args) {
        for (String mode : new String[]{"counts", "timed"}) {
            require(BatchHookProbe.start(mode).contains(mode));
            BatchHookProbe.enter(TAKE);
            BatchHookProbe.scopeCreated();
            BatchHookProbe.enter(VANILLA_TAKE);
            BatchHookProbe.enter(DEFER);
            BatchHookProbe.deferResult(true);
            BatchHookProbe.exit(DEFER);
            BatchHookProbe.exit(VANILLA_TAKE);
            BatchHookProbe.exit(TAKE);
            String result = BatchHookProbe.finish();
            require(result.contains("\"scopes\":1") && result.contains("\"deferred\":1"));
            require(result.contains("\"max_depth\":3"));
            require(result.contains("\"take\":{\"calls\":1,"));
            require(result.contains("\"vanilla_take\":{\"calls\":1,"));
            require(result.contains("\"flush\":{\"calls\":0,"));
        }
        BatchHookProbe.start("counts");
        BatchHookProbe.enter(TAKE);
        try {
            BatchHookProbe.finish();
            throw new AssertionError("Unbalanced scope accepted");
        } catch (IllegalStateException expected) {}
        BatchHookProbe.start("counts");
        require(BatchHookProbe.finish().contains("\"max_depth\":0"));
        System.out.println("Batch hook probe nesting and reset checks passed");
    }
}
