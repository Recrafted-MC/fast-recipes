package dev.fastrecipes.experiment;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.function.Predicate;
import java.util.function.Supplier;
import net.minecraft.core.Holder;
import net.minecraft.world.item.crafting.CraftingInput;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.level.Level;

/**
 * Fully associative LRU: fixed entries, hash buckets and intrusive links.
 * Unconditional replacement is the qualified default; alternative policies are research-only.
 * Identity collisions are resolved by complete dimension/holder comparisons.
 */
final class HashedInputCache<T> {
    private final Map<T, Integer> ordinals = new IdentityHashMap<>();
    private final List<DynamicRecipe<T>> dynamic = new ArrayList<>();
    private final Function<T, CraftingRecipe> recipeValue;
    private final Entry<T>[] entries;
    private final int[] buckets;
    private final boolean track;
    private long hits, misses, bypasses;
    // Bounded approximate history, used ONLY to choose whether to store a verified result.
    private final int[] recentHashes;
    private final long[] recentMisses;
    private long missClock;
    // One exact, replaceable probationary entry; periodically rotate a resident.
    private final boolean probationary;
    private int probation = -1, probationReplacements;
    private static final int MAX_PROBATION_REPLACEMENTS = 16;
    private long probationReuse;
    private int size, newest = -1, oldest = -1;

    @SuppressWarnings("unchecked")
    HashedInputCache(List<T> ordered, Function<T, CraftingRecipe> recipeValue,
                     Predicate<CraftingRecipe> indexable, int capacity, boolean track, boolean admitSecondTouch, boolean probationary) {
        this.recipeValue = recipeValue;
        this.track = track;
        this.probationary = probationary;
        recentHashes = admitSecondTouch ? new int[64] : null;
        recentMisses = admitSecondTouch ? new long[64] : null;
        entries = (Entry<T>[]) new Entry<?>[capacity];
        for (int i = 0; i < capacity; i++) entries[i] = new Entry<>();
        int bucketsCount = 1;
        while (bucketsCount < capacity * 4) bucketsCount <<= 1;
        buckets = new int[bucketsCount];
        Arrays.fill(buckets, -1);
        for (int i = 0; i < ordered.size(); i++) {
            T recipe = ordered.get(i);
            if (indexable.test(recipeValue.apply(recipe))) ordinals.putIfAbsent(recipe, i);
            else dynamic.add(new DynamicRecipe<>(i, recipe));
        }
    }

    long hits() { return hits; }
    long misses() { return misses; }
    long bypasses() { return bypasses; }
    long probationReuse() { return probationReuse; }

    private void promote(int index) {
        if (probationary && probation == index) {
            probation = -1;
            probationReplacements = 0;
        }
    }

    private int victim() {
        if (!probationary) return oldest;
        if (probation >= 0 && probationReplacements < MAX_PROBATION_REPLACEMENTS) {
            probationReplacements++;
            if (track) probationReuse++;
            return probation;
        }
        probationReplacements = 0;
        return oldest;
    }

    private boolean admit(int hash) {
        if (recentHashes == null) return true;
        long now = ++missClock;
        int index = (hash ^ (hash >>> 11)) & (recentHashes.length - 1);
        long previous = recentMisses[index];
        boolean seen = previous != 0 && now - previous <= 32 && recentHashes[index] == hash;
        recentHashes[index] = hash;
        recentMisses[index] = now;
        return seen;
    }

    T find(CraftingInput input, Level level, Supplier<T> search) {
        if (input.size() > 9) {
            if (track) misses++;
            return search.get();
        }
        int hash = 0;
        int index = newest;
        if (index < 0 || !entries[index].matches(input)) {
            hash = hash(input);
            index = findIndex(input, hash);
        }
        if (index >= 0) {
            if (track) hits++;
            promote(index);
            touch(index);
            // Snapshot mutable entry fields before calling any potentially reentrant predicate.
            int ordinal = entries[index].ordinal;
            T result = entries[index].result;
            for (DynamicRecipe<T> candidate : dynamic) {
                if (candidate.ordinal() >= ordinal) break;
                if (recipeValue.apply(candidate.recipe()).matches(input, level)) return candidate.recipe();
            }
            return result;
        }

        if (track) misses++;
        boolean admitted = admit(hash);
        T result = search.get();
        Integer ordinal = result == null ? Integer.valueOf(Integer.MAX_VALUE) : ordinals.get(result);
        if (ordinal != null) {
            // The search may have nested into this same cache, so check again.
            index = findIndex(input, hash);
            if (index >= 0) {
                entries[index].ordinal = ordinal;
                entries[index].result = result;
                promote(index);
                touch(index);
            } else {
                if (!admitted) {
                    if (track) bypasses++;
                    return result;
                }
                if (size < entries.length) index = size++;
                else {
                    index = victim();
                    unlinkBucket(index);
                    detach(index);
                    if (probationary) probation = index;
                }
                Entry<T> entry = entries[index];
                entry.write(input, hash, ordinal, result);
                int bucket = bucket(hash);
                entry.bucketNext = buckets[bucket];
                buckets[bucket] = index;
                linkNewest(index);
            }
        }
        return result;
    }

    private int bucket(int hash) { return hash & (buckets.length - 1); }

    private int findIndex(CraftingInput input, int hash) {
        for (int i = buckets[bucket(hash)]; i >= 0; i = entries[i].bucketNext) {
            Entry<T> entry = entries[i];
            if (entry.hash == hash && entry.matches(input)) return i;
        }
        return -1;
    }

    private void unlinkBucket(int index) {
        int bucket = bucket(entries[index].hash);
        int previous = -1;
        for (int i = buckets[bucket]; i >= 0; i = entries[i].bucketNext) {
            if (i == index) {
                if (previous < 0) buckets[bucket] = entries[i].bucketNext;
                else entries[previous].bucketNext = entries[i].bucketNext;
                return;
            }
            previous = i;
        }
        throw new IllegalStateException("Cache entry missing from hash bucket");
    }

    private void touch(int index) {
        if (index != newest) {
            detach(index);
            linkNewest(index);
        }
    }

    private void detach(int index) {
        Entry<T> e = entries[index];
        if (e.newer >= 0) entries[e.newer].older = e.older;
        else newest = e.older;
        if (e.older >= 0) entries[e.older].newer = e.newer;
        else oldest = e.newer;
    }

    private void linkNewest(int index) {
        Entry<T> e = entries[index];
        e.newer = -1;
        e.older = newest;
        if (newest >= 0) entries[newest].newer = index;
        else oldest = index;
        newest = index;
    }

    private static Holder<?> itemAt(CraftingInput input, int slot) {
        var stack = input.getItem(slot);
        return stack.isEmpty() ? null : stack.typeHolder();
    }

    private static int hash(CraftingInput input) {
        int h = input.width() * 31 + input.height();
        for (int i = 0; i < input.size(); i++) h = 31 * h + System.identityHashCode(itemAt(input, i));
        return h ^ (h >>> 16);
    }

    private record DynamicRecipe<T>(int ordinal, T recipe) {}

    private static final class Entry<T> {
        final Holder<?>[] items = new Holder<?>[9];
        int width, height, hash, ordinal, bucketNext = -1, newer = -1, older = -1;
        T result;

        void write(CraftingInput input, int hash, int ordinal, T result) {
            width = input.width();
            height = input.height();
            this.hash = hash;
            this.ordinal = ordinal;
            this.result = result;
            for (int i = 0; i < items.length; i++) items[i] = i < input.size() ? itemAt(input, i) : null;
        }

        boolean matches(CraftingInput input) {
            if (input.width() != width || input.height() != height) return false;
            for (int i = 0; i < input.size(); i++) if (itemAt(input, i) != items[i]) return false;
            return true;
        }
    }
}
