#!/usr/bin/env python3
"""Recover only the known R-007 Lithium console-path failure, never rerun Minecraft."""
import argparse
import importlib.util
import io
import json
import re
import time
import zipfile
from hashlib import sha256
from pathlib import Path

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

s = load("lithium_screen", "batching-lithium-screen.py")
g = load("github_recovery", "recover-batching-confirmatory.py")
require = s.c.require
SOURCE_RUN = 48409226394
SOURCE_HEAD = "4e8dbee36ddc5dd5e1a18387e6a75ca7ae54195b"
ERROR = "ValueError: Missing or duplicate session console"
STEP = "Run matched batching-off/off and batching-off/on JVMs with Lithium"
REPO = "Recrafted-MC/fast-recipes"


def provenance(record, job, artifact, cell, block, sessions):
    expected = {"source_run": SOURCE_RUN, "source_head": SOURCE_HEAD,
                "source_attempt": 1, "job_id": job["id"], "cell": cell,
                "block": block, "artifact_id": artifact["id"],
                "artifact_digest": artifact["digest"]}
    require(all(record.get(k) == v for k, v in expected.items()), "Wrong connector provenance")
    name = f"batching-lithium-{cell}-{block}"
    require(job["name"] == f"paired ({cell}, {block})" and job["conclusion"] == "failure"
            and [step["name"] for step in job["steps"] if step["conclusion"] == "failure"] == [STEP],
            "Unexpected original job failure")
    require(artifact["name"] == name and re.fullmatch(r"sha256:[0-9a-f]{64}", artifact["digest"]),
            "Wrong source archive")
    log = record["excerpt"]
    require(log.count(ERROR) == 1 and "Traceback (most recent call last)" in log
            and "in block_result" in log and "in collect" in log and "in <module>" in log
            and 'len(logs)==1' in log, "Not the exact console-path failure")
    require(f"CELL: {cell}" in log and f"BLOCK: {block}" in log
            and f"Artifact ID {artifact['id']}" in log
            and f"Artifact {name} has been successfully uploaded!" in log,
            "Source job or upload identity mismatch")
    found = re.findall(r"Results: [^;\n]*/results/([^/;\s]+); console: [^\n]*/sessions/([^/\s]+)/console\.log", log)
    require(len(found) == 2 and all(a == b for a,b in found)
            and {a for a,b in found} == set(sessions), "Original sessions do not match archived sessions")
    return {**expected, "original_error": ERROR, "sessions": sorted(sessions),
            "log_source": "github_connector_decoded_job_log_excerpt",
            "log_excerpt_sha256": sha256(log.encode()).hexdigest()}


def recover(root, repo, output):
    require(repo == REPO, "Wrong source repository")
    endpoint = f"repos/{repo}/actions/runs/{SOURCE_RUN}"
    run = g.gh_json(endpoint)
    require(run["id"] == SOURCE_RUN and run["head_sha"] == SOURCE_HEAD
            and run["run_attempt"] == 1 and run["status"] == "completed"
            and run["conclusion"] == "failure", "Wrong source run or attempt")
    jobs = [j for page in g.gh_json(endpoint + "/jobs?per_page=100", True) for j in page["jobs"]]
    arts = [a for page in g.gh_json(endpoint + "/artifacts?per_page=100", True)
            for a in page["artifacts"] if not a["expired"]]
    records = {}
    for path in sorted((Path(__file__).resolve().parents[1] / "docs/research/evidence").glob("r007-lithium-source-logs-*.json")):
        for key, record in json.loads(path.read_text()).items():
            require(key not in records, "Duplicate connector log record")
            records[key] = record
    require(len(records) == len(s.CELLS)*s.BLOCKS, "Incomplete connector log inventory")
    root.mkdir(parents=True, exist_ok=False)
    recovered, rejected = [], []
    for cell in s.CELLS:
        for block in range(s.BLOCKS):
            name = f"batching-lithium-{cell}-{block}"
            folder = root / name
            try:
                j = [j for j in jobs if j["name"] == f"paired ({cell}, {block})"]
                a = [a for a in arts if a["name"] == name]
                require(len(j) == len(a) == 1, "Missing or duplicate source job/artifact")
                job, artifact = j[0], a[0]
                payload = g.gh_bytes(f"repos/{repo}/actions/artifacts/{artifact['id']}/zip")
                require(artifact["digest"] == "sha256:" + sha256(payload).hexdigest(), "Source archive digest mismatch")
                with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                    members = archive.infolist()
                    require(len({m.filename for m in members}) == len(members), "Duplicate ZIP entry")
                    for member in members:
                        path = Path(member.filename)
                        require(not path.is_absolute() and ".." not in path.parts, "Unsafe archive path")
                    archive.extractall(folder)
                require(not list(folder.rglob("lithium-complete.json")), "Unexpected original completion marker")
                inputs = list(folder.rglob("lithium-inputs.txt"))
                require(len(inputs) == 1 and inputs[0].read_text().splitlines()[0] == SOURCE_HEAD,
                        "Original measurement revision mismatch")
                result = s.block_result(folder, cell, block)
                sessions = [r["session"] for r in result["runs"].values()]
                evidence = provenance(records[str(job["id"])], job, artifact, cell, block, sessions)
                # Only the separate recovered copy gets a reconstructed marker.
                s.c.save(inputs[0].with_name("lithium-complete.json"), result)
                recovered.append(evidence)
                print(f"Recovered {cell} block {block}: {artifact['id']}", flush=True)
            except (ValueError, KeyError, OSError, TypeError, IndexError, zipfile.BadZipFile, g.subprocess.CalledProcessError) as exc:
                rejected.append({"cell": cell, "block": block, "reason": str(exc)})
                print(f"Not recovered {cell} block {block}: {exc}", flush=True)
            time.sleep(1)
    report = s.aggregate(root)
    report.update(source_run=SOURCE_RUN, source_head=SOURCE_HEAD, source_attempt=1,
                  source_conclusion=run["conclusion"], recovered=recovered, rejected=rejected)
    report["screen_complete"] = report["screen_complete"] and not rejected and len(recovered) == len(s.CELLS)*s.BLOCKS
    s.c.save(output, report)
    print(f"Recovered {len(recovered)}/{len(s.CELLS)*s.BLOCKS} blocks; rejected {len(rejected)}", flush=True)
    if not report["screen_complete"]:
        raise SystemExit("Incomplete recovery; inspect retained per-cell evidence")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("repo")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    recover(args.root, args.repo, args.output)
