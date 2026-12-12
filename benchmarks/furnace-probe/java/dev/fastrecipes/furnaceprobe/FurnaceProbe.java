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
    private static int requested, requests, decisions, finishes;
    private static long requestTime, firstDecision, lastDecision, finishTime;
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
    private static void requireFrozen(ServerLevel l) {
        var rate=l.getServer().tickRateManager();
        if (!rate.isFrozen() || rate.isSprinting() || rate.isSteppingForward())
            throw new IllegalStateException("Fixture boundary is not frozen and idle");
    }
    public static void sprintRequested(int ticks) {
        if (level==null) return;
        requests++; requested=ticks; requestTime=level.getGameTime();
    }
    public static void sprintDecision() {
        if (level==null) return;
        long time=level.getGameTime();
        if (decisions==0) firstDecision=time;
        else if (time!=lastDecision+1) throw new IllegalStateException("Nonconsecutive sprint decisions");
        lastDecision=time; decisions++;
    }
    public static void sprintFinished() {
        if (level==null) return;
        finishes++; finishTime=level.getGameTime();
    }
    public static String begin(ServerLevel l) {
        if (level!=null || current!=-1) throw new IllegalStateException("Active count scope");
        requireFrozen(l);
        counts=new long[96][KEYS.length]; start=l.getGameTime();
        requested=requests=decisions=finishes=0;
        requestTime=firstDecision=lastDecision=finishTime=-1;
        level=l;
        return "{\"started\":true}";
    }
    public static String end(ServerLevel l) {
        if (level!=l || current!=-1) throw new IllegalStateException("Invalid count scope exit");
        requireFrozen(l);
        var result=new JsonObject();
        result.addProperty("ticks_elapsed",l.getGameTime()-start);
        result.addProperty("start_game_time",start);
        result.addProperty("end_game_time",l.getGameTime());
        result.addProperty("sprint_requests",requests);
        result.addProperty("sprint_requested_ticks",requested);
        result.addProperty("sprint_request_game_time",requestTime);
        result.addProperty("sprint_decisions",decisions);
        result.addProperty("first_sprint_game_time",firstDecision);
        result.addProperty("last_sprint_game_time",lastDecision);
        result.addProperty("sprint_finishes",finishes);
        result.addProperty("sprint_finish_game_time",finishTime);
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
    /** Attached input slot mutation. No world ticks or inventory transport timing. */
    public static String mutate(ServerLevel l, String name, int amount) {
        var item=switch(name) {
            case "raw_iron" -> net.minecraft.world.item.Items.RAW_IRON;
            case "sand" -> net.minecraft.world.item.Items.SAND;
            case "cobblestone" -> net.minecraft.world.item.Items.COBBLESTONE;
            case "bedrock" -> net.minecraft.world.item.Items.BEDROCK;
            case "barrier" -> net.minecraft.world.item.Items.BARRIER;
            default -> throw new IllegalArgumentException("Unexpected mutation item");
        };
        if (amount<1 || amount>2) throw new IllegalArgumentException("Unexpected count");
        begin(l);
        try {
            for (int x=2;x<14;x++) for (int z=2;z<10;z++) {
                var pos=new BlockPos(x,200,z);
                if (!l.getBlockState(pos).is(Blocks.FURNACE) ||
                        !(l.getBlockEntity(pos) instanceof AbstractFurnaceBlockEntity f))
                    throw new IllegalStateException("Missing furnace "+pos);
                enter(l,pos);
                try {
                    f.setItem(0,new ItemStack(item,amount));
                    if (!f.getItem(0).is(item) || f.getItem(0).getCount()!=amount)
                        throw new IllegalStateException("Mutation did not take effect");
                } finally { exit(l,pos); }
            }
            var out=JsonParser.parseString(end(l)).getAsJsonObject();
            for (String suffix:new String[]{"","_min","_max"})
                out.add("mutations"+suffix,out.remove("ticks"+suffix));
            out.addProperty("mode","input-setItem");
            return out.toString();
        } finally {
            level=null; counts=null; current=-1;
        }
    }
    private static String item(ItemStack s) {
        return s.isEmpty() ? "air:0" : BuiltInRegistries.ITEM.getKey(s.getItem()).getPath()+":"+s.getCount();
    }
    public static String snapshot(ServerLevel l) {
        if (level!=null) throw new IllegalStateException("Snapshot during measurement");
        requireFrozen(l);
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
        out.addProperty("frozen_idle",true);
        out.add("states",new Gson().toJsonTree(states));
        return out.toString();
    }
}
