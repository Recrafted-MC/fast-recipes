package dev.fastrecipes.batchprobe;

import java.lang.management.ManagementFactory;
import java.lang.management.ThreadMXBean;

/** Only packaged in the opt-in hook diagnostic mod. No production dependency. */
public final class BatchHookProbe {
    public enum Hook {
        TAKE, VANILLA_TAKE, SUPPORTS, DEFER, PREVIEW, DIRECT_SEND, FLUSH, FLUSH_PREVIEW, FLUSH_SEND
    }

    private static final ThreadLocal<State> ACTIVE = new ThreadLocal<>();
    private static final Hook[] HOOKS = Hook.values();
    private static final class State {
        final boolean timed;
        final ThreadMXBean clock;
        final long[] calls = new long[HOOKS.length];
        final long[] inclusive = new long[HOOKS.length];
        final long[] exclusive = new long[HOOKS.length];
        final int[] stack = new int[128];
        final long[] starts = new long[128];
        final long[] children = new long[128];
        int depth, maxDepth;
        long scopes, deferred;
        State(boolean timed) {
            this.timed = timed;
            clock = timed ? ManagementFactory.getThreadMXBean() : null;
            if (timed && !clock.isCurrentThreadCpuTimeSupported())
                throw new IllegalStateException("Thread CPU clock unavailable");
            if (timed && !clock.isThreadCpuTimeEnabled()) clock.setThreadCpuTimeEnabled(true);
        }
    }

    private BatchHookProbe() {}

    public static String start(String mode) {
        if (ACTIVE.get() != null || !("counts".equals(mode) || "timed".equals(mode)))
            throw new IllegalStateException("Invalid or overlapping hook diagnostic");
        ACTIVE.set(new State("timed".equals(mode)));
        return "{\"mode\":\"" + mode + "\"}";
    }

    public static void enter(Hook hook) {
        State s = ACTIVE.get();
        if (s == null) return;
        int i = s.depth++;
        if (i >= s.stack.length) throw new IllegalStateException("Hook stack overflow");
        s.maxDepth = Math.max(s.maxDepth, s.depth);
        s.stack[i] = hook.ordinal();
        s.children[i] = 0;
        s.calls[hook.ordinal()]++;
        if (s.timed) s.starts[i] = s.clock.getCurrentThreadCpuTime();
    }

    public static void exit(Hook hook) {
        State s = ACTIVE.get();
        if (s == null) return;
        int i = --s.depth;
        if (i < 0 || s.stack[i] != hook.ordinal())
            throw new IllegalStateException("Unbalanced hook diagnostic: " + hook);
        if (s.timed) {
            long elapsed = s.clock.getCurrentThreadCpuTime() - s.starts[i];
            if (elapsed < s.children[i]) throw new IllegalStateException("Invalid nested clock");
            s.inclusive[hook.ordinal()] += elapsed;
            s.exclusive[hook.ordinal()] += elapsed - s.children[i];
            if (i > 0) s.children[i - 1] += elapsed;
        }
    }

    public static void scopeCreated() {
        State s = ACTIVE.get();
        if (s != null) s.scopes++;
    }

    public static void deferResult(boolean value) {
        State s = ACTIVE.get();
        if (s != null && value) s.deferred++;
    }

    public static String finish() {
        State s = ACTIVE.get();
        ACTIVE.remove();
        if (s == null || s.depth != 0)
            throw new IllegalStateException("Missing or unbalanced hook diagnostic");
        StringBuilder out = new StringBuilder("{\"mode\":\"")
                .append(s.timed ? "timed" : "counts").append("\",\"scopes\":").append(s.scopes)
                .append(",\"deferred\":").append(s.deferred)
                .append(",\"max_depth\":").append(s.maxDepth).append(",\"hooks\":{");
        for (Hook h : HOOKS) {
            int i = h.ordinal();
            if (i > 0) out.append(',');
            out.append('"').append(h.name().toLowerCase(java.util.Locale.ROOT))
                    .append("\":{\"calls\":").append(s.calls[i])
                    .append(",\"inclusive_cpu_ns\":").append(s.inclusive[i])
                    .append(",\"exclusive_cpu_ns\":").append(s.exclusive[i]).append('}');
        }
        return out.append("}}").toString();
    }
}
