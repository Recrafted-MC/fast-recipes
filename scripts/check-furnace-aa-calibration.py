#!/usr/bin/env python3
"""Offline validation and summary for R-008 furnace A/A calibration."""
import argparse
import json
import sys
from pathlib import Path

spec_path = Path(__file__).with_name("furnace-aa-calibration-spec.py")
import importlib.util
loader = importlib.util.spec_from_file_location("furnace_aa_spec", spec_path)
contract = importlib.util.module_from_spec(loader)
loader.loader.exec_module(contract)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    pairs = {}
    errors = {}
    selected = (0,) if args.preflight else contract.PAIRS
    for pair in selected:
        try:
            pairs[str(pair)] = contract.check_pair(args.root / f"furnace-aa-v2-pair-{pair}", pair)
        except (ValueError, KeyError, TypeError, OSError) as error:
            errors[str(pair)] = str(error)
    valid = not errors and len(pairs) == len(selected)
    report = {
        "protocol": contract.PROTOCOL,
        "preflight": args.preflight,
        "valid": valid,
        "errors": errors,
        "pairs": pairs,
        "summary": contract.summarize(list(pairs.values())) if valid and not args.preflight else None,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": valid, "errors": errors, "summary": report["summary"]}), flush=True)
    if not valid:
        raise SystemExit("Incomplete or invalid A/A evidence; do not expand to treatment")


if __name__ == "__main__":
    main()
