package dev.fastrecipes.furnaceprobe.mixin;
import dev.fastrecipes.furnaceprobe.FurnaceProbe;
import com.mojang.brigadier.CommandDispatcher;
import net.minecraft.commands.*;
import net.minecraft.network.chat.Component;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
@Mixin(Commands.class)
abstract class FurnaceCommandsMixin {
    @Shadow public abstract CommandDispatcher<CommandSourceStack> getDispatcher();
    @Inject(method="<init>",at=@At("RETURN"))
    private void fr$register(CallbackInfo ci) {
        getDispatcher().register(Commands.literal("fr_furnace_begin").requires(s->s.getEntity()==null)
            .executes(c->reply(c.getSource(),FurnaceProbe.begin(c.getSource().getLevel()))));
        getDispatcher().register(Commands.literal("fr_furnace_end").requires(s->s.getEntity()==null)
            .executes(c->reply(c.getSource(),FurnaceProbe.end(c.getSource().getLevel()))));
        getDispatcher().register(Commands.literal("fr_furnace_mutate")
            .requires(s->s.getEntity()==null && Boolean.getBoolean("fastrecipes.furnaceMutationProbe"))
            .then(Commands.argument("item",com.mojang.brigadier.arguments.StringArgumentType.word())
                .then(Commands.argument("amount",com.mojang.brigadier.arguments.IntegerArgumentType.integer(1,2))
                    .executes(c->reply(c.getSource(),FurnaceProbe.mutate(c.getSource().getLevel(),
                        com.mojang.brigadier.arguments.StringArgumentType.getString(c,"item"),
                        com.mojang.brigadier.arguments.IntegerArgumentType.getInteger(c,"amount")))))));
        getDispatcher().register(Commands.literal("fr_furnace_snapshot").requires(s->s.getEntity()==null)
            .executes(c->reply(c.getSource(),FurnaceProbe.snapshot(c.getSource().getLevel()))));
    }
    private static int reply(CommandSourceStack s,String value) {
        s.sendSuccess(()->Component.literal(value),false); return 1;
    }
}
