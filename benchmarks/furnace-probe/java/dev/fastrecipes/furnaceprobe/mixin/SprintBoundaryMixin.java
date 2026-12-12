package dev.fastrecipes.furnaceprobe.mixin;

import dev.fastrecipes.furnaceprobe.FurnaceProbe;
import net.minecraft.server.ServerTickRateManager;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Observe vanilla scheduling, never alter the freeze/sprint state. */
@Mixin(ServerTickRateManager.class)
abstract class SprintBoundaryMixin {
    @Inject(method="requestGameToSprint(I)Z",at=@At("HEAD"))
    private void fr$request(int ticks, CallbackInfoReturnable<Boolean> ci) {
        FurnaceProbe.sprintRequested(ticks);
    }
    @Inject(method="checkShouldSprintThisTick()Z",at=@At("RETURN"))
    private void fr$decision(CallbackInfoReturnable<Boolean> ci) {
        if (ci.getReturnValue()) FurnaceProbe.sprintDecision();
    }
    @Inject(method="finishTickSprint()V",at=@At("RETURN"))
    private void fr$finish(CallbackInfo ci) {
        FurnaceProbe.sprintFinished();
    }
}
