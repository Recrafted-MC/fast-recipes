package dev.fastrecipes.benchmark;

import dev.fastrecipes.probe.MenuTiming;
import dev.fastrecipes.probe.ClickTrace;
import dev.fastrecipes.experiment.PairedCraftingAccess;
import net.minecraft.world.inventory.InventoryMenu;
import net.minecraft.world.inventory.CraftingMenu;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.BoolArgumentType;
import com.sun.management.ThreadMXBean;
import dev.fastrecipes.experiment.CraftingLookup;
import dev.fastrecipes.experiment.CraftingLookup.Mode;
import java.lang.management.ManagementFactory;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.crafting.CraftingRecipe;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.crafting.CraftingInput;
import net.minecraft.world.item.crafting.RecipeHolder;
import net.minecraft.world.item.crafting.RecipeManager;
import net.minecraft.world.item.crafting.RecipeMap;
import net.minecraft.world.item.crafting.RecipeType;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(Commands.class)
abstract class LookupProbeMixin {
    @Unique
    private static final int fastrecipes$pairedChunkRepeats = 8;

    @Unique
    private static final Map<RecipeManager, Map<String, PairedLookup>> fastrecipes$pairedLookups = new WeakHashMap<>();

    @Shadow
    public abstract CommandDispatcher<CommandSourceStack> getDispatcher();

    @Inject(method = "<init>", at = @At("RETURN"))
    private void fastrecipes$registerProbe(CallbackInfo callback) {
        getDispatcher().register(Commands.literal("fastrecipes_lookup_probe")
                .requires(source -> source.getEntity() == null)
                .then(Commands.argument("repeats", IntegerArgumentType.integer(1, 1024))
                        .executes(context -> fastrecipes$measure(context.getSource(),
                                IntegerArgumentType.getInteger(context, "repeats")))));
        var pair = Commands.literal("fastrecipes_lookup_pair")
                .requires(source -> source.getEntity() == null);
        pair.then(Commands.argument("mode", com.mojang.brigadier.arguments.StringArgumentType.word())
                .then(Commands.argument("repeats", IntegerArgumentType.integer(1, 16384))
                        .then(Commands.argument("candidateFirst", BoolArgumentType.bool())
                                .executes(context -> fastrecipes$measurePair(context.getSource(),
                                        com.mojang.brigadier.arguments.StringArgumentType.getString(context, "mode"),
                                        IntegerArgumentType.getInteger(context, "repeats"),
                                        BoolArgumentType.getBool(context, "candidateFirst"), "original", 1))
                                .then(Commands.argument("trace", com.mojang.brigadier.arguments.StringArgumentType.word())
                                        .then(Commands.argument("capacity", IntegerArgumentType.integer(1, 16))
                                                .executes(context -> fastrecipes$measurePair(context.getSource(),
                                                        com.mojang.brigadier.arguments.StringArgumentType.getString(context, "mode"),
                                                        IntegerArgumentType.getInteger(context, "repeats"),
                                                        BoolArgumentType.getBool(context, "candidateFirst"),
                                                        com.mojang.brigadier.arguments.StringArgumentType.getString(context, "trace"),
                                                        IntegerArgumentType.getInteger(context, "capacity"))))))));
        getDispatcher().register(pair);
        getDispatcher().register(Commands.literal("fastrecipes_select_arm")
                .requires(source -> source.getEntity() == null)
                .then(Commands.argument("arm", IntegerArgumentType.integer(0, 1))
                        .then(Commands.argument("mode", com.mojang.brigadier.arguments.StringArgumentType.word())
                                .then(Commands.argument("capacity", IntegerArgumentType.integer(1, 16))
                                        .executes(context -> {
                                            var source = context.getSource();
                                            try {
                                            var players = source.getServer().getPlayerList().getPlayers();
                                            if (players.size() != 1) throw new IllegalStateException("Expected one benchmark player");
                                            var menu = players.getFirst().containerMenu;
                                            if (!(menu instanceof InventoryMenu || menu instanceof CraftingMenu) || !menu.getCarried().isEmpty()
                                                    || menu.slots.stream().anyMatch(slot -> !slot.getItem().isEmpty())) {
                                                throw new IllegalStateException("Arm switch requires an empty crafting menu: " + menu.getClass().getName() + " carried=" + menu.getCarried() + " occupied=" + menu.slots.stream().filter(slot -> !slot.getItem().isEmpty()).map(slot -> slot.getItem().toString()).toList());
                                            }
                                            String name = com.mojang.brigadier.arguments.StringArgumentType.getString(context, "mode");
                                            Mode mode = Mode.parse(name);
                                            if (!mode.id().equals(name)) throw new IllegalArgumentException("Unknown mode");
                                            var access = (PairedCraftingAccess) source.getServer().getRecipeManager();
                                            access.fastrecipes$selectBenchmarkArm(IntegerArgumentType.getInteger(context, "arm"),
                                                    mode, IntegerArgumentType.getInteger(context, "capacity"));
                                            source.sendSuccess(() -> Component.literal(access.fastrecipes$benchmarkArmStatus()), false);
                                            return 1;
                                            } catch (RuntimeException | LinkageError failure) {
                                                com.mojang.logging.LogUtils.getLogger().error("FR_ARM selection failed", failure);
                                                var error = new com.google.gson.JsonObject();
                                                error.addProperty("error", failure.toString());
                                                source.sendSuccess(() -> Component.literal(error.toString()), false);
                                                return 0;
                                            }
                                        })))));
        getDispatcher().register(Commands.literal("fastrecipes_batch_arm")
                .requires(source -> source.getEntity() == null)
                .then(Commands.argument("enabled", com.mojang.brigadier.arguments.BoolArgumentType.bool())
                        .executes(context -> {
                            var source = context.getSource();
                            var players = source.getServer().getPlayerList().getPlayers();
                            if (players.size() != 1) throw new IllegalStateException("Expected one benchmark player");
                            var menu = players.getFirst().containerMenu;
                            if (!(menu instanceof InventoryMenu || menu instanceof CraftingMenu) || !menu.getCarried().isEmpty()
                                    || menu.slots.stream().anyMatch(slot -> !slot.getItem().isEmpty()))
                                throw new IllegalStateException("Batch switch requires empty crafting menu");
                            boolean selected = dev.fastrecipes.experiment.CraftingUpdateBatch.selectBenchmarkBatching(
                                    com.mojang.brigadier.arguments.BoolArgumentType.getBool(context, "enabled"));
                            source.sendSuccess(() -> Component.literal("{\"batching\":" + selected + "}"), false);
                            return 1;
                        })));
        getDispatcher().register(Commands.literal("fastrecipes_batch_status")
                .requires(source -> source.getEntity() == null)
                .executes(context -> {
                    var status = dev.fastrecipes.experiment.CraftingUpdateBatch.benchmarkBatchingStatus();
                    context.getSource().sendSuccess(() -> Component.literal(status), false);
                    return 1;
                }));
        getDispatcher().register(Commands.literal("fastrecipes_arm_status")
                .requires(source -> source.getEntity() == null)
                .executes(context -> {
                    var source = context.getSource();
                    var access = (PairedCraftingAccess) source.getServer().getRecipeManager();
                    source.sendSuccess(() -> Component.literal(access.fastrecipes$benchmarkArmStatus()), false);
                    return 1;
                }));
        getDispatcher().register(Commands.literal("fastrecipes_arm_audit")
                .requires(source -> source.getEntity() == null)
                .executes(context -> {
                    var source = context.getSource();
                    var access = (PairedCraftingAccess) source.getServer().getRecipeManager();
                    source.sendSuccess(() -> Component.literal(access.fastrecipes$benchmarkIsolationAudit()), false);
                    return 1;
                }));
        getDispatcher().register(Commands.literal("fastrecipes_click_trace_start")
                .requires(source -> source.getEntity() == null)
                .executes(context -> { ClickTrace.start(); return 1; }));
        getDispatcher().register(Commands.literal("fastrecipes_click_trace_mark")
                .requires(source -> source.getEntity() == null)
                .then(Commands.argument("phase", com.mojang.brigadier.arguments.StringArgumentType.word())
                        .executes(context -> {
                            String result = ClickTrace.status(com.mojang.brigadier.arguments.StringArgumentType.getString(context, "phase"));
                            context.getSource().sendSuccess(() -> Component.literal(result), false);
                            return 1;
                        })));
        getDispatcher().register(Commands.literal("fastrecipes_click_snapshot")
                .requires(source -> source.getEntity() == null)
                .executes(context -> {
                    var source = context.getSource();
                    var players = source.getServer().getPlayerList().getPlayers();
                    if (players.size() != 1) throw new IllegalStateException("Expected one diagnostic player");
                    var menu = players.getFirst().containerMenu;
                    var snapshot = new com.google.gson.JsonObject();
                    snapshot.addProperty("menu", menu.getClass().getSimpleName());
                    snapshot.addProperty("state_id", menu.getStateId());
                    snapshot.addProperty("result_count", menu.getSlot(0).getItem().getCount());
                    snapshot.addProperty("slots", ClickTrace.snapshot(menu));
                    snapshot.add("clicks", com.google.gson.JsonParser.parseString(ClickTrace.status("snapshot")));
                    source.sendSuccess(() -> Component.literal(snapshot.toString()), false);
                    return 1;
                }));
        getDispatcher().register(Commands.literal("fastrecipes_click_trace_finish")
                .requires(source -> source.getEntity() == null)
                .executes(context -> {
                    String result = ClickTrace.finish();
                    context.getSource().sendSuccess(() -> Component.literal(result), false);
                    return 1;
                }));
        getDispatcher().register(Commands.literal("fastrecipes_focus_state")
                .requires(source -> source.getEntity() == null && Boolean.getBoolean("fastrecipes.focusedCrafting"))
                .executes(context -> {
                    var source = context.getSource();
                    String result = dev.fastrecipes.probe.FocusedCrafting.state(source);
                    source.sendSuccess(() -> Component.literal(result), false);
                    return 1;
                }));
        getDispatcher().register(Commands.literal("fastrecipes_focus_take")
                .requires(source -> source.getEntity() == null && Boolean.getBoolean("fastrecipes.focusedCrafting"))
                .then(Commands.argument("quick", BoolArgumentType.bool())
                        .then(Commands.argument("clicks", IntegerArgumentType.integer(1, 16))
                                .then(Commands.argument("timed", BoolArgumentType.bool())
                                        .executes(context -> {
                                            var source = context.getSource();
                                            String result = dev.fastrecipes.probe.FocusedCrafting.run(source,
                                                    BoolArgumentType.getBool(context, "quick"),
                                                    IntegerArgumentType.getInteger(context, "clicks"),
                                                    BoolArgumentType.getBool(context, "timed"));
                                            source.sendSuccess(() -> Component.literal(result), false);
                                            return 1;
                                        })))));
        getDispatcher().register(Commands.literal("fastrecipes_focus_calibrate")
                .requires(source -> source.getEntity() == null && Boolean.getBoolean("fastrecipes.focusedCrafting"))
                .then(Commands.argument("quick", BoolArgumentType.bool())
                        .then(Commands.argument("segments", IntegerArgumentType.integer(1, 4))
                                .executes(context -> {
                                    var source = context.getSource();
                                    String result = dev.fastrecipes.probe.FocusedCrafting.calibration(source,
                                            BoolArgumentType.getBool(context, "quick"),
                                            IntegerArgumentType.getInteger(context, "segments"));
                                    source.sendSuccess(() -> Component.literal(result), false);
                                    return 1;
                                }))));
        getDispatcher().register(Commands.literal("fastrecipes_focus_intensity")
                .requires(source -> source.getEntity() == null && Boolean.getBoolean("fastrecipes.focusedIntensity"))
                .then(Commands.argument("crafts", IntegerArgumentType.integer(1, 64))
                        .then(Commands.argument("slots", IntegerArgumentType.integer(1, 4))
                                .then(Commands.argument("quick", BoolArgumentType.bool())
                                        .then(Commands.argument("segments", IntegerArgumentType.integer(1, 4))
                                                .then(Commands.argument("enabled", BoolArgumentType.bool())
                                                        .executes(context -> {
                                                            var source = context.getSource();
                                                            String result = dev.fastrecipes.probe.FocusedCrafting.intensity(source,
                                                                    IntegerArgumentType.getInteger(context, "crafts"),
                                                                    IntegerArgumentType.getInteger(context, "slots"),
                                                                    BoolArgumentType.getBool(context, "quick"),
                                                                    IntegerArgumentType.getInteger(context, "segments"),
                                                                    BoolArgumentType.getBool(context, "enabled"));
                                                            source.sendSuccess(() -> Component.literal(result), false);
                                                            return 1;
                                                        })))))));
        getDispatcher().register(Commands.literal("fastrecipes_menu_start")
                .requires(source -> source.getEntity() == null)
                .executes(context -> { MenuTiming.start(); return 1; }));
        getDispatcher().register(Commands.literal("fastrecipes_menu_finish")
                .requires(source -> source.getEntity() == null)
                .executes(context -> {
                    String result = MenuTiming.finish();
                    context.getSource().sendSuccess(() -> Component.literal(result), false);
                    return 1;
                }));
    }

    @Unique
    private static int fastrecipes$measure(CommandSourceStack source, int repeats) {
        ServerLevel level = source.getServer().overworld();
        var recipes = source.getServer().getRecipeManager();
        var inputs = new ArrayList<CraftingInput>();
        var expected = new ArrayList<String>();
        for (int count = 8; count > 0; count--) {
            inputs.add(CraftingInput.of(1, 1, List.of(new ItemStack(Items.OAK_LOG, count))));
            expected.add("minecraft:oak_planks");
        }
        for (int count = 4; count > 0; count--) {
            inputs.add(CraftingInput.of(2, 2, List.of(new ItemStack(Items.OAK_PLANKS, count),
                    new ItemStack(Items.OAK_PLANKS, count), new ItemStack(Items.OAK_PLANKS, count),
                    new ItemStack(Items.OAK_PLANKS, count))));
            expected.add("minecraft:crafting_table");
        }
        inputs.add(CraftingInput.of(2, 2, List.of(new ItemStack(Items.BEDROCK),
                new ItemStack(Items.OAK_PLANKS), new ItemStack(Items.OAK_PLANKS), new ItemStack(Items.OAK_PLANKS))));
        expected.add("");
        CraftingInput[] trace = inputs.toArray(CraftingInput[]::new);
        int expectedChecksum = 0;
        for (int index = 0; index < trace.length; index++) {
            var result = recipes.getRecipeFor(RecipeType.CRAFTING, trace[index], level).orElse(null);
            String id = result == null ? "" : result.id().identifier().toString();
            if (!id.equals(expected.get(index))) {
                throw new IllegalStateException("Lookup " + index + " expected '" + expected.get(index)
                        + "' but selected '" + id + "'");
            }
            expectedChecksum += System.identityHashCode(result);
        }

        var bean = (ThreadMXBean) ManagementFactory.getThreadMXBean();
        long thread = Thread.currentThread().threadId();
        bean.setThreadCpuTimeEnabled(true);
        bean.setThreadAllocatedMemoryEnabled(true);
        long allocatedBefore = bean.getThreadAllocatedBytes(thread);
        long cpuBefore = bean.getCurrentThreadCpuTime();
        int checksum = 0;
        for (int repeat = 0; repeat < repeats; repeat++) {
            for (CraftingInput input : trace) {
                var result = recipes.getRecipeFor(RecipeType.CRAFTING, input, level).orElse(null);
                checksum += System.identityHashCode(result);
            }
        }
        long cpu = bean.getCurrentThreadCpuTime() - cpuBefore;
        long allocated = bean.getThreadAllocatedBytes(thread) - allocatedBefore;
        if (checksum != expectedChecksum * repeats || cpu <= 0 || allocated < 0) {
            throw new IllegalStateException("Lookup probe returned inconsistent results or counters");
        }
        source.sendSuccess(() -> Component.literal("{\"lookups\":" + trace.length * repeats
                + ",\"cpu_ns\":" + cpu + ",\"allocated_bytes\":" + allocated + "}"), false);
        return trace.length * repeats;
    }

    @Unique
    private static int fastrecipes$measurePair(CommandSourceStack source, String modeName, int repeats,
                                                boolean candidateFirst, String trace, int capacity) {
        if (!modeName.startsWith("combined-to-") && !modeName.startsWith("adaptive-to-") && !modeName.startsWith("adaptive16-to-") && !modeName.startsWith("hashed16-to-") && repeats > 1024) {
            throw new IllegalArgumentException("Long probe windows are restricted to optimized-versus-optimized comparisons");
        }
        boolean admissionStudy = modeName.startsWith("hashed16-to-");
        boolean hashStudy = modeName.startsWith("adaptive16-to-") || admissionStudy;
        boolean directHash = modeName.equals("combined-to-hashed") || modeName.equals("adaptive-to-hashed")
                || modeName.equals("combined-to-probation") || modeName.equals("adaptive-to-probation");
        boolean hashed = modeName.equals("adaptive16-to-hashed") || admissionStudy || directHash;
        boolean admission = modeName.equals("hashed16-to-admission");
        boolean probationary = modeName.endsWith("-to-probation");
        if ((hashStudy || directHash) && capacity != 16) throw new IllegalArgumentException("Hash study requires capacity sixteen");
        Mode baselineMode = modeName.startsWith("combined-to-") ? Mode.COMBINED
                : (modeName.startsWith("adaptive-to-") || hashStudy) ? Mode.ADAPTIVE_CACHE : Mode.OFF;
        String candidateName = (hashStudy || directHash) ? "adaptive-cache" : modeName.startsWith("combined-to-") ? modeName.substring("combined-to-".length())
                : modeName.startsWith("adaptive-to-") ? modeName.substring("adaptive-to-".length()) : modeName;
        Mode mode = Mode.parse(candidateName);
        if (!mode.id().equals(candidateName) || (mode != Mode.OFF && mode != Mode.COMBINED
                && mode != Mode.ADAPTIVE_CACHE && mode != Mode.HASH_TREE
                && mode != Mode.CACHE && mode != Mode.COMBINED_CACHE)) {
            throw new IllegalArgumentException("Unsupported paired lookup mode: " + modeName);
        }
        ServerLevel level = source.getServer().overworld();
        RecipeManager manager = source.getServer().getRecipeManager();
        PairedLookup paired;
        synchronized (fastrecipes$pairedLookups) {
            paired = fastrecipes$pairedLookups
                    .computeIfAbsent(manager, ignored -> new HashMap<>())
                    .computeIfAbsent(modeName + ":" + trace + ":" + capacity,
                            ignored -> new PairedLookup(manager, baselineMode, mode, trace, capacity, hashStudy, hashed, admissionStudy, admission, probationary));
        }

        long baselineCpu;
        long candidateCpu;
        long baselineAllocated;
        long candidateAllocated;
        if (repeats % fastrecipes$pairedChunkRepeats != 0) {
            throw new IllegalArgumentException("Paired lookup repeats must be a multiple of "
                    + fastrecipes$pairedChunkRepeats);
        }
        baselineCpu = 0;
        candidateCpu = 0;
        baselineAllocated = 0;
        candidateAllocated = 0;
        int chunks = repeats / fastrecipes$pairedChunkRepeats;
        for (int chunk = 0; chunk < chunks; chunk++) {
            boolean measureCandidateFirst = candidateFirst ^ (chunk % 2 != 0);
            if (measureCandidateFirst) {
                Measurement candidate = paired.measure(paired.candidate, level, fastrecipes$pairedChunkRepeats);
                Measurement baseline = paired.measure(paired.baseline, level, fastrecipes$pairedChunkRepeats);
                candidateCpu += candidate.cpuNs;
                candidateAllocated += candidate.allocatedBytes;
                baselineCpu += baseline.cpuNs;
                baselineAllocated += baseline.allocatedBytes;
            } else {
                Measurement baseline = paired.measure(paired.baseline, level, fastrecipes$pairedChunkRepeats);
                Measurement candidate = paired.measure(paired.candidate, level, fastrecipes$pairedChunkRepeats);
                baselineCpu += baseline.cpuNs;
                baselineAllocated += baseline.allocatedBytes;
                candidateCpu += candidate.cpuNs;
                candidateAllocated += candidate.allocatedBytes;
            }
        }
        long measuredBaselineCpu = baselineCpu;
        long measuredCandidateCpu = candidateCpu;
        long measuredBaselineAllocated = baselineAllocated;
        long measuredCandidateAllocated = candidateAllocated;
        source.sendSuccess(() -> Component.literal("{\"lookups_per_arm\":" + paired.inputs.length * repeats
                + ",\"baseline_cpu_ns\":" + measuredBaselineCpu
                + ",\"candidate_cpu_ns\":" + measuredCandidateCpu
                + ",\"baseline_allocated_bytes\":" + measuredBaselineAllocated
                + ",\"candidate_allocated_bytes\":" + measuredCandidateAllocated
                + ",\"candidate_first\":" + candidateFirst + paired.cacheReport + "}"), false);
        return paired.inputs.length * repeats * 2;
    }

    @Unique
    private static final class PairedLookup {
        private final CraftingInput[] inputs;
        private final RecipeHolder<CraftingRecipe>[] expected;
        private final CraftingLookup<RecipeHolder<CraftingRecipe>> baseline;
        private final CraftingLookup<RecipeHolder<CraftingRecipe>> candidate;
        private final ThreadMXBean measurements;
        private final String cacheReport;

        @SuppressWarnings("unchecked")
        private PairedLookup(RecipeManager manager, Mode baselineMode, Mode mode, String trace, int capacity, boolean hashStudy, boolean hashed, boolean admissionStudy, boolean admission, boolean probationary) {
            RecipeMap map = ((RecipeManagerAccessor) manager).fastrecipes$getRecipeMap();
            List<RecipeHolder<CraftingRecipe>> ordered = List.copyOf(map.byType(RecipeType.CRAFTING));
            baseline = new CraftingLookup<>(baselineMode, ordered, RecipeHolder::value,
                    CraftingLookup.ADAPTIVE_CUTOFF, recipe -> true, hashStudy ? 16 : 1, admissionStudy, false);
            candidate = new CraftingLookup<>(mode, ordered, RecipeHolder::value,
                    CraftingLookup.ADAPTIVE_CUTOFF, recipe -> true, capacity, hashed, false, admission, probationary);
            inputs = fastrecipes$inputs(trace);
            expected = new RecipeHolder[inputs.length];
            int hits = 0;
            for (int index = 0; index < inputs.length; index++) {
                expected[index] = manager.getRecipeFor(RecipeType.CRAFTING, inputs[index], null).orElse(null);
                if (expected[index] != null) hits++;
                if (baseline.find(inputs[index], null) != expected[index]
                        || candidate.find(inputs[index], null) != expected[index]) {
                    throw new IllegalStateException("Paired lookup mode changed recipe selection at trace " + index);
                }
            }
            int expectedHits = switch (trace) {
                case "original" -> 12;
                case "alternating" -> 16;
                case "diverse" -> 12;
                case "wide32" -> 16;
                case "wide64" -> 32;
                case "wide64-burst" -> 128;
                case "wide64-hot" -> 96;
                case "wide64-mixed" -> 128;
                case "wide64-phase" -> 512;
                default -> throw new IllegalArgumentException("Unknown trace: " + trace);
            };
            if (hits != expectedHits) {
                throw new IllegalStateException("Trace " + trace + " expected " + expectedHits + " hits; got " + hits);
            }
            cacheReport = hashStudy ? cacheReplay(ordered, hashed, admissionStudy, admission, probationary, trace.equals("wide64-phase")) : "";
            measurements = (ThreadMXBean) ManagementFactory.getThreadMXBean();
            measurements.setThreadCpuTimeEnabled(true);
            measurements.setThreadAllocatedMemoryEnabled(true);
        }

        private String cacheReplay(List<RecipeHolder<CraftingRecipe>> ordered, boolean hashed, boolean admissionStudy, boolean admission, boolean probationary, boolean phaseTrace) {
            long[] counts = new long[4];
            long[] bypasses = new long[2];
            long[] replacements = new long[2];
            long[][] sweepMisses = phaseTrace ? new long[2][64] : null;
            for (int arm = 0; arm < 2; arm++) {
                var lookup = new CraftingLookup<>(Mode.ADAPTIVE_CACHE, ordered, RecipeHolder::value,
                        CraftingLookup.ADAPTIVE_CUTOFF, recipe -> true, 16, admissionStudy || arm == 1 && hashed, true, arm == 1 && admission, arm == 1 && probationary);
                for (int repeat = 0; repeat < 10; repeat++) {
                    if (repeat == 2) {
                        counts[2 * arm] = -lookup.cacheKeyHits();
                        counts[2 * arm + 1] = -lookup.cacheKeyMisses();
                        bypasses[arm] = -lookup.cacheAdmissionBypasses();
                        replacements[arm] = -lookup.cacheProbationReplacements();
                    }
                    for (int n = 0; n < inputs.length; n++) {
                        long before = phaseTrace && repeat >= 2 ? lookup.cacheKeyMisses() : 0;
                        if (lookup.find(inputs[n], null) != expected[n]) throw new IllegalStateException("Cache replay parity");
                        if (phaseTrace && repeat >= 2) sweepMisses[arm][n / 16] += lookup.cacheKeyMisses() - before;
                    }
                }
                counts[2 * arm] += lookup.cacheKeyHits();
                counts[2 * arm + 1] += lookup.cacheKeyMisses();
                bypasses[arm] += lookup.cacheAdmissionBypasses();
                replacements[arm] += lookup.cacheProbationReplacements();
            }
            if ((!admission && !probationary && (counts[0] != counts[2] || counts[1] != counts[3]))
                    || counts[0] + counts[1] != inputs.length * 8L || counts[2] + counts[3] != inputs.length * 8L
                    || bypasses[0] != 0 || bypasses[1] > counts[3]) {
                throw new IllegalStateException("Hash LRU changed cache-key decisions");
            }
            if (phaseTrace && (java.util.Arrays.stream(sweepMisses[0]).sum() != counts[1]
                    || java.util.Arrays.stream(sweepMisses[1]).sum() != counts[3])) {
                throw new IllegalStateException("Phase sweep totals differ from replay misses");
            }
            return ",\"baseline_key_hits\":" + counts[0] + ",\"baseline_key_misses\":" + counts[1]
                    + ",\"candidate_key_hits\":" + counts[2] + ",\"candidate_key_misses\":" + counts[3]
                    + ",\"baseline_admission_bypasses\":" + bypasses[0] + ",\"candidate_admission_bypasses\":" + bypasses[1]
                    + ",\"baseline_probation_replacements\":" + replacements[0] + ",\"candidate_probation_replacements\":" + replacements[1]
                    + (phaseTrace ? ",\"baseline_phase_sweep_misses\":" + java.util.Arrays.toString(sweepMisses[0])
                    + ",\"candidate_phase_sweep_misses\":" + java.util.Arrays.toString(sweepMisses[1]) : "");
        }

        private Measurement measure(CraftingLookup<RecipeHolder<CraftingRecipe>> lookup,
                                    ServerLevel level, int repeats) {
            long thread = Thread.currentThread().threadId();
            long allocatedBefore = measurements.getThreadAllocatedBytes(thread);
            long cpuBefore = measurements.getCurrentThreadCpuTime();
            int checksum = 0;
            for (int repeat = 0; repeat < repeats; repeat++) {
                for (int index = 0; index < inputs.length; index++) {
                    RecipeHolder<CraftingRecipe> result = lookup.find(inputs[index], level);
                    if (result != expected[index]) {
                        throw new IllegalStateException("Paired lookup changed recipe selection at trace " + index);
                    }
                    checksum += System.identityHashCode(result);
                }
            }
            long cpu = measurements.getCurrentThreadCpuTime() - cpuBefore;
            long allocated = measurements.getThreadAllocatedBytes(thread) - allocatedBefore;
            if (cpu <= 0 || allocated < 0 || checksum != fastrecipes$checksum(expected) * repeats) {
                throw new IllegalStateException("Paired lookup returned inconsistent results or counters");
            }
            return new Measurement(cpu, allocated);
        }
    }

    @Unique
    private static CraftingInput[] fastrecipes$inputs(String trace) {
        List<CraftingInput> inputs = new ArrayList<>();
        if (trace.equals("alternating")) {
            for (int index = 0; index < 16; index++) {
                inputs.add(CraftingInput.of(1, 1, List.of(new ItemStack(
                        index % 2 == 0 ? Items.OAK_LOG : Items.SPRUCE_LOG))));
            }
            return inputs.toArray(CraftingInput[]::new);
        }
        if (trace.equals("diverse")) {
            for (var log : List.of(Items.OAK_LOG, Items.SPRUCE_LOG, Items.BIRCH_LOG, Items.JUNGLE_LOG,
                    Items.ACACIA_LOG, Items.DARK_OAK_LOG, Items.MANGROVE_LOG, Items.CHERRY_LOG)) {
                inputs.add(CraftingInput.of(1, 1, List.of(new ItemStack(log))));
            }
            for (var plank : List.of(Items.OAK_PLANKS, Items.SPRUCE_PLANKS, Items.BIRCH_PLANKS, Items.JUNGLE_PLANKS)) {
                inputs.add(CraftingInput.of(2, 2, List.of(new ItemStack(plank), new ItemStack(plank),
                        new ItemStack(plank), new ItemStack(plank))));
            }
            for (var invalid : List.of(Items.BEDROCK, Items.BARRIER, Items.COMMAND_BLOCK, Items.STRUCTURE_BLOCK)) {
                inputs.add(CraftingInput.of(2, 2, List.of(new ItemStack(invalid), new ItemStack(Items.OAK_PLANKS),
                        new ItemStack(Items.OAK_PLANKS), new ItemStack(Items.OAK_PLANKS))));
            }
            return inputs.toArray(CraftingInput[]::new);
        }
        if (trace.equals("wide64-mixed") || trace.equals("wide64-phase")) {
            var base = fastrecipes$inputs("wide64");
            if (trace.equals("wide64-mixed")) {
                // Each adjacent valid/invalid pair receives the same burst length.
                // 1, 2, 4 and 9 give 256 requests and 128 recipe hits.
                int[] lengths = {1, 2, 4, 9};
                for (int i = 0; i < base.length; i++) {
                    for (int n = 0; n < lengths[(i / 2) % lengths.length]; n++) inputs.add(base[i]);
                }
            } else {
                // Four disjoint fitting sets, sixteen consecutive sweeps per set.
                // Retain cache state at every boundary; no synthetic cache resets.
                for (int phase = 0; phase < 4; phase++) {
                    for (int sweep = 0; sweep < 16; sweep++) {
                        for (int i = 0; i < 16; i++) inputs.add(base[16 * phase + i]);
                    }
                }
            }
            return inputs.toArray(CraftingInput[]::new);
        }
        if (trace.equals("wide64-burst") || trace.equals("wide64-hot")) {
            var base = fastrecipes$inputs("wide64");
            for (int i = 0; i < base.length; i++) {
                if (trace.equals("wide64-hot")) {
                    inputs.add(base[2 * (i % 8)]);
                    inputs.add(base[i]);
                } else {
                    for (int n = 0; n < 4; n++) inputs.add(base[i]);
                }
            }
            return inputs.toArray(CraftingInput[]::new);
        }
        if (trace.equals("wide32") || trace.equals("wide64")) {
            var logs = List.of(Items.OAK_LOG, Items.SPRUCE_LOG, Items.BIRCH_LOG, Items.JUNGLE_LOG,
                    Items.ACACIA_LOG, Items.DARK_OAK_LOG, Items.MANGROVE_LOG, Items.CHERRY_LOG);
            var planks = List.of(Items.OAK_PLANKS, Items.SPRUCE_PLANKS, Items.BIRCH_PLANKS, Items.JUNGLE_PLANKS,
                    Items.ACACIA_PLANKS, Items.DARK_OAK_PLANKS, Items.MANGROVE_PLANKS, Items.CHERRY_PLANKS);
            for (var log : logs) inputs.add(CraftingInput.of(1, 1, List.of(new ItemStack(log))));
            for (var plank : planks) inputs.add(CraftingInput.of(2, 2, List.of(new ItemStack(plank),
                    new ItemStack(plank), new ItemStack(plank), new ItemStack(plank))));
            if (trace.equals("wide64")) {
                for (var log : List.of(Items.STRIPPED_OAK_LOG, Items.STRIPPED_SPRUCE_LOG, Items.STRIPPED_BIRCH_LOG,
                        Items.STRIPPED_JUNGLE_LOG, Items.STRIPPED_ACACIA_LOG, Items.STRIPPED_DARK_OAK_LOG,
                        Items.STRIPPED_MANGROVE_LOG, Items.STRIPPED_CHERRY_LOG)) {
                    inputs.add(CraftingInput.of(1, 1, List.of(new ItemStack(log))));
                }
                for (var plank : planks) inputs.add(CraftingInput.of(1, 2,
                        List.of(new ItemStack(plank), new ItemStack(plank))));
            }
            // The invalid marker makes these unique log/plank combinations misses.
            // Reuse item constants already present in the valid fixtures.
            var colors = new ArrayList<>(logs);
            colors.addAll(planks);
            for (var marker : trace.equals("wide32") ? List.of(Items.BEDROCK) : List.of(Items.BEDROCK, Items.BARRIER)) {
                for (var color : colors) inputs.add(CraftingInput.of(2, 2, List.of(new ItemStack(marker),
                        new ItemStack(color), new ItemStack(Items.OAK_PLANKS), new ItemStack(Items.OAK_PLANKS))));
            }
            // Interleave hits and misses in a cyclic trace; all keys differ by dimensions or holder identity.
            var interleaved = new ArrayList<CraftingInput>();
            int half = inputs.size() / 2;
            for (int i = 0; i < half; i++) {
                interleaved.add(inputs.get(i));
                interleaved.add(inputs.get(i + half));
            }
            return interleaved.toArray(CraftingInput[]::new);
        }
        if (!trace.equals("original")) throw new IllegalArgumentException("Unknown trace: " + trace);
        for (int count = 8; count > 0; count--) {
            inputs.add(CraftingInput.of(1, 1, List.of(new ItemStack(Items.OAK_LOG, count))));
        }
        for (int count = 4; count > 0; count--) {
            inputs.add(CraftingInput.of(2, 2, List.of(new ItemStack(Items.OAK_PLANKS, count),
                    new ItemStack(Items.OAK_PLANKS, count), new ItemStack(Items.OAK_PLANKS, count),
                    new ItemStack(Items.OAK_PLANKS, count))));
        }
        inputs.add(CraftingInput.of(2, 2, List.of(new ItemStack(Items.BEDROCK),
                new ItemStack(Items.OAK_PLANKS), new ItemStack(Items.OAK_PLANKS), new ItemStack(Items.OAK_PLANKS))));
        return inputs.toArray(CraftingInput[]::new);
    }

    @Unique
    private static int fastrecipes$checksum(RecipeHolder<CraftingRecipe>[] values) {
        int checksum = 0;
        for (RecipeHolder<CraftingRecipe> value : values) {
            checksum += System.identityHashCode(value);
        }
        return checksum;
    }

    @Unique
    private record Measurement(long cpuNs, long allocatedBytes) {}
}
