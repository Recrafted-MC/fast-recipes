#!/usr/bin/env python3
"""Longer host windows, unchanged per-segment CPU/alloc timers."""
import functools
import focused_intensity as i
from focused_short_spec import PROTOCOL,MEASURED_COMMANDS,classes,command_count

def window(server,player,thread,sibling,workload,arm,label):
    index=int(label.removeprefix(workload+"-").rsplit("-",1)[0])
    return i.arm_window(server,player,thread,sibling,workload,arm,label,
                        command_count=command_count(workload,index))

if __name__=="__main__":
    i.base.classes=classes
    i.base.select=i.select
    i.base.arm_window=window
    i.base.main=functools.partial(i.base.main,preflight=i.preflight,pair_check=i.pair_check,
        extra_jvm_args=("-Dfastrecipes.focusedIntensity=true",),measured_commands=MEASURED_COMMANDS)
    i.env.main(protocol=PROTOCOL,warmup=i.WARMUP,trials=i.TRIALS,blocks=range(4))
