#!/usr/bin/env python3
"""Lit-invalid composition and real input-change count diagnostic; no CPU timing."""
import argparse, hashlib, importlib.util, json, os, shutil, sys
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"benchmarks"))
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
spec=module("contract",ROOT/"scripts/furnace-composition-spec.py")
fixture=module("fixture",ROOT/"scripts/run-furnace-study.py")
from server_baseline import configure_benchmark_world,verify_benchmark_world,protect_benchmark_player,benchmark_player_state
from focused_environment import task_snapshot,audit
from mc_lab.host import cpu_thread_siblings,wait_for_quiet_cpu_core,snapshot_host

def sprint(server,ticks):
    start=len(server.lines)
    server.rcon(f"tick sprint {ticks}t")
    server.wait_for_log("Sprint completed",45,start=start)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("install","packets","mod","probe","lithium","output"): p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--block",type=int,choices=range(3),required=True);p.add_argument("--cpu",type=int,required=True);p.add_argument("--accept-eula",action="store_true",required=True)
    a=p.parse_args();arm=spec.ARMS[a.block]
    physical=set(cpu_thread_siblings(a.cpu));workers=set(os.sched_getaffinity(0))
    spec.require(len(physical)==2 and len(workers)>=2 and not workers&physical,"Controller affinity")
    q=wait_for_quiet_cpu_core(a.cpu,max_busy_percent=10,max_cpu_pressure_some_avg10=5,stable_samples=10,timeout_seconds=600)
    spec.require(q.quiet,"Quiet core gate")
    session="furnace-attribution-"+uuid4().hex[:10]
    mods=a.install.resolve()/"test-mods"/session;mods.mkdir(parents=True)
    for j in (a.mod,a.probe,*([a.lithium] if a.block==2 else [])): shutil.copy2(j,mods)
    os.environ["MC_TEST_PROTOCOL_VERSION"]="777"
    options=fixture.LabConfig.from_env().server_options()
    server=fixture.ServerProcess(a.install.resolve(),session,"java",fixture.PacketIds.load(a.packets),loader="fabric",mods=mods,command_prefix=options["command_prefix"],
        jvm_args=[*options["jvm_args"],"-Dfastrecipes.furnaceHits=false",f"-Dfastrecipes.furnaceMisses={str(a.block!=0).lower()}","-Dfastrecipes.lookup=off","-Dfastrecipes.batchCrafting=false","-Dfastrecipes.furnaceMutationProbe=true"])
    a.output.mkdir(parents=True,exist_ok=False)
    def save(name,obj): fixture.save(a.output/name,obj)
    meta={"protocol":spec.PROTOCOL,"block":a.block,"arm":arm,"session":session,
        "inputs":{j.name:hashlib.sha256(j.read_bytes()).hexdigest() for j in (a.mod,a.probe,a.lithium)},
        "fixture_sha256":fixture.install_fixture(server.world,0),"quiet":q.as_dict(),"host":snapshot_host(),
        "cpu":a.cpu,"physical":sorted(physical),"workers":sorted(workers),"controller_pid":os.getpid(),"jvm_args":server.jvmOptions()}
    spec.require(all(sum(x.startswith(prefix) for x in meta["jvm_args"])==1 for prefix in ("-Xms","-Xmx")),"Duplicate or missing heap settings")
    save("manifest.json",meta)
    try:
        server.start()
        thread=fixture.ServerThread.of(server.pid)
        spec.require(set(os.sched_getaffinity(thread.pid))==workers,"JVM worker affinity")
        os.sched_setaffinity(thread.tid,{a.cpu})
        meta.update(pid=thread.pid,tid=thread.tid);save("manifest.json",meta)
        server.rcon("whitelist off")
        world=configure_benchmark_world(server)
        bot=server.bot("FurnaceStudy")
        server.rcon("setblock 0 200 0 minecraft:stone")
        server.rcon(f"tp {bot.name} 0.5 201 0.5")
        protect_benchmark_player(server,bot)
        server.rcon("forceload add 0 0")
        server.rcon("tick freeze")
        def snap(): return server.rcon_json("fr_furnace_snapshot")
        def audit_tasks():
            cs,js=task_snapshot(os.getpid()),task_snapshot(thread.pid)
            errors=audit(cs,js,thread.tid,a.cpu,physical,workers)
            spec.require(not errors,"Affinity violations: "+str(errors))
            return {"controller":cs,"jvm":js}
        save("world-before.json",{"world":world,"player":benchmark_player_state(bot)})
        rows=[]
        for w in spec.WORKLOADS:
            fixture.function(server,"place")
            # Allow an empty furnace to reach its normal idle/sleep state.
            sprint(server,20)
            if w in ("steady","lit-invalid","transition"):
                fixture.function(server,"load_raw_iron")
            if w in ("lit-invalid","transition"):
                sprint(server,20)
                source="bedrock" if w=="lit-invalid" else "sand"
                # Preserve the live lit block entity and fuel; changing input
                # calls vanilla setItem/getTotalCookTime outside counted ticks.
                for pos in fixture.POSITIONS:
                    reply=server.rcon(f"item replace block {pos} container.0 with minecraft:{source} 2")
                    spec.require("replaced" in reply.lower(),"Input transition failed: "+reply)
            elif w=="invalid":
                fixture.function(server,"load_bedrock")
            before=snap(); tasks_before=audit_tasks()
            spec.require(server.rcon_json("fr_furnace_begin")=={"started":True},"Count start")
            sprint(server,spec.tick.TICKS)
            counts=server.rcon_json("fr_furnace_end")
            after=snap();tasks_after=audit_tasks()
            row={"workload":w,"before":before,"after":after,"counts":counts,"tasks_before":tasks_before,"tasks_after":tasks_after}
            rows.append(row);save("windows.json",rows)
            print(json.dumps(spec.check_window(row,arm)),flush=True)
            fixture.function(server,"remove")
        mutations=[]
        for case,(initial,seq) in spec.CASES.items():
            fixture.function(server,"place")
            sprint(server,20)
            # Prime each real attached entity with input only, no fuel or output.
            for pos in fixture.POSITIONS:
                reply=server.rcon(f"item replace block {pos} container.0 with minecraft:{initial} 2")
                spec.require("replaced" in reply.lower(),"Initial input failed: "+reply)
            for i in range(spec.ROUNDS):
                name,n=seq[i%2]
                before=snap(); tasks_before=audit_tasks()
                counts=server.rcon_json(f"fr_furnace_mutate {name} {n}")
                after=snap(); tasks_after=audit_tasks()
                row={"case":case,"round":i,"item":name,"amount":n,"before":before,"after":after,"counts":counts,
                     "tasks_before":tasks_before,"tasks_after":tasks_after}
                mutations.append(row);save("mutations.json",mutations)
                print(json.dumps(spec.check_mutation(row,arm)),flush=True)
            fixture.function(server,"remove")
        save("world-after.json",{"world":verify_benchmark_world(server),"player":benchmark_player_state(bot)})
        spec.require(not server.suspicious_lines(),"Unexpected server diagnostics: "+str(server.suspicious_lines()))
    finally:
        try: server.stop()
        finally:
            if server.running: server.kill()
            shutil.copy2(server.directory/"console.log",a.output/"console.log")
    save("completed.json",{"session":session,"windows":len(rows),"mutations":len(mutations)})
if __name__=="__main__": main()
