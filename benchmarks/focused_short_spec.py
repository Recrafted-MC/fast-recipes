"""Frozen short-duration follow-up. Counts are commands of four segments."""
PROTOCOL="r007s-short-density-v1"
MEASURED_COMMANDS={"table1":64,"table4":64,"table16":32}

def classes(block):
    return (("table1","table4","table16"),("table16","table4","table1"),
            ("table4","table16","table1"),("table1","table16","table4"))[block]

def command_count(workload,index):
    return 4 if index<0 else MEASURED_COMMANDS[workload]
