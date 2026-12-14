#!/usr/bin/env python3
"""Verdict reproduction set — leg package assembler (stage 1.5).

Builds ONE leg's registration package from the build1 reference
package (panels, CSVs, reported values are the frozen recipe
constants of the VM reference build) plus that leg's own bindings:
its G1 report file and its installed-environment manifest, bound
into manifest.json BEFORE the preliminary commits — diagnose
verifies them against the running environment, and the closing
transitions allow the manifest to gain only attempts_log_sha256
afterwards, so they cannot be added later.

Output layout mirrors build1: <out>/repo with pkg/ + attempts.jsonl
and two commits (content, then record adding preliminary_commit).
Self-checks with load_registration(phase="preliminary").
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
sys.path.insert(0, REPO_ROOT)

from audit_app import grain_cli as cli  # noqa: E402
from audit_app import grain_core as gc  # noqa: E402

GIT_ENV_EXTRA = {
    "GIT_AUTHOR_NAME": "Repro Set",
    "GIT_AUTHOR_EMAIL": "repro@example.invalid",
    "GIT_COMMITTER_NAME": "Repro Set",
    "GIT_COMMITTER_EMAIL": "repro@example.invalid",
}


def _git(repo, *a, env_extra=None):
    env = dict(os.environ, **GIT_ENV_EXTRA, **(env_extra or {}))
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True,
                       text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a)} failed: {r.stderr}")
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-repo", required=True)
    ap.add_argument("--g1-file", required=True)
    ap.add_argument("--env-manifest-file", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--remote-url", required=True)
    ap.add_argument("--remote-host", required=True)
    ap.add_argument("--epoch", required=True, type=int)
    args = ap.parse_args()

    src_pkg = os.path.join(args.src_repo, "pkg")
    repo = os.path.join(args.out, "repo")
    pkg = os.path.join(repo, "pkg")
    os.makedirs(pkg)
    for name in os.listdir(src_pkg):
        shutil.copy2(os.path.join(src_pkg, name), os.path.join(pkg, name))
    shutil.copy2(os.path.join(args.src_repo, "attempts.jsonl"),
                 os.path.join(repo, "attempts.jsonl"))
    shutil.copy2(args.g1_file, os.path.join(pkg, "g1_report.json"))
    shutil.copy2(args.env_manifest_file,
                 os.path.join(pkg, "installed_manifest.json"))

    with open(os.path.join(src_pkg, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    manifest.pop("preliminary_commit", None)
    env_manifest = json.load(open(args.env_manifest_file, encoding="utf-8"))
    manifest["core_set_hash"] = cli.core_set_hash(cli.core_file_set())
    manifest["remote_url"] = args.remote_url
    manifest["remote_host"] = args.remote_host
    manifest["g1_report"] = {"reports": {args.tag: {
        "path": "g1_report.json",
        "sha256": gc.file_sha256(os.path.join(pkg, "g1_report.json"))}}}
    manifest["lock"] = {
        "installed_manifests": {args.tag: {
            "file": "installed_manifest.json",
            "sha256": gc.file_sha256(
                os.path.join(pkg, "installed_manifest.json"))}},
        "package_set": cli.package_set(env_manifest)}
    with open(os.path.join(pkg, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
        f.write("\n")

    date = f"{args.epoch} +0900"
    env = {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    _git(repo, "init", "-b", "main")
    _git(repo, "remote", "add", "origin", args.remote_url)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "repro preliminary content", env_extra=env)
    content = _git(repo, "rev-parse", "HEAD")
    manifest["preliminary_commit"] = content
    with open(os.path.join(pkg, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
        f.write("\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "repro preliminary record", env_extra=env)
    record = _git(repo, "rev-parse", "HEAD")

    rows, man, problems, row_input = cli.load_registration(pkg, phase="preliminary")
    print(f"content commit: {content}")
    print(f"record commit:  {record}")
    print(f"load_registration problems: {problems}")
    print(f"row_input deviations: {row_input}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
