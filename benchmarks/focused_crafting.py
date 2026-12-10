#!/usr/bin/env python3
"""R-007M functional feasibility only: compare real result clicks, not speedups."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from uuid import uuid4

from server_baseline import (
    InventoryClient, PacketIds, ServerProcess, await_client_fence,
    benchmark_player_state, configure_benchmark_world, fill_crafting_slot,
    protect_benchmark_player, verify_benchmark_world,
)

AIR = {"item": "minecraft:air", "count": 0}
def stack(item, count):
    return {"item": "minecraft:" + item, "count": count} if count else AIR

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def state(server):
    return server.rcon_json("fastrecipes_focus_state")

def empty(s):
    return s["carried"] == AIR and all(x == AIR for x in s["slots"])

def count(s, item):
    return sum(x["count"] for x in s["slots"][9:45] if x["item"] == "minecraft:" + item)

def select(server, enabled):
    require(empty(state(server)), "Dirty menu before selection")
    arm = int(enabled)
    result = server.rcon_json(f"fastrecipes_select_arm {arm} adaptive-hashed 16")
    require(result == {"arm":arm,"mode":"adaptive-hashed","capacity":16,"lookup_calls":0}, str(result))
    require(server.rcon_json(f"fastrecipes_batch_arm {str(enabled).lower()}") == {"batching":enabled}, "Wrong batching selection")

def exercise(server, player, enabled, workload, driver, timed, label):
    select(server, enabled)
    quick = workload != "ordinary"
    partial = workload == "partial"
    size = 4 if partial else 64 if quick else 8
    clicks = 1 if quick else size
    crafts = 1 if partial else size
    ingredient = "oak_planks" if quick else "oak_log"
    product = "crafting_table" if quick else "oak_planks"
    slots = player.four_slot_grid() if quick else (1,)
    for slot in slots:
        fill_crafting_slot(server, player, slot, ingredient, size,
                           (1 if quick else 4) if slot == slots[-1] else None)
    if partial:
        for i in range(36):
            slot = f"hotbar.{i}" if i < 9 else f"inventory.{i-9}"
            item = "crafting_table 63" if i == 0 else "cobblestone 64"
            require(server.rcon(f"item replace entity {player.name} {slot} with minecraft:{item}").startswith("Replaced 1 slot(s)"), "Partial capacity setup failed")
    await_client_fence(server, player, label+"-prepared")
    before = state(server)
    require(before["menu"] == "InventoryMenu" and before["carried"] == AIR, "Wrong prepared menu")
    require(before["slots"][0] == stack(product,1 if quick else 4), "Wrong preview")
    require(all(before["slots"][i] == stack(ingredient,size) for i in slots), "Wrong prepared ingredients")
    if partial:
        require(count(before,"crafting_table")==63 and count(before,"cobblestone")==35*64, "Wrong capacity")
    baseline = server.rcon_json("fastrecipes_arm_status")["lookup_calls"]
    if not timed:
        server.rcon("fastrecipes_click_trace_start")
    updates = player.result_updates
    full = player.full_content_updates
    timing = None
    if driver == "direct":
        timing = server.rcon_json(f"fastrecipes_focus_take {str(quick).lower()} {clicks} {str(timed).lower()}")
        require(timing["clicks"] == clicks and timing["timed"] is timed, "Wrong driver readback")
    else:
        for i in range(clicks):
            observed = player.result_observations
            player.click(0,0,int(quick))
            player.await_result(observed,1 if partial else 0 if quick or i==clicks-1 else 4)
    await_client_fence(server, player, label+"-taken")
    after = state(server)
    trace = None if timed else server.rcon_json("fastrecipes_click_trace_finish")
    lookups = server.rcon_json("fastrecipes_arm_status")["lookup_calls"] - baseline
    packet_count = player.result_updates - updates
    full_count = player.full_content_updates - full
    status = server.rcon_json("fastrecipes_batch_status")
    require(status["batching"] is enabled and (not enabled or not quick or status["recomputations"] is True), "Wrong path capability")
    require(after["menu"] == "InventoryMenu", "Menu changed")
    require(after["slots"][0] == (stack(product,1) if partial else AIR), "Wrong final preview")
    require(all(after["slots"][i] == stack(ingredient,size-crafts) for i in slots), "Wrong input consumption")
    key = "tables_crafted" if quick else "planks_crafted"
    delta = after[key]-before[key]
    require(delta == crafts*(1 if quick else 4), f"Wrong crafted statistic: {delta}")
    if quick:
        require(after["carried"] == AIR and count(after,product)-count(before,product)==crafts, "Wrong quick move output")
        if partial:
            require(count(after,"cobblestone")==count(before,"cobblestone"), "Unrelated inventory changed")
    else:
        require(after["carried"] == stack(product,crafts*4), "Wrong pickup output")
        player.click(9,0,0)
        player.await_stack(9,(player.item_ids["minecraft:oak_planks"],crafts*4))
    if trace is not None:
        require(trace == {"entered":clicks,"completed":clicks,"result_clicks":clicks if quick else 0,"pending":0}, f"Wrong click trace: {trace}")
    # Compare authoritative and observed preview after the connection fence.
    require(player.result_count == after["slots"][0]["count"], "Client preview differs")
    server.rcon(f"clear {player.name}")
    await_client_fence(server,player,label+"-cleared")
    # Clear may leave the crafting grid; remove any residual input explicitly.
    for slot in slots:
        if state(server)["slots"][slot] != AIR:
            player.click(slot,0,2)
            player.await_stack(slot,(None,0))
            server.rcon(f"clear {player.name}")
            await_client_fence(server,player,label+f"-cleanup-{slot}")
    require(empty(state(server)), "Cleanup failed")
    benchmark_player_state(player)
    row = {"enabled":enabled,"workload":workload,"driver":driver,"timed":timed,
           "crafts":crafts,"clicks":clicks,"before":before,"after":after,"trace":trace,
           "lookups":lookups,"result_packets":packet_count,"full_packets":full_count,
           "status":status,"timing":timing,"clean":True}
    print(json.dumps(row),flush=True)
    return row

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("install","packets","mod","probe","api","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--block",type=int,choices=(0,1),required=True)
    p.add_argument("--accept-eula",action="store_true",required=True)
    args=p.parse_args()
    session="focused-crafting-"+uuid4().hex[:10]
    install=args.install.resolve()
    mods=install/"test-mods"/session
    mods.mkdir(parents=True)
    for jar in (args.mod,args.probe,args.api):
        shutil.copy2(jar,mods)
    packets=PacketIds.load(args.packets)
    server=ServerProcess(install,session,"java",packets,loader="fabric",mods=mods,
        jvm_args=["-Xms2G","-Xmx2G","-Dfastrecipes.lookup=off","-Dfastrecipes.craftingCacheEntries=16",
                  "-Dfastrecipes.benchmarkInterleave=true","-Dfastrecipes.batchCrafting=false",
                  "-Dfastrecipes.benchmarkBatching=true","-Dfastrecipes.focusedCrafting=true"])
    player=InventoryClient("RecipeBaseline","127.0.0.1",server.port,packets,protocol_version=777)
    player.enable_inventory_tracking(args.packets)
    args.output.mkdir(parents=True,exist_ok=False)
    meta={"protocol":"r007m-focused-feasibility-v1","block":args.block,"session":session,
          "inputs":{j.name:hashlib.sha256(j.read_bytes()).hexdigest() for j in (args.mod,args.probe,args.api)},
          "diagnostic_only":True}
    (args.output/"manifest.json").write_text(json.dumps(meta,indent=2)+"\n")
    try:
        server.start()
        server.wait_for_log(r"Loading Minecraft 26\.3 with Fabric Loader 0\.20\.1",5)
        server.rcon("whitelist off")
        world=configure_benchmark_world(server)
        player.connect()
        player.wait_for(lambda _:player.inventory_state is not None,10,"receive player inventory")
        protect_benchmark_player(server,player)
        with (args.output/"cases.jsonl").open("x",buffering=1) as out:
            for enabled in ((False,True) if args.block==0 else (True,False)):
                for workload in ("ordinary","sustained","partial"):
                    for driver in (("protocol","direct") if args.block==0 else ("direct","protocol")):
                        row=exercise(server,player,enabled,workload,driver,False,f"{enabled}-{workload}-{driver}")
                        out.write(json.dumps(row)+"\n")
                for workload in ("ordinary","sustained"):
                    row=exercise(server,player,enabled,workload,"direct",True,f"{enabled}-{workload}-timed")
                    out.write(json.dumps(row)+"\n")
        require(verify_benchmark_world(server)==world,"World changed")
        select(server,False)
        audit=server.rcon_json("fastrecipes_arm_audit")
        (args.output/"arm-audit.json").write_text(json.dumps(audit,indent=2)+"\n")
        player.assert_connected()
        diagnostics=server.suspicious_lines()
        require(not diagnostics,"Unexpected server diagnostics: "+str(diagnostics))
    finally:
        player.disconnect()
        try:
            server.stop()
        finally:
            if server.running: server.kill()
            shutil.copy2(server.directory/"console.log",args.output/"console.log")
    (args.output/"completed.json").write_text(json.dumps({"session":session,"cases":16})+"\n")

if __name__=="__main__":
    main()
