package dev.fastrecipes;

import net.fabricmc.api.DedicatedServerModInitializer;

public final class FastRecipes implements DedicatedServerModInitializer {
    @Override
    public void onInitializeServer() {
        var config = FastRecipesConfig.current();
        com.mojang.logging.LogUtils.getLogger().info("Fast Recipes effective configuration: lookup={} cache_entries={} batch_crafting={} smithing_index={} stonecutting_index={} furnace_hits={} furnace_misses={}",
                config.lookup().id(), config.craftingCacheEntries(), config.batchCrafting(), config.smithingIndex(),
                config.stonecuttingIndex(), config.furnaceHits(), config.furnaceMisses());
    }
}
