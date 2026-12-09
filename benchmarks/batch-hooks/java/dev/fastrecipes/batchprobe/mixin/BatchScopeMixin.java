package dev.fastrecipes.batchprobe.mixin;

import dev.fastrecipes.batchprobe.BatchHookProbe;
import static dev.fastrecipes.batchprobe.BatchHookProbe.Hook.*;
import net.minecraft.network.protocol.Packet;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(targets = "dev.fastrecipes.experiment.CraftingUpdateBatch$Batch", remap = false)
abstract class BatchScopeMixin {
    @Inject(method = "<init>", at = @At("RETURN"))
    private void fastrecipes$scopeCreated(CallbackInfo ci) { BatchHookProbe.scopeCreated(); }

    @Inject(method = "flush", at = @At("HEAD"))
    private void fastrecipes$flushStart(CallbackInfo ci) { BatchHookProbe.enter(FLUSH); }
    @Inject(method = "flush", at = @At("RETURN"))
    private void fastrecipes$flushEnd(CallbackInfo ci) { BatchHookProbe.exit(FLUSH); }

    @Inject(method = "flushPreview", at = @At("HEAD"))
    private void fastrecipes$flushPreviewStart(CallbackInfo ci) { BatchHookProbe.enter(FLUSH_PREVIEW); }
    @Inject(method = "flushPreview", at = @At("RETURN"))
    private void fastrecipes$flushPreviewEnd(CallbackInfo ci) { BatchHookProbe.exit(FLUSH_PREVIEW); }

    @Redirect(method = "flushPreview", at = @At(value = "INVOKE", target = "Lnet/minecraft/server/network/ServerGamePacketListenerImpl;send(Lnet/minecraft/network/protocol/Packet;)V", remap = false))
    private void fastrecipes$flushSend(ServerGamePacketListenerImpl connection, Packet<?> packet) {
        BatchHookProbe.enter(FLUSH_SEND);
        try { connection.send(packet); }
        finally { BatchHookProbe.exit(FLUSH_SEND); }
    }
}
