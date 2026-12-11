"""Frozen R-007S stock intensity screen schedule and count contracts."""
PROTOCOL="r007s-stock-intensity-v1"
WARMUP=32
TRIALS=16
SEGMENTS=4
COMMANDS=4
CELLS={"ordinary":(8,1,False),"table1":(1,4,True),"table4":(4,4,True),
       "table16":(16,4,True),"table64":(64,4,True),"planks64":(64,1,True)}
def classes(block):
    a=list(CELLS)
    return tuple((a,a[::-1],a[3:]+a[:3],(a[3:]+a[:3])[::-1])[block])
def expected(workload,arm):
    n,s,q=CELLS[workload]
    return {"crafts":n,"slots":s,"quick":q,"clicks":1 if q else n,
            "crafted_stat_delta":n*(1 if s==4 else 4),
            "lookups":n*(2 if q and arm else s+1),
            "result_packets":n*(s if q and not arm else 1)}
