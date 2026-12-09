package dev.fastrecipes.experiment;

import java.util.concurrent.atomic.AtomicReference;

public final class BatchStorageVerification {
    private static final class Scope implements BatchStorage.Reusable {
        Object menu, connection, pending, preview;
        boolean recomputations;
        Runnable callback;
        int flushes;
        Scope() { initialize(); }
        void initialize() {
            menu = new Object(); connection = new Object();
            pending = new Object(); preview = new Object();
            recomputations = true;
        }
        @Override public void flush() { flushes++; if (callback != null) callback.run(); }
        @Override public void reset() {
            menu = connection = pending = preview = null;
            recomputations = false;
            callback = null;
        }
        boolean empty() {
            return menu == null && connection == null && pending == null && preview == null
                    && !recomputations && callback == null;
        }
    }
    private static void require(boolean value) {
        if (!value) throw new AssertionError("Batch storage invariant failed");
    }
    public static void main(String[] args) throws InterruptedException {
        BatchStorage<Scope> storage = new BatchStorage<>();
        require(storage.checkout() == null);
        Scope outer = new Scope();
        storage.finish(outer);
        require(outer.empty() && outer.flushes == 1);
        require(storage.checkout() == outer && storage.checkout() == null);
        outer.initialize();
        Scope nested = new Scope();
        outer.callback = () -> {
            require(storage.checkout() == null);
            require(!outer.empty());
            storage.finish(nested);
            require(nested.empty() && storage.peek() == nested);
        };
        storage.finish(outer);
        require(storage.peek() == outer && outer.empty() && nested.empty());
        require(storage.checkout() == outer);
        outer.initialize();
        var failure = new IllegalStateException("flush failure");
        outer.callback = () -> { throw failure; };
        try {
            storage.finish(outer);
            throw new AssertionError("Expected flush exception");
        } catch (IllegalStateException ex) { require(ex == failure); }
        require(storage.peek() == outer && outer.empty());
        AtomicReference<Throwable> threadFailure = new AtomicReference<>();
        Thread worker = new Thread(() -> {
            try {
                require(storage.checkout() == null);
                Scope other = new Scope();
                storage.finish(other);
                require(storage.peek() == other && other.empty());
                storage.clear();
            } catch (Throwable ex) { threadFailure.set(ex); }
        });
        worker.start(); worker.join();
        require(threadFailure.get() == null && storage.peek() == outer);
        storage.clear();
        require(storage.peek() == null && storage.checkout() == null);
        System.out.println("Batch storage reuse, reentry, flush failure, reset and thread isolation passed");
    }
}
