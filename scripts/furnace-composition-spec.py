"""R-008 composition and input-change attribution; count-only, no timing."""
import importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location("tick_contract",Path(__file__).with_name("furnace-attribution-spec.py"))
tick=importlib.util.module_from_spec(s);s.loader.exec_module(tick)
require=tick.require
PROTOCOL="r008-furnace-composition-v1"
ARMS=("stock-off","stock-misses","lithium-misses")
WORKLOADS=("lit-invalid",)
POPULATION=96
ROUNDS=8
CASES={
    "same-item":("raw_iron",(("raw_iron",1),("raw_iron",2))),
    "valid-alternation":("sand",(("cobblestone",2),("sand",2))),
    "invalid-alternation":("bedrock",(("barrier",2),("bedrock",2))),
    "mixed-alternation":("sand",(("bedrock",2),("sand",2))),
}
VALID={"raw_iron","sand","cobblestone"}

def check_window(row,arm):
    # Lit-invalid should execute all scheduled ticks even with Lithium.
    mapped="stock-misses" if arm.endswith("misses") else "stock-off"
    out=tick.check_window(row,mapped)
    if arm.endswith("misses"):
        require(out["scans"]==0 and out["cached_miss"]==out["fallback"],"Expected warmed negative reuse")
    return out

def schedule():
    return [(case,i,*seq[i%2]) for case,(_,seq) in CASES.items() for i in range(ROUNDS)]

def check_mutation(row,arm):
    case,i,name,n=row["case"],row["round"],row["item"],row["amount"]
    require((case,i,name,n) in schedule(),"Unexpected mutation schedule")
    initial,seq=CASES[case]
    prior=(initial,2) if i==0 else seq[(i-1)%2]
    before,after=tick.state(row["before"]),tick.state(row["after"])
    require(before[:3]==(f"{prior[0]}:{prior[1]}","air:0","air:0") and after[:3]==(f"{name}:{n}","air:0","air:0"),"Unexpected mutation item/fuel/output")
    require(before[3:]==after[3:] and after[3:]==(0,0,200,False),"Unexpected progress/burn/time state")
    c=row["counts"]; start=row["before"]["game_time"]; end=row["after"]["game_time"]
    require(row["before"]["frozen_idle"] is True and row["after"]["frozen_idle"] is True,"Not frozen")
    require(c["mode"]=="input-setItem" and start==end==c["start_game_time"]==c["end_game_time"] and c["ticks_elapsed"]==0,"Mutation advanced world time")
    require(c["sprint_requests"]==c["sprint_decisions"]==c["sprint_finishes"]==0,"Mutation sprint")
    for key in ("mutations","hinted","fallback","present","scans","cached_miss","cached_hit"):
        x,lo,hi=(c[key],c[key+"_min"],c[key+"_max"])
        require(all(type(y) is int for y in (x,lo,hi)) and 0<=lo<=hi<=1 and POPULATION*lo<=x<=POPULATION*hi,"Counter bounds "+key)
    require(c["mutations"]==POPULATION and c["mutations_min"]==1,"Missing mutations")
    require(c["fallback"]<=c["hinted"] and c["hinted"]-c["fallback"]<=c["present"]<=c["hinted"],"Hint conservation")
    require(c["fallback"]==c["scans"]+c["cached_miss"]+c["cached_hit"],"Fallback conservation")
    require(c["cached_hit"]==0 and (arm.endswith("misses") or c["cached_miss"]==0),"Unexpected cache reuse")
    expected=0 if case=="same-item" else POPULATION
    require(c["hinted"]==expected and c["present"]==(expected if name in VALID else 0),"Unexpected lookup/result count")
    fallback=0 if case=="same-item" or (case=="mixed-alternation" and name=="sand") else POPULATION
    require(c["fallback"]==fallback,"Unexpected hint fallback")
    if case=="valid-alternation":
        require(c["scans"]==POPULATION,"Valid fallback must search with positive cache off")
    return {"case":case,"round":i,"item":name,"amount":n,"mutations":c["mutations"],"hinted":c["hinted"],"hint_success":c["hinted"]-c["fallback"],"fallback":c["fallback"],"scans":c["scans"],"cached_miss":c["cached_miss"],"present":c["present"]}
