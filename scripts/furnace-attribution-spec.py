"""Frozen R-008 diagnostic contracts; no timing inference."""
PROTOCOL="r008-furnace-attribution-v1"
ARMS=("stock-off","stock-misses","lithium-off")
WORKLOADS=("empty","steady","invalid","lit-invalid","transition")
TICKS=405
POPULATION=96

def require(ok,message):
    if not ok: raise ValueError(message)

def state(snapshot):
    require(sum(snapshot["states"].values())==POPULATION and len(snapshot["states"])==1,"Nonuniform or incomplete fixture")
    key=next(iter(snapshot["states"]))
    i,f,o,lit,progress,total,lit_flag=key.split(",")
    return i,f,o,int(lit),int(progress),int(total),lit_flag=="true"

def check_window(row,arm):
    w=row["workload"]; c=row["counts"]; a=state(row["before"]); b=state(row["after"])
    require(w in WORKLOADS,"Unexpected workload")
    require(c["ticks_elapsed"]==TICKS and row["after"]["game_time"]-row["before"]["game_time"]==TICKS,"Unexpected elapsed game ticks")
    for k in ("ticks","hinted","fallback","present","scans","cached_miss","cached_hit"):
        x,lo,hi=(c[k],c[k+"_min"],c[k+"_max"])
        require(all(type(v) is int for v in (x,lo,hi)) and 0<=lo<=hi and POPULATION*lo<=x<=POPULATION*hi,"Invalid count bounds "+k)
    require(c["ticks_max"]<=TICKS and c["ticks"]<=POPULATION*TICKS,"Excess ticks")
    if arm!="lithium-off":
        require(c["ticks"]==POPULATION*TICKS and c["ticks_min"]==TICKS,"Stock lost fixture ticks")
    require(c["fallback"]<=c["hinted"] and c["hinted"]-c["fallback"]<=c["present"]<=c["hinted"],"Hint conservation")
    require(c["fallback"]==c["scans"]+c["cached_miss"]+c["cached_hit"],"Unhinted conservation")
    require(c["cached_hit"]==0 and (arm=="stock-misses" or c["cached_miss"]==0),"Unexpected cache serve")
    require(a[4]==0 and b[4]==0,"Unexpected cooking progress")
    require(a[6]==(a[3]>0) and b[6]==(b[3]>0),"LIT state mismatch")
    if w=="empty":
        require(a[:5]==b[:5]==("air:0","air:0","air:0",0,0) and c["hinted"]==0,"Idle state")
    elif w=="invalid":
        require(a[:5]==b[:5]==("bedrock:2","coal:2","air:0",0,0),"Invalid state")
        require(c["hinted"]==c["fallback"]==c["ticks"] and c["present"]==0,"Invalid tick path")
    elif w=="lit-invalid":
        require(a[:3]==b[:3]==("bedrock:2","coal:1","air:0") and a[3]>TICKS and b[3]==a[3]-TICKS,"Lit invalid state")
        require(c["ticks"]==POPULATION*TICKS and c["hinted"]==c["fallback"]==c["ticks"] and c["present"]==0,"Lit invalid path")
    else:
        source,product=("raw_iron","iron_ingot") if w=="steady" else ("sand","glass")
        require(a[:3]==(source+":2","coal:"+("2" if w=="steady" else "1"),"air:0"),"Valid input state")
        require(b[:3]==("air:0","coal:1",product+":2") and b[3]>0,"Valid output/fuel")
        require(c["hinted"]>=POPULATION*400 and c["present"]==c["hinted"],"Valid lookup path")
    if arm=="stock-misses" and w in ("invalid","lit-invalid"):
        require(c["cached_miss"]>0,"No negative reuse")
    return {"workload":w,"scheduled":POPULATION*TICKS,"executed":c["ticks"],"hinted":c["hinted"],"hint_success":c["hinted"]-c["fallback"],"fallback":c["fallback"],"scans":c["scans"],"cached_miss":c["cached_miss"],"present":c["present"]}
