package dev.fastrecipes.furnaceprobe.mixin;
import dev.fastrecipes.furnaceprobe.FurnaceProbe;
import dev.fastrecipes.experiment.CookingLookupCache;
import java.util.Optional;
import net.minecraft.core.Holder;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
@Mixin(value=CookingLookupCache.class,remap=false)
abstract class CookingCacheProbeMixin {
    @Inject(method="get",at=@At("RETURN"))
    private void fr$reuse(Holder<?> item, CallbackInfoReturnable<Optional<?>> ci) {
        var result=ci.getReturnValue();
        if(result!=null) FurnaceProbe.count(result.isEmpty()?5:6);
    }
}
