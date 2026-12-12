package dev.fastrecipes.furnaceprobe.mixin;
import dev.fastrecipes.furnaceprobe.FurnaceProbe;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.entity.AbstractFurnaceBlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
@Mixin(AbstractFurnaceBlockEntity.class)
abstract class FurnaceTickMixin {
    @Inject(method="serverTick",at=@At("HEAD"))
    private static void fr$enter(ServerLevel l, BlockPos p, BlockState s, AbstractFurnaceBlockEntity f, CallbackInfo ci) {
        FurnaceProbe.enter(l,p);
    }
    @Inject(method="serverTick",at=@At("RETURN"))
    private static void fr$exit(ServerLevel l, BlockPos p, BlockState s, AbstractFurnaceBlockEntity f, CallbackInfo ci) {
        FurnaceProbe.exit(l,p);
    }
}
