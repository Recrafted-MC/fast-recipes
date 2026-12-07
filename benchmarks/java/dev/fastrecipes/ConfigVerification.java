package dev.fastrecipes;

import dev.fastrecipes.experiment.CraftingLookup.Mode;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;

/** Startup configuration regression fixture, run by Gradle check. */
public final class ConfigVerification {
    private static void expect(FastRecipesConfig config, Mode mode, int capacity) {
        if (config.lookup() != mode || config.craftingCacheEntries() != capacity
                || config.batchCrafting() || config.smithingIndex() || config.stonecuttingIndex()
                || config.furnaceHits() || config.furnaceMisses()) {
            throw new AssertionError("Unexpected configuration: " + config);
        }
    }

    private static void check(Path file, String contents, Mode mode, int capacity) throws Exception {
        Files.writeString(file, contents);
        expect(FastRecipesConfig.load(file), mode, capacity);
        if (!Files.readString(file).equals(contents)) throw new AssertionError("Existing configuration rewritten");
    }

    public static void main(String[] args) throws Exception {
        Path dir = Files.createTempDirectory("fast-recipes-config-");
        Path file = dir.resolve("config/fast-recipes.toml");
        String lookup = "fastrecipes.lookup", entries = "fastrecipes.craftingCacheEntries";
        try {
            expect(FastRecipesConfig.load(file), Mode.ADAPTIVE_HASHED, 16);
            String generated = Files.readString(file);
            if (!generated.contains("lookup = \"adaptive-hashed\"") || !generated.contains("crafting_cache_entries = 16"))
                throw new AssertionError("Wrong bundled template");
            check(file, "lookup = \"off\"\ncrafting_cache_entries = 1\n", Mode.OFF, 1);
            check(file, "lookup = \"adaptive-cache\"\ncrafting_cache_entries = 4\n", Mode.ADAPTIVE_CACHE, 4);
            check(file, "lookup = \"adaptive-cache\"\n", Mode.ADAPTIVE_CACHE, 1);
            check(file, "", Mode.ADAPTIVE_HASHED, 16);
            check(file, "lookup = \"adaptive-hashed\"\ncrafting_cache_entries = 8\n", Mode.ADAPTIVE_HASHED, 8);
            check(file, "lookup = \"unknown\"\n", Mode.OFF, 1);
            check(file, "crafting_cache_entries = 17\n", Mode.OFF, 1);
            check(file, "lookup = [\n", Mode.OFF, 1);
            check(file, "lookup = 2\n", Mode.OFF, 1);
            Files.writeString(file, generated);
            System.setProperty(lookup, "off");
            expect(FastRecipesConfig.load(file), Mode.OFF, 16);
            System.setProperty(lookup, "adaptive-cache");
            System.setProperty(entries, "4");
            expect(FastRecipesConfig.load(file), Mode.ADAPTIVE_CACHE, 4);
            System.clearProperty(lookup);
            System.clearProperty(entries);
            Files.writeString(file, "lookup = \"off\"\nbatch_crafting = true\n");
            if (!FastRecipesConfig.load(file).batchCrafting()) throw new AssertionError("Explicit switch lost");
            System.out.println("Configuration verification passed");
        } finally {
            System.clearProperty(lookup);
            System.clearProperty(entries);
            try (var files = Files.walk(dir)) {
                for (Path path : files.sorted(Comparator.reverseOrder()).toList()) Files.deleteIfExists(path);
            }
        }
    }
}
