"""Grain CLI: analyze / fixture / diagnose / batch / finalize.

Implements the FEATURE_SPEC (i18n + grain) command surface (section 2.9),
the literature validation protocol (section 4) and the freeze identity
rules (section 4.4). Batch produces results only; verdicts exist solely
as finalize output.
"""
import argparse
import csv
import hashlib
import importlib.metadata
import io
import json
import math
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audit_app import grain_core as gc
from audit_app import grain_reference as gr

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ helpers

def _load_json(path):
    if not os.path.isfile(path):
        raise gc.GrainError("missing_input", f"file missing: {path}")
    with open(path, "r", encoding="utf-8-sig") as f:
        try:
            return json.load(f)
        except ValueError as e:
            raise gc.GrainError("bad_json", f"unparseable JSON in {path}: {e}")


def _write_json(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def _sym_diff(a, b):
    return gc.symmetric_rel_diff(a, b)


def core_file_set():
    """Analysis sources reachable from this CLI (spec 4.4 freeze scope).

    Derived, not hand-listed: walk the static import graph inside the
    audit_app package from grain_cli.py (plus the package __init__,
    which every import executes). A new helper module imported by any
    reachable file enters the freeze automatically.
    """
    import ast as _ast

    def candidates(module_parts):
        out = []
        p = os.path.join(REPO_ROOT, *module_parts)
        out.append(p + ".py")
        out.append(os.path.join(p, "__init__.py"))
        return out

    seen = {}
    queue = ["audit_app/__init__.py", "audit_app/grain_cli.py"]
    while queue:
        rel = queue.pop()
        if rel in seen:
            continue
        path = os.path.join(REPO_ROOT, rel)
        seen[rel] = gc.file_sha256(path)
        with open(path, encoding="utf-8") as f:
            tree = _ast.parse(f.read())
        pkg_parts = rel.split("/")[:-1]
        for node in _ast.walk(tree):
            mods = []
            if isinstance(node, _ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, _ast.ImportFrom):
                if node.level:
                    base = pkg_parts[:len(pkg_parts) - node.level + 1] if node.level > 1 else pkg_parts
                    if node.module:
                        mods = [".".join(base + node.module.split("."))]
                    mods += [".".join(base + [a.name]) for a in node.names]
                elif node.module:
                    mods = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            for m in mods:
                if m == "audit_app" or m.startswith("audit_app."):
                    for cand in candidates(m.split(".")):
                        if os.path.isfile(cand):
                            r = os.path.relpath(cand, REPO_ROOT).replace(os.sep, "/")
                            if r not in seen:
                                queue.append(r)
    return dict(sorted(seen.items()))


def core_set_hash(core_set):
    return gc.sha256_hex(gc.canonical_json_bytes(core_set))


def library_versions():
    out = {}
    for name in ("numpy", "scipy", "scikit-image", "Pillow", "tifffile", "imageio"):
        try:
            out[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            out[name] = None
    return out


def runtime_record():
    import platform as _pf
    import socket
    import sysconfig
    return {"python": _pf.python_version(), "implementation": _pf.python_implementation(),
            "platform_tag": sysconfig.get_platform(), "hostname": socket.gethostname()}


# ------------------------------------------------------- environment lock

_SKIP_MANIFEST_NAMES = {"RECORD", "INSTALLER", "REQUESTED", "entry_points.txt"}


def installed_file_manifest():
    """Committed-manifest candidate: per-distribution payload file hashes.

    Payload = files inside package directories / top-level modules in
    site-packages; excludes __pycache__/.pyc and entry-point scripts.
    """
    manifest = {}
    for dist in importlib.metadata.distributions():
        name = dist.metadata["Name"]
        files = {}
        if dist.files:
            for f in dist.files:
                rel = str(f)
                if "__pycache__" in rel or rel.endswith((".pyc", ".pyo")):
                    continue
                if os.path.basename(rel) in _SKIP_MANIFEST_NAMES:
                    continue
                try:
                    p = dist.locate_file(f)
                    if not os.path.isfile(p):
                        continue
                    # entry-point scripts live outside site-packages trees
                    if os.path.basename(os.path.dirname(str(p))) in ("bin", "Scripts"):
                        continue
                    files[rel] = gc.file_sha256(str(p))
                except Exception:
                    continue
        manifest[name] = {"version": dist.version, "files": files}
    return manifest


def verify_installed_manifest(committed):
    current = installed_file_manifest()
    problems = []
    for name in current:
        if name not in committed:
            problems.append(f"unexpected distribution installed: {name}")
    for name, rec in committed.items():
        cur = current.get(name)
        if cur is None:
            problems.append(f"distribution missing: {name}")
            continue
        if cur["version"] != rec["version"]:
            problems.append(f"version mismatch: {name} {rec['version']} != {cur['version']}")
            continue
        if cur["files"] != rec["files"]:
            problems.append(f"installed files differ: {name}")
    return problems


def package_set(manifest):
    return {name: rec["version"] for name, rec in sorted(manifest.items())}


# ------------------------------------------------------------- git + tokens

def _git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise gc.GrainError("git_failed", f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def git_commit_reachable_from_remote(repo, commit):
    _git(repo, "fetch", "--all", "--quiet", check=False)
    r = _git(repo, "branch", "-r", "--contains", commit, check=False)
    return bool(r.stdout.strip())


def git_is_ancestor(repo, ancestor, descendant):
    r = _git(repo, "merge-base", "--is-ancestor", ancestor, descendant, check=False)
    return r.returncode == 0


def remote_host_problem(manifest):
    """Spec 4.2 single remote policy: the declared remote must live on a
    different host than the machine executing batch/finalize, and the
    remote URL must be a genuine network URL whose host matches the
    declared remote_host — a same-host 'remote' proves nothing about
    independent reachability, and a local path is not a remote at all."""
    import socket
    host = manifest.get("remote_host")
    if not host:
        return "manifest does not declare remote_host (spec 4.2 remote policy)"
    if host == socket.gethostname():
        return ("declared remote is hosted on the executing machine "
                "(spec 4.2 remote policy)")
    url = (manifest.get("remote_url") or "").strip()
    if not url:
        return "manifest does not declare remote_url (spec 4.2 remote policy)"
    url_host = None
    if "://" in url:
        rest = url.split("://", 1)[1]
        authority = rest.split("/", 1)[0]
        url_host = authority.rsplit("@", 1)[-1].split(":", 1)[0]
    elif "@" in url and ":" in url.split("@", 1)[1]:
        url_host = url.split("@", 1)[1].split(":", 1)[0]
    if not url_host:
        return "remote_url is not a network URL with a host (spec 4.2)"
    if _host_is_local(url_host):
        return ("remote_url points at the executing machine or a loopback "
                "host (spec 4.2)")
    _ssh_family = ("ssh" in url.split("://", 1)[0]) if "://" in url \
        else ("@" in url)
    if _ssh_family:
        effective = _ssh_effective_host(url_host)
        if effective and effective != url_host and _host_is_local(effective):
            return ("remote host resolves through ssh config to this "
                    "machine (spec 4.2)")
        if _ssh_proxy_present(url_host):
            return ("remote ssh config routes through a proxy; the "
                    "effective endpoint cannot be verified (spec 4.2)")
    if url_host != host:
        return "declared remote_host does not match the remote_url host (spec 4.2)"
    return None



def url_rewrite_problem(repo):
    """Spec 4.2 (v61): a git url.*.insteadOf (or pushInsteadOf) rule
    rewrites the declared remote URL before transport, so the URL/host
    checks and the reachability test would silently target a different
    endpoint. Any such rule in the registration repo's effective
    config refuses confirmatory."""
    if not repo:
        return None
    r = subprocess.run(
        ["git", "-C", repo, "config", "--get-regexp",
         r"^url\..*\.(insteadof|pushinsteadof)$"],
        capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        return ("git url.*.insteadOf rewriting is configured in the "
                "registration repo; the declared remote URL is not the "
                "transported endpoint (confirmatory refused)")
    return None


def _ssh_effective_host(host):
    """Resolve a host through the local ssh client configuration
    (ssh -G): a Host alias can redirect an innocuous name to this
    machine although neither DNS nor /etc/hosts shows it (spec 4.2,
    v58). Returns None when ssh cannot answer."""
    try:
        r = subprocess.run(["ssh", "-G", host], capture_output=True,
                           text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    for line in (r.stdout or "").splitlines():
        if line.startswith("hostname "):
            return line.split(None, 1)[1].strip()
    return None


def _ssh_proxy_present(host):
    """ssh -G also reports ProxyCommand/ProxyJump routing: a proxied
    endpoint cannot be verified as a different host from the config
    alone, so proxied ssh remotes are refused (spec 4.2, v59)."""
    try:
        r = subprocess.run(["ssh", "-G", host], capture_output=True,
                           text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    for line in (r.stdout or "").splitlines():
        for key in ("proxycommand ", "proxyjump "):
            if line.startswith(key):
                v = line[len(key):].strip().lower()
                if v and v != "none":
                    return True
    return False


def _host_is_local(hostname):
    """Spec 4.2 (v56): semantic local-host test for the remote policy.
    Local means: a loopback name or address (the whole 127.0.0.0/8
    range, ::1, localhost), the executing machine's own hostname, a
    literal local interface address, or a name that resolves to a
    loopback or local interface address. Resolution failure falls back
    to the literal checks (an offline run must not hard-fail a genuine
    remote); /etc/hosts aliases resolve through getaddrinfo, so the
    alias route is covered."""
    import ipaddress
    import socket
    h = (hostname or "").strip().lower().rstrip(".").strip("[]")
    if not h or h == "localhost":
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        pass
    if h == socket.gethostname().lower():
        return True
    local_ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            local_ips.add(info[4][0])
    except OSError:
        pass
    if h in local_ips:
        return True
    try:
        resolved = {info[4][0] for info in socket.getaddrinfo(h, None)}
    except OSError:
        resolved = set()
    for addr in resolved:
        try:
            if ipaddress.ip_address(addr).is_loopback or addr in local_ips:
                return True
        except ValueError:
            continue
    return False

def env_lock_hash():
    """Spec 2.9 (v54): canonical hash of the whole environment manifest
    (package (name, version) set + installed payload file hashes), so a
    G1 report binds the exact environment it validated — not just version
    strings that a different wheel build could satisfy."""
    return gc.sha256_hex(gc.canonical_json_bytes(installed_file_manifest()))


def attempts_log_path(args, pkg):
    p = getattr(args, "attempts_log", None)
    if p:
        return p
    return os.path.join(os.path.dirname(os.path.abspath(pkg)), "attempts.jsonl")


def read_attempts(path):
    entries = []
    if not os.path.isfile(path):
        return entries
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except ValueError as e:
                raise gc.GrainError("bad_json", f"unparseable attempts log line: {e}")
    return entries


def append_attempt(path, entry):
    from datetime import datetime, timezone
    entry = dict(entry)
    entry.setdefault("recorded_at", datetime.now(timezone.utc).isoformat())
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


def attempts_log_problem(log_path, manifest, pkg, repo):
    """Spec 4.2 (v54): the append-only attempt log binds every preliminary
    registration and diagnostic run, so an unfavorable preliminary cannot
    be silently abandoned. Returns a problem string or None."""
    if not os.path.isfile(log_path):
        return "attempts log missing (spec 4.2 attempt log)"
    declared = manifest.get("attempts_log_sha256")
    if not declared:
        return "closing manifest does not bind attempts_log_sha256"
    if gc.file_sha256(log_path) != declared:
        return "attempts log hash differs from the closing manifest binding"
    try:
        entries = read_attempts(log_path)
    except gc.GrainError as e:
        return f"attempts log unreadable: {e.message}"
    prelim = manifest.get("preliminary_commit")
    diag_path = os.path.join(pkg, "diagnostics.json")
    diag_hash = gc.file_sha256(diag_path) if os.path.isfile(diag_path) else None
    diag_entries = [e for e in entries
                    if e.get("kind") == "diagnostic"
                    and e.get("preliminary_commit") == prelim]
    if not diag_entries or diag_entries[-1].get("diagnostics_sha256") != diag_hash:
        return "attempts log has no diagnostic entry binding this batch's diagnostics"
    abandoned = {e.get("preliminary_commit") for e in entries
                 if e.get("kind") == "abandon"}
    seen = {e.get("preliminary_commit") for e in entries if e.get("preliminary_commit")}
    lineage_pairs = [(e.get("previous_batch"),
                      e.get("previous_results_commit"))
                     for e in entries
                     if e.get("kind") == "lineage" and e.get("previous_batch")]
    prev_batches = {pb for pb, _rc in lineage_pairs}
    # terminal exemption (spec 4.2, v63): a previous preliminary is
    # closed, not abandoned, only through the verifiable completion
    # chain -- the lineage entry names the predecessor's TERMINAL
    # commit (the one adding the finalize verdict record at
    # verdicts/<results_commit>.json) and its results commit; the
    # verdict record must carry an issued verdict (a DEVELOPMENT
    # record is a refusal, not a completion) and name a registration
    # commit whose manifest names that preliminary. Registration
    # closure alone is not completion.
    resolved = {}
    if repo and prev_batches:
        root_r = _git(repo, "rev-parse", "--show-toplevel", check=False)
        if root_r.returncode == 0:
            rel = os.path.relpath(
                os.path.abspath(os.path.join(pkg, "manifest.json")),
                root_r.stdout.strip())
            for pb, rc in lineage_pairs:
                info = {"prelim": None, "hash": None, "terminal": False}
                if rc:
                    r = subprocess.run(
                        ["git", "-C", repo, "show",
                         f"{pb}:verdicts/{rc}.json"], capture_output=True)
                    if r.returncode == 0:
                        try:
                            vdoc = json.loads(r.stdout.decode("utf-8"))
                        except (ValueError, UnicodeDecodeError):
                            vdoc = None
                        if isinstance(vdoc, dict):
                            info["terminal"] = vdoc.get("verdict") in (
                                "PASS", "FAIL", "INCONCLUSIVE")
                            reg = vdoc.get("registration_commit")
                            if isinstance(reg, str) and reg:
                                r2 = subprocess.run(
                                    ["git", "-C", repo, "show",
                                     f"{reg}:{rel}"], capture_output=True)
                                if r2.returncode == 0:
                                    try:
                                        mdoc = json.loads(
                                            r2.stdout.decode("utf-8"))
                                    except (ValueError, UnicodeDecodeError):
                                        mdoc = None
                                    if isinstance(mdoc, dict):
                                        pc = mdoc.get("preliminary_commit")
                                        if isinstance(pc, str) and pc:
                                            info["prelim"] = pc
                                        hh = mdoc.get("attempts_log_sha256")
                                        if isinstance(hh, str) and hh:
                                            info["hash"] = hh
                resolved[pb] = info
    exempt = {i["prelim"] for i in resolved.values()
              if i["terminal"] and i["prelim"]}
    for c in seen:
        if c != prelim and c not in abandoned and c not in exempt:
            return ("attempts log shows an earlier preliminary registration "
                    "with no abandonment record")
    # lineage inheritance (spec 4.2, v61; anchor v63): the continued
    # log must begin with the complete log bytes bound by the
    # predecessor's registration manifest (reached through its verdict
    # chain), read at its terminal commit.
    if repo and prev_batches:
        root_r = _git(repo, "rev-parse", "--show-toplevel", check=False)
        if root_r.returncode == 0:
            log_rel = os.path.relpath(os.path.abspath(log_path),
                                      root_r.stdout.strip())
            try:
                with open(log_path, "rb") as f:
                    disk_bytes = f.read()
            except OSError:
                disk_bytes = b""
            for pb, rc in lineage_pairs:
                info = resolved.get(pb) or {}
                if not info.get("hash"):
                    return ("lineage inheritance is not established: the "
                            "predecessor verdict chain binds no attempts "
                            "log hash")
                r = subprocess.run(["git", "-C", repo, "show",
                                    f"{pb}:{log_rel}"], capture_output=True)
                if r.returncode != 0:
                    return ("lineage inheritance is not established: no "
                            "attempts log at the predecessor terminal "
                            "commit")
                if hashlib.sha256(r.stdout).hexdigest() != info["hash"]:
                    return ("lineage inheritance is not established: the "
                            "predecessor log bytes do not match the hash "
                            "bound by its registration manifest")
                if not disk_bytes.startswith(r.stdout):
                    return ("the attempts log does not begin with the "
                            "complete log bound by the predecessor "
                            "registration manifest (truncated inheritance)")

    if repo:
        for c in seen | prev_batches:
            if c and not git_commit_reachable_from_remote(repo, c):
                return ("attempts log references a preliminary commit that is "
                        "not remote-reachable")
    return None


def attestation_problem(token_path, att_path, cert_path, expected):
    """Spec 4.2: the RFC 3161 token is issued over an attestation file
    binding the commit hash to the content hash, so the token proves the
    COMMIT existed at token time, not just the content. Returns
    (problem_or_None, gen_time)."""
    if not att_path or not os.path.isfile(att_path):
        return "attestation file missing", None
    try:
        att = _load_json(att_path)
    except gc.GrainError as e:
        return f"attestation unreadable: {e.message}", None
    for k, v in expected.items():
        if att.get(k) != v:
            return f"attestation field {k} does not match the verified value", None
    ok, info = verify_rfc3161_token_for_file(token_path, att_path, cert_path)
    if not ok:
        return "timestamp token invalid for the attestation", None
    return None, info


def expansion_protocol_problem(manifest, pkg_dir, repo=None, prelim_commit=None):
    """Spec 4.1: pool-expansion parameters are frozen by including the
    protocol document's bytes in the protocol freeze commit — an
    ancestor of the preliminary registration commit (the manifest's
    expansion_protocol.commit when declared, else the preliminary
    commit itself). Returns a problem string or None (also None when
    no expansion was declared)."""
    proto = manifest.get("expansion_protocol")
    if not proto:
        return None
    rel = proto.get("file", "")
    path = os.path.join(pkg_dir, rel)
    if not rel or not os.path.isfile(path):
        return "declared expansion protocol file missing from the package"
    if gc.file_sha256(path) != proto.get("sha256"):
        return "expansion protocol file hash mismatch"
    if repo and prelim_commit:
        freeze_commit = proto.get("commit") or prelim_commit
        r = subprocess.run(["git", "-C", repo, "show", f"{freeze_commit}:{rel}"],
                           capture_output=True)
        if r.returncode != 0 or hashlib.sha256(r.stdout).hexdigest() != proto.get("sha256"):
            return "expansion protocol was not frozen in its freeze commit"
        if freeze_commit != prelim_commit:
            a = subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor",
                                freeze_commit, prelim_commit], capture_output=True)
            if a.returncode != 0:
                return ("protocol freeze commit is not an ancestor of the "
                        "preliminary registration commit")
    return None


def candidate_register_problem(pkg_dir, repo, preliminary_commit, closing_commit):
    """Spec 4.2 (v53): the candidate register is frozen as bytes in the
    PRELIMINARY registration commit — the closing commit and the disk
    copy must match it byte for byte, so no screened candidate can be
    silently dropped after diagnostic results are known. Returns a
    problem string or None (None also when no register file exists —
    its absence is handled by the digest/attestation path)."""
    rel = "candidate_register.csv"
    path = os.path.join(pkg_dir, rel)
    if not os.path.isfile(path):
        return None
    disk_hash = gc.file_sha256(path)
    for label, commit in (("preliminary", preliminary_commit),
                          ("closing", closing_commit)):
        if not commit:
            continue
        r = subprocess.run(["git", "-C", repo, "show", f"{commit}:{rel}"],
                           capture_output=True)
        if r.returncode != 0:
            return (f"candidate register missing from the {label} "
                    f"registration commit (spec 4.2 freeze)")
        if hashlib.sha256(r.stdout).hexdigest() != disk_hash:
            return (f"candidate register differs from the {label} "
                    f"registration commit (spec 4.2 freeze)")
    return None



def attempts_prefix_problem(log_path, repo, preliminary_commit):
    """Spec 4.2 (v57): append-only growth of the attempts log is verified
    against content, not just the final hash: the log must already exist
    in the preliminary commit's tree, and the current bytes must extend
    those bytes as a prefix. A shortened or rewritten log fails here
    even though its own final hash would still bind at closing."""
    if not preliminary_commit:
        return "no preliminary commit recorded for the attempts log check"
    r = _git(repo, "rev-parse", "--show-toplevel", check=False)
    if r.returncode != 0:
        return "cannot determine the registration repo root"
    rel = os.path.relpath(os.path.abspath(log_path), r.stdout.strip())
    r = subprocess.run(["git", "-C", repo, "show",
                        f"{preliminary_commit}:{rel}"], capture_output=True)
    if r.returncode != 0:
        return ("attempts log not committed at the preliminary "
                "registration (spec 4.2)")
    try:
        cur = open(log_path, "rb").read()
    except OSError:
        return "attempts log missing on disk"
    if not cur.startswith(r.stdout):
        return ("attempts log is not an append-only extension of the "
                "preliminary log (spec 4.2)")
    return None

def tsa_fingerprint_problem(manifest, pkg_dir):
    """The TSA anchor is the certificate fingerprint pinned in the
    registration manifest (spec 4.2) — the cert file shipped in the
    package must hash to it, so the verification chain is anchored to a
    value fixed at registration time, not to whatever file arrives."""
    tsa = manifest.get("tsa") or {}
    fp = tsa.get("fingerprint")
    if not fp:
        return "manifest tsa entry has no pinned certificate fingerprint"
    cert_path = os.path.join(pkg_dir, tsa.get("cert_file", ""))
    if not os.path.isfile(cert_path):
        return "pinned TSA certificate file missing from the package"
    if gc.file_sha256(cert_path) != fp:
        return "TSA certificate fingerprint mismatch"
    return None


def verify_rfc3161_token_for_file(token_path, data_path, tsa_cert_path):
    """openssl ts -verify: checks signature chain via the pinned CA cert
    and that the token's imprint matches sha256(data_path). Returns
    (ok, info) with info = {gen_time, accuracy_s (None when the token
    carries no accuracy), ordering (bool)} from the TST text dump."""
    if not (os.path.isfile(token_path) and os.path.isfile(tsa_cert_path)):
        return False, None
    r = subprocess.run(
        ["openssl", "ts", "-verify", "-data", data_path, "-in", token_path,
         "-CAfile", tsa_cert_path],
        capture_output=True, text=True)
    if r.returncode != 0 or "Verification: OK" not in (r.stdout + r.stderr):
        return False, None
    r2 = subprocess.run(["openssl", "ts", "-reply", "-in", token_path, "-text"],
                        capture_output=True, text=True)
    info = {"gen_time": None, "accuracy_s": None, "ordering": False}
    for line in (r2.stdout or "").splitlines():
        ls = line.strip()
        if "Time stamp:" in ls:
            info["gen_time"] = ls.split("Time stamp:", 1)[1].strip()
        elif ls.startswith("Accuracy:"):
            total = 0.0
            m = re.search(r"(\d+)\s*second", ls)
            if m:
                total += int(m.group(1))
            m = re.search(r"(\d+)\s*milli", ls)
            if m:
                total += int(m.group(1)) / 1000.0
            m = re.search(r"(\d+)\s*micro", ls)
            if m:
                total += int(m.group(1)) / 1e6
            info["accuracy_s"] = total
        elif ls.startswith("Ordering:"):
            info["ordering"] = ls.split(":", 1)[1].strip().lower() == "yes"
    return True, info


def token_order_established(info_r, info_s, default_accuracy_s=None):
    """RFC 3161 section 2.4.2 (spec 4.2, v62/v63): with ordering=true
    on both tokens the genTime order decides; otherwise the genTime
    separation must exceed the sum of the accuracies. An accuracy
    absent from a token falls back to the registered TSA policy
    accuracy (the manifest's tsa.accuracy_s); with neither, this
    branch cannot establish ordering -- absence is not a 1-second
    bound."""
    t_r = _parse_tsa_time(info_r.get("gen_time") if info_r else None)
    t_s = _parse_tsa_time(info_s.get("gen_time") if info_s else None)
    if t_r is None or t_s is None:
        return False
    if info_r.get("ordering") and info_s.get("ordering"):
        return t_r < t_s
    a_r = info_r.get("accuracy_s")
    a_s = info_s.get("accuracy_s")
    a_r = default_accuracy_s if a_r is None else a_r
    a_s = default_accuracy_s if a_s is None else a_s
    if a_r is None or a_s is None:
        return False
    return (t_s - t_r).total_seconds() > a_r + a_s


# ------------------------------------------------------------- analyze path

def run_analyze(image_path, cal_path, roi_path, cfg, out_dir, primary=True):
    """Shared analyze implementation. Returns (exit_code, summary, result).

    Delegates to _run_analyze_with_scale with the sidecar's own scale so
    the standalone analyze path and the batch/finalize path are one
    implementation.
    """
    for pth in (image_path, cal_path, roi_path):
        if not os.path.isfile(pth):
            raise gc.GrainError("missing_input", f"input file not found: {pth}")
    image_sha = gc.file_sha256(image_path)
    gray_head = Image.open(image_path)
    W, H = gray_head.size
    cal_doc = _load_json(cal_path)
    nm_per_px, _u, _m, _b = gc.compute_calibration(cal_doc, image_sha, W, H)
    return _run_analyze_with_scale(image_path, cal_path, roi_path, cfg,
                                   nm_per_px, out_dir, primary=primary)


def io_module_bytes(labels):
    import tifffile
    buf = io.BytesIO()
    tifffile.imwrite(buf, labels.astype(np.int32))
    return buf.getvalue()


# ------------------------------------------------------------------ fixture

FIXTURE_CONDITIONS = [(150, 1.0), (150, 2.5), (300, 1.0), (300, 2.5),
                      (600, 1.0), (600, 2.5)]
BASELINE_PATH = os.path.join(REPO_ROOT, "grain_validation", "FIXTURE_BASELINE.json")


def _fixture_cal_roi(out_dir, name, img_sha, W, H, nm_per_px):
    cal = {"nm_per_px": nm_per_px, "uncertainty_rel": 0.01, "source": "fixture",
           "image_sha256": img_sha, "image_width": W, "image_height": H}
    cal_path = os.path.join(out_dir, name + ".cal.json")
    _write_json(cal, cal_path)
    roi = {"roi": None, "annotation_strip_bbox": None,
           "annotation_free_confirmed": True, "modality": "SE-SEM-top-view",
           "eligibility": {"grooves_continuous": True, "full_coverage": True},
           "image_sha256": img_sha, "image_width": W, "image_height": H}
    roi_path = os.path.join(out_dir, name + ".roi.json")
    _write_json(roi, roi_path)
    return cal_path, roi_path


def cmd_fixture(args):
    cfg = _load_json(args.config) if args.config else gc.default_config()
    if gc.config_hash(cfg) != gc.config_hash(gc.default_config()):
        raise gc.GrainError("bad_config", "fixture requires the default (standard) config")
    out_dir = args.out
    os.makedirs(out_dir, exist_ok=True)
    fx_dir = os.path.join(out_dir, "fixtures")
    os.makedirs(fx_dir, exist_ok=True)

    def _reference_validity(labels, boundary, nm_per_px):
        gt = gr.reference_ecd_populations(labels, boundary, nm_per_px,
                                           gc.DEFAULT_D_EXPECTED_NM)
        return gt["border_excluded"]["N"] >= 30 and gt["border_included"]["N"] >= 30

    artifacts = {}
    conditions_meta = {}
    images = []
    for target_nm, nmpx in FIXTURE_CONDITIONS:
        for seed in (42, 43):
            gen = gc.generate_fixture(target_nm, nmpx, seed,
                                      validity_fn=_reference_validity)
            name = f"g1_{target_nm}nm_{nmpx}nmpx_s{seed}"
            if gen is None:
                images.append({"name": name, "fixture_invalid": True})
                continue
            img8, gt_labels, boundary, F, n_sites, steps = gen
            conditions_meta[name] = {"F": F, "enlargement_steps": steps,
                                     "n_sites": n_sites}
            img_path = os.path.join(fx_dir, name + ".png")
            Image.fromarray(img8).save(img_path)
            gt_path = os.path.join(fx_dir, name + ".gt.tif")
            with open(gt_path, "wb") as f:
                f.write(io_module_bytes(gt_labels))
            b_path = os.path.join(fx_dir, name + ".boundary.tif")
            with open(b_path, "wb") as f:
                f.write(io_module_bytes(boundary.astype(np.uint8)))
            img_sha = gc.file_sha256(img_path)
            cal_path, roi_path = _fixture_cal_roi(fx_dir, name, img_sha, F, F, nmpx)
            artifacts[name + ".png"] = img_sha
            artifacts[name + ".gt.tif"] = gc.file_sha256(gt_path)
            artifacts[name + ".boundary.tif"] = gc.file_sha256(b_path)
            artifacts[name + ".cal.json"] = gc.file_sha256(cal_path)
            artifacts[name + ".roi.json"] = gc.file_sha256(roi_path)
            images.append({"name": name, "target_nm": target_nm, "nm_per_px": nmpx,
                           "seed": seed, "F": F, "n_sites": n_sites,
                           "img_path": img_path, "gt_labels": gt_labels,
                           "boundary": boundary, "cal_path": cal_path,
                           "roi_path": roi_path})

    gen_src = core_file_set()
    baseline = {"artifacts": artifacts, "generator_sources": gen_src,
                "conditions": conditions_meta,
                "config_hash": gc.config_hash(cfg)}
    if os.path.isfile(BASELINE_PATH):
        committed = _load_json(BASELINE_PATH)
        if committed["artifacts"] != artifacts or committed["generator_sources"] != gen_src \
                or committed.get("conditions") != conditions_meta:
            report = {"verdict": "INVALID", "reason": "fixture artifacts differ from FIXTURE_BASELINE"}
            _write_json(report, os.path.join(out_dir, "g1_report.json"))
            print(json.dumps(report, ensure_ascii=False))
            return 1
        baseline_hash = gc.file_sha256(BASELINE_PATH)
    elif getattr(args, "write_baseline", False):
        # baseline creation is an explicit act (a baseline-update
        # commit), never a side effect of a G1 run
        _write_json(baseline, BASELINE_PATH)
        baseline_hash = gc.file_sha256(BASELINE_PATH)
        print(f"FIXTURE_BASELINE created at {BASELINE_PATH}", file=sys.stderr)
    else:
        report = {"verdict": "INVALID",
                  "reason": "FIXTURE_BASELINE.json is absent; create it deliberately "
                            "with --write-baseline and commit it before gating"}
        _write_json(report, os.path.join(out_dir, "g1_report.json"))
        print(json.dumps(report, ensure_ascii=False))
        return 1

    per_image = []
    all_pass = True
    for im in images:
        if im.get("fixture_invalid"):
            per_image.append({"name": im["name"], "pass": False, "reason": "fixture_invalid"})
            all_pass = False
            continue
        run_dir = os.path.join(out_dir, "runs", im["name"])
        code, summary, res = run_analyze(im["img_path"], im["cal_path"], im["roi_path"],
                                         cfg, run_dir)
        labels = res["labels"]
        gt = gr.reference_ecd_populations(im["gt_labels"], im["boundary"],
                                          im["nm_per_px"], gc.DEFAULT_D_EXPECTED_NM)
        gt_lb = gr.reference_intercept_lbar(im["gt_labels"], im["nm_per_px"])
        entry = {"name": im["name"], "F": im["F"], "exit_code": code}
        ok = code in (0, 2)
        for pop in ("border_excluded", "border_included"):
            pm, gm = summary["ecd"][pop]["mean"], gt[pop]["mean"]
            pn, gn = summary["ecd"][pop]["N"], gt[pop]["N"]
            e_ecd = abs(pm - gm) / gm if (pm is not None and gm) else None
            e_n = abs(pn - gn) / gn if gn else None
            m = gc.match_populations(labels, im["gt_labels"],
                                     res["population_ids"][pop],
                                     gt[pop + "_ids"])
            entry[pop] = {"ecd_err": e_ecd, "n_err": e_n, "match": m,
                          "prod_mean": pm, "gt_mean": gm, "prod_n": pn, "gt_n": gn,
                          "gt_median": gt[pop]["median"]}
            ok = ok and e_ecd is not None and e_ecd <= 0.10 and e_n is not None \
                and e_n <= 0.10 and summary["ecd"][pop]["status"] == "ok" \
                and m["matched_frac"] >= 0.90 and m["mean_iou"] >= 0.7
        pl, glb = summary["lbar"]["lbar_nm"], gt_lb["lbar_nm"]
        e_l = abs(pl - glb) / glb if (pl is not None and glb) else None
        entry["lbar_err"] = e_l
        ok = ok and e_l is not None and e_l <= 0.10
        entry["pass"] = bool(ok)
        all_pass = all_pass and ok
        per_image.append(entry)

    report = {"verdict": "PASS" if all_pass else "FAIL",
              "per_image": per_image,
              "core_set": core_file_set(), "core_set_hash": core_set_hash(core_file_set()),
              "env_lock_sha256": env_lock_hash(),
              "config_hash": gc.config_hash(cfg),
              "fixture_baseline_hash": baseline_hash,
              "libraries": library_versions(), "runtime": runtime_record()}
    _write_json(report, os.path.join(out_dir, "g1_report.json"))
    print(json.dumps({"verdict": report["verdict"],
                      "passed": sum(1 for e in per_image if e.get("pass")),
                      "total": len(per_image)}, ensure_ascii=False))
    return 0 if all_pass else 2




# ------------------------------------------------------- registration model

REG_COLUMNS = ["paper_id", "series_id", "condition_id", "panel_id", "image_path",
               "image_sha256", "parent_sha256", "panel_bbox", "roi_file",
               "roi_sha256", "calibration_file", "calibration_sha256",
               "acquisition_quote", "acquisition_source", "statistic",
               "population", "population_basis", "role", "exclusion_reason",
               "reported_verbatim", "reported_value", "reported_unit",
               "reported_source", "digitization_uncertainty_nm",
               "reported_precision", "reported_sd", "reported_sd_verbatim",
               "aggregation", "distribution_evidence", "sub90_fraction_reported",
               "sub90_source", "bar_px", "u", "pixel_aspect",
               "bar_label_verbatim", "definition_quote", "paper_field_count"]
CONDITION_INVARIANT_FIELDS = ["reported_verbatim", "reported_value", "reported_unit",
                              "reported_source", "digitization_uncertainty_nm",
                              "reported_precision", "reported_sd",
                              "reported_sd_verbatim", "aggregation", "statistic",
                              "population", "population_basis", "role", "series_id",
                              "distribution_evidence", "sub90_fraction_reported",
                              "sub90_source", "paper_field_count"]
_NUM_RE = __import__("re").compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(nm|µm|μm|um)?\s*$")


def parse_verbatim(verbatim):
    """Parse a printed numeral (+optional unit). Returns (value, unit, numeral_str)."""
    m = _NUM_RE.match(verbatim or "")
    if not m:
        raise gc.GrainError("bad_verbatim", f"cannot parse reported_verbatim: {verbatim!r}")
    return float(m.group(1)), m.group(2), m.group(1)


def derive_precision(verbatim, reported_unit):
    """Mechanical precision from the printed numeral (spec 2.9)."""
    value, unit, numeral = parse_verbatim(verbatim)
    unit = unit or reported_unit
    factor = gc.unit_factor_nm(unit)
    if "." in numeral:
        decimals = len(numeral.split(".")[1])
        p = 10.0 ** (-decimals)
        path = "decimal"
    else:
        zeros = len(numeral) - len(numeral.rstrip("0"))
        p = 10.0 ** zeros if zeros > 0 else 1.0
        path = "trailing_zeros"
    return p * factor, path


def row_id_of(row):
    return f"{row['paper_id']}/{row['condition_id']}/{row['panel_id']}"


def _f(x):
    return float(x) if x not in ("", None) else None


def load_registration(pkg_dir, phase="closing", bar_only=False):
    """Validate a registration package. Returns (rows, manifest, problems).

    phase: 'preliminary' reads preliminary_registration.csv and skips
    closing-only requirements; 'closing' reads registration.csv and also
    enforces byte equality with the preliminary CSV.
    """
    problems = []
    manifest_path = os.path.join(pkg_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        raise gc.GrainError("missing_input",
                            f"registration manifest missing: {manifest_path}")
    manifest = _load_json(manifest_path)
    csv_name = "preliminary_registration.csv" if phase == "preliminary" else "registration.csv"
    csv_path = os.path.join(pkg_dir, csv_name)
    if not os.path.isfile(csv_path):
        raise gc.GrainError("missing_input",
                            f"registration CSV missing: {csv_path}")
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or any(c not in reader.fieldnames for c in REG_COLUMNS):
            problems.append("registration CSV is missing required columns")
            return [], manifest, problems
        rows = [dict(r) for r in reader]

    if phase == "closing":
        prelim = os.path.join(pkg_dir, "preliminary_registration.csv")
        if not os.path.isfile(prelim) or gc.file_sha256(prelim) != gc.file_sha256(csv_path):
            problems.append("closing registration differs from preliminary registration")

    seen_img, seen_panel = set(), set()
    for row in rows:
        rid = row_id_of(row)
        if row["role"] == "excluded":
            continue
        if row["image_sha256"] in seen_img:
            problems.append(f"{rid}: duplicate image_sha256")
        seen_img.add(row["image_sha256"])
        key = (row["paper_id"], row["panel_id"])
        if key in seen_panel:
            problems.append(f"{rid}: duplicate (paper_id, panel_id)")
        seen_panel.add(key)

    groups = {}
    for row in rows:
        groups.setdefault((row["paper_id"], row["condition_id"]), []).append(row)
    AGGREGATIONS = {"single_field", "multi_field_mean_of_means",
                    "multi_field_pooled", "multi_field_unknown"}
    for key, grows in groups.items():
        first = grows[0]
        for field in CONDITION_INVARIANT_FIELDS:
            if any(g.get(field) != first.get(field) for g in grows):
                problems.append(f"{key}: condition rows disagree on {field}")
        if first["role"] in ("primary", "secondary"):
            if first["aggregation"] not in AGGREGATIONS:
                problems.append(f"{key}: unknown aggregation token "
                                f"{first['aggregation']!r}")
            elif first["aggregation"] == "single_field" and len(grows) > 1:
                problems.append(f"{key}: single_field condition has "
                                f"{len(grows)} panels (cardinality mismatch)")
            pfc = (first.get("paper_field_count") or "").strip()
            if pfc:
                try:
                    pfc_n = int(pfc)
                except ValueError:
                    pfc_n = None
                if pfc_n is None or pfc_n < 1:
                    problems.append(f"{key}: paper_field_count {pfc!r} is "
                                    f"not a positive integer")
                elif len(grows) > pfc_n:
                    problems.append(
                        f"{key}: {len(grows)} registered panels exceed "
                        f"the paper's declared field count {pfc_n} "
                        f"(spec 2.9 paper_field_count)")
        if first["role"] == "excluded" and len(grows) != 1:
            problems.append(f"{key}: excluded condition must have exactly "
                            f"one ledger row (spec 2.9)")

    series = {}
    for row in rows:
        series.setdefault((row["paper_id"], row["series_id"]), []).append(row)
    for sid, srows in series.items():
        if len({r["statistic"] for r in srows}) > 1 or len({r["population"] for r in srows}) > 1:
            problems.append(f"series {sid}: mixed statistic/population")

    base = os.path.dirname(csv_path)
    for row in rows:
        rid = row_id_of(row)
        if row["role"] == "excluded":
            if not row["exclusion_reason"]:
                problems.append(f"{rid}: excluded row without exclusion_reason")
            continue
        if (row.get("pixel_aspect") or "") != "square_attested":
            problems.append(f"{rid}: measured row lacks "
                            "pixel_aspect=square_attested (spec 2.2)")
        # file bindings
        for path_key, hash_key in (("image_path", "image_sha256"),
                                   ("roi_file", "roi_sha256"),
                                   ("calibration_file", "calibration_sha256")):
            p = os.path.join(base, row[path_key])
            if not os.path.isfile(p):
                problems.append(f"{rid}: missing file {row[path_key]}")
            elif gc.file_sha256(p) != row[hash_key]:
                problems.append(f"{rid}: {path_key} hash mismatch")
        # reported value / precision mechanical checks
        digitized = (row.get("reported_source") or "printed").strip() == "digitized"
        try:
            if digitized:
                # graph-digitized values are secondary-only (spec 2.9,
                # v58): no printed numeral exists, so precision comes
                # from the declared digitization uncertainty instead
                if row["role"] != "secondary":
                    problems.append(f"{rid}: digitized values are secondary-only (spec 2.9)")
                if (row["reported_verbatim"] or "").strip():
                    problems.append(f"{rid}: digitized rows carry no reported_verbatim")
                unc = _f(row.get("digitization_uncertainty_nm"))
                if unc is None or unc <= 0:
                    raise gc.GrainError("bad_digitization",
                                        "digitization_uncertainty_nm must be positive")
                parsed_nm = _f(row["reported_value"])
                if parsed_nm is None:
                    raise gc.GrainError("bad_digitization", "reported_value missing")
                p_derived = 2.0 * unc
                if _f(row["reported_precision"]) is None or \
                        abs(p_derived - _f(row["reported_precision"])) > 1e-9:
                    problems.append(f"{rid}: reported_precision disagrees with "
                                    "2x digitization uncertainty")
            else:
                value, vunit, _ = parse_verbatim(row["reported_verbatim"])
                factor = gc.unit_factor_nm(vunit or row["reported_unit"])
                parsed_nm = value * factor
                if _f(row["reported_value"]) is None or abs(parsed_nm - _f(row["reported_value"])) > 1e-6:
                    problems.append(f"{rid}: reported_value disagrees with reported_verbatim")
                p_derived, _path = derive_precision(row["reported_verbatim"], row["reported_unit"])
                if _f(row["reported_precision"]) is None or abs(p_derived - _f(row["reported_precision"])) > 1e-9:
                    problems.append(f"{rid}: reported_precision disagrees with derivation")
            if row["role"] in ("primary", "secondary") and parsed_nm - p_derived / 2.0 <= 0:
                problems.append(f"{rid}: reported value minus half precision is not positive")
            # pre-exclusions (spec 4.1): out-of-range ECD conditions must
            # be registered as excluded, never judged numerically
            if row["role"] in ("primary", "secondary") and row["statistic"] == "mean_ecd" \
                    and (parsed_nm < 90.0 or parsed_nm > 2000.0):
                problems.append(f"{rid}: ECD reported value {parsed_nm} nm is outside "
                                "[90, 2000] and must be pre-excluded (spec 4.1)")
        except gc.GrainError as e:
            problems.append(f"{rid}: {e.message}")
        # reported_sd derivation from its verbatim (spec 2.9): the sd is a
        # mechanically derived value, never a free-typed number
        sd_verbatim = (row["reported_sd_verbatim"] or "").strip()
        if not sd_verbatim:
            if (row["reported_sd"] or "").strip():
                problems.append(f"{rid}: reported_sd present without reported_sd_verbatim")
        else:
            try:
                sd_val, sd_unit, _ = parse_verbatim(sd_verbatim)
                sd_factor = gc.unit_factor_nm(sd_unit or row["reported_unit"])
                sd_nm = sd_val * sd_factor
                if _f(row["reported_sd"]) is None or abs(sd_nm - _f(row["reported_sd"])) > 1e-6:
                    problems.append(f"{rid}: reported_sd disagrees with reported_sd_verbatim")
                if sd_nm < 0:
                    problems.append(f"{rid}: reported_sd is negative")
            except gc.GrainError as e:
                problems.append(f"{rid}: reported_sd_verbatim: {e.message}")
        # sub90 cross-check value format (spec 2.9): empty, the literal
        # 'indeterminate', or a fraction in [0, 1] — anything else would
        # reach the judge as an unparseable free-text value
        sub90_raw = (row["sub90_fraction_reported"] or "").strip()
        if sub90_raw not in ("", "indeterminate"):
            try:
                sub90_val = float(sub90_raw)
                if not (0.0 <= sub90_val <= 1.0):
                    problems.append(f"{rid}: sub90_fraction_reported {sub90_raw!r} "
                                    "is outside [0, 1]")
            except ValueError:
                problems.append(f"{rid}: sub90_fraction_reported {sub90_raw!r} is not "
                                "a number, 'indeterminate', or empty")
        row["sub90_fraction_reported"] = sub90_raw  # canonical stripped form
        # primary rows: all provenance fields are mandatory (spec 2.9)
        if row["role"] == "primary":
            for field in ("acquisition_quote", "acquisition_source", "definition_quote",
                          "distribution_evidence", "reported_verbatim"):
                if not (row[field] or "").strip():
                    problems.append(f"{rid}: primary row is missing {field}")
            if (row["sub90_fraction_reported"] or "").strip() \
                    and not (row["sub90_source"] or "").strip():
                problems.append(f"{rid}: sub90_fraction_reported without sub90_source")
        # calibration recomputation
        cal_path = os.path.join(base, row["calibration_file"])
        img_path = os.path.join(base, row["image_path"])
        if os.path.isfile(cal_path) and os.path.isfile(img_path):
            try:
                gray_head = Image.open(img_path)
                W, H = gray_head.size
                cal_doc = _load_json(cal_path)
                nm_per_px, u, method, bar_px = gc.compute_calibration(
                    cal_doc, row["image_sha256"], W, H)
                row["_nm_per_px"], row["_u"], row["_cal_method"] = nm_per_px, u, method
                if bar_only and method != "bar":
                    problems.append(f"{rid}: direct calibration is not allowed here")
                if bar_px is not None:
                    if row["role"] in ("primary", "secondary") and bar_px < 30.0:
                        problems.append(f"{rid}: scale bar {bar_px} px is below the 30 px "
                                        "floor and must be pre-excluded (spec 4.1)")
                    if _f(row["bar_px"]) is None or abs(_f(row["bar_px"]) - bar_px) > 1e-9:
                        problems.append(f"{rid}: CSV bar_px disagrees with sidecar")
                    if _f(row["u"]) is None or abs(_f(row["u"]) - u) > 1e-9:
                        problems.append(f"{rid}: CSV u disagrees with sidecar-derived u")
                    # bar label identity
                    lv, lunit, _ = parse_verbatim(row["bar_label_verbatim"])
                    lfactor = gc.unit_factor_nm(lunit)
                    bar_len_nm = cal_doc["bar"]["value"] * gc.unit_factor_nm(cal_doc["bar"]["unit"])
                    if abs(lv * lfactor - bar_len_nm) > 1e-6:
                        problems.append(f"{rid}: bar_label_verbatim disagrees with sidecar bar")
                # orthogonal second bar: anisotropy cross-check (spec 2.2)
                second_rel = (row.get("second_calibration_file") or "").strip()
                if second_rel:
                    try:
                        cal2 = _load_json(os.path.join(base, second_rel))
                        nm2, u2, _m2, _b2 = gc.compute_calibration(
                            cal2, row["image_sha256"], W, H)
                        lo = max(nm_per_px / (1 + u), nm2 / (1 + u2))
                        hi = min(nm_per_px / (1 - u), nm2 / (1 - u2))
                        if lo > hi:
                            problems.append(f"{rid}: orthogonal scale bars "
                                            "disagree (anisotropy check, spec 2.2)")
                    except gc.GrainError as e:
                        problems.append(f"{rid}: second calibration: {e.message}")
            except gc.GrainError as e:
                problems.append(f"{rid}: calibration: {e.message}")
        # ROI content validation at registration time (spec 2.9: strip
        # geometry, modality and eligibility are rejected at registration
        # AND at execution — not only when numbers are produced)
        roi_path = os.path.join(base, row["roi_file"])
        if os.path.isfile(roi_path) and os.path.isfile(img_path):
            try:
                with Image.open(img_path) as _im:
                    _W, _H = _im.size
                roi_doc = _load_json(roi_path)
                if roi_doc.get("image_sha256") != row["image_sha256"] \
                        or roi_doc.get("image_width") != _W or roi_doc.get("image_height") != _H:
                    problems.append(f"{rid}: ROI binding fields do not match the image")
                gc.validate_roi_input(roi_doc, _W, _H,
                                      primary=(row["role"] == "primary"))
            except gc.GrainError as e:
                problems.append(f"{rid}: roi: {e.message}")
            except Exception as e:
                problems.append(f"{rid}: roi unreadable: {e}")
        # parent panel extraction fidelity
        if row["parent_sha256"]:
            parent_rel = (manifest.get("parent_files") or {}).get(row["parent_sha256"])
            parent_path = os.path.join(base, parent_rel) if parent_rel else ""
            if not parent_rel or not os.path.isfile(parent_path):
                problems.append(f"{rid}: parent figure file missing from package")
            else:
                if gc.file_sha256(parent_path) != row["parent_sha256"]:
                    problems.append(f"{rid}: parent hash mismatch")
                elif not (row["panel_bbox"] or "").strip():
                    problems.append(f"{rid}: panel_bbox is mandatory when a parent figure exists")
                else:
                    bbox = json.loads(row["panel_bbox"])
                    parent = np.asarray(Image.open(parent_path))
                    panel = np.asarray(Image.open(img_path))
                    crop = parent[bbox[1]:bbox[3], bbox[0]:bbox[2]]
                    if crop.shape != panel.shape or not np.array_equal(crop, panel):
                        problems.append(f"{rid}: panel pixels differ from parent crop")

    # condition inventory completeness
    inv_path = os.path.join(pkg_dir, "condition_inventory.csv")
    if os.path.isfile(inv_path):
        with open(inv_path, newline="", encoding="utf-8-sig") as f:
            inv = [dict(r) for r in csv.DictReader(f)]
        registered = {(r["paper_id"], r["condition_id"]) for r in rows}
        for item in inv:
            key = (item["paper_id"], item["condition_id"])
            if key not in registered and not item.get("exclusion_reason"):
                problems.append(f"inventory condition {key} neither registered nor excluded")
        axis_series = {}
        series_axes = {}
        for r in rows:
            inv_match = [i for i in inv if (i["paper_id"], i["condition_id"])
                         == (r["paper_id"], r["condition_id"])]
            if inv_match:
                ak = (r["paper_id"], inv_match[0]["axis_label"])
                if ak in axis_series and axis_series[ak] != r["series_id"]:
                    problems.append(f"{ak}: one axis split across two series")
                axis_series[ak] = r["series_id"]
                sk = (r["paper_id"], r["series_id"])
                series_axes.setdefault(sk, set()).add(inv_match[0]["axis_label"])
        for sk, axes in series_axes.items():
            if len(axes) > 1:
                problems.append(f"{sk}: one series spans multiple axes {sorted(axes)}")
    else:
        problems.append("condition_inventory.csv missing")

    return rows, manifest, problems


def verify_g1_report(manifest, pkg_dir):
    """G1 report authentication at batch parity (spec 2.9/4.4). The
    manifest may bind one report per platform (spec 2.9, v62): the
    running platform's report is selected, since one platform's
    environment lock cannot satisfy another platform's check."""
    ref = manifest.get("g1_report") or {}
    per_platform = ref.get("reports") or {}
    if per_platform:
        tag = runtime_record()["platform_tag"]
        entry = per_platform.get(tag) or {}
        if not entry:
            return [f"manifest binds no G1 report for platform {tag}"]
        path, sha = entry.get("path"), entry.get("sha256")
    else:
        path, sha = ref.get("path"), ref.get("sha256")
    if not path:
        return ["manifest has no G1 report reference"]
    full = path if os.path.isabs(path) else os.path.join(pkg_dir, path)
    if not os.path.isfile(full):
        return ["G1 report file missing"]
    if gc.file_sha256(full) != sha:
        return ["G1 report hash mismatch"]
    report = _load_json(full)
    problems = []
    if report.get("verdict") != "PASS":
        problems.append("G1 report verdict is not PASS")
    if report.get("core_set_hash") != core_set_hash(core_file_set()):
        problems.append("G1 report core hash differs from the running core set")
    if manifest.get("core_set_hash") != core_set_hash(core_file_set()):
        problems.append("registration core set differs from the running core set")
    if report.get("config_hash") != gc.config_hash(gc.default_config()):
        problems.append("G1 report config is not the standard config")
    if not os.path.isfile(BASELINE_PATH) or \
            report.get("fixture_baseline_hash") != gc.file_sha256(BASELINE_PATH):
        problems.append("G1 report baseline hash differs from current FIXTURE_BASELINE")
    if report.get("libraries") != library_versions():
        problems.append("G1 report library versions differ from the running environment")
    if report.get("env_lock_sha256") != env_lock_hash():
        problems.append("G1 report environment lock hash differs from the running "
                        "environment (spec 2.9: G1 must be rerun)")
    return problems


def verify_lock(manifest, pkg_dir):
    ref = manifest.get("lock") or {}
    problems = []
    # per-platform manifest selection (spec 4.4): the lock may carry one
    # installed-file manifest per platform tag; select the running
    # platform's file. The single-file form remains valid for
    # single-platform packages.
    per_platform = ref.get("installed_manifests") or {}
    man_file = None
    if per_platform:
        tag = runtime_record()["platform_tag"]
        man_file = per_platform.get(tag)
        if not man_file:
            return [f"environment lock has no installed manifest for "
                    f"platform {tag}"]
    else:
        man_file = ref.get("installed_manifest")
    if not man_file:
        return ["manifest has no environment lock"]
    full = man_file if os.path.isabs(man_file) else os.path.join(pkg_dir, man_file)
    if not os.path.isfile(full):
        return ["installed-file manifest missing"]
    committed = _load_json(full)
    if package_set(committed) != (ref.get("package_set") or {}):
        problems.append("lock package set disagrees with installed manifest")
    problems += verify_installed_manifest(committed)
    return problems


def config_set_hashes():
    base = gc.default_config()
    diag = dict(base); diag["gate_frac"] = 0.15
    s07 = dict(base); s07["d_expected_nm"] = base["d_expected_nm"] * 0.7
    s14 = dict(base); s14["d_expected_nm"] = base["d_expected_nm"] * 1.4
    return {"primary": gc.config_hash(base), "diagnostic": gc.config_hash(diag),
            "sensitivity_0.7": gc.config_hash(s07), "sensitivity_1.4": gc.config_hash(s14)}


def verify_config_set(manifest):
    expected = config_set_hashes()
    got = (manifest.get("config_set") or {})
    return [] if got == expected else ["registration config set differs from the standard set"]


# ------------------------------------------------------------------ diagnose

def _diagnostic_config():
    cfg = gc.default_config()
    cfg["gate_frac"] = 0.15
    return cfg


def run_diagnostics(rows, pkg_dir, cfg_diag):
    """Population diagnostics per ECD condition (spec 4.1), pooled by panel.

    Returns (conditions, row_labels): per-condition observed ratios and,
    per row, the canonical label hash of the diagnostic run — finalize
    re-executes the diagnostic and compares both levels (spec 2.9).
    """
    base = pkg_dir
    per_condition = {}
    row_labels = {}
    ecd_rows = [r for r in rows if r["role"] in ("primary", "secondary")
                and r["statistic"] == "mean_ecd"]
    for row in ecd_rows:
        key = (row["paper_id"], row["condition_id"])
        acc = per_condition.setdefault(key, {"retained": 0, "band": 0,
                                             "subgate_area": 0.0, "total_area": 0.0})
        img_path = os.path.join(base, row["image_path"])
        gray = gc.load_image_gray(img_path)
        H, W = gray.shape
        nm_per_px = row["_nm_per_px"]
        roi_doc = _load_json(os.path.join(base, row["roi_file"]))
        if roi_doc.get("image_sha256") != row["image_sha256"] \
                or roi_doc.get("image_width") != W or roi_doc.get("image_height") != H:
            raise gc.GrainError("roi_image_mismatch",
                                "ROI input binding fields do not match the image")
        rect, _ = gc.validate_roi_input(roi_doc, W, H, primary=(row["role"] == "primary"))
        res = gc.analyze_gray(gray, nm_per_px, cfg_diag, rect,
                              roi_offset=(rect[0], rect[1]))
        row_labels[row_id_of(row)] = gc.labels_canonical_hash(res["labels"])
        labels = res["labels"]
        groove = res["groove_mask"]
        dpx = cfg_diag["d_expected_nm"] / nm_per_px
        min_area = math.pi * (cfg_diag["gate_frac"] * dpx) ** 2 / 4.0
        ids_total, counts_total = np.unique(labels, return_counts=True)
        total_area = {int(i): int(c) for i, c in zip(ids_total, counts_total) if i != 0}
        ids_g, counts_g = np.unique(labels[groove], return_counts=True)
        groove_area = {int(i): int(c) for i, c in zip(ids_g, counts_g) if i != 0}
        bt = set(np.unique(labels[0, :])) | set(np.unique(labels[-1, :])) | \
            set(np.unique(labels[:, 0])) | set(np.unique(labels[:, -1]))
        for lab, tot in total_area.items():
            # both observables use the registered population (spec 4.1):
            # border-touching labels leave the area sums too, not only
            # the band count
            if row["population"] == "border_excluded" and lab in bt:
                continue
            a = tot - groove_area.get(lab, 0)
            acc["total_area"] += a
            if a < min_area:
                acc["subgate_area"] += a
                continue
            ecd = 2.0 * math.sqrt(a * nm_per_px ** 2 / math.pi)
            acc["retained"] += 1
            if 45.0 <= ecd < 90.0:
                acc["band"] += 1
    out = {}
    for (paper, cond), acc in per_condition.items():
        band_ratio = (acc["band"] / acc["retained"]) if acc["retained"] else None
        area_ratio = (acc["subgate_area"] / acc["total_area"]) if acc["total_area"] else None
        cap = (band_ratio is not None and band_ratio > 0.10) or \
              (area_ratio is not None and area_ratio > 0.10)
        out[f"{paper}/{cond}"] = {"band_ratio": band_ratio, "subgate_area_ratio": area_ratio,
                                  "retained_n": acc["retained"], "cap": bool(cap)}
    return out, row_labels


def cmd_diagnose(args):
    pkg = args.registration
    rows, manifest, problems = load_registration(pkg, phase="preliminary", bar_only=True)
    problems += verify_g1_report(manifest, pkg)
    problems += verify_lock(manifest, pkg)
    if manifest.get("config_set", {}).get("diagnostic") != config_set_hashes()["diagnostic"]:
        problems.append("diagnostic config hash mismatch")
    repo = _repo_root(pkg)
    prelim_commit = manifest.get("preliminary_commit")
    if not prelim_commit or not git_commit_reachable_from_remote(repo, prelim_commit):
        problems.append("preliminary registration commit is not reachable from a remote")
    rh_problem = remote_host_problem(manifest)
    if rh_problem:
        problems.append(rh_problem)
    ep_problem = expansion_protocol_problem(manifest, pkg, repo=repo,
                                            prelim_commit=prelim_commit)
    if ep_problem:
        problems.append(ep_problem)
    cr_problem = candidate_register_problem(pkg, repo, prelim_commit, prelim_commit)
    if cr_problem:
        problems.append(cr_problem)
    if problems:
        print(json.dumps({"diagnose": "refused", "problems": problems}, ensure_ascii=False))
        return 1
    if getattr(args, "config", None):
        given = _load_json(args.config)
        if gc.config_hash(given) != gc.config_hash(_diagnostic_config()):
            print(json.dumps({"diagnose": "refused",
                              "problems": ["--config does not match the frozen "
                                            "diagnostic config"]}, ensure_ascii=False))
            return 1
    diag, row_labels = run_diagnostics(rows, pkg, _diagnostic_config())
    _diag_out = getattr(args, "out", None) or os.path.join(pkg, "diagnostics.json")
    _write_json({"diagnostics": diag, "row_labels": row_labels,
                 "core_set_hash": core_set_hash(core_file_set()),
                 "diagnostic_config_hash": config_set_hashes()["diagnostic"]},
                _diag_out)
    append_attempt(attempts_log_path(args, pkg),
                   {"kind": "diagnostic",
                    "preliminary_commit": manifest.get("preliminary_commit"),
                    "diagnostics_sha256": gc.file_sha256(_diag_out)})
    print(json.dumps({"diagnose": "ok", "conditions": diag}, ensure_ascii=False))
    return 0


def _repo_root(pkg):
    r = subprocess.run(["git", "-C", pkg, "rev-parse", "--show-toplevel"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise gc.GrainError("git_failed", "registration package is not inside a git repo")
    return r.stdout.strip()


# --------------------------------------------------------------------- batch

RUN_KINDS = ("primary", "sensitivity_0.7", "sensitivity_1.4",
             "perturb_plus", "perturb_minus")


def _deviation_code(err):
    """Map an execution-time GrainError to a stage-C deviation code."""
    if err.code == "roi_image_mismatch":
        return "roi_changed"
    if err.code in ("bad_calibration", "calibration_image_mismatch"):
        return "calibration_changed"
    return "eligibility_deviation"


def _run_variants(row, pkg_dir, out_root):
    """Execute the 5 frozen run kinds for one registration row."""
    base = pkg_dir
    img_path = os.path.join(base, row["image_path"])
    cal_path = os.path.join(base, row["calibration_file"])
    roi_path = os.path.join(base, row["roi_file"])
    nm0, u = row["_nm_per_px"], row["_u"]
    cfg0 = gc.default_config()
    variants = {}
    variants["primary"] = (cfg0, nm0, gc.file_sha256(cal_path))
    s07 = dict(cfg0); s07["d_expected_nm"] = cfg0["d_expected_nm"] * 0.7
    s14 = dict(cfg0); s14["d_expected_nm"] = cfg0["d_expected_nm"] * 1.4
    variants["sensitivity_0.7"] = (s07, nm0, gc.file_sha256(cal_path))
    variants["sensitivity_1.4"] = (s14, nm0, gc.file_sha256(cal_path))
    variants["perturb_plus"] = (cfg0, gc.perturb_nm_per_px(nm0, u, "perturb_plus"),
                                f"perturb:+u:{row_id_of(row)}")
    variants["perturb_minus"] = (cfg0, gc.perturb_nm_per_px(nm0, u, "perturb_minus"),
                                 f"perturb:-u:{row_id_of(row)}")
    entries = []
    for kind in RUN_KINDS:
        cfg, nm_per_px, cal_source = variants[kind]
        out_dir = os.path.join(out_root, row_id_of(row).replace("/", "__"), kind)
        code, summary, _res = _run_analyze_with_scale(
            img_path, cal_path, roi_path, cfg, nm_per_px, out_dir,
            primary=(row["role"] == "primary"))
        entries.append({
            "row_id": row_id_of(row), "run_kind": kind,
            "summary_sha256": gc.file_sha256(os.path.join(out_dir, "summary.json")),
            "labels_sha256": summary["labels_sha256"],
            "config_hash": gc.config_hash(cfg),
            "calibration_source": cal_source,
            "dir": os.path.relpath(out_dir, out_root),
            "measured": _condition_panel_value(summary, row),
        })
    return entries


def _run_analyze_with_scale(image_path, cal_path, roi_path, cfg, nm_per_px, out_dir,
                            primary=True):
    """run_analyze with an explicit nm_per_px (perturbation variants).

    The sidecar is still validated for binding; the scale override is the
    frozen perturbation mechanism, recorded in the summary's calibration.
    """
    for pth in (image_path, cal_path, roi_path):
        if not os.path.isfile(pth):
            raise gc.GrainError("missing_input", f"input file not found: {pth}")
    os.makedirs(out_dir, exist_ok=True)
    image_sha = gc.file_sha256(image_path)
    gray = gc.load_image_gray(image_path)
    H, W = gray.shape
    cal_doc = _load_json(cal_path)
    _nm, u, method, bar_px = gc.compute_calibration(cal_doc, image_sha, W, H)
    roi_doc = _load_json(roi_path)
    if roi_doc.get("image_sha256") != image_sha or roi_doc.get("image_width") != W \
            or roi_doc.get("image_height") != H:
        raise gc.GrainError("roi_image_mismatch",
                            "ROI input must carry image binding fields matching the image")
    rect, _ = gc.validate_roi_input(roi_doc, W, H, primary=primary)
    res = gc.analyze_gray(gray, nm_per_px, cfg, rect, roi_offset=(rect[0], rect[1]))
    buf = io_module_bytes(res["labels"])
    labels_path = os.path.join(out_dir, "labels.tif")
    with open(labels_path, "wb") as f:
        f.write(buf)
    labels_hash = gc.labels_canonical_hash(res["labels"])
    cfg_h = gc.config_hash(cfg)
    core_h = core_set_hash(core_file_set())
    eff_cal = {"nm_per_px": nm_per_px, "u": u, "method": method}
    eff_cal_h = gc.sha256_hex(gc.canonical_json_bytes(eff_cal))
    roi_h = gc.file_sha256(roi_path)
    run_id = gc.sha256_hex(gc.canonical_json_bytes(
        [image_sha, roi_h, eff_cal_h, cfg_h, core_h, labels_hash]))
    summary = {
        "run_id": run_id,
        "experiment_identity": {"core_set": core_file_set(), "core_set_hash": core_h,
                                "config_hash": cfg_h, "libraries": library_versions(),
                                "runtime": runtime_record()},
        "image": {"path": os.path.basename(image_path), "sha256": image_sha,
                  "width": W, "height": H},
        "roi": {"file_sha256": roi_h, "rect": list(rect)},
        "calibration": {"nm_per_px": nm_per_px, "u": u, "method": method,
                        "bar_px": bar_px, "file_sha256": gc.file_sha256(cal_path),
                        "effective_hash": eff_cal_h},
        "config": cfg,
        "groove_area_fraction": res["groove_area_fraction"],
        "n_all": res["n_all"], "operating_range": res["operating_range"],
        "ecd": res["ecd"], "lbar": res["lbar"],
        "audit": {"pre": res["ecd"], "post": res["ecd"], "n_excluded": 0},
        "labels_sha256": labels_hash, "status": res["status"],
        "grains": [{"ecd_nm": g["ecd_nm"], "touches_border": g["touches_border"],
                    "used": g["used"]} for g in res["grains"]],
    }
    _write_json(summary, os.path.join(out_dir, "summary.json"))
    # grains.csv (same contract as analyze)
    grains_path = os.path.join(out_dir, "grains.csv")
    with open(grains_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["grain_label", "area_nm2", "ecd_nm", "feret_diameter_max",
                    "axis_major_length", "axis_minor_length", "centroid_x_px",
                    "centroid_y_px", "solidity", "touches_border", "used", "risk_flags"])
        med = res["ecd"]["border_excluded"]["median"]
        sols = sorted(g["solidity"] for g in res["grains"]
                      if g["used"] and not g["touches_border"] and g["solidity"] is not None)
        sol_cut = float(np.percentile(sols, 10)) if sols else None
        for g in res["grains"]:
            flags = []
            if g["used"] and not g["touches_border"]:
                if med and g["ecd_nm"] > 1.8 * med:
                    flags.append("large")
                if med and g["ecd_nm"] < 0.4 * med:
                    flags.append("small")
                if sol_cut is not None and g["solidity"] is not None and g["solidity"] < sol_cut:
                    flags.append("low_solidity")
            w.writerow([g["grain_label"], g["area_nm2"], g["ecd_nm"],
                        g["feret_diameter_max"], g["axis_major_length"],
                        g["axis_minor_length"], g["centroid_x_px"], g["centroid_y_px"],
                        g["solidity"], g["touches_border"], g["used"], ";".join(flags)])
    code = 0 if res["status"] == "ok" else 2
    return code, summary, res


def _condition_panel_value(summary, row):
    """The registered statistic's value from one panel summary (or None)."""
    if row["statistic"] == "mean_ecd":
        block = summary["ecd"][row["population"]]
        return block["mean"] if block["status"] == "ok" else None
    block = summary["lbar"]
    return block["lbar_nm"] if block["status"] == "ok" else None


def _package_files_match_commit(pkg_dir, repo, commit):
    problems = []
    for dirpath, dirs, files in os.walk(pkg_dir):
        dirs[:] = [d for d in dirs if d != ".git"]
        for fn in files:
            full = os.path.join(dirpath, fn)
            rel_repo = os.path.relpath(full, repo).replace(os.sep, "/")
            r = subprocess.run(["git", "-C", repo, "show", f"{commit}:{rel_repo}"],
                               capture_output=True)
            if r.returncode != 0:
                problems.append(f"{rel_repo}: not present in commit {commit[:8]}")
            elif hashlib.sha256(r.stdout).hexdigest() != gc.file_sha256(full):
                problems.append(f"{rel_repo}: content differs from commit {commit[:8]}")
    return problems


def registration_index_digest(pkg_dir, rows, manifest, closing=True):
    payload = {
        "registration_csv": gc.file_sha256(os.path.join(
            pkg_dir, "registration.csv" if closing else "preliminary_registration.csv")),
        "inventory": gc.file_sha256(os.path.join(pkg_dir, "condition_inventory.csv"))
                     if os.path.isfile(os.path.join(pkg_dir, "condition_inventory.csv")) else None,
        "core_set_hash": manifest.get("core_set_hash"),
        "config_set": manifest.get("config_set"),
        "inputs": {row_id_of(r): {"image": r["image_sha256"], "roi": r["roi_sha256"],
                                  "calibration": r["calibration_sha256"]}
                   for r in rows if r["role"] != "excluded"},
    }
    if closing:
        cand = os.path.join(pkg_dir, "candidate_register.csv")
        diag = os.path.join(pkg_dir, "diagnostics.json")
        payload["candidate_register"] = gc.file_sha256(cand) if os.path.isfile(cand) else None
        payload["diagnostics"] = gc.file_sha256(diag) if os.path.isfile(diag) else None
    return gc.sha256_hex(gc.canonical_json_bytes(payload)), payload


def cmd_batch(args):
    pkg = args.registration
    if getattr(args, "config", None):
        supplied = _load_json(args.config)
        if gc.config_hash(supplied) != config_set_hashes()["primary"]:
            raise gc.GrainError("batch_config_not_frozen",
                                "batch executes only the frozen standard "
                                "config set; the supplied config differs")
    rows, manifest, problems = load_registration(pkg, phase="closing", bar_only=True)
    problems += verify_g1_report(manifest, pkg)
    problems += verify_lock(manifest, pkg)
    problems += verify_config_set(manifest)
    repo = _repo_root(pkg)
    reg_commit = manifest.get("registration_commit")
    if not reg_commit:
        problems.append("manifest has no registration_commit")
    else:
        if not git_commit_reachable_from_remote(repo, reg_commit):
            problems.append("registration commit is not reachable from a remote")
        problems += _package_files_match_commit(pkg, repo, reg_commit)
    rh_problem = remote_host_problem(manifest)
    if rh_problem:
        problems.append(rh_problem)
    uw_problem = url_rewrite_problem(repo)
    if uw_problem:
        problems.append(uw_problem)
    ep_problem = expansion_protocol_problem(manifest, pkg)
    if ep_problem:
        problems.append(ep_problem)
    cr_problem = candidate_register_problem(
        pkg, repo, manifest.get("preliminary_commit"), reg_commit)
    if cr_problem:
        problems.append(cr_problem)
    # registration attestation + token verification (batch verifies it, spec 4.2)
    fp_problem = tsa_fingerprint_problem(manifest, pkg)
    if fp_problem:
        problems.append(fp_problem)
    tsa = manifest.get("tsa") or {}
    idx_path = os.path.join(pkg, "registration_index.json")
    cert_path = os.path.join(pkg, tsa.get("cert_file", ""))
    tok_path = getattr(args, "registration_token", None) or os.path.join(pkg, "registration_token.tsr")
    att_path = getattr(args, "registration_attestation", None)
    if not os.path.isfile(idx_path):
        problems.append("registration_index.json missing")
    att_prob, _t = attestation_problem(
        tok_path, att_path, cert_path,
        {"registration_commit": reg_commit,
         "index_sha256": gc.file_sha256(idx_path) if os.path.isfile(idx_path) else None})
    if att_prob:
        problems.append(f"registration attestation: {att_prob}")
    att_log_prob = attempts_log_problem(attempts_log_path(args, pkg), manifest, pkg, repo)
    if att_log_prob:
        problems.append(att_log_prob)
    att_prefix_prob = attempts_prefix_problem(
        attempts_log_path(args, pkg), repo, manifest.get("preliminary_commit"))
    if att_prefix_prob:
        problems.append(att_prefix_prob)
    if problems:
        print(json.dumps({"batch": "refused", "problems": problems}, ensure_ascii=False))
        return 1
    out_root = args.out
    os.makedirs(out_root, exist_ok=True)
    _stale = os.path.join(out_root, "results_manifest.json")
    if os.path.isfile(_stale):
        # an aborted re-run must not leave a previous batch's manifest
        # behind as if it were this run's output (spec 2.9, v58)
        os.remove(_stale)
    entries = []
    deviations = []
    for row in rows:
        if row["role"] == "excluded":
            continue
        try:
            entries += _run_variants(row, pkg, out_root)
        except gc.GrainError as e:
            # a row that cannot be executed under the registered inputs
            # is a protocol deviation (spec 4.3 stage C), recorded for
            # the judge — it does not abort the rest of the batch
            deviations.append({"row_id": row_id_of(row),
                               "code": _deviation_code(e),
                               "detail": f"{e.code}: {e.message}"})
    results_manifest = {
        "registration_commit": reg_commit,
        "core_set": core_file_set(), "core_set_hash": core_set_hash(core_file_set()),
        "config_set": config_set_hashes(),
        "entries": entries,
        "deviations": deviations,
        "findings_sha256": None,
    }
    _write_json(results_manifest, os.path.join(out_root, "results_manifest.json"))
    print(json.dumps({"batch": "executed", "entries": len(entries)}, ensure_ascii=False))
    return 0




def findings_problems(results_dir, results, entries, judge_deviations):
    """Spec 4.4 (v58): verify the post-analysis eligibility findings of
    a submitted results manifest. Returns (problems, deviations) --
    deviations maps (paper_id, condition_id) to "eligibility_deviation"
    for every finding whose detail is bound to an executed primary
    labels hash of the same condition. Human judgements are NOT
    re-derived by re-execution; the hash chain (attestation ->
    manifest findings_sha256 -> findings file -> labels hash) is the
    verification."""
    problems, deviations = [], {}
    fsha = results.get("findings_sha256")
    if fsha is None:
        return problems, deviations
    fpath = os.path.join(results_dir, "eligibility_findings.json")
    if not os.path.isfile(fpath) or gc.file_sha256(fpath) != fsha:
        problems.append("eligibility findings file missing or hash mismatch")
        return problems, deviations
    try:
        fdoc = _load_json(fpath)
    except gc.GrainError:
        problems.append("eligibility findings file unreadable")
        return problems, deviations
    for f in fdoc.get("findings") or []:
        key = (f["paper_id"], f["condition_id"])
        if f.get("criterion") not in ("grooves_continuous", "full_coverage"):
            problems.append(f"eligibility finding for {key} lacks a valid "
                            "criterion (spec 4.4)")
            continue
        if not (f.get("note") or "").strip():
            problems.append(f"eligibility finding for {key} has no "
                            f"observation note (spec 4.4)")
        valid = [e["labels_sha256"] for e in entries
                 if e["row_id"].startswith(f"{key[0]}/{key[1]}/")
                 and e["run_kind"] == "primary"]
        if f["detail"] not in valid:
            problems.append(f"eligibility finding for {key} is not bound to "
                            "an executed primary labels hash")
        elif key in deviations or key in judge_deviations:
            problems.append(f"duplicate/conflicting deviation for {key}")
        else:
            deviations[key] = "eligibility_deviation"
    return problems, deviations

def cmd_findings(args):
    """Spec 4.4 (v58): record a post-analysis eligibility finding. The
    finding's detail is bound mechanically to the labels hash of the
    condition's primary run in the results manifest -- the overlay the
    reviewer actually inspected -- and the findings file is hash-bound
    from the manifest, so the attested chain covers it."""
    rdir = args.results
    mpath = os.path.join(rdir, "results_manifest.json")
    manifest = _load_json(mpath)
    key_prefix = f"{args.paper}/{args.condition}/"
    labels = [e["labels_sha256"] for e in manifest.get("entries") or []
              if e["row_id"].startswith(key_prefix)
              and e["run_kind"] == "primary"]
    if not labels:
        print(json.dumps({"findings": "refused",
                          "reason": "condition has no executed primary run "
                                    "in the results manifest"},
                         ensure_ascii=False))
        return 1
    fpath = os.path.join(rdir, "eligibility_findings.json")
    doc = ({"findings": []} if not os.path.isfile(fpath)
           else _load_json(fpath))
    if any(f["paper_id"] == args.paper and f["condition_id"] == args.condition
           for f in doc["findings"]):
        print(json.dumps({"findings": "refused",
                          "reason": "finding already recorded for the condition"},
                         ensure_ascii=False))
        return 1
    if not (getattr(args, "note", "") or "").strip():
        print(json.dumps({"findings": "refused",
                          "reason": "an eligibility finding requires an "
                                    "observation note (--note)"},
                         ensure_ascii=False))
        return 1
    doc["findings"].append({"paper_id": args.paper,
                            "condition_id": args.condition,
                            "criterion": args.criterion,
                            "note": getattr(args, "note", "") or "",
                            "detail": labels[0]})
    _write_json(doc, fpath)
    manifest["findings_sha256"] = gc.file_sha256(fpath)
    _write_json(manifest, mpath)
    print(json.dumps({"findings": "recorded", "detail": labels[0]},
                     ensure_ascii=False))
    return 0

# ------------------------------------------------------------------- judging

def _panel_measurement(summary, row):
    if row["statistic"] == "mean_ecd":
        out = {}
        for pop in ("border_excluded", "border_included"):
            b = summary["ecd"][pop]
            out[pop] = {"mean": b["mean"] if b["status"] == "ok" else None,
                        "n": b["N"]}
        return out
    b = summary["lbar"]
    return {"lbar": b["lbar_nm"] if b["status"] == "ok" else None,
            "segments": b["segment_total"], "length": b["line_length_total"]}


def _aggregate(panels, row):
    """Condition value from panel measurements, registered aggregation."""
    agg = row["aggregation"]
    if agg == "multi_field_unknown":
        return None
    if row["statistic"] == "mean_ecd":
        pop = row["population"]
        vals = [p[pop] for p in panels]
        if any(v["mean"] is None for v in vals):
            return None
        if agg == "multi_field_pooled":
            tot_n = sum(v["n"] for v in vals)
            return sum(v["mean"] * v["n"] for v in vals) / tot_n if tot_n else None
        return sum(v["mean"] for v in vals) / len(vals)
    vals = [p for p in panels]
    if any(v["lbar"] is None for v in vals):
        return None
    if agg == "multi_field_pooled":
        tot_s = sum(v["segments"] for v in vals)
        return sum(v["length"] for v in vals) / tot_s if tot_s else None
    return sum(v["lbar"] for v in vals) / len(vals)


def _aggregate_population(panels, row, pop):
    vals = [p[pop] for p in panels]
    if any(v["mean"] is None for v in vals):
        return None
    agg = row["aggregation"]
    if agg == "multi_field_pooled":
        tot_n = sum(v["n"] for v in vals)
        return sum(v["mean"] * v["n"] for v in vals) / tot_n if tot_n else None
    if agg == "multi_field_unknown":
        return None
    return sum(v["mean"] for v in vals) / len(vals)


def _point_category(m, v):
    if m is None:
        return None
    r = m / v
    return "PASS" if 0.80 <= r <= 1.20 else "FAIL"


def _sign(x):
    return (x > 0) - (x < 0)



def _row_calibration_envelope(summary, row):
    """Spec 4.3 stage E (v57): admissible range of one row's registered-
    population ECD mean under its own calibration scale error, WITH gate
    membership changes. The partition is scale-free; at scale factor s
    every grain's ECD scales by s and the population keeps grains with
    s*ecd >= 0.3*d_expected. The mean is piecewise linear in s with jumps
    at s = cut/ecd, so extrema are evaluated at the interval ends and at
    every in-interval breakpoint (both sides). Returns (mean_lo,
    mean_hi, can_vanish, sum_lo, sum_hi, n_min, n_max), or None when the
    summary carries no grain list (production batch summaries always
    do; the field is part of the 2.9 summary schema)."""
    model = _row_scale_model(summary, row)
    if model is None:
        return None
    cand, _at = model
    means, sums, ns = [], [], []
    vanish = False
    for s_ in cand:
        r = _at(s_)
        if r is None:
            vanish = True
            continue
        means.append(r[0]); sums.append(r[1]); ns.append(r[2])
    if not means:
        return (None, None, True, 0.0, 0.0, 0, 0)
    return (min(means), max(means), vanish,
            min(sums), max(sums), min(ns), max(ns))


def _row_scale_model(summary, row):
    """(sorted candidate scales, eval) for one row, or None. eval(s)
    returns (mean, S, N) of the registered population at scale s, or
    None when the population is empty there. Candidates are the
    interval ends plus both sides of every in-interval gate breakpoint
    -- the mean is linear in s between breakpoints and jumps at them,
    so extrema over the admissible interval occur at candidates."""
    from bisect import bisect_left
    grains = summary.get("grains")
    cfg = summary.get("config") or {}
    cal = summary.get("calibration") or {}
    if grains is None or cfg.get("d_expected_nm") is None \
            or cal.get("u") is None:
        return None
    pop = row["population"]
    vals = sorted(g["ecd_nm"] for g in grains
                  if pop == "border_included" or not g["touches_border"])
    cut = 0.3 * float(cfg["d_expected_nm"])
    u = float(cal["u"])
    if u >= 1.0:
        return None
    s_lo, s_hi = 1.0 / (1.0 + u), 1.0 / (1.0 - u)
    pref = [0.0]
    for e in vals:
        pref.append(pref[-1] + e)
    n_all = len(vals)

    def _at(s):
        i = bisect_left(vals, cut / s)
        n = n_all - i
        if n == 0:
            return None
        tot = s * (pref[n_all] - pref[i])
        return tot / n, tot, n

    cand = {s_lo, s_hi}
    for e in vals:
        if e > 0:
            b = cut / e
            if s_lo < b < s_hi:
                cand.add(b)
                cand.add(b * (1 - 1e-9))
    return sorted(cand), _at


def _condition_calibration_envelope(c, summaries):
    """Combine row envelopes under the registered aggregation (v57).
    Mean-of-means averages the row ranges (rows are independent, and
    a vanished row makes the aggregate undefined). Pooled evaluates
    the pooled mean exactly over the product of per-panel candidate
    scales (v59); the independent-extrema outer bound is only the
    fallback when the combination count explodes. Vanish for a pooled
    condition means the POOLED population can empty (total N == 0 at
    some combination) -- one panel emptying does not empty the pool.
    Returns (lo, hi, can_vanish, exact), or None for non-ECD statistics /
    missing grain data (the caller then uses the fixed-population
    interval, which is exact for the intercept)."""
    if c["meta"]["statistic"] != "mean_ecd":
        return None
    envs = []
    for r in c["rows"]:
        env = _row_calibration_envelope(summaries[(row_id_of(r), "primary")], r)
        if env is None:
            return None
        envs.append(env)
    if c["meta"]["aggregation"] == "multi_field_pooled" and len(envs) > 1:
        # exact pooled envelope (v59): each panel has its OWN
        # calibration, so the pooled mean is evaluated at every
        # combination of per-panel candidate scales (the pooled mean
        # is a ratio of sums, monotone in each scale between that
        # panel's breakpoints, so extrema occur at combinations). The
        # loose independent-extrema bound is only a fallback when the
        # combination count explodes.
        import itertools
        models = []
        total = 1
        for r in c["rows"]:
            m = _row_scale_model(summaries[(row_id_of(r), "primary")], r)
            if m is None:
                models = None
                break
            models.append(m)
            total *= len(m[0])
        if models is not None and total <= 200000:
            lo = hi = None
            vanish_any = False
            for combo in itertools.product(*[m[0] for m in models]):
                S = N = 0.0
                N = 0
                for (cand, _at), s_ in zip(models, combo):
                    r_ = _at(s_)
                    if r_ is not None:
                        S += r_[1]; N += r_[2]
                if N == 0:
                    vanish_any = True
                    continue
                v = S / N
                lo = v if lo is None or v < lo else lo
                hi = v if hi is None or v > hi else hi
            if lo is None:
                return (None, None, True, True)
            return (lo, hi, vanish_any, True)
        return (sum(e[3] for e in envs) / sum(e[6] for e in envs),
                sum(e[4] for e in envs) / sum(e[5] for e in envs),
                all(e[2] for e in envs), False)
    if any(e[2] for e in envs):
        return (None, None, True, True)
    return (sum(e[0] for e in envs) / len(envs),
            sum(e[1] for e in envs) / len(envs), False, True)

def judge_batch(rows, summaries, diagnostics, deviations=None):
    """summaries: {(row_id, run_kind): summary}. deviations: {(paper,
    condition): code} protocol deviations recorded at execution (spec
    4.3 stage C). Returns (conditions, batch)."""
    deviations = deviations or {}
    cond_rows = {}
    for row in rows:
        if row["role"] in ("primary", "secondary"):
            cond_rows.setdefault((row["paper_id"], row["condition_id"]), []).append(row)
    conds = {}
    for key, crows in cond_rows.items():
        meta = crows[0]
        if key in deviations:
            conds[key] = {"meta": meta, "rows": crows, "m": None,
                          "v": _f(meta["reported_value"]),
                          "p": _f(meta["reported_precision"]),
                          "u": max(r["_u"] for r in crows), "panels": None,
                          "codes": [], "status": None, "candidate": None}
            continue
        panels = {kind: [_panel_measurement(summaries[(row_id_of(r), kind)], r)
                         for r in crows]
                  for kind in RUN_KINDS}
        m = _aggregate(panels["primary"], meta)
        v = _f(meta["reported_value"])
        p = _f(meta["reported_precision"])
        u = max(r["_u"] for r in crows)
        conds[key] = {"meta": meta, "rows": crows, "m": m, "v": v, "p": p, "u": u,
                      "panels": panels, "codes": [], "status": None,
                      "candidate": None}
    # trend pair set (non-tied by reported values), per-paper series
    series_conditions = {}
    for key, c in conds.items():
        series_conditions.setdefault((key[0], c["meta"]["series_id"]), []).append(key)

    for key, c in conds.items():
        meta = c["meta"]
        # stage C (protocol deviation): a qualification gate on the
        # comparison itself, evaluated before A/A2 outcome labels and
        # before B (spec 4.3) — a deviated comparison is not evidence.
        if key in deviations:
            c["status"] = "INCONCLUSIVE"; c["codes"].append(deviations[key])
            continue
        # stage A / A2
        if meta["aggregation"] == "multi_field_unknown":
            c["status"] = "INCONCLUSIVE"; c["codes"].append("aggregation_unmatched")
            continue
        if c["m"] is None:
            c["status"] = "INCONCLUSIVE"; c["codes"].append("no_result")
            continue
        caps = []
        if meta["statistic"] == "mean_ecd":
            diag = diagnostics.get(f"{key[0]}/{key[1]}") or {}
            sub90 = (meta["sub90_fraction_reported"] or "").strip()
            try:
                sub90_num = _f(sub90)
            except (TypeError, ValueError):
                sub90_num = None  # registration rejects this; never crash the judge
            if diag.get("cap") or sub90 == "indeterminate" or \
                    (sub90_num is not None and sub90_num > 0.10):
                caps.append("population_mismatch")
            if meta["population_basis"] == "defaulted":
                excl = _aggregate_population(c["panels"]["primary"], meta, "border_excluded")
                incl = _aggregate_population(c["panels"]["primary"], meta, "border_included")
                if excl is None or incl is None or excl == 0 or \
                        abs(incl - excl) / excl > 0.10:
                    caps.append("population_sensitive")
        if c["p"] is not None and c["v"] and c["p"] > 0.10 * c["v"]:
            caps.append("rounding_dominated")
        if caps:
            if meta["role"] == "primary":
                c["status"] = "INCONCLUSIVE"; c["codes"] += caps
                continue
            # trend/record secondaries (spec 4.3, v58): A2 caps are
            # numerical-comparison concepts; for a secondary they are
            # recorded as notes and never block its trend evaluation --
            # the tie rule governs coarse reported precision there
            c["codes"] += [cp + "_note" for cp in caps]
        # stage B numeric
        v, p, m, u = c["v"], c["p"] or 0.0, c["m"], c["u"]
        lo = m / (1 + u) / (v + p / 2.0)
        hi = m / (1 - u) / (v - p / 2.0)
        if hi < 0.80 or lo > 1.20:
            c["candidate"] = "FAIL"
        elif lo >= 0.80 and hi <= 1.20:
            c["candidate"] = "PASS"
        else:
            c["candidate"] = "BOUNDARY"
        c["interval"] = [lo, hi]

    # trend attribution among surviving conditions
    trend_pp_run = {}
    for sid, keys in series_conditions.items():
        live = [k for k in keys if conds[k]["status"] is None]
        ran = False
        ran_pp = False
        for i in range(len(live)):
            for j in range(i + 1, len(live)):
                a, b = conds[live[i]], conds[live[j]]
                if abs(a["v"] - b["v"]) <= max(a["p"] or 0.0, b["p"] or 0.0):
                    continue  # reported tie: excluded
                ran = True
                if a["meta"]["role"] == "primary" and b["meta"]["role"] == "primary":
                    ran_pp = True
                # sign comparison (spec 2.9/4.3): a measured tie against
                # a non-tied reported pair IS a reversal (sign 0 != +-1)
                if _sign(a["m"] - b["m"]) != _sign(a["v"] - b["v"]):
                    for c, partner in ((a, b), (b, a)):
                        # v53 endpoint rule (spec 4.3): a primary's
                        # status changes only through a primary partner;
                        # a reversal involving a secondary is recorded
                        # on the secondary endpoint only (secondary
                        # trends never support or damage the verdict)
                        if (c["meta"]["role"] == "primary"
                                and partner["meta"]["role"] != "primary"):
                            continue
                        c["candidate"] = "FAIL"
                        if "trend_reversed" not in c["codes"]:
                            c["codes"].append("trend_reversed")
        trend_pp_run[sid] = ran_pp

    # stages D and E. Two passes: pass 1 computes every survivor's
    # stage E flip set against the full trend pair set (the conditions
    # that survived A/A2/C, i.e. hold a stage B candidate) so an order
    # flip is attributed symmetrically to BOTH endpoints; pass 2 then
    # applies stage D and stage E per condition.
    survivors = [key for key, c in conds.items() if c["status"] is None]
    env_map = {key: _condition_calibration_envelope(conds[key], summaries)
               for key in survivors}
    flip_map = {}
    for key in survivors:
        c = conds[key]
        flip_kinds = set()
        if c["m"] is not None:
            if env_map.get(key) is not None and env_map[key][2]:
                # the condition's own value can vanish inside its
                # calibration envelope (gate membership empties it)
                flip_kinds.add("perturb_oppose")
            base_cat = _point_category(c["m"], c["v"])
            for kind in RUN_KINDS[1:]:
                mv = _aggregate(c["panels"][kind], c["meta"])
                if mv is None or _point_category(mv, c["v"]) != base_cat:
                    flip_kinds.add(kind)
            # order relations on the trend pair set: partners that left
            # the pipeline (A/A2/C) hold no candidate and are not in
            # the pair set (spec 4.4)
            sid = (key[0], c["meta"]["series_id"])
            for other_key in series_conditions[sid]:
                if other_key == key:
                    continue
                o = conds[other_key]
                if (c["meta"]["role"] == "primary"
                        and o["meta"]["role"] != "primary"):
                    continue  # v53 endpoint rule, same as stage B
                if o["candidate"] is None or o["m"] is None:
                    continue
                if abs(c["v"] - o["v"]) <= max(c["p"] or 0.0, o["p"] or 0.0):
                    continue
                rel_p = _sign(c["m"] - o["m"])
                for kind in RUN_KINDS[1:]:
                    mv_c = _aggregate(c["panels"][kind], c["meta"])
                    mv_o = _aggregate(o["panels"][kind], o["meta"])
                    if mv_c is None or mv_o is None:
                        flip_kinds.add(kind)
                        continue
                    if _sign(mv_c - mv_o) != rel_p:
                        flip_kinds.add(kind)
                # pair calibration check (spec 4.3 stage E; envelope
                # form v57): the perturbation runs move every row in
                # the same direction, so opposing per-condition errors
                # are checked against gate-aware calibration envelopes
                # computed from the per-grain ECD lists. The plain
                # interval remains as the fallback (exact for the
                # intercept statistic, which has no gate).
                env_c, env_o = env_map.get(key), env_map.get(other_key)
                if env_c is not None and env_o is not None:
                    if env_c[2] or env_o[2]:
                        flip_kinds.add("perturb_oppose")
                    elif (_sign(env_c[0] - env_o[1]) != rel_p
                          or _sign(env_c[1] - env_o[0]) != rel_p):
                        # a flip shown only by the conservative outer
                        # bound (combination budget exceeded) is not a
                        # demonstrated reversal (spec 4.3, v60)
                        flip_kinds.add("perturb_oppose" if (env_c[3] and env_o[3])
                                       else "perturb_oppose_inexact")
                else:
                    uc, uo = c["u"] or 0.0, o["u"] or 0.0
                    if uc < 1.0 and uo < 1.0:
                        d_lo = c["m"] / (1.0 + uc) - o["m"] / (1.0 - uo)
                        d_hi = c["m"] / (1.0 - uc) - o["m"] / (1.0 + uo)
                        if _sign(d_lo) != rel_p or _sign(d_hi) != rel_p:
                            # the fixed-population interval is exact
                            # only for single-panel conditions; with
                            # several panels it pools per-panel
                            # uncertainties at the maximum u -- an outer
                            # bound (spec 4.3, v63)
                            flip_kinds.add(
                                "perturb_oppose"
                                if len(c["rows"]) == 1
                                and len(o["rows"]) == 1
                                else "perturb_oppose_inexact")
        flip_map[key] = flip_kinds
    for key in survivors:
        c = conds[key]
        cand = c["candidate"]
        # stage B2 (spec 4.3, v61): numerical acceptance envelope for
        # ECD primaries. The two perturbation runs act in a common
        # direction on every panel, so opposite per-panel calibration
        # errors escape them; with gate nonlinearity they can move the
        # pooled mean outside the acceptance band while the nominal
        # comparison, the priors and both common endpoints pass. The
        # gate-aware condition envelope (independent per-panel scales)
        # is therefore applied to numerical acceptance as well: a PASS
        # candidate whose envelope ratio range leaves the band, a FAIL
        # candidate whose range intersects it, or a population that can
        # vanish under allowed calibration cannot stand.
        if (c["meta"]["role"] == "primary"
                and c["meta"]["statistic"] == "mean_ecd"
                and cand in ("PASS", "FAIL")
                and "trend_reversed" not in c["codes"]):
            env = env_map.get(key)
            if env is not None:
                b2_fire = False
                if env[2]:
                    b2_fire = True
                elif env[0] is not None:
                    # ratio range against the reported-value interval,
                    # the same denominators as the stage B comparison:
                    # [M_lo/(v+p/2), M_hi/(v-p/2)] (spec 4.3, v62)
                    _p = c["p"] or 0.0
                    lo_r = env[0] / (c["v"] + _p / 2)
                    hi_r = env[1] / (c["v"] - _p / 2)
                    if cand == "PASS":
                        b2_fire = lo_r < 0.80 or hi_r > 1.20
                    else:
                        b2_fire = lo_r <= 1.20 and hi_r >= 0.80
                if b2_fire:
                    c["status"] = "INCONCLUSIVE"
                    # a crossing shown only by the conservative outer
                    # bound is unresolved, not demonstrated (stage E
                    # discipline); a vanishing population is
                    # demonstrated either way
                    if not env[2] and not env[3]:
                        c["codes"].append("calibration_unresolved")
                    else:
                        c["codes"].append("calibration_sensitive")
                    continue
        sd = _f(c["meta"]["reported_sd"])
        if cand != "FAIL" and sd is not None and abs(c["m"] - c["v"]) > sd:
            c["status"] = "INCONCLUSIVE"; c["codes"].append("sd_outside")
            continue
        flip_kinds = flip_map[key]
        if flip_kinds and cand != "FAIL":
            # cap codes split by variant family (spec 4.4): d_expected
            # sensitivity flips vs calibration perturbation flips
            if flip_kinds & {"sensitivity_0.7", "sensitivity_1.4"}:
                c["codes"].append("sensitivity_flip")
            if flip_kinds & {"perturb_plus", "perturb_minus", "perturb_oppose"}:
                c["codes"].append("calibration_sensitive")
            elif "perturb_oppose_inexact" in flip_kinds:
                c["codes"].append("calibration_unresolved")
            c["status"] = "INCONCLUSIVE"
            continue
        c["status"] = cand

    _series_candidates = {}
    for c in conds.values():
        if c.get("candidate") is not None:
            k = (c["meta"]["paper_id"], c["meta"]["series_id"])
            _series_candidates[k] = _series_candidates.get(k, 0) + 1
    conditions_out = {}
    for (paper, cond), c in conds.items():
        entry = {
            "status": c["status"], "codes": c["codes"],
            "measured": c["m"], "reported": c["v"],
            "interval": c.get("interval"), "role": c["meta"]["role"],
            "statistic": c["meta"]["statistic"], "series_id": c["meta"]["series_id"]}
        if c["meta"]["role"] == "secondary":
            # the secondary record separates the numerical outcome
            # (status) from trend conformity (spec 4.3, v60): a
            # secondary can FAIL numerically while its ordering
            # conforms exactly, and only the latter is its claim
            if any(code in c["codes"] for code in
                   ("trend_reversed", "calibration_sensitive",
                    "calibration_unresolved", "sensitivity_flip")):
                entry["trend_conform"] = "non_conform"
            elif c.get("candidate") is not None and \
                    _series_candidates.get((paper, c["meta"]["series_id"]), 0) > 1:
                entry["trend_conform"] = "conform"
            else:
                entry["trend_conform"] = "not_evaluated"
        conditions_out[f"{paper}/{cond}"] = entry
    prim = [c for c in conds.values() if c["meta"]["role"] == "primary"]
    batch = {"verdict": "INCONCLUSIVE"}
    if any(c["status"] == "FAIL" for c in prim):
        batch["verdict"] = "FAIL"
    elif prim and all(c["status"] == "PASS" for c in prim):
        n_pass = sum(1 for c in prim if c["status"] == "PASS")
        papers = {c["meta"]["paper_id"] for c in prim}
        ecd_ok = any(c["status"] == "PASS" and c["meta"]["statistic"] == "mean_ecd"
                     for c in prim)
        int_ok = any(c["status"] == "PASS" and c["meta"]["statistic"] == "intercept"
                     for c in prim)
        # the trend evidence for batch PASS must include at least one
        # trend check between two primary conditions of the series —
        # a primary-secondary pair alone does not establish it
        trend_ok = any(trend_pp_run.get((c["meta"]["paper_id"], c["meta"]["series_id"])) and
                       sum(1 for k in series_conditions[(c["meta"]["paper_id"], c["meta"]["series_id"])]
                           if conds[k]["meta"]["role"] == "primary") >= 2
                       for c in prim)
        if n_pass >= 3 and len(papers) >= 2 and ecd_ok and int_ok and trend_ok:
            batch["verdict"] = "PASS"
    batch["evidence_split"] = {
        "distribution_backed_ecd_primary_pass": sum(
            1 for c in prim if c["status"] == "PASS" and c["meta"]["statistic"] == "mean_ecd"
            and c["meta"]["distribution_evidence"] == "published"),
        "diagnostic_only_ecd_primary_pass": sum(
            1 for c in prim if c["status"] == "PASS" and c["meta"]["statistic"] == "mean_ecd"
            and c["meta"]["distribution_evidence"] != "published"),
    }
    return conditions_out, batch


# ------------------------------------------------------------------ finalize

def _parse_tsa_time(s):
    from datetime import datetime
    if s is None:
        return None
    s = " ".join(s.replace("GMT", "").split())
    for fmt in ("%b %d %H:%M:%S %Y", "%b %d %H:%M:%S %Y %Z"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _sensitivity_report(rows, summaries, pair_store, deviated_conditions):
    """Spec 4.4 sensitivity reporting, from the re-executed runs:
    ECD effect decomposition for the d_expected variants (common-match
    set C under the registered aggregation), segment totals + Lbar
    ratios for intercept conditions, and perturbation-factor-normalized
    ratios for the calibration perturbations (no decomposition there —
    a scale change must not be attributed to segmentation)."""
    cond_rows = {}
    for row in rows:
        if row["role"] in ("primary", "secondary"):
            cond_rows.setdefault((row["paper_id"], row["condition_id"]), []).append(row)
    report = {}
    for key, crows in cond_rows.items():
        if key in deviated_conditions:
            continue
        meta = crows[0]
        entry = {}

        def agg(kind, _crows=crows, _meta=meta):
            return _aggregate([_panel_measurement(summaries[(row_id_of(r), kind)], r)
                               for r in _crows], _meta)

        p_all = agg("primary")
        if meta["statistic"] == "mean_ecd":
            for kind in ("sensitivity_0.7", "sensitivity_1.4"):
                s_all = agg(kind)
                pooled, panel_means, empty_panels = [], [], []
                for r in crows:
                    pairs = pair_store.get((row_id_of(r), kind))
                    if pairs is None:
                        continue
                    if not pairs:
                        empty_panels.append(row_id_of(r))
                        continue
                    pooled += pairs
                    panel_means.append((sum(p for p, _s in pairs) / len(pairs),
                                        sum(s for _p, s in pairs) / len(pairs)))
                if not pooled or s_all is None or p_all is None:
                    entry[kind] = {"status": "not_decomposable",
                                   "reason": "empty common set" if not pooled
                                             else "variant no-result",
                                   "excluded_panels": empty_panels}
                    continue
                if meta["aggregation"] == "multi_field_pooled":
                    p_c = sum(p for p, _s in pooled) / len(pooled)
                    s_c = sum(s for _p, s in pooled) / len(pooled)
                else:
                    p_c = sum(m for m, _s in panel_means) / len(panel_means)
                    s_c = sum(s for _m, s in panel_means) / len(panel_means)
                entry[kind] = {"status": "ok", "S_all": s_all, "P_all": p_all,
                               "S_C": s_c, "P_C": p_c,
                               "segmentation": s_c - p_c,
                               "population_in": s_all - s_c,
                               "population_out": p_c - p_all,
                               "total_change": s_all - p_all,
                               "n_pairs": len(pooled),
                               "excluded_panels": empty_panels}
        else:
            for kind in ("sensitivity_0.7", "sensitivity_1.4"):
                s_all = agg(kind)
                entry[kind] = {
                    "segment_total": sum(
                        summaries[(row_id_of(r), kind)]["lbar"]["segment_total"]
                        for r in crows),
                    "primary_segment_total": sum(
                        summaries[(row_id_of(r), "primary")]["lbar"]["segment_total"]
                        for r in crows),
                    "lbar_ratio": (s_all / p_all) if (s_all is not None and p_all) else None}
        u = max(r["_u"] for r in crows)
        pert = {}
        for kind in ("perturb_plus", "perturb_minus"):
            v_all = agg(kind)
            factor = gc.perturb_nm_per_px(1.0, u, kind)
            ratio = (v_all / p_all) if (v_all is not None and p_all) else None
            pert[kind] = {"ratio": ratio, "factor": factor,
                          "normalized_ratio": (ratio / factor) if ratio is not None else None}
        entry["perturbations"] = pert
        report[f"{key[0]}/{key[1]}"] = entry
    return report


def cmd_finalize(args):
    pkg = args.registration
    refusals = []
    rows, manifest, problems = load_registration(pkg, phase="closing", bar_only=True)
    refusals += problems
    if core_set_hash(core_file_set()) != manifest.get("core_set_hash"):
        refusals.append("running core set differs from the registered core set (DEVELOPMENT)")
    refusals += verify_lock(manifest, pkg)
    refusals += verify_config_set(manifest)
    refusals += verify_g1_report(manifest, pkg)

    results_dir = os.path.dirname(os.path.abspath(args.results_manifest))
    results = _load_json(args.results_manifest)
    reg_commit = results.get("registration_commit") or manifest.get("registration_commit")
    repo = _repo_root(pkg)
    results_repo = _repo_root(results_dir)
    head = subprocess.run(["git", "-C", results_repo, "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    results_commit = args.results_commit or head
    if not reg_commit or not git_is_ancestor(repo, reg_commit, results_commit):
        refusals.append("results commit is not a descendant of the registration commit")
    for commit, what in ((reg_commit, "registration"), (results_commit, "results")):
        if commit and not git_commit_reachable_from_remote(repo, commit):
            refusals.append(f"{what} commit is not reachable from a remote")
    rh_problem = remote_host_problem(manifest)
    if rh_problem:
        refusals.append(rh_problem)
    uw_problem = url_rewrite_problem(repo)
    if uw_problem:
        refusals.append(uw_problem)
    ep_problem = expansion_protocol_problem(
        manifest, pkg, repo=repo,
        prelim_commit=manifest.get("preliminary_commit"))
    if ep_problem:
        refusals.append(ep_problem)
    cr_problem = candidate_register_problem(
        pkg, repo, manifest.get("preliminary_commit"), reg_commit)
    if cr_problem:
        refusals.append(cr_problem)
    if reg_commit:
        refusals += _package_files_match_commit(pkg, repo, reg_commit)

    # tokens
    fp_problem = tsa_fingerprint_problem(manifest, pkg)
    if fp_problem:
        refusals.append(fp_problem)
    tsa = manifest.get("tsa") or {}
    cert_path = os.path.join(pkg, tsa.get("cert_file", ""))
    idx_path = os.path.join(pkg, "registration_index.json")
    digest, _payload = registration_index_digest(pkg, rows, manifest, closing=True)
    if os.path.isfile(idx_path):
        idx_doc = _load_json(idx_path)
        if idx_doc.get("digest") != digest:
            refusals.append("registration index digest mismatch")
    else:
        refusals.append("registration_index.json missing")
    att_log_prob = attempts_log_problem(
        attempts_log_path(args, pkg), manifest, pkg, repo)
    if att_log_prob:
        refusals.append(att_log_prob)
    att_prefix_prob = attempts_prefix_problem(
        attempts_log_path(args, pkg), repo, manifest.get("preliminary_commit"))
    if att_prefix_prob:
        refusals.append(att_prefix_prob)
    prob_r, info_reg = attestation_problem(
        args.registration_token, getattr(args, "registration_attestation", None),
        cert_path,
        {"registration_commit": reg_commit,
         "index_sha256": gc.file_sha256(idx_path) if os.path.isfile(idx_path) else None})
    prob_s, info_res = attestation_problem(
        args.results_token, getattr(args, "results_attestation", None),
        cert_path,
        {"results_commit": results_commit,
         "results_manifest_sha256": gc.file_sha256(os.path.abspath(args.results_manifest))})
    ok_r, ok_s = prob_r is None, prob_s is None
    if prob_r:
        refusals.append(f"registration attestation: {prob_r}")
    if prob_s:
        refusals.append(f"results attestation: {prob_s}")
    _tsa_acc = None
    try:
        _tsa_acc = float(tsa.get("accuracy_s")) \
            if tsa.get("accuracy_s") is not None else None
    except (TypeError, ValueError):
        _tsa_acc = None
    if ok_r and ok_s and not token_order_established(
            info_reg, info_res, default_accuracy_s=_tsa_acc):
        refusals.append("token ordering does not hold under RFC 3161 2.4.2 "
                        "(registration must precede results)")

    # results manifest completeness + binding
    entries = results.get("entries") or []
    by_key = {}
    for e in entries:
        k = (e["row_id"], e["run_kind"])
        if k in by_key:
            refusals.append(f"duplicate results entry {k}")
        by_key[k] = e
    live_rows = [r for r in rows if r["role"] != "excluded"]
    live_ids = {row_id_of(r) for r in live_rows}
    for e in entries:
        if e["row_id"] not in live_ids:
            refusals.append(f"results entry for unregistered row {e['row_id']}")
    # recorded protocol deviations (spec 4.3 stage C): a deviated row has
    # no run entries; finalize re-derives the deviation below before it
    # may reach the judge
    dev_by_row = {}
    for d in results.get("deviations") or []:
        if d["row_id"] not in live_ids:
            refusals.append(f"deviation recorded for unregistered row {d['row_id']}")
        if d["row_id"] in dev_by_row:
            refusals.append(f"duplicate deviation for row {d['row_id']}")
        dev_by_row[d["row_id"]] = d
        if any(e["row_id"] == d["row_id"] for e in entries):
            refusals.append(f"row {d['row_id']} is both executed and deviated")
    expected_cfg = config_set_hashes()
    cfg_for_kind = {"primary": expected_cfg["primary"],
                    "sensitivity_0.7": expected_cfg["sensitivity_0.7"],
                    "sensitivity_1.4": expected_cfg["sensitivity_1.4"],
                    "perturb_plus": expected_cfg["primary"],
                    "perturb_minus": expected_cfg["primary"]}
    summaries = {}
    for row in live_rows:
        rid = row_id_of(row)
        if rid in dev_by_row:
            continue
        for kind in RUN_KINDS:
            e = by_key.get((rid, kind))
            if e is None:
                refusals.append(f"missing results entry {(rid, kind)}")
                continue
            if e["config_hash"] != cfg_for_kind[kind]:
                refusals.append(f"{rid}/{kind}: config binding mismatch")
            if kind in ("primary", "sensitivity_0.7", "sensitivity_1.4"):
                if e["calibration_source"] != row["calibration_sha256"]:
                    refusals.append(f"{rid}/{kind}: calibration source mismatch")
            else:
                sign = "+u" if kind == "perturb_plus" else "-u"
                if e["calibration_source"] != f"perturb:{sign}:{rid}":
                    refusals.append(f"{rid}/{kind}: perturbation source mismatch")
            s_path = os.path.join(results_dir, e["dir"], "summary.json")
            if not os.path.isfile(s_path) or gc.file_sha256(s_path) != e["summary_sha256"]:
                refusals.append(f"{rid}/{kind}: summary file hash mismatch")
                continue
            s = _load_json(s_path)
            summaries[(rid, kind)] = s
            if s["image"]["sha256"] != row["image_sha256"] or \
                    s["roi"]["file_sha256"] != row["roi_sha256"] or \
                    s["calibration"]["file_sha256"] != row["calibration_sha256"] or \
                    s["labels_sha256"] != e["labels_sha256"] or \
                    s["experiment_identity"]["config_hash"] != e["config_hash"]:
                refusals.append(f"{rid}/{kind}: summary identity fields mismatch")
            nm_expected = row["_nm_per_px"]
            if kind in ("perturb_plus", "perturb_minus"):
                nm_expected = gc.perturb_nm_per_px(nm_expected, row["_u"], kind)
            if abs(s["calibration"]["nm_per_px"] - nm_expected) > 1e-9 * nm_expected:
                refusals.append(f"{rid}/{kind}: summary calibration scale mismatch")

    # deviation re-derivation: a recorded deviation reaches the judge
    # only if re-attempting the row's primary run reproduces the same
    # deviation class from the registered inputs
    judge_deviations = {}
    if not refusals and dev_by_row:
        import tempfile
        tmp_dev = tempfile.mkdtemp(prefix="grain_finalize_dev_")
        for row in live_rows:
            rid = row_id_of(row)
            if rid not in dev_by_row:
                continue
            try:
                _run_analyze_with_scale(
                    os.path.join(pkg, row["image_path"]),
                    os.path.join(pkg, row["calibration_file"]),
                    os.path.join(pkg, row["roi_file"]), gc.default_config(),
                    row["_nm_per_px"], os.path.join(tmp_dev, rid.replace("/", "__")),
                    primary=(row["role"] == "primary"))
                refusals.append(f"{rid}: recorded deviation does not reproduce "
                                "(primary run now succeeds)")
            except gc.GrainError as e:
                if _deviation_code(e) != dev_by_row[rid]["code"]:
                    refusals.append(f"{rid}: recorded deviation "
                                    f"{dev_by_row[rid]['code']} != re-derived "
                                    f"{_deviation_code(e)}")
                else:
                    key = (row["paper_id"], row["condition_id"])
                    if key in judge_deviations and \
                            judge_deviations[key] != dev_by_row[rid]["code"]:
                        refusals.append(
                            f"{rid}: rows of one condition re-derive "
                            f"conflicting deviation codes "
                            f"({judge_deviations[key]} vs "
                            f"{dev_by_row[rid]['code']})")
                    judge_deviations.setdefault(key, dev_by_row[rid]["code"])

    pair_store = {}
    replay_summaries = {}
    # re-execution (the substantive basis of the verdict)
    if not refusals:
        import tempfile
        tmp = tempfile.mkdtemp(prefix="grain_finalize_")
        for row in live_rows:
            rid = row_id_of(row)
            if rid in dev_by_row:
                continue
            row_res = {}
            for kind in RUN_KINDS:
                e = by_key[(rid, kind)]
                cfg = gc.default_config()
                nm = row["_nm_per_px"]
                if kind == "sensitivity_0.7":
                    cfg["d_expected_nm"] *= 0.7
                elif kind == "sensitivity_1.4":
                    cfg["d_expected_nm"] *= 1.4
                elif kind in ("perturb_plus", "perturb_minus"):
                    nm = gc.perturb_nm_per_px(nm, row["_u"], kind)
                out_dir = os.path.join(tmp, rid.replace("/", "__"), kind)
                try:
                    _code, s2, _r = _run_analyze_with_scale(
                        os.path.join(pkg, row["image_path"]),
                        os.path.join(pkg, row["calibration_file"]),
                        os.path.join(pkg, row["roi_file"]), cfg, nm, out_dir,
                        primary=(row["role"] == "primary"))
                except gc.GrainError as ge:
                    # an execution failure at finalize is a refusal with
                    # a DEVELOPMENT record (spec 2.9), not a bare crash
                    refusals.append(f"{rid}/{kind}: re-execution raised {ge.code}")
                    continue
                if s2["labels_sha256"] != e["labels_sha256"]:
                    refusals.append(f"{rid}/{kind}: re-executed labels differ")
                    continue
                replay_summaries[(rid, kind)] = s2
                if kind in ("primary", "sensitivity_0.7", "sensitivity_1.4"):
                    row_res[kind] = _r
                s1 = summaries[(rid, kind)]
                # None-vs-value is a mismatch, never a pass: _sym_diff
                # alone cannot express it, so null-ness is compared first
                def _num_eq(a, b, what):
                    if (a is None) != (b is None):
                        refusals.append(f"{rid}/{kind}: re-executed {what} null-ness differs")
                        return
                    if a is not None:
                        d = _sym_diff(a, b)
                        if d is not None and d > 0.001:
                            refusals.append(f"{rid}/{kind}: re-executed {what} differs")
                for pop in ("border_excluded", "border_included"):
                    for field in ("mean", "median", "sd"):
                        _num_eq(s1["ecd"][pop][field], s2["ecd"][pop][field],
                                f"ECD {pop}.{field}")
                    if s1["ecd"][pop]["N"] != s2["ecd"][pop]["N"]:
                        refusals.append(f"{rid}/{kind}: re-executed ECD {pop}.N differs")
                    if s1["ecd"][pop]["status"] != s2["ecd"][pop]["status"]:
                        refusals.append(f"{rid}/{kind}: re-executed ECD {pop}.status differs")
                _num_eq(s1["lbar"]["lbar_nm"], s2["lbar"]["lbar_nm"], "Lbar")
                if s1["lbar"]["segment_total"] != s2["lbar"]["segment_total"]:
                    refusals.append(f"{rid}/{kind}: re-executed segment_total differs")
                if s1["n_all"] != s2["n_all"]:
                    refusals.append(f"{rid}/{kind}: re-executed n_all differs")
                if s1["groove_area_fraction"] != s2["groove_area_fraction"]:
                    refusals.append(f"{rid}/{kind}: re-executed groove_area_fraction differs")
            # matched-pair capture for the 4.4 effect decomposition
            if row["statistic"] == "mean_ecd" and "primary" in row_res:
                pop = row["population"]
                rp = row_res["primary"]
                p_ecd = {g["grain_label"]: g["ecd_nm"] for g in rp["grains"]}
                for kind in ("sensitivity_0.7", "sensitivity_1.4"):
                    if kind not in row_res:
                        continue
                    rv = row_res[kind]
                    v_ecd = {g["grain_label"]: g["ecd_nm"] for g in rv["grains"]}
                    pairs = gc.matched_label_pairs(
                        rp["labels"], rv["labels"],
                        rp["population_ids"][pop], rv["population_ids"][pop])
                    pair_store[(rid, kind)] = [
                        (p_ecd[a], v_ecd[b]) for a, b, _iou in pairs
                        if a in p_ecd and b in v_ecd]

    # diagnostic re-execution: the A2 population caps rest on the 4.1
    # diagnostic, so it is re-derived here like every other run the
    # verdict depends on (spec 2.9). The paper-distribution cross-check
    # is a registration record, not an executable artifact.
    diag_reexecuted = None
    if not refusals:
        diag_path = os.path.join(pkg, "diagnostics.json")
        if not os.path.isfile(diag_path):
            refusals.append("diagnostics.json missing at finalize")
        else:
            recorded = _load_json(diag_path)
            if recorded.get("core_set_hash") != core_set_hash(core_file_set()) or \
                    recorded.get("diagnostic_config_hash") != config_set_hashes()["diagnostic"]:
                refusals.append("recorded diagnostics core/config binding mismatch")
            rec_labels = recorded.get("row_labels")
            if not isinstance(rec_labels, dict):
                refusals.append("recorded diagnostics lack row label bindings")
            else:
                try:
                    re_diag, re_labels = run_diagnostics(rows, pkg, _diagnostic_config())
                except gc.GrainError as ge:
                    refusals.append(f"diagnostic re-execution raised {ge.code}")
                    re_diag, re_labels = None, {}
                rec_diag = recorded.get("diagnostics", {})
                if re_diag is None:
                    # re-execution already refused above; skip comparisons
                    rec_diag = {}
                    rec_labels = {}
                for key, rv in rec_labels.items():
                    if re_labels.get(key) != rv:
                        refusals.append(f"diagnostic re-execution: labels differ for {key}")
                for key, cv in rec_diag.items():
                    rv = re_diag.get(key)
                    if rv is None:
                        refusals.append(f"diagnostic re-execution: condition {key} missing")
                        continue
                    if rv["retained_n"] != cv["retained_n"] or rv["cap"] != cv["cap"]:
                        refusals.append(f"diagnostic re-execution: {key} counts/cap differ")
                    for field in ("band_ratio", "subgate_area_ratio"):
                        d = _sym_diff(cv[field], rv[field])
                        if d is not None and d > 0.001:
                            refusals.append(f"diagnostic re-execution: {key}.{field} differs")
                if not refusals:
                    diag_reexecuted = re_diag

    # eligibility findings are verified BEFORE the refusals gate so
    # their refusals are enforced by it (spec 4.4, v58)
    _f_problems, _f_devs = findings_problems(
        os.path.dirname(os.path.abspath(args.results_manifest)),
        results, entries, judge_deviations)
    refusals += _f_problems
    judge_deviations.update(_f_devs)

    if refusals:
        record = {"verdict": None, "status": "DEVELOPMENT", "refusals": refusals}
        _write_json(record, args.out)
        print(json.dumps(record, ensure_ascii=False))
        return 1

    diag_doc = _load_json(os.path.join(pkg, "diagnostics.json")) \
        if os.path.isfile(os.path.join(pkg, "diagnostics.json")) else {}
    diagnostics = diag_reexecuted if diag_reexecuted is not None \
        else diag_doc.get("diagnostics", {})
    # the verdict is computed from the REPLAYED artifacts, never from
    # the submitted summaries (spec 2.9, v59): the submitted values are
    # the agreement screen, the replay is the authoritative input -- a
    # tolerance window must not let a threshold verdict rest on values
    # the frozen core did not itself produce here
    conditions_out, batch = judge_batch(rows, replay_summaries, diagnostics,
                                        deviations=judge_deviations)
    sens_report = _sensitivity_report(rows, replay_summaries, pair_store,
                                      set(judge_deviations))
    record = {"verdict": batch["verdict"], "status": "confirmatory",
              "conditions": conditions_out, "batch": batch,
              "sensitivity_report": sens_report,
              "registration_commit": reg_commit, "results_commit": results_commit,
              "core_set_hash": core_set_hash(core_file_set())}
    _write_json(record, args.out)
    print(json.dumps({"verdict": batch["verdict"], "status": "confirmatory"},
                     ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(prog="grain_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("analyze")
    p.add_argument("--image", required=True)
    p.add_argument("--calibration", required=True)
    p.add_argument("--roi", required=True)
    p.add_argument("--config")
    p.add_argument("--out", required=True)
    p.add_argument("--secondary", action="store_true")
    p.add_argument("--nm-per-px-override", type=float,
                   help="explicit scale override (spec 4.4 injection path); "
                        "takes precedence over the sidecar and is recorded")

    p = sub.add_parser("fixture")
    p.add_argument("--config")
    p.add_argument("--out", required=True)
    p.add_argument("--write-baseline", action="store_true",
                   help="create FIXTURE_BASELINE.json if absent (a deliberate "
                        "baseline-update act, never a gating side effect)")

    p = sub.add_parser("diagnose")
    p.add_argument("--registration", required=True)
    p.add_argument("--config")
    p.add_argument("--out")

    p = sub.add_parser("batch")
    p.add_argument("--registration", required=True)
    p.add_argument("--config",
                   help="accepted for the spec CLI surface; batch runs only "
                        "the frozen standard config set, so a supplied config "
                        "must hash-match the frozen primary config")
    p.add_argument("--registration-token")
    p.add_argument("--registration-attestation")
    p.add_argument("--attempts-log")
    p.add_argument("--out", required=True)

    p = sub.add_parser("finalize")
    p.add_argument("--registration", required=True)
    p.add_argument("--results-manifest", required=True)
    p.add_argument("--registration-token", required=True)
    p.add_argument("--results-token", required=True)
    p.add_argument("--registration-attestation")
    p.add_argument("--results-attestation")
    p.add_argument("--attempts-log")
    p.add_argument("--results-commit")
    p.add_argument("--out", required=True)

    p = sub.add_parser("findings")
    p.add_argument("--results", required=True)
    p.add_argument("--paper", required=True)
    p.add_argument("--condition", required=True)
    p.add_argument("--criterion", required=True,
                   choices=["grooves_continuous", "full_coverage"])
    p.add_argument("--note", default="")
    p = sub.add_parser("attempts")
    p.add_argument("--log", required=True)
    p.add_argument("--preliminary")
    p.add_argument("--reason")
    p.add_argument("--init", action="store_true")
    p.add_argument("--previous", default="")
    p.add_argument("--previous-results", default="")
    p.add_argument("--from-log", default="")

    p = sub.add_parser("env-manifest")
    p.add_argument("--out", required=True)

    if argv is None:
        argv = sys.argv[1:]
    # spec CLI surface: `batch finalize ...` is the finalize command
    if list(argv[:2]) == ["batch", "finalize"]:
        argv = ["finalize"] + list(argv[2:])
    args = ap.parse_args(argv)
    try:
        if args.cmd == "analyze":
            cfg = _load_json(args.config) if args.config else gc.default_config()
            if args.nm_per_px_override is not None:
                code, _s, _r = _run_analyze_with_scale(
                    args.image, args.calibration, args.roi, cfg,
                    args.nm_per_px_override, args.out,
                    primary=not args.secondary)
                return code
            code, _s, _r = run_analyze(args.image, args.calibration, args.roi, cfg,
                                       args.out, primary=not args.secondary)
            return code
        if args.cmd == "fixture":
            return cmd_fixture(args)
        if args.cmd == "diagnose":
            return cmd_diagnose(args)
        if args.cmd == "batch":
            return cmd_batch(args)
        if args.cmd == "finalize":
            return cmd_finalize(args)
        if args.cmd == "findings":
            return cmd_findings(args)
        if args.cmd == "attempts":
            if args.init:
                if args.from_log:
                    # a new lineage CONTINUES the previous lineage's
                    # log content (spec 4.2, v59): the abandonment
                    # accounting is global over the file, so a diagnosed
                    # preliminary from an earlier lineage cannot be
                    # buried by starting a new one
                    if os.path.isfile(args.log) and os.path.getsize(args.log) > 0:
                        print(json.dumps({"error": "--from-log needs a "
                                                   "fresh (empty) target log"},
                                         ensure_ascii=False))
                        return 1
                    if not os.path.isfile(args.from_log):
                        print(json.dumps({"error": "previous lineage log "
                                                   "not found"},
                                         ensure_ascii=False))
                        return 1
                    with open(args.from_log, "rb") as _src, \
                            open(args.log, "wb") as _dst:
                        _dst.write(_src.read())
                append_attempt(args.log, {"kind": "lineage",
                                          "previous_batch": args.previous,
                                          "previous_results_commit":
                                              getattr(args,
                                                      "previous_results",
                                                      "") or ""})
            elif args.preliminary and args.reason is not None:
                append_attempt(args.log, {"kind": "abandon",
                                          "preliminary_commit": args.preliminary,
                                          "reason": args.reason})
            else:
                print(json.dumps({"error": "attempts needs --init, or "
                                           "--preliminary and --reason"},
                                 ensure_ascii=False))
                return 1
            print(json.dumps({"attempts": "appended"}, ensure_ascii=False))
            return 0
        if args.cmd == "env-manifest":
            _write_json(installed_file_manifest(), args.out)
            print(json.dumps({"env-manifest": args.out}, ensure_ascii=False))
            return 0
    except gc.GrainError as e:
        print(json.dumps({"error": e.code, "message": e.message}, ensure_ascii=False))
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
