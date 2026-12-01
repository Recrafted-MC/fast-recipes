package dev.fastrecipes.benchmark;

import dev.fastrecipes.probe.MenuTiming;

import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.CraftingMenu;
import net.minecraft.world.inventory.InventoryMenu;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Measures actual menu work, excluding the surrounding packet dispatch and idle ticks. */
@Mixin(AbstractContainerMenu.class)
abstract class MenuTimingMixin {
    @Inject(method = "clicked", at = @At("HEAD"))
    private void fastrecipes$beginClick(CallbackInfo callback) {
        Object menu = this;
        if (menu instanceof InventoryMenu || menu instanceof CraftingMenu) MenuTiming.enter();
    }

    @Inject(method = "clicked", at = @At("RETURN"))
    private void fastrecipes$endClick(CallbackInfo callback) {
        Object menu = this;
        if (menu instanceof InventoryMenu || menu instanceof CraftingMenu) MenuTiming.exit();
    }
}
