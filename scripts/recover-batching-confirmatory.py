#!/usr/bin/env python3
"""Read-only recovery of v2 artifacts rejected by the known capability assertion.

Original archives are never modified on GitHub. Recovered markers are written
only to a separate local evidence copy, with explicit job/log provenance.
"""
import argparse
import importlib.util
import io
import json
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import time
import zipfile

spec = importlib.util.spec_from_file_location("confirm", Path(__file__).with_name("batching-confirmatory.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

SOURCE_RUN = 48187168990
SOURCE_HEAD = "559bdfd4f9189c902f66f026bcbc8299c3219898"
ERROR = "ValueError: Disabled arm recomputed via batching"
JOB_PATTERN = re.compile(r"^ab \(([^,]+), (\d+), ")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def matching_failure(log, job, artifact, gate, manifest):
    """Require the original failed validation, not merely a missing marker."""
    require(job.get("conclusion") == "failure", "Not a failed source job")
    failed = [step["name"] for step in job["steps"] if step["conclusion"] == "failure"]
    require(failed == ["Run fixed confirmatory JVM"], "Different failure step")
    require(artifact.get("name") == f"batching-confirmatory-ab-{manifest['cell']}-{manifest['block']}",
            "Wrong artifact")
    require(job["name"].startswith(f"ab ({manifest['cell']}, {manifest['block']}, "),
            "Wrong job identity")
    require("GATE: " + gate in log and "PHASE: ab" in log and
            "CELL: " + manifest["cell"] in log and "BLOCK: " + str(manifest["block"]) in log,
            "Missing original treatment gate/identity")
    require(log.count(ERROR) == 1 and "in check_row" in log and "in collect" in log and
            "in main" in log and "require_marker=False" in log,
            "Not the exact archived validator rejection")
    require("Traceback (most recent call last)" in log and
            "Results: " in log and manifest["session"] in log,
            "Missing original completed benchmark session")
    require(f"Artifact ID {artifact['id']}" in log and
            f"Artifact {artifact['name']} has been successfully uploaded!" in log,
            "Cannot bind uploaded artifact to failed job")
    return {"source_run": SOURCE_RUN, "source_head": SOURCE_HEAD, "job_id": job["id"],
            "artifact_id": artifact["id"], "artifact_digest": artifact.get("digest"),
            "job_log_sha256": sha256(log.encode()).hexdigest(),
            "original_error": ERROR, "manifest": manifest}


def gh_bytes(endpoint, paginate=False):
    cmd = ["gh", "api", endpoint]
    if paginate:
        cmd += ["--paginate", "--slurp"]
    # A single request at a time, including redirects. Bounded retries for
    # transient transport/secondary-rate-limit errors, never auth failures.
    for attempt in range(6):
        result = subprocess.run(cmd, capture_output=True)
        if result.returncode == 0:
            return result.stdout
        error = result.stderr.decode(errors="replace")
        retryable = any(s in error.lower() for s in
                        ("rate limit", "http 429", "http 502", "http 503",
                         "http 504", "connection reset", "timeout", "unexpected eof"))
        if not retryable or attempt == 5:
            raise subprocess.CalledProcessError(result.returncode, cmd, stderr=result.stderr)
        delay = min(120, 15 * 2**attempt)
        print(f"Transient GitHub API failure; retrying after {delay}s: {error[:250]}", flush=True)
        time.sleep(delay)


def gh_json(endpoint, paginate=False):
    return json.loads(gh_bytes(endpoint, paginate))


def source_snapshot(repo):
    run = gh_json(f"repos/{repo}/actions/runs/{SOURCE_RUN}")
    require(run["head_sha"] == SOURCE_HEAD and run["id"] == SOURCE_RUN, "Wrong source revision")
    require(run["run_attempt"] == 1, "Source attempt changed; investigate before pooling")
    jobs = [j for page in gh_json(f"repos/{repo}/actions/runs/{SOURCE_RUN}/jobs?per_page=100", True)
            for j in page["jobs"]]
    artifacts = [a for page in gh_json(f"repos/{repo}/actions/runs/{SOURCE_RUN}/artifacts?per_page=100", True)
                 for a in page["artifacts"] if not a.get("expired")]
    by_name = {}
    for artifact in artifacts:
        require(artifact["name"] not in by_name, "Duplicate artifact name")
        by_name[artifact["name"]] = artifact
    return run, jobs, by_name


def download_evidence(root, repo, artifacts):
    """Sequential downloads from the fixed inventory; no concurrent burst."""
    root.mkdir(parents=True, exist_ok=True)
    wanted = [a for name, a in sorted(artifacts.items())
              if name == "batching-confirmatory-calibration" or
              re.fullmatch(r"batching-confirmatory-(aa|ab)-[a-z0-9-]+-\d+", name)]
    require(any(a["name"] == "batching-confirmatory-calibration" for a in wanted),
            "Original calibration artifact not available")
    for i, artifact in enumerate(wanted, 1):
        folder = root / artifact["name"]
        require(not folder.exists(), f"Evidence folder already exists: {folder}")
        payload = gh_bytes(f"repos/{repo}/actions/artifacts/{artifact['id']}/zip")
        expected = artifact.get("digest")
        if expected:
            require(expected == "sha256:" + sha256(payload).hexdigest(),
                    f"Archive digest mismatch: {artifact['name']}")
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            for member in archive.infolist():
                path = Path(member.filename)
                require(not path.is_absolute() and ".." not in path.parts,
                        "Unsafe artifact path")
            archive.extractall(folder)
        if i % 20 == 0 or i == len(wanted):
            print(f"Downloaded {i}/{len(wanted)} original artifacts", flush=True)
        time.sleep(1)


def connector_log(job, artifact, gate, manifest):
    """Recheck timestamped source-log excerpts captured via the connector."""
    directory = Path(__file__).resolve().parents[1] / "docs/research/evidence"
    matches = []
    for path in directory.glob("r007-v2-*-logs-*.json"):
        records = json.loads(path.read_text())
        if str(job["id"]) in records:
            matches.append((path, records[str(job["id"])]))
    require(len(matches) == 1, "Missing or ambiguous connector log provenance")
    path, record = matches[0]
    expected = {"source_run": SOURCE_RUN, "source_head": SOURCE_HEAD, "source_attempt": 1,
                "job_id": job["id"], "cell": manifest["cell"], "block": manifest["block"],
                "artifact_id": artifact["id"], "gate": gate, "session": manifest["session"],
                "original_error_count": 1, "log_source": "github_connector_decoded_job_log",
                "log_url": f"https://api.github.com/repos/Recrafted-MC/fast-recipes/actions/jobs/{job['id']}/logs"}
    require(all(record.get(key) == value for key, value in expected.items()),
            "Connector log identity mismatch")
    evidence = matching_failure(record["excerpt"], job, artifact, gate, manifest)
    evidence["log_excerpt_sha256"] = evidence.pop("job_log_sha256")
    evidence["log_source"] = record["log_source"]
    evidence["log_url"] = record["log_url"]
    evidence["log_excerpt"] = record["excerpt"]
    evidence["connector_bundle_sha256"] = sha256(path.read_bytes()).hexdigest()
    return evidence


def recover(root, repo, out):
    # Freeze status and inventory before downloads: a mid-run snapshot stays
    # provisional even if the source completes while we are downloading.
    run, jobs, by_name = source_snapshot(repo)
    download_evidence(root, repo, by_name)
    aa = c.aggregate(root, "aa")
    original = root / "batching-confirmatory-calibration" / "calibration.json"
    require(original.is_file(), "Missing original calibration report")
    original_aa = json.loads(original.read_text())
    require(original_aa["protocol"] == c.PROTOCOL and original_aa["calibration"] == aa,
            "Recomputed A/A differs from original treatment authorization")
    recovered, rejected = [], []
    for job in jobs:
        match = JOB_PATTERN.match(job["name"])
        if job["conclusion"] != "failure" or not match:
            continue
        cell, block = match.group(1), int(match.group(2))
        name = f"batching-confirmatory-ab-{cell}-{block}"
        folder = root / name
        try:
            require(cell in aa and aa[cell]["pass"], "No original A/A authorization")
            require(folder.is_dir() and name in by_name, "Missing source artifact")
            require(not list(folder.rglob("confirmatory-complete.json")), "Existing completion marker; not recoverable")
            gate = c.digest(aa[cell])
            result = c.collect(folder, cell, "ab", block, gate, require_marker=False)
            manifest = result["manifest"]
            a = aa[cell]["runs"][0]["manifest"]
            require(a["input_sha256"] == manifest["input_sha256"] and a["fixture"] == manifest["fixture"],
                    "A/A and A/B input/fixture mismatch")
            try:
                log = gh_bytes(f"repos/{repo}/actions/jobs/{job['id']}/logs").decode("utf-8", errors="replace")
                time.sleep(1)
            except subprocess.CalledProcessError as error:
                print(f"Source log API failed for {job['id']}: {error.stderr.decode(errors='replace')[:300]}", flush=True)
                evidence = connector_log(job, by_name[name], gate, manifest)
            else:
                evidence = matching_failure(log, job, by_name[name], gate, manifest)
                evidence["log_source"] = "github_actions_job_log_api"
            # This marker belongs only to the recovered evidence copy.
            marker = next(folder.rglob("confirmatory-inputs.txt")).with_name("confirmatory-complete.json")
            c.save(marker, manifest)
            c.collect(folder, cell, "ab", block, gate)
            recovered.append(evidence)
            print(f"Recovered {cell} block {block}: source job {job['id']}", flush=True)
        except (ValueError, KeyError, OSError, TypeError, subprocess.CalledProcessError) as exc:
            rejected.append({"cell": cell, "block": block, "job_id": job["id"], "reason": str(exc)})
            print(f"Not recovered: {cell} block {block}: {exc}", flush=True)
    ab = c.aggregate(root, "ab", aa)
    complete = run["status"] == "completed"
    summary = {"protocol": c.PROTOCOL, "source_run": SOURCE_RUN, "source_head": SOURCE_HEAD,
               "source_status": run["status"], "source_conclusion": run["conclusion"],
               "provisional": not complete, "calibration": aa, "treatment": ab,
               "recovered": recovered, "unrecovered_failed_jobs": rejected,
               "all_cpu_gates_pass": complete and all(r["pass"] for r in ab.values()),
               "release_promoted": False}
    c.save(out, summary)
    print("A/A:"); c.report(aa)
    print("A/B:"); c.report(ab)
    print(f"Recovered {len(recovered)} jobs; {len(rejected)} unrecovered failures; provisional={not complete}")
    # A successfully completed analysis is distinct from a passing CPU gate.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("repo")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    recover(args.root, args.repo, args.output)


if __name__ == "__main__":
    main()
