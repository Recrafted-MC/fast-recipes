package dev.fastrecipes.benchmark;

import com.sun.management.ThreadMXBean;
import java.lang.management.ManagementFactory;

/** Server-thread-only diagnostic counters, outside the production artifact. */
public final class MenuTiming {
    private static final ThreadLocal<MenuTiming> ACTIVE = new ThreadLocal<>();
    private final ThreadMXBean bean;
    private long cpuStart, allocatedStart;
    private long cpu, allocated, clicks;
    private boolean inClick;

    private MenuTiming() {
        bean = (ThreadMXBean) ManagementFactory.getThreadMXBean();
        bean.setThreadCpuTimeEnabled(true);
        bean.setThreadAllocatedMemoryEnabled(true);
    }

    public static void start() {
        if (ACTIVE.get() != null) throw new IllegalStateException("Menu measurement already active");
        ACTIVE.set(new MenuTiming());
    }

    public static void enter() {
        var timing = ACTIVE.get();
        if (timing == null) return;
        if (timing.inClick) throw new IllegalStateException("Nested menu click");
        timing.inClick = true;
        timing.allocatedStart = timing.bean.getThreadAllocatedBytes(Thread.currentThread().threadId());
        timing.cpuStart = timing.bean.getCurrentThreadCpuTime();
    }

    public static void exit() {
        var timing = ACTIVE.get();
        if (timing == null) return;
        long end = timing.bean.getCurrentThreadCpuTime();
        long allocatedEnd = timing.bean.getThreadAllocatedBytes(Thread.currentThread().threadId());
        if (!timing.inClick || end <= timing.cpuStart || allocatedEnd < timing.allocatedStart) {
            throw new IllegalStateException("Invalid menu click counters");
        }
        timing.cpu += end - timing.cpuStart;
        timing.allocated += allocatedEnd - timing.allocatedStart;
        timing.clicks++;
        timing.inClick = false;
    }

    public static String finish() {
        var timing = ACTIVE.get();
        ACTIVE.remove();
        if (timing == null || timing.inClick || timing.clicks == 0) {
            throw new IllegalStateException("Missing or incomplete menu click measurement");
        }
        return "{\"menu_cpu_ns\":" + timing.cpu + ",\"menu_allocated_bytes\":" + timing.allocated
                + ",\"menu_clicks\":" + timing.clicks + "}";
    }
}
