package dev.fastrecipes.probe;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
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
}
