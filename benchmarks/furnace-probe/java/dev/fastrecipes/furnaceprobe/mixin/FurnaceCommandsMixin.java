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
        getDispatcher().register(Commands.literal("fr_furnace_snapshot").requires(s->s.getEntity()==null)
            .executes(c->reply(c.getSource(),FurnaceProbe.snapshot(c.getSource().getLevel()))));
    }
    private static int reply(CommandSourceStack s,String value) {
        s.sendSuccess(()->Component.literal(value),false); return 1;
    }
}
