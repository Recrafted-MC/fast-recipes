package dev.fastrecipes.experiment;

/** One detached, empty scope per thread. Never lend an active or flushing scope. */
final class BatchStorage<T extends BatchStorage.Reusable> {
    interface Reusable {
        void flush();
        void reset();
    }

    private final ThreadLocal<T> idle = new ThreadLocal<>();

    T checkout() {
        T value = idle.get();
        if (value != null) idle.set(null);
        return value;
    }

    // Called only after ACTIVE was cleared. A callback during flush may borrow
    // a different scope; the currently flushing value is still checked out.
    void finish(T value) {
        try {
            value.flush();
        } finally {
            value.reset();
            // If a reentrant flush returned another idle scope, replace it.
            // Both are cleared; retain at most one.
            idle.set(value);
        }
    }

    T peek() { return idle.get(); }
    void clear() { idle.remove(); }
}
