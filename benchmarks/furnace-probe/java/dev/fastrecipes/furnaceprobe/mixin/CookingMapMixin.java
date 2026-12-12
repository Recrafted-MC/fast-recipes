package dev.fastrecipes.furnaceprobe.mixin;
import dev.fastrecipes.furnaceprobe.FurnaceProbe;
import java.util.stream.Stream;
import net.minecraft.world.item.crafting.*;
import net.minecraft.world.level.Level;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
@Mixin(RecipeMap.class)
abstract class CookingMapMixin {
    @Inject(method="getRecipesFor",at=@At("HEAD"))
    private void fr$scan(RecipeType<?> type, RecipeInput input, Level level, CallbackInfoReturnable<Stream<?>> ci) {
        if(type==RecipeType.SMELTING) FurnaceProbe.count(4);
    }
}
