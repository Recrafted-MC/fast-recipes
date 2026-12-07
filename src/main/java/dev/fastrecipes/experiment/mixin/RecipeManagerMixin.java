package dev.fastrecipes.experiment.mixin;

import dev.fastrecipes.FastRecipesConfig;
import com.mojang.logging.LogUtils;
import dev.fastrecipes.experiment.CraftingLookup;
import dev.fastrecipes.experiment.PairedCraftingAccess;
import dev.fastrecipes.experiment.CraftingLookup.Mode;
import dev.fastrecipes.experiment.FabricRecipePredicates;
import dev.fastrecipes.experiment.SmithingLookup;
import dev.fastrecipes.experiment.StonecuttingIndexAccess;
import dev.fastrecipes.experiment.StonecuttingLookup;
import java.util.List;
import java.util.Optional;
import java.util.function.Predicate;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.crafting.CraftingInput;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.item.crafting.Recipe;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeInput;
import net.minecraft.world.item.crafting.RecipeManager;
import net.minecraft.world.item.crafting.RecipeMap;
import net.minecraft.world.item.crafting.RecipeType;
import net.minecraft.world.item.crafting.SelectableRecipe.SingleInputSet;
import net.minecraft.world.item.crafting.SmithingRecipeInput;
import net.minecraft.world.item.crafting.StonecutterRecipe;
import net.minecraft.world.level.Level;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(RecipeManager.class)
abstract class RecipeManagerMixin implements StonecuttingIndexAccess, PairedCraftingAccess {
    @Shadow
    @Final
    private RecipeMap recipes;

    @Unique
    private static final String fastrecipes$modeName = FastRecipesConfig.current().lookup().id();
    @Unique
    private static final Mode fastrecipes$mode = FastRecipesConfig.current().lookup();
    @Unique
    private static final int fastrecipes$cacheEntries = FastRecipesConfig.current().craftingCacheEntries();
    @Unique
    private static final boolean fastrecipes$fabricRecipeApi = FabricLoader.getInstance().isModLoaded("fabric-recipe-api-v1");
    @Unique
    private static final boolean fastrecipes$measureSetup = Boolean.getBoolean("fastrecipes.measureSetup");
    @Unique
    private static final boolean fastrecipes$smithingEnabled = FastRecipesConfig.current().smithingIndex();
    @Unique
    private CraftingLookup<RecipeHolder<CraftingRecipe>> fastrecipes$lookup;
    // Constant false for ordinary launches; the companion is also required.
    @Unique
    private static final boolean fastrecipes$benchmarkInterleave = Boolean.getBoolean("fastrecipes.benchmarkInterleave")
            && FabricLoader.getInstance().isModLoaded("fast_recipes_lookup_probe");
    @Unique
    private int fastrecipes$benchmarkArm = -1;
    @Unique
    private Mode[] fastrecipes$benchmarkModes;
    @Unique
    private int[] fastrecipes$benchmarkCapacities;
    @Unique
    private java.util.Map<Integer, CraftingLookup<RecipeHolder<CraftingRecipe>>> fastrecipes$benchmarkLookups;
    @Unique
    private long fastrecipes$benchmarkCalls;

    @Override
    public void fastrecipes$selectBenchmarkArm(int arm, Mode mode, int capacity) {
        if (!fastrecipes$benchmarkInterleave || fastrecipes$mode != Mode.OFF
                || arm < 0 || arm > 1 || capacity < 1 || capacity > 16
                || (mode != Mode.OFF && mode != Mode.ADAPTIVE_CACHE && mode != Mode.ADAPTIVE_HASHED && mode != Mode.COMBINED)) {
            throw new IllegalStateException("Invalid or disabled benchmark arm");
        }
        if (fastrecipes$benchmarkModes == null) {
            fastrecipes$benchmarkModes = new Mode[2];
            fastrecipes$benchmarkCapacities = new int[2];
            fastrecipes$benchmarkLookups = new java.util.HashMap<>();
        }
        if (fastrecipes$benchmarkModes[arm] != null && (fastrecipes$benchmarkModes[arm] != mode
                || fastrecipes$benchmarkCapacities[arm] != capacity)) {
            throw new IllegalStateException("Cannot change a configured arm within a recipe manager");
        }
        fastrecipes$benchmarkModes[arm] = mode;
        fastrecipes$benchmarkCapacities[arm] = capacity;
        fastrecipes$benchmarkArm = arm;
        fastrecipes$benchmarkCalls = 0;
    }

    @Override
    public String fastrecipes$benchmarkArmStatus() {
        if (!fastrecipes$benchmarkInterleave || fastrecipes$benchmarkModes == null || fastrecipes$benchmarkArm < 0) {
            throw new IllegalStateException("No active benchmark arm");
        }
        int arm = fastrecipes$benchmarkArm;
        return "{\"arm\":" + arm + ",\"mode\":\"" + fastrecipes$benchmarkModes[arm].id()
                + "\",\"capacity\":" + fastrecipes$benchmarkCapacities[arm] + ",\"lookup_calls\":"
                + fastrecipes$benchmarkCalls + "}";
    }

    @Override
    public String fastrecipes$benchmarkIsolationAudit() {
        if (!fastrecipes$benchmarkInterleave || fastrecipes$mode != Mode.OFF
                || fastrecipes$benchmarkModes == null || fastrecipes$lookup != null) {
            throw new IllegalStateException("Benchmark routing is not isolated from production state");
        }
        var first = fastrecipes$benchmarkLookups.get(0);
        var second = fastrecipes$benchmarkLookups.get(1);
        if (fastrecipes$benchmarkModes[0] == null || fastrecipes$benchmarkModes[1] == null
                || first != null && first == second) {
            throw new IllegalStateException("Missing arm or shared lookup");
        }
        var result = new com.google.gson.JsonObject();
        var arms = new com.google.gson.JsonArray();
        for (int arm = 0; arm < 2; arm++) {
            var mode = fastrecipes$benchmarkModes[arm];
            var lookup = fastrecipes$benchmarkLookups.get(arm);
            if ((mode == Mode.OFF) != (lookup == null)
                    || lookup != null && lookup.usesHashedStorage() != (mode == Mode.ADAPTIVE_HASHED)) {
                throw new IllegalStateException("Arm storage does not match selected mode");
            }
            var entry = new com.google.gson.JsonObject();
            entry.addProperty("arm", arm);
            entry.addProperty("mode", mode.id());
            entry.addProperty("capacity", fastrecipes$benchmarkCapacities[arm]);
            entry.addProperty("lookup_present", lookup != null);
            entry.addProperty("hashed_storage", lookup != null && lookup.usesHashedStorage());
            entry.addProperty("lookup_identity", System.identityHashCode(lookup));
            arms.add(entry);
        }
        result.addProperty("production_lookup_absent", true);
        result.addProperty("manager_identity", System.identityHashCode(this));
        result.add("arms", arms);
        return result.toString();
    }

    @Unique
    private SmithingLookup fastrecipes$smithing;

    @Unique
    private StonecuttingLookup fastrecipes$stonecutting;
    @Unique
    private SingleInputSet<StonecutterRecipe> fastrecipes$stonecuttingCatalog;

    @Override
    public StonecuttingLookup fastrecipes$stonecuttingIndex(SingleInputSet<StonecutterRecipe> catalog) {
        if (fastrecipes$stonecuttingCatalog != catalog) {
            fastrecipes$stonecutting = new StonecuttingLookup(catalog,
                    fastrecipes$fabricRecipeApi ? FabricRecipePredicates::isVanillaIngredient : ingredient -> true);
            fastrecipes$stonecuttingCatalog = catalog;
            LogUtils.getLogger().info("Fast Recipes stonecutting index experiment initialized");
        }
        return fastrecipes$stonecutting;
    }

    @Inject(method = "getRecipeFor(Lnet/minecraft/world/item/crafting/RecipeType;"
            + "Lnet/minecraft/world/item/crafting/RecipeInput;Lnet/minecraft/world/level/Level;)Ljava/util/Optional;",
            at = @At("HEAD"), cancellable = true)
    @SuppressWarnings("unchecked")
    private <I extends RecipeInput, T extends Recipe<I>> void fastrecipes$findFirst(
            RecipeType<T> type, I input, Level level, CallbackInfoReturnable<Optional<RecipeHolder<T>>> callback) {
        boolean smithing = fastrecipes$smithingEnabled && type == RecipeType.SMITHING
                && input instanceof SmithingRecipeInput;
        boolean benchmark = fastrecipes$benchmarkInterleave && fastrecipes$benchmarkModes != null && fastrecipes$benchmarkArm >= 0;
        Mode mode = benchmark ? fastrecipes$benchmarkModes[fastrecipes$benchmarkArm] : fastrecipes$mode;
        if (!smithing && ((mode == Mode.OFF && !benchmark)
                || type != RecipeType.CRAFTING || input.getClass() != CraftingInput.class)) {
            return;
        }
        if (!(level instanceof ServerLevel serverLevel) || !serverLevel.getServer().isSameThread()
                || ((Object) this).getClass() != RecipeManager.class) {
            return;
        }
        if (smithing) {
            if (fastrecipes$smithing == null) {
                fastrecipes$smithing = new SmithingLookup(List.copyOf(recipes.byType(RecipeType.SMITHING)),
                        fastrecipes$fabricRecipeApi ? FabricRecipePredicates::isVanillaIngredient : ingredient -> true);
                LogUtils.getLogger().info("Fast Recipes smithing index experiment initialized");
            }
            var result = fastrecipes$smithing.find((SmithingRecipeInput) input, level);
            callback.setReturnValue(Optional.ofNullable((RecipeHolder<T>) (RecipeHolder<?>) result));
            return;
        }

        if (benchmark) fastrecipes$benchmarkCalls++;
        if (mode == Mode.OFF) return; // actual vanilla path, not the experimental ordered loop
        CraftingInput craftingInput = (CraftingInput) input;
        if (craftingInput.isEmpty()) {
            callback.setReturnValue(Optional.empty());
            return;
        }
        CraftingLookup<RecipeHolder<CraftingRecipe>> lookup = benchmark
                ? fastrecipes$benchmarkLookups.get(fastrecipes$benchmarkArm) : fastrecipes$lookup;
        if (lookup == null) {
            long start = fastrecipes$measureSetup ? System.nanoTime() : 0;
            var ordered = List.copyOf(recipes.byType(RecipeType.CRAFTING));
            Predicate<CraftingRecipe> vanillaIngredients = fastrecipes$fabricRecipeApi
                    ? FabricRecipePredicates::hasOnlyVanillaIngredients : recipe -> true;
            int capacity = benchmark ? fastrecipes$benchmarkCapacities[fastrecipes$benchmarkArm] : fastrecipes$cacheEntries;
            lookup = new CraftingLookup<>(mode, ordered, RecipeHolder::value,
                    CraftingLookup.ADAPTIVE_CUTOFF, vanillaIngredients, capacity);
            if (benchmark) fastrecipes$benchmarkLookups.put(fastrecipes$benchmarkArm, lookup);
            else fastrecipes$lookup = lookup;
            if (fastrecipes$measureSetup) {
                LogUtils.getLogger().info("Fast Recipes setup lookup mode={} recipes={} wall_ns={}",
                        mode.id(), ordered.size(), System.nanoTime() - start);
            }
            LogUtils.getLogger().info("Fast Recipes recipe experiment initialized: {} ({} crafting recipes)",
                    mode.id(), ordered.size());
        }
        RecipeHolder<CraftingRecipe> holder = lookup.find(craftingInput, level);
        callback.setReturnValue(Optional.ofNullable((RecipeHolder<T>) (RecipeHolder<?>) holder));
    }
}
