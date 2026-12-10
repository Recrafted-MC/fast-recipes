#!/usr/bin/env python3
"""Bounded isolated A/A calibration, frozen v2 schedule."""
import focused_environment

if __name__ == "__main__":
    focused_environment.main(protocol="r007m-focused-aa-v2",warmup=32,trials=16,blocks=range(4))
