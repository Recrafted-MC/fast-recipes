#!/usr/bin/env python3
"""Focused stock off/on intensity screen using the calibrated environment."""
import functools
import focused_environment as env
import focused_calibration as base
from focused_intensity_spec import PROTOCOL,WARMUP,TRIALS,SEGMENTS,COMMANDS,CELLS,classes,expected
from focused_crafting import empty,require,state

def select(server,arm):
    require(empty(state(server)),"Dirty menu before selection")
    r=server.rcon_json(f"fastrecipes_select_arm {arm} adaptive-hashed 16")
    require(r=={"arm":arm,"mode":"adaptive-hashed","capacity":16,"lookup_calls":0},str(r))
    require(server.rcon_json(f"fastrecipes_batch_arm {str(bool(arm)).lower()}")=={"batching":bool(arm)},"Wrong batching arm")

def command(server,workload,arm,segments):
    n,s,q=CELLS[workload]
    cmd=server.rcon_json(f"fastrecipes_focus_intensity {n} {s} {str(q).lower()} {segments} {str(bool(arm)).lower()}")
    require(all(cmd[k]==v for k,v in {"arm":arm,"quick":q,"crafts":n,"slots":s,"enabled":bool(arm),"segments":segments,"clean":True}.items()) and len(cmd["rows"])==segments,"Wrong command readback")
    ex=expected(workload,arm)
    for row in cmd["rows"]:
        require(all(row[k]==ex[k] for k in ("crafts","clicks","crafted_stat_delta","lookups")),"Result count changed")
    return cmd

def preflight(server,player,workload,arm):
    before=player.result_updates
    full=player.full_content_updates
    cmd=command(server,workload,arm,1)
    base.await_client_fence(server,player,f"screen-{workload}-{arm}-fence")
    cmd["result_packets"]=player.result_updates-before
    cmd["full_packets"]=player.full_content_updates-full
    ex=expected(workload,arm)
    require(cmd["result_packets"]==ex["slots"]+ex["result_packets"],"Unexpected preflight packet count")
    cmd["status"]=server.rcon_json("fastrecipes_batch_status")
    require(cmd["status"]["batching"] is bool(arm) and (not arm or not ex["quick"] or cmd["status"]["recomputations"] is True),"Wrong capability")
    return cmd

def arm_window(server,player,thread,sibling,workload,arm,label, *, command_count=COMMANDS):
    select(server,arm)
    require(base.benchmark_player_state(player)=={"health":20.0,"respawns":0},"Player survival")
    updates=player.result_updates
    full=player.full_content_updates
    before=base.read_cpu_counters(sibling)
    with thread.window(max_wait_fraction=.25) as outer:
        commands=[command(server,workload,arm,SEGMENTS) for _ in range(command_count)]
        base.await_client_fence(server,player,label)
    try:
        busy=max(base.cpu_busy_percent(before,base.read_cpu_counters(sibling)).values())
    except ValueError:
        busy=None
    require(empty(state(server)) and player.result_count==0,"Dirty or unsynchronized final menu")
    status=server.rcon_json("fastrecipes_batch_status")
    ex=expected(workload,arm)
    require(status["batching"] is bool(arm) and (not arm or not ex["quick"] or status["recomputations"] is True),"Wrong stock capability")
    arm_status=server.rcon_json("fastrecipes_arm_status")
    require(arm_status["arm"]==arm and arm_status["mode"]=="adaptive-hashed" and arm_status["capacity"]==16,"Wrong arm")
    lookups=sum(s[k] for cmd in commands for s in cmd["rows"] for k in ("lookups","setup_lookups","reset_lookups"))
    require(lookups==arm_status["lookup_calls"],"Lookup conservation failed")
    packets=player.result_updates-updates
    require(packets==command_count*SEGMENTS*(ex["slots"]+ex["result_packets"]),"Wrong window packet count")
    return {"arm":arm,"status":status,"commands":commands,"outer":outer.result,"sibling_busy_percent":busy,
            "quality_pass":outer.result["quality_pass"] and busy is not None and busy<=15,
            "lookups":lookups,"result_packets":packets,"full_packets":player.full_content_updates-full,
            "survival":base.benchmark_player_state(player)}

def pair_check(workload,a,b):
    sa,sb=([r for cmd in x["commands"] for r in cmd["rows"]] for x in (a,b))
    require(all(x[k]==y[k] for x,y in zip(sa,sb) for k in ("setup_lookups","reset_lookups","crafted_stat_delta")),"A/B setup/reset or output mismatch")

if __name__=="__main__":
    base.classes=classes
    base.select=select
    base.arm_window=arm_window
    base.main=functools.partial(base.main,preflight=preflight,pair_check=pair_check,extra_jvm_args=("-Dfastrecipes.focusedIntensity=true",))
    env.main(protocol=PROTOCOL,warmup=WARMUP,trials=TRIALS,blocks=range(4))
