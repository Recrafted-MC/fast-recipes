package dev.fastrecipes.furnaceprobe;

import com.google.gson.*;
import java.util.Arrays;
import java.util.TreeMap;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.AbstractFurnaceBlockEntity;
import net.minecraft.world.level.block.AbstractFurnaceBlock;
import dev.fastrecipes.furnaceprobe.mixin.FurnaceFields;

/** Server-thread-only count diagnostic. No timers or mutation of vanilla state. */
public final class FurnaceProbe {
    private static ServerLevel level;
    private static int current=-1;
    private static long start;
    private static long[][] counts;
    private static final String[] KEYS={"ticks","hinted","fallback","present","scans","cached_miss","cached_hit"};
    private static int index(BlockPos p) {
        return p.getY()==200 && p.getX()>=2 && p.getX()<14 && p.getZ()>=2 && p.getZ()<10
            ? (p.getX()-2)*8+p.getZ()-2 : -1;
    }
    public static void enter(ServerLevel l, BlockPos p) {
        if (level!=l) return;
        int i=index(p);
        if (i<0) return;
        if (current!=-1) throw new IllegalStateException("Nested fixture furnace tick");
        current=i; count(0);
    }
    public static void exit(ServerLevel l, BlockPos p) {
        if (level!=l || index(p)<0) return;
        if (current!=index(p)) throw new IllegalStateException("Unbalanced furnace scope");
        current=-1;
    }
    public static void count(int k) {
        if (current>=0) counts[current][k]++;
    }
    public static String begin(ServerLevel l) {
        if (level!=null || current!=-1) throw new IllegalStateException("Active count scope");
        counts=new long[96][KEYS.length]; start=l.getGameTime(); level=l;
        return "{\"started\":true}";
    }
    public static String end(ServerLevel l) {
        if (level!=l || current!=-1) throw new IllegalStateException("Invalid count scope exit");
        var result=new JsonObject();
        result.addProperty("ticks_elapsed",l.getGameTime()-start);
        for (int k=0;k<KEYS.length;k++) {
            final int column=k;
            var values=Arrays.stream(counts).mapToLong(r->r[column]).summaryStatistics();
            result.addProperty(KEYS[k],values.getSum());
            result.addProperty(KEYS[k]+"_min",values.getMin());
            result.addProperty(KEYS[k]+"_max",values.getMax());
        }
        level=null; counts=null;
        return result.toString();
    }
    private static String item(ItemStack s) {
        return s.isEmpty() ? "air:0" : BuiltInRegistries.ITEM.getKey(s.getItem()).getPath()+":"+s.getCount();
    }
    public static String snapshot(ServerLevel l) {
        if (level!=null) throw new IllegalStateException("Snapshot during measurement");
        var states=new TreeMap<String,Integer>();
        for (int x=2;x<14;x++) for (int z=2;z<10;z++) {
            var pos=new BlockPos(x,200,z);
            if (!l.getBlockState(pos).is(Blocks.FURNACE) ||
                    !(l.getBlockEntity(pos) instanceof AbstractFurnaceBlockEntity f))
                throw new IllegalStateException("Missing furnace "+pos);
            var a=(FurnaceFields) f;
            String key=item(f.getItem(0))+","+item(f.getItem(1))+","+item(f.getItem(2))
                +","+a.fr$lit()+","+a.fr$progress()+","+a.fr$total()
                +","+l.getBlockState(pos).getValue(AbstractFurnaceBlock.LIT);
            states.merge(key,1,Integer::sum);
        }
        var out=new JsonObject();
        out.addProperty("game_time",l.getGameTime());
        out.add("states",new Gson().toJsonTree(states));
        return out.toString();
    }
}
