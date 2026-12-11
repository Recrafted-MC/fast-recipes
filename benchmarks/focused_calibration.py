#!/usr/bin/env python3
"""R-007M bounded A/A calibration; no treatment or qualification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
from uuid import uuid4

from focused_crafting import empty, require, state
from server_baseline import (
    InventoryClient, PacketIds, ServerProcess, ServerThread, LabConfig,
    await_client_fence, benchmark_player_state, configure_benchmark_world,
    protect_benchmark_player, verify_benchmark_world, cpu_thread_siblings,
    cpu_busy_percent, read_cpu_counters, snapshot_host, wait_for_quiet_cpu_core,
)

PROTOCOL = "r007m-focused-aa-v1"
WARMUP = 8
TRIALS = 12
COMMANDS = 4
SEGMENTS = 4
# Two blocks per class order and per initial arm order; crossed.
def classes(block):
    return ("ordinary","sustained") if block in (0,3) else ("sustained","ordinary")

def first(block,index):
    return (index % 2) ^ (block % 2)

def select(server, arm):
    require(empty(state(server)), "Dirty menu before selection")
    result=server.rcon_json(f"fastrecipes_select_arm {arm} adaptive-hashed 16")
    require(result=={"arm":arm,"mode":"adaptive-hashed","capacity":16,"lookup_calls":0},str(result))
    require(server.rcon_json("fastrecipes_batch_arm false")=={"batching":False},"Batching enabled")

def command(server, quick, arm, segments):
    result=server.rcon_json(f"fastrecipes_focus_calibrate {str(quick).lower()} {segments}")
    require(result["arm"]==arm and result["quick"] is quick and result["segments"]==segments
            and result["clean"] is True and len(result["rows"])==segments,"Wrong dense driver readback")
    return result

def arm_window(server,player,thread,sibling,workload,arm,label):
    quick=workload=="sustained"
    select(server,arm)
    require(benchmark_player_state(player)=={"health":20.0,"respawns":0},"Player survival")
    # The enclosing Linux window spans multiple commands and a client fence.
    # It is an observable host-quality boundary, not the focused CPU timer.
    updates=player.result_updates
    full=player.full_content_updates
    before=read_cpu_counters(sibling)
    with thread.window(max_wait_fraction=.25) as outer:
        commands=[command(server,quick,arm,SEGMENTS) for _ in range(COMMANDS)]
        await_client_fence(server,player,label)
    try:
        busy=max(cpu_busy_percent(before,read_cpu_counters(sibling)).values())
    except ValueError:
        busy=None
    require(empty(state(server)) and player.result_count==0,"Dirty or unsynchronized final menu")
    status=server.rcon_json("fastrecipes_batch_status")
    require(status=={"batching":False,"recomputations":False},"Unexpected batching capability")
    arm_status=server.rcon_json("fastrecipes_arm_status")
    require(arm_status["arm"]==arm and arm_status["mode"]=="adaptive-hashed" and arm_status["capacity"]==16,"Wrong arm")
    lookup_sum=sum(s[k] for cmd in commands for s in cmd["rows"] for k in ("lookups","setup_lookups","reset_lookups"))
    require(lookup_sum==arm_status["lookup_calls"],"Lookup conservation failed")
    return {"arm":arm,"status":status,"commands":commands,"outer":outer.result,
            "sibling_busy_percent":busy,"quality_pass":outer.result["quality_pass"] and busy is not None and busy<=15,
            "lookups":lookup_sum,"result_packets":player.result_updates-updates,
            "full_packets":player.full_content_updates-full,"survival":benchmark_player_state(player)}

def main(*, preflight=None, pair_check=None, extra_jvm_args=(), measured_commands=None):
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("install","packets","mod","probe","api","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--block",type=int,choices=range(4),required=True)
    p.add_argument("--cpu",type=int,required=True)
    p.add_argument("--accept-eula",action="store_true",required=True)
    args=p.parse_args()
    q=wait_for_quiet_cpu_core(args.cpu,max_busy_percent=10,max_cpu_pressure_some_avg10=5,
                             stable_samples=10,timeout_seconds=600)
    require(q.quiet,"Quiet core gate failed")
    siblings=tuple(cpu_thread_siblings(args.cpu))
    sibling=tuple(cpu for cpu in siblings if cpu!=args.cpu)
    require(len(sibling)==1,"Need one exposed sibling")
    lab=LabConfig.from_env()
    options=lab.server_options()
    session="focused-calibration-"+uuid4().hex[:10]
    install=args.install.resolve()
    mods=install/"test-mods"/session
    mods.mkdir(parents=True)
    for jar in (args.mod,args.probe,args.api): shutil.copy2(jar,mods)
    packets=PacketIds.load(args.packets)
    server=ServerProcess(install,session,"java",packets,loader="fabric",mods=mods,
        command_prefix=options["command_prefix"],
        jvm_args=["-Xms2G","-Xmx2G",*options["jvm_args"],"-Dfastrecipes.lookup=off",
                  "-Dfastrecipes.craftingCacheEntries=16","-Dfastrecipes.benchmarkInterleave=true",
                  "-Dfastrecipes.batchCrafting=false","-Dfastrecipes.benchmarkBatching=true",
                  "-Dfastrecipes.focusedCrafting=true",*extra_jvm_args])
    player=InventoryClient("RecipeBaseline","127.0.0.1",server.port,packets,protocol_version=777)
    player.enable_inventory_tracking(args.packets)
    args.output.mkdir(parents=True,exist_ok=False)
    meta={"protocol":PROTOCOL,"block":args.block,"session":session,"diagnostic_only":True,
          "warmup":WARMUP,"trials":TRIALS,"commands":COMMANDS,"segments":SEGMENTS,
          "classes":list(classes(args.block)),"cpu":args.cpu,"quiet":q.as_dict(),
          "inputs":{j.name:hashlib.sha256(j.read_bytes()).hexdigest() for j in (args.mod,args.probe,args.api)},
          "host":snapshot_host(),"jvm_args":server.jvmOptions()}
    if measured_commands is not None:
        meta["measured_commands"]=measured_commands
    def save(name,value):
        (args.output/name).write_text(json.dumps(value,indent=2)+"\n")
    save("manifest.json",meta)
    try:
        server.start()
        thread=ServerThread.of(server.pid)
        workers=os.sched_getaffinity(thread.pid)
        require(len(workers)>=2 and not workers & set(siblings),"Worker affinity overlaps measured physical core")
        os.sched_setaffinity(thread.tid,{args.cpu})
        require(os.sched_getaffinity(thread.tid)=={args.cpu},"Wrong server affinity")
        meta["affinity"]={"server_thread":[args.cpu],"jvm_leader":sorted(workers)}
        save("manifest.json",meta)
        server.wait_for_log(r"Loading Minecraft 26\.3 with Fabric Loader 0\.20\.1",5)
        server.rcon("whitelist off")
        world=configure_benchmark_world(server)
        player.connect()
        player.wait_for(lambda _:player.inventory_state is not None,10,"receive player inventory")
        protect_benchmark_player(server,player)
        save("world-before.json",{"world":world,"player":benchmark_player_state(player)})
        audit={}
        with (args.output/"windows.jsonl").open("x",buffering=1) as out:
            for workload in classes(args.block):
                # One-segment preflight validates dense staging/reset on both arms.
                # Not included in any timing estimate or equal warmup schedule.
                for arm in (first(args.block,0),1-first(args.block,0)):
                    select(server,arm)
                    probe=(preflight(server,player,workload,arm) if preflight else command(server,workload=="sustained",arm,1))
                    await_client_fence(server,player,f"preflight-{workload}-{arm}")
                    require(empty(state(server)) and player.result_count==0,"Preflight state")
                    save(f"preflight-{workload}-{arm}.json",probe)
                for index in range(-WARMUP,TRIALS):
                    if index==0:
                        audit[workload+"-after-warmup"]=server.rcon_json("fastrecipes_arm_audit")
                    initial=first(args.block,index)
                    arms={}
                    for arm in (initial,1-initial):
                        arms[str(arm)]=arm_window(server,player,thread,sibling,workload,arm,f"{workload}-{index}-{arm}")
                    a,b=arms["0"],arms["1"]
                    if pair_check:
                        pair_check(workload,a,b)
                    else:
                        require(a["lookups"]==b["lookups"] and a["result_packets"]==b["result_packets"],
                                "A/A operation count mismatch")
                    row={"workload":workload,"index":index,"first":initial,"arms":arms,
                         "quality_pass":a["quality_pass"] and b["quality_pass"]}
                    out.write(json.dumps(row)+"\n")
                    print(json.dumps({"workload":workload,"index":index,"quality_pass":row["quality_pass"],
                          "focused_cpu_ns":[sum(s["cpu_ns"] for cmd in arms[str(i)]["commands"] for s in cmd["rows"]) for i in (0,1)],
                          "result_packets":a["result_packets"]}),flush=True)
                audit[workload+"-after-measurement"]=server.rcon_json("fastrecipes_arm_audit")
                save("arm-audit.json",audit)
        save("world-after.json",{"world":verify_benchmark_world(server),"player":benchmark_player_state(player)})
        require(verify_benchmark_world(server)==world,"World changed")
        select(server,0)
        player.assert_connected()
        require(not server.suspicious_lines(),"Unexpected server diagnostics: "+str(server.suspicious_lines()))
    finally:
        player.disconnect()
        try:
            server.stop()
        finally:
            if server.running: server.kill()
            shutil.copy2(server.directory/"console.log",args.output/"console.log")
    save("completed.json",{"session":session,"pairs":len(classes(args.block))*(WARMUP+TRIALS)})

if __name__=="__main__":
    main()
