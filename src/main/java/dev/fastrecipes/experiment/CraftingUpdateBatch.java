package dev.fastrecipes.experiment;

import dev.fastrecipes.FastRecipesConfig;
import com.mojang.logging.LogUtils;
import java.lang.ref.WeakReference;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.game.ClientboundContainerSetSlotPacket;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import net.minecraft.world.Container;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.CraftingMenu;
import net.minecraft.world.inventory.InventoryMenu;
import net.minecraft.world.inventory.ResultSlot;
import net.minecraft.world.inventory.Slot;
import net.minecraft.world.inventory.TransientCraftingContainer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.item.crafting.RecipeManager;
import net.minecraft.world.item.crafting.ShapedRecipe;
import net.minecraft.world.item.crafting.ShapelessRecipe;

public final class CraftingUpdateBatch {
    private static final boolean ENABLED = FastRecipesConfig.current().batchCrafting();
    private static final boolean FABRIC_INGREDIENTS = FabricLoader.getInstance().isModLoaded("fabric-recipe-api-v1");
    private static final ThreadLocal<Batch> ACTIVE = new ThreadLocal<>();
    private static final boolean BENCHMARK = Boolean.getBoolean("fastrecipes.benchmarkBatching")
            && FabricLoader.getInstance().isModLoaded("fast_recipes_lookup_probe");
    // Experimental only: the production default remains ThreadLocal.remove().
    private static final boolean PARITY_RETAIN_ENTRY = Boolean.getBoolean("fastrecipes.experimentalBatchClear")
            && FabricLoader.getInstance().isModLoaded("fast_recipes_lookup_probe");
    private static boolean benchmarkEnabled;
    private static boolean benchmarkRetainEntry;
    private static final boolean PARITY_REUSE_SCOPE = Boolean.getBoolean("fastrecipes.experimentalBatchReuse")
            && FabricLoader.getInstance().isModLoaded("fast_recipes_lookup_probe");
    private static final BatchStorage<Batch> IDLE = new BatchStorage<>();
    private static boolean benchmarkReuseScope;

    private static boolean reuseScope() { return BENCHMARK ? benchmarkReuseScope : PARITY_REUSE_SCOPE; }

    public static boolean selectBenchmarkReuse(boolean reuse) {
        if (!BENCHMARK || ENABLED || ACTIVE.get() != null || benchmarkRetainEntry)
            throw new IllegalStateException("Invalid or active reuse benchmark");
        if (!reuse) IDLE.clear();
        benchmarkReuseScope = reuse;
        return benchmarkReuseScope;
    }

    public static String benchmarkReuseStatus() {
        if (!FabricLoader.getInstance().isModLoaded("fast_recipes_lookup_probe") || ACTIVE.get() != null)
            throw new IllegalStateException("Invalid or active reuse check");
        Batch idle = IDLE.peek();
        if (idle != null && (!reuseScope() || !idle.isCleared()))
            throw new IllegalStateException("Idle scope retained live state");
        return "{\"reuse_scope\":" + reuseScope() + ",\"idle_scope\":" + (idle != null) + "}";
    }

    private static boolean retainEntry() { return BENCHMARK ? benchmarkRetainEntry : PARITY_RETAIN_ENTRY; }

    private static void clearActive() {
        if (retainEntry()) ACTIVE.set(null);
        else ACTIVE.remove();
    }

    public static boolean selectBenchmarkLifecycle(boolean retain) {
        if (!BENCHMARK || ENABLED || ACTIVE.get() != null || benchmarkReuseScope)
            throw new IllegalStateException("Invalid or active lifecycle benchmark");
        benchmarkRetainEntry = retain;
        return benchmarkRetainEntry;
    }

    public static boolean benchmarkLifecycleStatus() {
        if (!FabricLoader.getInstance().isModLoaded("fast_recipes_lookup_probe") || ACTIVE.get() != null)
            throw new IllegalStateException("Invalid or active lifecycle check");
        return retainEntry();
    }

    private static boolean enabled() { return BENCHMARK ? benchmarkEnabled : ENABLED; }

    /** Only the companion uses this, between completed transactions. */
    public static boolean selectBenchmarkBatching(boolean enabled) {
        if (!BENCHMARK || ENABLED || ACTIVE.get() != null)
            throw new IllegalStateException("Invalid or active batching benchmark");
        benchmarkEnabled = enabled;
        return benchmarkEnabled;
    }

    public static String benchmarkBatchingStatus() {
        if (!BENCHMARK || ACTIVE.get() != null)
            throw new IllegalStateException("Invalid or active batching benchmark");
        return "{\"batching\":" + benchmarkEnabled + ",\"recomputations\":" + batchRecomputations + "}";
    }

    // The experiment only runs on the dedicated server thread.
    private static WeakReference<RecipeManager> checkedManager = new WeakReference<>(null);
    private static boolean batchRecomputations;

    private CraftingUpdateBatch() {}

    public static void take(AbstractContainerMenu menu, Slot slot, Player player, ItemStack stack) {
        if (!enabled()) {
            slot.onTake(player, stack);
            return;
        }
        Batch previous = ACTIVE.get();
        if (previous != null) {
            clearActive();
            try {
                previous.flush();
                slot.onTake(player, stack);
            } finally {
                ACTIVE.set(previous);
            }
            return;
        }
        if (!(player instanceof ServerPlayer serverPlayer) || !supports(menu, slot, serverPlayer)) {
            slot.onTake(player, stack);
            return;
        }

        boolean reuse = reuseScope();
        Batch batch = reuse ? IDLE.checkout() : null;
        if (batch == null) {
            batch = new Batch(menu, serverPlayer.connection, batchRecomputations);
        } else {
            batch.initialize(menu, serverPlayer.connection, batchRecomputations);
        }
        ACTIVE.set(batch);
        try {
            slot.onTake(player, stack);
        } finally {
            clearActive();
            if (reuse) IDLE.finish(batch);
            else batch.flush();
        }
    }

    public static boolean defer(AbstractContainerMenu menu, Container container) {
        if (!enabled()) {
            return false;
        }
        Batch batch = ACTIVE.get();
        if (batch == null || !batch.recomputations || batch.menu != menu
                || container.getClass() != TransientCraftingContainer.class) {
            return false;
        }
        batch.pending = container;
        return true;
    }

    public static void sendPreview(ServerGamePacketListenerImpl connection, Packet<?> packet,
                                   AbstractContainerMenu menu) {
        Batch batch = enabled() ? ACTIVE.get() : null;
        // Mixed recipe sets still run every intermediate callback and advance vanilla state IDs.
        // Only the result-slot packet snapshot from this call site is coalesced.
        if (batch != null && !batch.recomputations && batch.menu == menu && batch.connection == connection
                && packet instanceof ClientboundContainerSetSlotPacket) {
            batch.preview = packet;
            return;
        }
        if (batch != null && batch.connection == connection) {
            batch.flushPreview();
        }
        connection.send(packet);
    }

    private static boolean supports(AbstractContainerMenu menu, Slot slot, ServerPlayer player) {
        if (slot.getClass() != ResultSlot.class
                || (menu.getClass() != CraftingMenu.class && menu.getClass() != InventoryMenu.class)
                || !(player.level() instanceof ServerLevel level) || !level.getServer().isSameThread()) {
            return false;
        }
        RecipeManager manager = level.getServer().getRecipeManager();
        if (manager.getClass() != RecipeManager.class) {
            return false;
        }
        if (manager != checkedManager.get()) {
            batchRecomputations = manager.getRecipes().stream()
                    .noneMatch(holder -> holder.value() instanceof CraftingRecipe recipe && !supportsRecipe(recipe));
            checkedManager = new WeakReference<>(manager);
            if (batchRecomputations) {
                LogUtils.getLogger().info("Fast Recipes crafting update experiment initialized");
            } else {
                LogUtils.getLogger().info("Fast Recipes crafting packet batching experiment initialized");
            }
        }
        return true;
    }

    private static boolean supportsRecipe(CraftingRecipe recipe) {
        Class<?> type = recipe.getClass();
        if (!type.getPackageName().equals(CraftingRecipe.class.getPackageName())) {
            return false;
        }
        // The built-in special recipes have no serialized Fabric ingredients.
        return !FABRIC_INGREDIENTS || (type != ShapedRecipe.class && type != ShapelessRecipe.class)
                || FabricRecipePredicates.hasOnlyVanillaIngredients(recipe);
    }

    private static final class Batch implements BatchStorage.Reusable {
        private AbstractContainerMenu menu;
        private ServerGamePacketListenerImpl connection;
        private boolean recomputations;
        private Container pending;
        private Packet<?> preview;

        private Batch(AbstractContainerMenu menu, ServerGamePacketListenerImpl connection, boolean recomputations) {
            initialize(menu, connection, recomputations);
        }

        private void initialize(AbstractContainerMenu menu, ServerGamePacketListenerImpl connection, boolean recomputations) {
            if (!isCleared()) throw new IllegalStateException("Reusing a live crafting scope");
            this.menu = menu;
            this.connection = connection;
            this.recomputations = recomputations;
        }

        private boolean isCleared() {
            return menu == null && connection == null && pending == null && preview == null && !recomputations;
        }

        @Override
        public void reset() {
            menu = null;
            connection = null;
            pending = null;
            preview = null;
            recomputations = false;
        }

        @Override
        public void flush() {
            if (pending != null) {
                Container container = pending;
                pending = null;
                menu.slotsChanged(container);
            }
            flushPreview();
        }

        private void flushPreview() {
            if (preview != null) {
                Packet<?> packet = preview;
                preview = null;
                if (connection.player.containerMenu == menu) {
                    connection.send(packet);
                }
            }
        }
    }
}
