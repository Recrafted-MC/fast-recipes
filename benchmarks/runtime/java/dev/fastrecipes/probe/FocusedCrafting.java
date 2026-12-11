package dev.fastrecipes.probe;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import dev.fastrecipes.experiment.PairedCraftingAccess;
import dev.fastrecipes.experiment.CraftingUpdateBatch;
import com.sun.management.ThreadMXBean;
import java.lang.management.ManagementFactory;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.stats.Stats;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.InventoryMenu;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

/** Bounded real-menu feasibility driver. Included only in the lookup companion. */
public final class FocusedCrafting {
    private FocusedCrafting() {}

    private static ServerPlayer player(CommandSourceStack source) {
        if (!Boolean.getBoolean("fastrecipes.focusedCrafting")
                || !Boolean.getBoolean("fastrecipes.benchmarkBatching")
                || source.getEntity() != null || !source.getServer().isSameThread())
            throw new IllegalStateException("Focused crafting requires the isolated benchmark flags and server thread");
        var players = source.getServer().getPlayerList().getPlayers();
        if (players.size() != 1 || players.getFirst().containerMenu.getClass() != InventoryMenu.class)
            throw new IllegalStateException("Expected one connected player with the actual inventory menu");
        return players.getFirst();
    }

    private static JsonObject stack(ItemStack stack) {
        var out = new JsonObject();
        out.addProperty("item", stack.isEmpty() ? "minecraft:air" : BuiltInRegistries.ITEM.getKey(stack.getItem()).toString());
        out.addProperty("count", stack.getCount());
        return out;
    }

    public static String state(CommandSourceStack source) {
        var player = player(source);
        var menu = player.containerMenu;
        var out = new JsonObject();
        out.addProperty("menu", menu.getClass().getSimpleName());
        out.addProperty("state_id", menu.getStateId());
        out.add("carried", stack(menu.getCarried()));
        var slots = new JsonArray();
        for (var slot : menu.slots) slots.add(stack(slot.getItem()));
        out.add("slots", slots);
        out.addProperty("planks_crafted", player.getStats().getValue(Stats.ITEM_CRAFTED.get(Items.OAK_PLANKS)));
        out.addProperty("tables_crafted", player.getStats().getValue(Stats.ITEM_CRAFTED.get(Items.CRAFTING_TABLE)));
        return out.toString();
    }

    public static String run(CommandSourceStack source, boolean quick, int clicks, boolean timed) {
        var player = player(source);
        var menu = player.containerMenu;
        if (clicks < 1 || clicks > 16 || (quick && clicks != 1)
                || !menu.getCarried().isEmpty()
                || !menu.getSlot(0).getItem().is(quick ? Items.CRAFTING_TABLE : Items.OAK_PLANKS))
            throw new IllegalStateException("Invalid prepared result or bounded click count");
        var action = quick ? ContainerInput.QUICK_MOVE : ContainerInput.PICKUP;
        // No per-click timing; trace runs use timed=false. Broadcast keeps the
        // connected client synchronized but does not emulate packet dispatch.
        ThreadMXBean bean = null;
        long tid = Thread.currentThread().threadId(), cpu = 0, allocated = 0;
        if (timed) {
            bean = (ThreadMXBean) ManagementFactory.getThreadMXBean();
            bean.setThreadCpuTimeEnabled(true);
            bean.setThreadAllocatedMemoryEnabled(true);
            allocated = bean.getThreadAllocatedBytes(tid);
            cpu = bean.getCurrentThreadCpuTime();
        }
        for (int i = 0; i < clicks; i++) {
            menu.clicked(0, 0, action, player);
            menu.broadcastChanges();
        }
        if (timed) {
            cpu = bean.getCurrentThreadCpuTime() - cpu;
            allocated = bean.getThreadAllocatedBytes(tid) - allocated;
            if (cpu <= 0 || allocated < 0) throw new IllegalStateException("Invalid focused timing");
        }
        if (player.containerMenu != menu) throw new IllegalStateException("Active menu changed");
        var out = new JsonObject();
        out.addProperty("clicks", clicks);
        out.addProperty("timed", timed);
        out.addProperty("cpu_ns", cpu);
        out.addProperty("allocated_bytes", allocated);
        return out.toString();
    }

    private static void check(boolean condition, String message) {
        if (!condition) throw new IllegalStateException(message);
    }

    private static boolean empty(InventoryMenu menu) {
        return menu.getCarried().isEmpty() && menu.slots.stream().allMatch(slot -> slot.getItem().isEmpty());
    }

    private static int lookups(PairedCraftingAccess access) {
        return JsonParser.parseString(access.fastrecipes$benchmarkArmStatus()).getAsJsonObject()
                .get("lookup_calls").getAsInt();
    }

    /** Repeated prepared result-taking segments on the same real connected menu.
     * Reset/setup have separate clocks; no subtraction of estimated overhead.
     * Only A/A, bounded to four segments per command. */
    public static String calibration(CommandSourceStack source, boolean quick, int segments) {
        return segments(source, quick, quick ? 64 : 8, quick ? 4 : 1, segments, false, false);
    }

    public static String intensity(CommandSourceStack source, int crafts, int slots, boolean quick, int segments, boolean enabled) {
        check(Boolean.getBoolean("fastrecipes.focusedIntensity"), "Intensity flag missing");
        check((!quick && crafts == 8 && slots == 1) || (quick && ((slots == 4 && (crafts == 1 || crafts == 4 || crafts == 16 || crafts == 64)) || (slots == 1 && crafts == 64))), "Invalid screen workload");
        return segments(source, quick, crafts, slots, segments, true, enabled);
    }

    private static String segments(CommandSourceStack source, boolean quick, int crafts, int slots, int segments, boolean screen, boolean enabled) {
        var player = player(source);
        var menu = (InventoryMenu) player.containerMenu;
        var access = (PairedCraftingAccess) source.getServer().getRecipeManager();
        var status = JsonParser.parseString(CraftingUpdateBatch.benchmarkBatchingStatus()).getAsJsonObject();
        check(status.get("batching").getAsBoolean() == enabled && (screen || !status.get("recomputations").getAsBoolean()),
                "Wrong batching selector or calibration capability");
        check(segments >= 1 && segments <= 4 && empty(menu), "Invalid calibration entry");
        var arm = JsonParser.parseString(access.fastrecipes$benchmarkArmStatus()).getAsJsonObject();
        check(arm.get("mode").getAsString().equals("adaptive-hashed") && arm.get("capacity").getAsInt() == 16,
                "Calibration requires hash16 arm");
        var bean = (ThreadMXBean) ManagementFactory.getThreadMXBean();
        bean.setThreadCpuTimeEnabled(true);
        bean.setThreadAllocatedMemoryEnabled(true);
        long tid = Thread.currentThread().threadId();
        var rows = new JsonArray();
        var floor = new JsonArray();
        for (int i = 0; i < 16; i++) {
            long a = bean.getCurrentThreadCpuTime();
            floor.add(bean.getCurrentThreadCpuTime() - a);
        }
        var ingredient = slots == 4 ? Items.OAK_PLANKS : Items.OAK_LOG;
        var product = slots == 4 ? Items.CRAFTING_TABLE : Items.OAK_PLANKS;
        int units = slots == 4 ? 1 : 4;
        int clicks = quick ? 1 : crafts;
        var action = quick ? ContainerInput.QUICK_MOVE : ContainerInput.PICKUP;
        var stat = Stats.ITEM_CRAFTED.get(product);
        for (int segment = 0; segment < segments; segment++) {
            check(empty(menu), "Dirty segment entry");
            int statBefore = player.getStats().getValue(stat);
            int lookupBefore = lookups(access);
            long setupAllocated = bean.getThreadAllocatedBytes(tid);
            long setupCpu = bean.getCurrentThreadCpuTime();
            for (int slot = 1; slot <= slots; slot++)
                menu.getSlot(slot).set(new ItemStack(ingredient, crafts));
            menu.broadcastChanges();
            setupCpu = bean.getCurrentThreadCpuTime() - setupCpu;
            setupAllocated = bean.getThreadAllocatedBytes(tid) - setupAllocated;
            check(menu.getSlot(0).getItem().is(product)
                    && menu.getSlot(0).getItem().getCount() == units, "Wrong prepared preview");
            for (int slot = 1; slot <= slots; slot++)
                check(menu.getSlot(slot).getItem().is(ingredient)
                        && menu.getSlot(slot).getItem().getCount() == crafts, "Wrong prepared ingredient");
            int lookupPrepared = lookups(access);
            int stateBefore = menu.getStateId();
            long allocated = bean.getThreadAllocatedBytes(tid);
            long cpu = bean.getCurrentThreadCpuTime();
            for (int i = 0; i < clicks; i++) {
                menu.clicked(0, 0, action, player);
                menu.broadcastChanges();
            }
            cpu = bean.getCurrentThreadCpuTime() - cpu;
            allocated = bean.getThreadAllocatedBytes(tid) - allocated;
            int stateDelta = (menu.getStateId() - stateBefore) & 32767;
            int lookupTaken = lookups(access);
            int crafted = player.getStats().getValue(stat) - statBefore;
            check(crafted == crafts * units, "Wrong crafted statistics");
            check(lookupTaken - lookupPrepared == crafts * (quick && enabled ? 2 : slots + 1), "Result-taking lookup count changed");
            if (screen && quick && enabled) {
                var capability = JsonParser.parseString(CraftingUpdateBatch.benchmarkBatchingStatus()).getAsJsonObject();
                check(capability.get("recomputations").getAsBoolean(), "Stock capability missing");
            }
            check(menu.getSlot(0).getItem().isEmpty(), "Unexpected remaining preview");
            for (int slot = 1; slot <= 4; slot++)
                check(menu.getSlot(slot).getItem().isEmpty(), "Unexpected remaining ingredients");
            int output = 0;
            for (int slot = 5; slot < menu.slots.size(); slot++) {
                var item = menu.getSlot(slot).getItem();
                if (!item.isEmpty()) {
                    check(quick && item.is(product), "Unexpected inventory output");
                    output += item.getCount();
                }
            }
            check(quick ? output == crafts * units && menu.getCarried().isEmpty()
                        : output == 0 && menu.getCarried().is(product) && menu.getCarried().getCount() == crafts * 4,
                    "Wrong result output");
            long resetAllocated = bean.getThreadAllocatedBytes(tid);
            long resetCpu = bean.getCurrentThreadCpuTime();
            if (quick) {
                for (int slot = 5; slot < menu.slots.size(); slot++)
                    if (!menu.getSlot(slot).getItem().isEmpty()) menu.getSlot(slot).set(ItemStack.EMPTY);
            } else {
                menu.setCarried(ItemStack.EMPTY);
            }
            menu.broadcastChanges();
            resetCpu = bean.getCurrentThreadCpuTime() - resetCpu;
            resetAllocated = bean.getThreadAllocatedBytes(tid) - resetAllocated;
            check(empty(menu) && player.containerMenu == menu, "Dirty segment exit");
            check(cpu > 0 && allocated >= 0 && setupCpu > 0 && setupAllocated >= 0
                    && resetCpu > 0 && resetAllocated >= 0, "Invalid segment counters");
            var row = new JsonObject();
            row.addProperty("cpu_ns", cpu);
            row.addProperty("allocated_bytes", allocated);
            row.addProperty("setup_cpu_ns", setupCpu);
            row.addProperty("setup_allocated_bytes", setupAllocated);
            row.addProperty("reset_cpu_ns", resetCpu);
            row.addProperty("reset_allocated_bytes", resetAllocated);
            row.addProperty("lookups", lookupTaken - lookupPrepared);
            row.addProperty("setup_lookups", lookupPrepared - lookupBefore);
            row.addProperty("reset_lookups", lookups(access) - lookupTaken);
            row.addProperty("state_id_delta", stateDelta);
            row.addProperty("crafted_stat_delta", crafted);
            row.addProperty("crafts", crafts);
            row.addProperty("clicks", clicks);
            rows.add(row);
        }
        var result = new JsonObject();
        result.addProperty("arm", arm.get("arm").getAsInt());
        result.addProperty("quick", quick);
        result.addProperty("segments", segments);
        if (screen) {
            result.addProperty("enabled", enabled);
            result.addProperty("crafts", crafts);
            result.addProperty("slots", slots);
        }
        result.add("timer_floor_ns", floor);
        result.add("rows", rows);
        result.addProperty("clean", true);
        return result.toString();
    }
}
