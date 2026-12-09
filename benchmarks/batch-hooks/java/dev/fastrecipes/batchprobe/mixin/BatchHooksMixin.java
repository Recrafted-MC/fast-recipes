package dev.fastrecipes.batchprobe.mixin;

import dev.fastrecipes.batchprobe.BatchHookProbe;
import static dev.fastrecipes.batchprobe.BatchHookProbe.Hook.*;
import dev.fastrecipes.experiment.CraftingUpdateBatch;
import net.minecraft.network.protocol.Packet;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.Slot;
import net.minecraft.world.item.ItemStack;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(value = CraftingUpdateBatch.class, remap = false)
abstract class BatchHooksMixin {
    @Inject(method = "take", at = @At("HEAD"))
    private static void fastrecipes$takeStart(CallbackInfo ci) { BatchHookProbe.enter(TAKE); }
    @Inject(method = "take", at = @At("RETURN"))
    private static void fastrecipes$takeEnd(CallbackInfo ci) { BatchHookProbe.exit(TAKE); }

    // Separate the actual vanilla Slot.onTake body from surrounding scope costs.
    @Redirect(method = "take", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/inventory/Slot;onTake(Lnet/minecraft/world/entity/player/Player;Lnet/minecraft/world/item/ItemStack;)V", remap = false))
    private static void fastrecipes$vanillaTake(Slot slot, Player player, ItemStack stack) {
        BatchHookProbe.enter(VANILLA_TAKE);
        try { slot.onTake(player, stack); }
        finally { BatchHookProbe.exit(VANILLA_TAKE); }
    }

    @Inject(method = "supports", at = @At("HEAD"))
    private static void fastrecipes$supportsStart(CallbackInfoReturnable<Boolean> cir) { BatchHookProbe.enter(SUPPORTS); }
    @Inject(method = "supports", at = @At("RETURN"))
    private static void fastrecipes$supportsEnd(CallbackInfoReturnable<Boolean> cir) { BatchHookProbe.exit(SUPPORTS); }

    @Inject(method = "defer", at = @At("HEAD"))
    private static void fastrecipes$deferStart(CallbackInfoReturnable<Boolean> cir) { BatchHookProbe.enter(DEFER); }
    @Inject(method = "defer", at = @At("RETURN"))
    private static void fastrecipes$deferEnd(CallbackInfoReturnable<Boolean> cir) {
        BatchHookProbe.deferResult(cir.getReturnValue());
        BatchHookProbe.exit(DEFER);
    }

    @Inject(method = "sendPreview", at = @At("HEAD"))
    private static void fastrecipes$previewStart(CallbackInfo ci) { BatchHookProbe.enter(PREVIEW); }
    @Inject(method = "sendPreview", at = @At("RETURN"))
    private static void fastrecipes$previewEnd(CallbackInfo ci) { BatchHookProbe.exit(PREVIEW); }

    @Redirect(method = "sendPreview", at = @At(value = "INVOKE", target = "Lnet/minecraft/server/network/ServerGamePacketListenerImpl;send(Lnet/minecraft/network/protocol/Packet;)V", remap = false))
    private static void fastrecipes$directSend(ServerGamePacketListenerImpl connection, Packet<?> packet) {
        BatchHookProbe.enter(DIRECT_SEND);
        try { connection.send(packet); }
        finally { BatchHookProbe.exit(DIRECT_SEND); }
    }
}
