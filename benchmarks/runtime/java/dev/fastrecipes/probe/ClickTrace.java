package dev.fastrecipes.probe;

import com.mojang.logging.LogUtils;
import java.util.ArrayDeque;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ContainerInput;

/** Diagnostic-only server-thread trace. Never used by the production mod. */
public final class ClickTrace {
    private static final ThreadLocal<ClickTrace> ACTIVE = new ThreadLocal<>();
    private final ArrayDeque<Long> pending = new ArrayDeque<>();
    private long sequence, completed, resultClicks;

    public static void start() {
        if (ACTIVE.get() != null) throw new IllegalStateException("Click trace already active");
        ACTIVE.set(new ClickTrace());
    }

    private static String snapshot(AbstractContainerMenu menu) {
        var out = new StringBuilder("state=").append(menu.getStateId())
                .append(" carried=").append(menu.getCarried()).append(" slots=[");
        for (int i = 0; i < menu.slots.size(); i++) {
            var item = menu.getSlot(i).getItem();
            if (!item.isEmpty()) out.append(i).append('=').append(item).append(';');
        }
        return out.append(']').toString();
    }

    public static void enter(AbstractContainerMenu menu, int slot, int button, ContainerInput type, Player player) {
        var trace = ACTIVE.get();
        if (trace == null) return;
        long id = ++trace.sequence;
        trace.pending.push(id);
        LogUtils.getLogger().info("FR_CLICK enter id={} player={} menu={} slot={} button={} action={} {}",
                id, player.getName().getString(), menu.getClass().getSimpleName(), slot, button, type, snapshot(menu));
    }

    public static void exit(AbstractContainerMenu menu, int slot, int button, ContainerInput type, Player player) {
        var trace = ACTIVE.get();
        if (trace == null) return;
        if (trace.pending.isEmpty()) throw new IllegalStateException("Unmatched click return");
        long id = trace.pending.pop();
        trace.completed++;
        if (slot == 0 && type.ordinal() == 1) trace.resultClicks++;
        LogUtils.getLogger().info("FR_CLICK return id={} player={} menu={} slot={} button={} action={} {}",
                id, player.getName().getString(), menu.getClass().getSimpleName(), slot, button, type, snapshot(menu));
    }

    public static String status(String phase) {
        var trace = ACTIVE.get();
        if (trace == null) throw new IllegalStateException("Click trace not active");
        String state = "{\"entered\":" + trace.sequence + ",\"completed\":" + trace.completed
                + ",\"result_clicks\":" + trace.resultClicks + ",\"pending\":" + trace.pending.size() + "}";
        LogUtils.getLogger().info("FR_CLICK mark {} {}", phase, state);
        return state;
    }

    public static String finish() {
        String result = status("finish");
        ACTIVE.remove();
        return result;
    }
}
