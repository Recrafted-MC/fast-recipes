package dev.fastrecipes.batchprobe.mixin;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.StringArgumentType;
import dev.fastrecipes.batchprobe.BatchHookProbe;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(Commands.class)
abstract class HookCommandsMixin {
    @Shadow public abstract CommandDispatcher<CommandSourceStack> getDispatcher();

    @Inject(method = "<init>", at = @At("RETURN"))
    private void fastrecipes$registerBatchHooks(CallbackInfo ci) {
        getDispatcher().register(Commands.literal("fastrecipes_batch_hooks_start")
                .requires(source -> source.getEntity() == null)
                .then(Commands.argument("mode", StringArgumentType.word()).executes(ctx -> {
                    String result = BatchHookProbe.start(StringArgumentType.getString(ctx, "mode"));
                    ctx.getSource().sendSuccess(() -> Component.literal(result), false);
                    return 1;
                })));
        getDispatcher().register(Commands.literal("fastrecipes_batch_hooks_finish")
                .requires(source -> source.getEntity() == null).executes(ctx -> {
                    String result = BatchHookProbe.finish();
                    ctx.getSource().sendSuccess(() -> Component.literal(result), false);
                    return 1;
                }));
    }
}
