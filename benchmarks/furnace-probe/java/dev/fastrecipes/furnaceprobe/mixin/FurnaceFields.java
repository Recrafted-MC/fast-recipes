package dev.fastrecipes.furnaceprobe.mixin;
import net.minecraft.world.level.block.entity.AbstractFurnaceBlockEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;
@Mixin(AbstractFurnaceBlockEntity.class)
public interface FurnaceFields {
    @Accessor("litTimeRemaining") int fr$lit();
    @Accessor("cookingTimer") int fr$progress();
    @Accessor("cookingTotalTime") int fr$total();
}
