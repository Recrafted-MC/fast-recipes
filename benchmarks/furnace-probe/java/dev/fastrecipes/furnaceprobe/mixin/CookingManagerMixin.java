package dev.fastrecipes.furnaceprobe.mixin;
import dev.fastrecipes.furnaceprobe.FurnaceProbe;
import java.util.Optional;
import net.minecraft.world.item.crafting.*;
import net.minecraft.world.level.Level;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.*;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
@Mixin(RecipeManager.class)
abstract class CookingManagerMixin {
    private static final String HOLDER="getRecipeFor(Lnet/minecraft/world/item/crafting/RecipeType;Lnet/minecraft/world/item/crafting/RecipeInput;Lnet/minecraft/world/level/Level;Lnet/minecraft/world/item/crafting/RecipeHolder;)Ljava/util/Optional;";
    @Inject(method=HOLDER,at=@At("HEAD"))
    private void fr$hint(RecipeType<?> type, RecipeInput input, Level level, RecipeHolder<?> hint, CallbackInfoReturnable<Optional<?>> ci) {
        if(type==RecipeType.SMELTING) FurnaceProbe.count(1);
    }
    @Inject(method=HOLDER,at=@At(value="INVOKE",target="Lnet/minecraft/world/item/crafting/RecipeManager;getRecipeFor(Lnet/minecraft/world/item/crafting/RecipeType;Lnet/minecraft/world/item/crafting/RecipeInput;Lnet/minecraft/world/level/Level;)Ljava/util/Optional;"))
    private void fr$fallback(RecipeType<?> type, RecipeInput input, Level level, RecipeHolder<?> hint, CallbackInfoReturnable<Optional<?>> ci) {
        if(type==RecipeType.SMELTING) FurnaceProbe.count(2);
    }
    @Inject(method=HOLDER,at=@At("RETURN"))
    private void fr$result(RecipeType<?> type, RecipeInput input, Level level, RecipeHolder<?> hint, CallbackInfoReturnable<Optional<?>> ci) {
        if(type==RecipeType.SMELTING && ci.getReturnValue().isPresent()) FurnaceProbe.count(3);
    }
}
