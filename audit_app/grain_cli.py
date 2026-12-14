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
import shutil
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
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except OSError as e:
        raise gc.GrainError("bad_json", f"cannot read {path}: {e}")
    except ValueError as e:
        raise gc.GrainError("bad_json", f"unparseable JSON in {path}: {e}")


def _image_sha256(path):
    """Hash an analyze input image; an unreadable image is the
    coded image_load_failed error, not a raw OSError (r107)."""
    try:
        return gc.file_sha256(path)
    except OSError as e:
        raise gc.GrainError(
            "image_load_failed", f"cannot read image {path}: {e}")


def _safe_sha256(path):
    """file_sha256 that returns None instead of raising OSError:
    an unreadable artifact is a refusal, never a crash (r104)."""
    try:
        return gc.file_sha256(path)
    except OSError:
        return None


def _stage_json(obj, path):
    """Write obj to a temporary sibling of path and return the temp
    path; the caller replaces it (os.replace) when ready. A failure
    here leaves nothing at the destination."""
    tmp = f"{path}.tmp-{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write("\n")
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return tmp


def _write_json(obj, path):
    # atomic publication (r113): stage a temporary sibling, close it
    # successfully, then replace -- a failure during the write leaves
    # no partial file at the destination, so a JSON artifact's
    # presence certifies a complete write
    tmp = _stage_json(obj, path)
    try:
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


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
    import sys
    import sysconfig
    return {"python": _pf.python_version(), "implementation": _pf.python_implementation(),
            "platform_tag": sysconfig.get_platform(), "hostname": socket.gethostname(),
            "soabi": sysconfig.get_config_var("SOABI"),
            "abiflags": getattr(sys, "abiflags", "")}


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
        if not dist.files:
            # no payload inventory exists for this distribution: the
            # lock records that fact (files=None) instead of an empty
            # dict a later verification would accept as a checked
            # payload (spec 4.4, r74)
            manifest[name] = {"version": dist.version, "files": None}
            continue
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
                except Exception as e:
                    # an environment lock that silently omits a file
                    # it could not inspect would later "match" an
                    # equally partial lock -- fail closed instead
                    raise gc.GrainError(
                        "bad_config",
                        f"environment manifest cannot inspect {name} "
                        f"payload file {f}: {e}")
        manifest[name] = {"version": dist.version, "files": files}
    return manifest


def verify_installed_manifest(committed, current=None):
    if current is None:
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
        if cur["files"] is None or rec["files"] is None:
            problems.append(f"payload inventory unavailable: {name} "
                            f"(spec 4.4: an uninventoried distribution "
                            f"is not a verified payload)")
            continue
        if cur["files"] != rec["files"]:
            problems.append(f"installed files differ: {name}")
    return problems


def package_set(manifest):
    return {name: rec["version"] for name, rec in sorted(manifest.items())}


# ------------------------------------------------------------- git + tokens

def _repo_rel(path, repo):
    """Repo-relative path for git operations. Both sides go through
    realpath: git reports resolved paths (e.g. /private/var/... on
    macOS for a /var/... input), while caller paths keep their
    unresolved spelling -- a relpath across that seam produces ../..
    escapes and every git show lookup fails. Canonicalizing here is
    what makes the git-bound checks platform-portable."""
    return os.path.relpath(os.path.realpath(path),
                           os.path.realpath(repo)).replace(os.sep, "/")


def _git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise gc.GrainError("git_failed", f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def git_commit_reachable_from_remote(repo, commit, remote_url=None):
    """Spec 4.2 reachability, bound to the DECLARED remote: the commit
    must be contained in the tracking refs of the remote whose URL is
    the declared one, after a fetch from that remote that SUCCEEDED.
    A failed fetch proves nothing (stale tracking refs are not
    evidence of current reachability), and containment under some
    other remote's refs says nothing about the declared endpoint."""
    names = _git(repo, "remote", check=False).stdout.split()
    target = None
    for name in names:
        url = _git(repo, "remote", "get-url", name, check=False).stdout.strip()
        if remote_url is None or url == remote_url:
            target = name
            if remote_url is not None:
                break
    if target is None:
        return False
    # --prune: a branch deleted on the remote must stop counting as
    # reachability evidence -- without it the stale tracking ref
    # would authenticate a commit the remote no longer holds
    if _git(repo, "fetch", "--quiet", "--prune", target,
            check=False).returncode != 0:
        return False
    r = _git(repo, "branch", "-r", "--contains", commit, check=False)
    prefix = target + "/"
    return any(line.strip().startswith(prefix)
               for line in r.stdout.splitlines())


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
    raw_url = manifest.get("remote_url")
    if raw_url is not None and not isinstance(raw_url, str):
        return "manifest remote_url is malformed"
    url = (raw_url or "").strip()
    if not url:
        return "manifest does not declare remote_url (spec 4.2 remote policy)"
    url_host = None
    if "://" in url:
        scheme = url.split("://", 1)[0].lower()
        if scheme not in ("ssh", "https", "git"):
            return (f"remote_url scheme {scheme!r} is not in the "
                    f"registered set (scp form, ssh://, https://, "
                    f"git://; spec 4.2)")
        rest = url.split("://", 1)[1]
        authority = rest.split("/", 1)[0].rsplit("@", 1)[-1]
        if authority.startswith("["):
            # IPv6 literal: the host is the bracketed part -- a naive
            # colon split would read "[" and skip every locality
            # check (r75)
            _end = authority.find("]")
            url_host = authority[1:_end] if _end > 0 else ""
        else:
            url_host = authority.split(":", 1)[0]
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
        _dest = url_host
        _port = None
        _ui = (url.split("://", 1)[1] if "://" in url else url)
        if "@" in _ui:
            _user = _ui.split("@", 1)[0].split(":", 1)[0]
            if _user:
                _dest = f"{_user}@{url_host}"
        if "://" in url:
            _hp = _ui.rsplit("@", 1)[-1].split("/", 1)[0]
            if _hp.startswith("[") and "]:" in _hp:
                _ptxt = _hp.rsplit("]:", 1)[1]
                if _ptxt.isdigit():
                    _port = int(_ptxt)
            elif not _hp.startswith("[") and _hp.count(":") == 1:
                _ptxt = _hp.split(":", 1)[1]
                if _ptxt.isdigit():
                    _port = int(_ptxt)
        effective = _ssh_effective_host(_dest, _port)
        if effective and effective != url_host and _host_is_local(effective):
            return ("remote host resolves through ssh config to this "
                    "machine (spec 4.2)")
        if _ssh_proxy_present(_dest, _port):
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


def _ssh_effective_host(host, port=None):
    """Resolve a host through the local ssh client configuration
    (ssh -G): a Host alias can redirect an innocuous name to this
    machine although neither DNS nor /etc/hosts shows it (spec 4.2,
    v58). The destination is evaluated exactly as the git transport
    builds it -- user and explicit port included (r87). Returns
    None when ssh cannot answer."""
    _cmd = ["ssh", "-G"] + (["-p", str(port)] if port else []) + [host]
    try:
        r = subprocess.run(_cmd, capture_output=True,
                           text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    for line in (r.stdout or "").splitlines():
        if line.startswith("hostname "):
            return line.split(None, 1)[1].strip()
    return None


def _ssh_proxy_present(host, port=None):
    """ssh -G also reports ProxyCommand/ProxyJump routing: a proxied
    endpoint cannot be verified as a different host from the config
    alone, so proxied ssh remotes are refused (spec 4.2, v59)."""
    _cmd = ["ssh", "-G"] + (["-p", str(port)] if port else []) + [host]
    try:
        r = subprocess.run(_cmd, capture_output=True,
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


def _binds_locally(addr):
    """True when a UDP socket can bind to the concrete address, which
    succeeds only for addresses of this machine's own interfaces --
    a complete stdlib oracle for interface membership, unlike the
    hostname's resolution set, which can miss interfaces (r70)."""
    import socket as _s
    if addr in ("0.0.0.0", "::"):
        return False
    try:
        fam = _s.AF_INET6 if ":" in addr else _s.AF_INET
        sk = _s.socket(fam, _s.SOCK_DGRAM)
    except OSError:
        return False
    try:
        sk.bind((addr, 0))
        return True
    except OSError:
        return False
    finally:
        sk.close()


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
    literal_ip = None
    try:
        literal_ip = ipaddress.ip_address(h)
    except ValueError:
        pass
    if literal_ip is not None and literal_ip.is_loopback:
        return True
    if h == socket.gethostname().lower():
        return True
    local_ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            local_ips.add(info[4][0])
    except OSError:
        pass
    if literal_ip is not None:
        # a non-loopback literal can still be THIS machine: one of
        # its own interface addresses is local by the spec's semantic
        # definition -- the loopback shortcut must not bypass the
        # interface comparison (r69)
        return h in local_ips or _binds_locally(h)
    if h in local_ips:
        return True
    try:
        resolved = {info[4][0] for info in socket.getaddrinfo(h, None)}
    except OSError:
        resolved = set()
    for addr in resolved:
        try:
            if ipaddress.ip_address(addr).is_loopback or addr in local_ips \
                    or _binds_locally(addr):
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
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
    except (OSError, UnicodeDecodeError) as e:
        raise gc.GrainError("bad_json", f"cannot read attempts log {path}: {e}")
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except ValueError as e:
            raise gc.GrainError("bad_json", f"unparseable attempts log line: {e}")
        if not isinstance(entry, dict):
            raise gc.GrainError(
                "bad_json",
                f"attempts log entry is not a JSON object: {line[:60]!r}")
        entries.append(entry)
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
    if _safe_sha256(log_path) != declared:
        return "attempts log hash differs from the closing manifest binding"
    try:
        entries = read_attempts(log_path)
    except gc.GrainError as e:
        return f"attempts log unreadable: {e.message}"
    for _e in entries:
        for _k in ("preliminary_commit", "previous_batch",
                   "previous_results_commit", "diagnostics_sha256"):
            _v = _e.get(_k)
            if _v is not None and not isinstance(_v, str):
                return (f"attempts log entry has a non-string "
                        f"{_k} (spec 4.2 record hygiene)")
        if _e.get("kind") in ("diagnostic", "abandon"):
            _pc = _e.get("preliminary_commit")
            if not (isinstance(_pc, str) and _pc):
                return (f"attempts log {_e.get('kind')} entry does "
                        f"not name its preliminary_commit (spec "
                        f"4.2 record hygiene)")
    # the log opens with its lineage head (spec 4.2, v82): a genesis
    # entry (both predecessor fields empty) or a continuation entry
    # (both set). A log that starts with anything else -- in
    # particular a fresh log containing only the current diagnostic
    # -- does not declare its lineage and is not accepted; replacing
    # the whole log remains the operator-collusion residual of
    # section 7, but an undeclared log is invalid on its face (r79)
    if not entries or entries[0].get("kind") != "lineage" or (
            "previous_batch" not in entries[0]
            or "previous_results_commit" not in entries[0]) or (
            not entries[0].get("previous_batch")
            and entries[0].get("previous_results_commit")):
        return ("attempts log does not open with a valid lineage "
                "head entry (spec 4.2)")
    prelim = manifest.get("preliminary_commit")
    diag_path = os.path.join(pkg, "diagnostics.json")
    diag_hash = _safe_sha256(diag_path) if os.path.isfile(diag_path) else None
    diag_entries = [e for e in entries
                    if e.get("kind") == "diagnostic"
                    and e.get("preliminary_commit") == prelim]
    if not diag_hash or not diag_entries or \
            diag_entries[-1].get("diagnostics_sha256") != diag_hash:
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
                                # the predecessor package may live at
                                # a different path than the current one
                                # (r80): locate its manifest by content
                                # -- exactly one distinct (preliminary,
                                # attempts hash) pair among the commit's
                                # manifest.json files binds the chain;
                                # zero or several stay unbound (refused)
                                _pairs = set()
                                _lt = subprocess.run(
                                    ["git", "-C", repo, "ls-tree", "-r",
                                     "--name-only", reg],
                                    capture_output=True)
                                if _lt.returncode == 0:
                                    for _cand in _lt.stdout.decode(
                                            "utf-8", "replace").splitlines():
                                        if not (_cand == "manifest.json"
                                                or _cand.endswith(
                                                    "/manifest.json")):
                                            continue
                                        r2 = subprocess.run(
                                            ["git", "-C", repo, "show",
                                             f"{reg}:{_cand}"],
                                            capture_output=True)
                                        if r2.returncode != 0:
                                            continue
                                        try:
                                            mdoc = json.loads(
                                                r2.stdout.decode("utf-8"))
                                        except (ValueError,
                                                UnicodeDecodeError):
                                            continue
                                        if isinstance(mdoc, dict):
                                            pc = mdoc.get(
                                                "preliminary_commit")
                                            hh = mdoc.get(
                                                "attempts_log_sha256")
                                            if isinstance(pc, str) and pc \
                                                    and isinstance(hh, str) \
                                                    and hh:
                                                _pairs.add((pc, hh))
                                if len(_pairs) == 1:
                                    info["prelim"], info["hash"] = \
                                        next(iter(_pairs))
                                elif len(_pairs) > 1:
                                    # historical packages preserved in
                                    # the same tree make the pair set
                                    # non-unique (r81): bind through
                                    # the chain instead -- a candidate
                                    # is confirmed when the log bytes
                                    # its manifest bound sit at the
                                    # terminal commit AND the current
                                    # log begins with them; the
                                    # predecessor is the confirmed
                                    # candidate whose log is not a
                                    # proper prefix of another
                                    # confirmed candidate's log
                                    try:
                                        with open(log_path, "rb") as _lf:
                                            _disk = _lf.read()
                                    except OSError:
                                        _disk = b""
                                    _blobs = {}
                                    _lt2 = subprocess.run(
                                        ["git", "-C", repo, "ls-tree",
                                         "-r", "--name-only", pb],
                                        capture_output=True)
                                    if _lt2.returncode == 0:
                                        for _cand in _lt2.stdout.decode(
                                                "utf-8", "replace"
                                                ).splitlines():
                                            if not _cand.endswith(".jsonl"):
                                                continue
                                            _rr = subprocess.run(
                                                ["git", "-C", repo, "show",
                                                 f"{pb}:{_cand}"],
                                                capture_output=True)
                                            if _rr.returncode == 0:
                                                _blobs[hashlib.sha256(
                                                    _rr.stdout).hexdigest()
                                                    ] = _rr.stdout
                                    _conf = {}
                                    for _pc, _hh in _pairs:
                                        _b = _blobs.get(_hh)
                                        if _b is not None and _disk.startswith(
                                                _b):
                                            _conf[(_pc, _hh)] = _b
                                    _max = [(pc, hh) for (pc, hh), b
                                            in _conf.items()
                                            if not any(
                                                b is not b2
                                                and b2.startswith(b)
                                                and len(b2) > len(b)
                                                for b2 in _conf.values())]
                                    if len(_max) == 1:
                                        info["prelim"], info["hash"] = \
                                            _max[0]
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
                # each lineage keeps its OWN log file (spec 4.2),
                # so the predecessor's log is found by content: the
                # .jsonl file at the terminal commit whose bytes hash
                # to the value its registration manifest bound (r80)
                _pred = None
                _lt = subprocess.run(
                    ["git", "-C", repo, "ls-tree", "-r", "--name-only", pb],
                    capture_output=True)
                if _lt.returncode == 0:
                    for _cand in _lt.stdout.decode(
                            "utf-8", "replace").splitlines():
                        if not _cand.endswith(".jsonl"):
                            continue
                        r = subprocess.run(
                            ["git", "-C", repo, "show", f"{pb}:{_cand}"],
                            capture_output=True)
                        if r.returncode == 0 and hashlib.sha256(
                                r.stdout).hexdigest() == info["hash"]:
                            _pred = r.stdout
                            break
                if _pred is None:
                    return ("lineage inheritance is not established: no "
                            "attempts log at the predecessor terminal "
                            "commit matches the hash bound by its "
                            "registration manifest")
                if not disk_bytes.startswith(_pred):
                    return ("the attempts log does not begin with the "
                            "complete log bound by the predecessor "
                            "registration manifest (truncated inheritance)")

    if repo:
        for c in seen | prev_batches:
            if c and not git_commit_reachable_from_remote(repo, c, manifest.get("remote_url")):
                return ("attempts log references a preliminary commit that is "
                        "not remote-reachable")
    return None


def _trend_pair_evaluable(rs):
    """Spec 4.1 closure: one pair in the series, same statistic,
    whose reported values differ by more than the larger of their
    mechanical precisions (derive_precision returns (value, path)
    -- the unpacking is part of the contract, r89)."""
    for _i in range(len(rs)):
        for _j in range(_i + 1, len(rs)):
            _a, _b = rs[_i], rs[_j]
            if _a.get("statistic") != _b.get("statistic"):
                continue
            try:
                _va = float(_a["reported_value"])
                _vb = float(_b["reported_value"])
                _pa = derive_precision(_a["reported_verbatim"],
                                       _a["reported_unit"])[0]
                _pb = derive_precision(_b["reported_verbatim"],
                                       _b["reported_unit"])[0]
            except (TypeError, ValueError, KeyError, gc.GrainError):
                continue
            if abs(_va - _vb) > max(_pa, _pb):
                return True
    return False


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
    if not isinstance(att, dict):
        return "attestation is not a JSON object", None
    for k, v in expected.items():
        if att.get(k) != v:
            return f"attestation field {k} does not match the verified value", None
    try:
        ok, info = verify_rfc3161_token_for_file(
            token_path, att_path, cert_path)
    except gc.GrainError as e:
        return f"timestamp verification unavailable: {e.message}", None
    if not ok:
        return "timestamp token invalid for the attestation", None
    return None, info


def expansion_protocol_problem(manifest, pkg_dir, repo=None, prelim_commit=None):
    """Spec 4.1: pool-expansion parameters are frozen by including the
    protocol document's bytes in the protocol freeze commit — a strict
    ancestor of the preliminary registration commit, named in the
    manifest (there is no fallback). Returns a problem string or None
    (also None when no expansion was declared)."""
    proto = manifest.get("expansion_protocol")
    if proto is not None and not isinstance(proto, dict):
        return "expansion protocol declaration is malformed"
    if not proto:
        # absence of a declaration is not an exemption (spec 4.1): a
        # register containing expansion-sourced candidates requires
        # the frozen protocol -- the connection is checkable from
        # the register's own source column (r72)
        _reg = os.path.join(pkg_dir, "candidate_register.csv")
        if os.path.isfile(_reg):
            try:
                with open(_reg, newline="", encoding="utf-8-sig") as f:
                    _rows = list(csv.DictReader(f))
            except Exception:
                _rows = []
            if any((r.get("source") or "").strip() == "expansion"
                   for r in _rows):
                return ("candidate register contains expansion-sourced "
                        "candidates but the manifest declares no "
                        "expansion protocol (spec 4.1)")
        return None
    rel = proto.get("file", "")
    if not isinstance(rel, str):
        return "expansion protocol declaration is malformed"
    path = os.path.join(pkg_dir, rel)
    if not rel or not os.path.isfile(path):
        return "declared expansion protocol file missing from the package"
    if _safe_sha256(path) != proto.get("sha256"):
        return "expansion protocol file hash mismatch"
    if repo and prelim_commit:
        # the freeze commit must be NAMED and must be a STRICT ancestor
        # of the preliminary commit (spec 4.1, v59): falling back to the
        # preliminary commit itself, or accepting equality, would let
        # the protocol be "frozen" at or after the registration it is
        # supposed to precede -- the timeline would not exist
        freeze_commit = proto.get("commit")
        if not freeze_commit:
            return "expansion protocol does not name its freeze commit"
        pkg_rel = _repo_rel(pkg_dir, repo)
        git_rel = rel if pkg_rel in ("", ".") else f"{pkg_rel}/{rel}"
        r = subprocess.run(["git", "-C", repo, "show", f"{freeze_commit}:{git_rel}"],
                           capture_output=True)
        if r.returncode != 0 or hashlib.sha256(r.stdout).hexdigest() != proto.get("sha256"):
            return "expansion protocol was not frozen in its freeze commit"
        if freeze_commit == prelim_commit:
            return ("protocol freeze commit must be a strict ancestor of "
                    "the preliminary registration commit, not the commit itself")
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
    silently dropped after diagnostic results are known. The register
    is MANDATORY for a confirmatory batch (spec 4.2: a batch whose
    preliminary commit holds no register cannot be confirmatory), so
    absence — on disk or in either commit — is a problem, not a pass.
    """
    rel = "candidate_register.csv"
    path = os.path.join(pkg_dir, rel)
    if not os.path.isfile(path):
        return ("candidate register missing from the registration "
                "package (spec 4.2: no register, no confirmatory batch)")
    # minimal content contract (spec 4.2): an existing-but-empty or
    # header-only register authenticates nothing -- every screened
    # candidate needs a row with an include/exclude decision and its
    # reason
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reg_rows = [dict(r) for r in csv.DictReader(f)]
    except Exception:
        return "candidate register is not readable CSV (spec 4.2)"
    if not reg_rows:
        return "candidate register has no candidate rows (spec 4.2)"
    for i, rr in enumerate(reg_rows):
        if not (rr.get("candidate") or "").strip():
            return f"candidate register row {i + 2}: empty candidate"
        if (rr.get("status") or "").strip() not in (
                "include", "exclude"):
            return (f"candidate register row {i + 2}: status must be "
                    f"include or exclude (spec 4.2)")
        if not (rr.get("reason") or "").strip():
            return f"candidate register row {i + 2}: empty reason"
        if (rr.get("source") or "").strip() not in ("pool", "expansion"):
            return (f"candidate register row {i + 2}: source must be "
                    f"pool or expansion (spec 4.1)")
    disk_hash = _safe_sha256(path)
    if disk_hash is None:
        return "candidate register is unreadable (spec 4.2)"
    pkg_rel = _repo_rel(pkg_dir, repo)
    git_rel = rel if pkg_rel in ("", ".") else f"{pkg_rel}/{rel}"
    for label, commit in (("preliminary", preliminary_commit),
                          ("closing", closing_commit)):
        if not commit:
            continue
        r = subprocess.run(["git", "-C", repo, "show", f"{commit}:{git_rel}"],
                           capture_output=True)
        if r.returncode != 0:
            return (f"candidate register missing from the {label} "
                    f"registration commit (spec 4.2 freeze)")
        if hashlib.sha256(r.stdout).hexdigest() != disk_hash:
            return (f"candidate register differs from the {label} "
                    f"registration commit (spec 4.2 freeze)")
    return None



def attempts_log_committed_problem(log_path, repo, closing_commit):
    """Spec 4.2 (r67): the finalized attempts log is the file as
    committed in the closing commit -- its bytes IN that commit must
    equal the disk bytes (whose hash the closing manifest declares).
    Appending locally and leaving the append uncommitted does not
    finalize anything."""
    if not closing_commit:
        return "no closing registration commit for the attempts log check"
    if not os.path.isfile(log_path):
        return "attempts log missing on disk"
    raw = _git_show_bytes(repo, closing_commit, _repo_rel(log_path, repo))
    if raw is None:
        return ("attempts log is not present in the closing "
                "registration commit (spec 4.2)")
    try:
        cur = open(log_path, "rb").read()
    except OSError:
        return "attempts log missing on disk"
    if raw != cur:
        return ("attempts log bytes differ from the closing "
                "registration commit (spec 4.2)")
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
    rel = _repo_rel(log_path, r.stdout.strip())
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
    if not isinstance(tsa, dict):
        return "manifest tsa entry is malformed"
    fp = tsa.get("fingerprint")
    if not fp:
        return "manifest tsa entry has no pinned certificate fingerprint"
    if not isinstance(tsa.get("cert_file", ""), str):
        return "manifest tsa cert_file is malformed"
    cert_path = os.path.join(pkg_dir, tsa.get("cert_file", ""))
    if not os.path.isfile(cert_path):
        return "pinned TSA certificate file missing from the package"
    if _cert_fingerprint(cert_path) != fp:
        return "TSA certificate fingerprint mismatch"
    return None


def _cert_fingerprint(path):
    """SHA-256 of a certificate file's DER bytes (PEM armor is
    decoded; anything else is hashed as-is). None on failure."""
    try:
        raw = open(path, "rb").read()
    except OSError:
        return None
    if b"-----BEGIN CERTIFICATE-----" in raw:
        try:
            import base64 as _b64
            body = raw.split(b"-----BEGIN CERTIFICATE-----", 1)[1]
            body = body.split(b"-----END CERTIFICATE-----", 1)[0]
            raw = _b64.b64decode(body)
        except Exception:
            return None
    return hashlib.sha256(raw).hexdigest()


def _extract_tstoken(resp_path):
    """The raw bytes of the ContentInfo token inside a TimeStampResp
    file (SEQUENCE { PKIStatusInfo, ContentInfo }): a minimal DER
    walk returns the second element's complete TLV. None when the
    file is not shaped like a response. openssl ts -verify consumes
    the response; openssl cms consumes only the token, so the
    signer extraction must unwrap first (r94)."""
    try:
        data = open(resp_path, "rb").read()
    except OSError:
        return None

    def _tlv(buf, off):
        if off + 2 > len(buf) or buf[off] != 0x30:
            return None
        lb = buf[off + 1]
        if lb & 0x80:
            n = lb & 0x7F
            if n == 0 or n > 4 or off + 2 + n > len(buf):
                return None
            ln = int.from_bytes(buf[off + 2:off + 2 + n], "big")
            hdr = 2 + n
        else:
            ln, hdr = lb, 2
        if off + hdr + ln > len(buf):
            return None
        return hdr, ln

    outer = _tlv(data, 0)
    if outer is None:
        return None
    hdr, _ln = outer
    first = _tlv(data, hdr)
    if first is None:
        return None
    fh, fl = first
    tok_off = hdr + fh + fl
    tok = _tlv(data, tok_off)
    if tok is None:
        return None
    th, tl = tok
    return data[tok_off:tok_off + th + tl]


def _token_signer_fingerprint(token_path, tsa_cert_path):
    """The fingerprint of the token's actual signing certificate,
    but only when it is the pinned TSA certificate: openssl cms
    extracts the signer, whose DER hash must equal the pinned
    file's. Any failure returns None (the ordering shortcut then
    stays unavailable -- fail-closed)."""
    pinned = _cert_fingerprint(tsa_cert_path)
    if pinned is None:
        return None
    import tempfile as _tf
    token_bytes = _extract_tstoken(token_path)
    if token_bytes is None:
        return None
    try:
        with _tf.TemporaryDirectory() as td:
            tok_file = os.path.join(td, "token.der")
            with open(tok_file, "wb") as f:
                f.write(token_bytes)
            signer = os.path.join(td, "signer.pem")
            try:
                r = subprocess.run(
                    ["openssl", "cms", "-verify", "-inform", "DER",
                     "-in", tok_file, "-CAfile", tsa_cert_path,
                     "-purpose", "any",
                     "-out", os.devnull, "-signer", signer],
                    capture_output=True, text=True)
            except OSError:
                return None
            if r.returncode != 0 or not os.path.isfile(signer):
                return None
            fp = _cert_fingerprint(signer)
    except Exception:
        return None
    return fp if fp == pinned else None


def verify_rfc3161_token_for_file(token_path, data_path, tsa_cert_path):
    """openssl ts -verify: checks signature chain via the pinned CA cert
    and that the token's imprint matches sha256(data_path). Returns
    (ok, info) with info = {gen_time, accuracy_s (None when the token
    carries no accuracy), ordering (bool)} from the TST text dump."""
    if not (os.path.isfile(token_path) and os.path.isfile(tsa_cert_path)):
        return False, None
    if shutil.which("openssl") is None:
        raise gc.GrainError(
            "tool_unavailable",
            "openssl executable unavailable (verification tooling "
            "prerequisite, spec 6)")
    try:
        r = subprocess.run(
            ["openssl", "ts", "-verify", "-data", data_path, "-in",
             token_path, "-CAfile", tsa_cert_path],
            capture_output=True, text=True)
    except OSError:
        return False, None
    if r.returncode != 0 or "Verification: OK" not in (r.stdout + r.stderr):
        return False, None
    try:
        r2 = subprocess.run(["openssl", "ts", "-reply", "-in", token_path,
                             "-text"], capture_output=True, text=True)
    except OSError:
        return False, None
    info = {"gen_time": None, "accuracy_s": None, "ordering": False,
            "signer_fp": _token_signer_fingerprint(token_path,
                                                   tsa_cert_path)}
    for line in (r2.stdout or "").splitlines():
        ls = line.strip()
        if "Time stamp:" in ls:
            info["gen_time"] = ls.split("Time stamp:", 1)[1].strip()
        elif ls.startswith("Accuracy:"):
            # OpenSSL prints "Accuracy: unspecified" when the token
            # carries no accuracy: absence must stay None (unknown),
            # never 0.0 (a claim of perfect accuracy) -- an unknown
            # accuracy cannot establish token ordering (r68). The
            # values it does print are HEXADECIMAL ("0x01F4 millis"
            # is 500 ms, not 4): parse each component with base
            # detection (r69)
            total = 0.0
            found = False
            for unit, div in (("second", 1.0), ("milli", 1000.0),
                              ("micro", 1e6)):
                m = re.search(r"(0x[0-9a-fA-F]+|\d+)\s*" + unit, ls)
                if m:
                    total += int(m.group(1), 0) / div
                    found = True
            if found:
                info["accuracy_s"] = total
        elif ls.startswith("Ordering:"):
            info["ordering"] = ls.split(":", 1)[1].strip().lower() == "yes"
    # the signer pin binds acceptance itself, not only the ordering
    # shortcut (r95): a chain-valid token from a DIFFERENT signer
    # under the pinned CA is not the registered TSA's token. The
    # pinned file is a PEM bundle ordered signer-first, then chain;
    # its first certificate is the pin (spec 4.2)
    _pinned = _cert_fingerprint(tsa_cert_path)
    if not info["signer_fp"] or not _pinned \
            or info["signer_fp"] != _pinned:
        return False, None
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
    if info_r.get("ordering") and info_s.get("ordering") \
            and info_r.get("signer_fp") \
            and info_r.get("signer_fp") == info_s.get("signer_fp"):
        # RFC 3161 2.4.2's shortcut presumes one TSA: both tokens
        # must be signed by the pinned TSA certificate (v96)
        return t_r < t_s
    a_r = info_r.get("accuracy_s")
    a_s = info_s.get("accuracy_s")
    a_r = default_accuracy_s if a_r is None else a_r
    a_s = default_accuracy_s if a_s is None else a_s
    if a_r is None or a_s is None:
        return False
    try:
        a_r = float(a_r)
        a_s = float(a_s)
    except (TypeError, ValueError):
        return False
    # an accuracy outside its domain (negative, NaN, infinite) would
    # manufacture ordering out of a negative bound (r76); a result
    # not strictly after the registration also never orders,
    # whatever the accuracies say (spec 4.2)
    if not (math.isfinite(a_r) and math.isfinite(a_s)) \
            or a_r < 0 or a_s < 0:
        return False
    if not t_s > t_r:
        return False
    return (t_s - t_r).total_seconds() > a_r + a_s


# ------------------------------------------------------------- analyze path

_RUN_ARTIFACTS = ("summary.json", "labels.tif", "grains.csv",
                  "groove_mask.tif")


def _cf_real(p):
    """Realpath compared case-insensitively: on a case-insensitive
    filesystem (the default on macOS/Windows) two spellings of one
    file must compare equal, or cleanup deletes through the alias
    (r124). On a case-sensitive filesystem this can refuse a
    legitimate pair of case-distinct names -- fail-closed by
    design."""
    return os.path.realpath(p).casefold()


def _paths_overlap(a, b):
    ra, rb = _cf_real(a), _cf_real(b)
    sep = os.sep.casefold()
    return (ra == rb or ra.startswith(rb + sep)
            or rb.startswith(ra + sep))


_REGISTERED_INPUT_KEYS = ("image_path", "calibration_file",
                          "roi_file", "second_calibration_file")

_REGISTERED_SHA_KEYS = {
    "image_path": "image_sha256",
    "calibration_file": "calibration_sha256",
    "roi_file": "roi_sha256",
    "second_calibration_file": "second_calibration_sha256",
}


def _registered_inputs_under(rows, pkg, targets, extra_paths=()):
    """Registered input paths that a cleanup target would delete
    (a target equal to, containing, or inside an input path).
    Covers every registered file binding: row inputs including the
    second calibration, plus caller-supplied paths (the manifest's
    parent figures)."""
    hits = []
    paths = list(extra_paths)
    for row in rows:
        for key in _REGISTERED_INPUT_KEYS:
            rel = row.get(key)
            if isinstance(rel, str) and rel:
                paths.append(os.path.join(pkg, rel))
    for p in paths:
        if any(_paths_overlap(p, tg) for tg in targets):
            hits.append(p)
    return hits


def _row_inputs_changed(row, pkg_dir):
    """Registered row inputs whose current bytes no longer match
    the registered hash (spec 4.4: re-verified before every run)."""
    changed = []
    for key in _REGISTERED_INPUT_KEYS:
        rel = row.get(key)
        want = row.get(_REGISTERED_SHA_KEYS[key])
        if isinstance(rel, str) and rel and isinstance(want, str) and want:
            p = os.path.join(pkg_dir, rel)
            if not os.path.isfile(p) or gc.file_sha256(p) != want:
                changed.append(key)
    return changed


def _clear_run_artifacts(out_dir, inputs=()):
    """A new analyze attempt invalidates any previous run's
    artifacts in its output directory: a failed rerun must not
    leave a stale summary standing as its output (spec 2.9 exit
    contract, r111). An input that resolves to one of the artifact
    paths is refused before anything is deleted -- cleanup must
    never destroy its own input (r121)."""
    _art_paths = {_cf_real(os.path.join(out_dir, _art))
                  for _art in _RUN_ARTIFACTS}
    for _inp in inputs:
        if _inp and _cf_real(_inp) in _art_paths:
            raise gc.GrainError(
                "input_output_alias",
                f"input file {_inp} is an output artifact path in "
                f"{out_dir}; refusing to clear it")
    for _art in _RUN_ARTIFACTS:
        _ap = os.path.join(out_dir, _art)
        if os.path.isfile(_ap):
            try:
                os.remove(_ap)
            except OSError as _oe:
                raise gc.GrainError(
                    "output_cleanup_failed",
                    f"cannot clear previous run artifact {_art}: {_oe}")


def run_analyze(image_path, cal_path, roi_path, cfg, out_dir, primary=True):
    """Shared analyze implementation. Returns (exit_code, summary, result).

    Delegates to _run_analyze_with_scale with the sidecar's own scale so
    the standalone analyze path and the batch/finalize path are one
    implementation.
    """
    _clear_run_artifacts(out_dir,
                          inputs=(image_path, cal_path, roi_path))
    for pth in (image_path, cal_path, roi_path):
        if not os.path.isfile(pth):
            raise gc.GrainError("missing_input", f"input file not found: {pth}")
    image_sha = _image_sha256(image_path)
    try:
        with Image.open(image_path) as gray_head:
            W, H = gray_head.size
    except Exception as e:
        raise gc.GrainError(
            "image_load_failed",
            f"cannot read image header of {image_path}: {e}")
    cal_doc = _load_json(cal_path)
    nm_per_px, _u, _m, _b = gc.compute_calibration(cal_doc, image_sha, W, H)
    return _run_analyze_with_scale(image_path, cal_path, roi_path, cfg,
                                   nm_per_px, out_dir, primary=primary)


def run_analyze_dataset_default(image_path, dataset_cal_path, roi_path, cfg,
                                out_dir, primary=True):
    """Analyze with the dataset-default calibration (spec 2.2): the
    fallback that applies ONLY when the image has no sidecar. The
    summary records method "dataset_default" and the dataset file's
    hash, so the provenance shows which calibration governed the run.
    Batch never uses this path (registration pins per-row sidecars)."""
    _clear_run_artifacts(
        out_dir, inputs=(image_path, dataset_cal_path, roi_path))
    for pth in (image_path, dataset_cal_path, roi_path):
        if not os.path.isfile(pth):
            raise gc.GrainError("missing_input", f"input file not found: {pth}")
    for cand in (image_path + ".cal.json",
                 os.path.splitext(image_path)[0] + ".cal.json"):
        if os.path.isfile(cand):
            raise gc.GrainError(
                "bad_calibration",
                f"dataset-default fallback unavailable: a per-image "
                f"sidecar exists at {cand} (spec 2.2 -- the fallback "
                f"applies only when no sidecar exists, so an existing "
                f"broken sidecar surfaces instead of being bypassed)")
    cal_doc = _load_json(dataset_cal_path)
    nm_per_px, u, _m, bar_px = gc.compute_dataset_calibration(cal_doc)
    return _run_analyze_with_scale(
        image_path, dataset_cal_path, roi_path, cfg, nm_per_px, out_dir,
        primary=primary, cal_values=(u, "dataset_default", bar_px))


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

    # suites run FIRST (spec 6: the decision-table tests are a
    # prerequisite of G1) and their outcomes are part of this
    # report; the fixture analyses follow for evidence
    # completeness, and no PASS is issued unless both passed
    suites = {}
    for name, script in (("units", "test_grain_units.py"),
                         ("judge", "test_grain_judge.py")):
        r = subprocess.run([sys.executable,
                            os.path.join(REPO_ROOT, "tests", script)],
                           capture_output=True, text=True,
                           cwd=REPO_ROOT,
                           env={**os.environ,
                                "GRAIN_FIXTURE_SUITE_NESTED": "1"})
        suites[name] = {"exit_code": r.returncode,
                        "passed": r.returncode == 0,
                        "skips": sum(1 for _ln in
                                     (r.stdout or "").splitlines()
                                     if _ln.startswith("SKIP ")),
                        # the suites are part of the frozen evaluation
                        # identity (spec 2.6/6): their source bytes are
                        # recorded so a weakened expectation cannot
                        # inherit an earlier PASS (r71)
                        "sha256": gc.file_sha256(
                            os.path.join(REPO_ROOT, "tests", script))}
    suites_pass = all(s["passed"] for s in suites.values())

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

    baseline_path = getattr(args, "baseline_path", None) or BASELINE_PATH
    suite_src = {name: gc.file_sha256(os.path.join(REPO_ROOT, "tests", script))
                 for name, script in (("units", "test_grain_units.py"),
                                      ("judge", "test_grain_judge.py"))}
    gen_src = core_file_set()
    # Fixture baselines are PER-PLATFORM (spec 2.6, v68): the image
    # synthesis passes through floating-point blur, whose last-bit
    # results differ across CPU architectures, so PNG bytes are not
    # portable even though the GT labels, boundary masks and
    # condition metadata are (integer-exact). The baseline document
    # therefore keys artifact sets by platform tag; creating an entry
    # is an explicit act per platform, never a side effect of a run.
    tag = runtime_record()["platform_tag"]
    entry = {"artifacts": artifacts, "generator_sources": gen_src,
             "conditions": conditions_meta, "suite_sources": suite_src}
    cfg_hash = gc.config_hash(cfg)

    def _invalid(reason):
        report = {"verdict": "INVALID", "reason": reason}
        _write_json(report, os.path.join(out_dir, "g1_report.json"))
        print(json.dumps(report, ensure_ascii=True))
        return 1

    if getattr(args, "write_baseline", False):
        # --write-baseline is a recording act, never a gate (spec
        # 2.6): EVERY invocation (re)writes this platform's entry from
        # the current tree and ends BASELINE_WRITTEN -- including
        # when an identical or differing entry already exists (r72)
        if os.path.isfile(baseline_path):
            try:
                doc = _load_json(baseline_path)
            except gc.GrainError:
                return _invalid("FIXTURE_BASELINE.json exists but is "
                                "not parseable JSON; repair or remove "
                                "it deliberately (spec 2.6)")
            if not isinstance(doc, dict) or not isinstance(
                    doc.get("platforms"), dict):
                doc = {"schema": 2, "platforms": {}}
        else:
            doc = {"schema": 2, "platforms": {}}
        doc.setdefault("platforms", {})[tag] = entry
        doc["config_hash"] = cfg_hash
        os.makedirs(os.path.dirname(baseline_path), exist_ok=True)
        _write_json(doc, baseline_path)
        print(f"FIXTURE_BASELINE entry for {tag} written at {baseline_path}",
              file=sys.stderr)
        report = {"verdict": "BASELINE_WRITTEN",
                  "reason": "baseline entry written; commit it, then "
                            "re-run without --write-baseline to gate"}
        _write_json(report, os.path.join(out_dir, "g1_report.json"))
        print(json.dumps(report, ensure_ascii=True))
        return 0
    if not os.path.isfile(baseline_path):
        return _invalid("FIXTURE_BASELINE.json is absent; create it deliberately "
                        "with --write-baseline and commit it before gating")
    try:
        doc = _load_json(baseline_path)
    except gc.GrainError:
        return _invalid("FIXTURE_BASELINE.json is not parseable JSON "
                        "(spec 2.6: an INVALID gate, not a crash)")
    platforms = doc.get("platforms") if isinstance(doc, dict) else None
    committed = (platforms.get(tag)
                 if isinstance(platforms, dict) else None)
    if committed is None:
        return _invalid(f"FIXTURE_BASELINE has no entry for platform {tag}; "
                        "create it deliberately with --write-baseline")
    if not isinstance(committed, dict) \
            or not isinstance(committed.get("artifacts"), dict) \
            or not isinstance(committed.get("generator_sources"), dict):
        return _invalid(f"FIXTURE_BASELINE entry for platform {tag} is "
                        "malformed (spec 2.6: a damaged baseline is an "
                        "INVALID gate, not a crash)")
    if committed["artifacts"] != artifacts \
            or committed["generator_sources"] != gen_src \
            or committed.get("conditions") != conditions_meta \
            or doc.get("config_hash") != cfg_hash:
        return _invalid("fixture artifacts differ from FIXTURE_BASELINE "
                        f"for platform {tag}")
    if committed.get("suite_sources") != suite_src:
        return _invalid("evaluation suite sources differ from FIXTURE_BASELINE "
                        f"for platform {tag} (spec 2.6: the suites are part "
                        "of the frozen identity; regenerate the baseline)")
    baseline_hash = gc.file_sha256(baseline_path)
    # the gate authenticates COMMITTED bytes (spec 2.6): when the
    # baseline lives in a git work tree it must be tracked and clean,
    # and the report binds the commit that holds it (r72)
    # the gate verdict exists only against COMMITTED baseline bytes
    # (spec 2.6): no work tree, an untracked or ignored baseline, a
    # dirty file, or bytes differing from the HEAD blob all refuse
    # BEFORE analysis -- a PASS issued against uncommitted bytes is
    # not a gate verdict (r73)
    _bt = subprocess.run(["git", "-C", os.path.dirname(baseline_path) or ".",
                          "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    if _bt.returncode != 0:
        return _invalid("FIXTURE_BASELINE is not inside a git work tree; "
                        "the gate requires a tracked, committed baseline "
                        "(spec 2.6)")
    _top = _bt.stdout.strip()
    _rel = os.path.relpath(baseline_path, _top).replace(os.sep, "/")
    _ls = subprocess.run(["git", "-C", _top, "ls-files", "--error-unmatch",
                          "--", _rel], capture_output=True, text=True)
    _st = subprocess.run(["git", "-C", _top, "status", "--porcelain", "--",
                          _rel], capture_output=True, text=True)
    if _ls.returncode != 0 or _st.returncode != 0 or _st.stdout.strip():
        return _invalid("FIXTURE_BASELINE is not committed (tracked and "
                        "clean) in its git work tree; commit it before "
                        "gating (spec 2.6)")
    baseline_commit = subprocess.run(
        ["git", "-C", _top, "rev-parse", "HEAD"],
        capture_output=True, text=True).stdout.strip() or None
    _blob = subprocess.run(["git", "-C", _top, "cat-file", "blob",
                            f"HEAD:{_rel}"], capture_output=True)
    if _blob.returncode != 0 or hashlib.sha256(
            _blob.stdout).hexdigest() != baseline_hash:
        return _invalid("FIXTURE_BASELINE bytes differ from the committed "
                        "HEAD blob (spec 2.6)")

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
        if res["status"] == "no_grains_detected" or "population_ids" not in res:
            # a fixture whose analysis terminates without statistics
            # FAILS the gate with the termination reason recorded --
            # it is a result, not a crash (spec 2.6, v68)
            per_image.append({"name": im["name"], "pass": False,
                              "reason": res.get("reason") or res["status"],
                              "exit_code": code})
            all_pass = False
            continue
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

    # G1 is the fixture results AND the two suites together (spec 6):
    # a fixture PASS on its own does not establish the gate, so the

    report = {"verdict": "PASS" if (all_pass and suites_pass) else "FAIL",
              "per_image": per_image, "suites": suites,
              "core_set": core_file_set(), "core_set_hash": core_set_hash(core_file_set()),
              "env_lock_sha256": env_lock_hash(),
              "config_hash": gc.config_hash(cfg),
              "fixture_baseline_hash": baseline_hash,
              "baseline_commit": baseline_commit,
              "libraries": library_versions(), "runtime": runtime_record()}
    _write_json(report, os.path.join(out_dir, "g1_report.json"))
    print(json.dumps({"verdict": report["verdict"],
                      "passed": sum(1 for e in per_image if e.get("pass")),
                      "total": len(per_image)}, ensure_ascii=True))
    return 0 if (all_pass and suites_pass) else 2




# ------------------------------------------------------- registration model

REG_COLUMNS = ["paper_id", "series_id", "condition_id", "panel_id", "image_path",
               "image_sha256", "parent_sha256", "panel_bbox", "roi_file",
               "roi_sha256", "calibration_file", "calibration_sha256",
               "second_calibration_file", "second_calibration_sha256",
               "acquisition_quote", "acquisition_source", "statistic",
               "population", "population_basis", "role", "exclusion_reason",
               "reported_verbatim", "reported_value", "reported_unit",
               "reported_source", "digitization_uncertainty_nm",
               "reported_precision", "reported_sd", "reported_sd_verbatim",
               "aggregation", "distribution_evidence", "sub90_fraction_reported",
               "sub90_source", "bar_px", "u", "pixel_aspect",
               "bar_label_verbatim", "definition_quote", "paper_field_count", "doi"]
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
    """Parse a numeric field: a finite float, or None. NaN and the
    infinities parse as floats in Python but are not numbers a
    registration may carry -- every comparison against NaN is False,
    which once let a NaN reported SD slip past the stage-D check and
    turn an INCONCLUSIVE into a PASS (r68). Unparseable text is None
    too, so malformed fields surface as registration problems, not
    crashes."""
    if x in ("", None):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def canonical_doi(raw):
    """Canonical cross-batch paper identity (spec 2.9, r97/r98):
    strip whitespace, lowercase, and remove a resolver/URI prefix
    (doi:, http(s)://doi.org/, http(s)://dx.doi.org/) so spelling
    variants of one DOI compare equal."""
    d = (raw or "").strip().lower()
    for pre in ("https://doi.org/", "http://doi.org/",
                "https://dx.doi.org/", "http://dx.doi.org/",
                "doi.org/", "doi:"):
        if d.startswith(pre):
            d = d[len(pre):].strip()
            break
    return d


def load_registration(pkg_dir, phase="closing", bar_only=False):
    """Validate a registration package. Returns (rows, manifest,
    problems, row_input): frame-level problems in `problems`, and
    row-level input-binding deviations in `row_input` mapping row_id
    to (code, detail) (spec 4.4).

    phase: 'preliminary' reads preliminary_registration.csv and skips
    closing-only requirements; 'closing' reads registration.csv and also
    enforces byte equality with the preliminary CSV.
    """
    problems = []
    row_input = {}
    manifest_path = os.path.join(pkg_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        raise gc.GrainError("missing_input",
                            f"registration manifest missing: {manifest_path}")
    manifest = _load_json(manifest_path)
    if not isinstance(manifest, dict):
        return [], {}, ["registration manifest is not a JSON "
                        "object"], {}
    if "parent_files" in manifest and not isinstance(
            manifest["parent_files"], dict):
        # frame-level: a deviated row exits before the per-row
        # parent block, so the declaration is validated here,
        # before any per-row early exit (r102)
        problems.append("manifest parent_files is not an object")
    elif "parent_files" in manifest:
        for _pfk, _pfv in manifest["parent_files"].items():
            if not isinstance(_pfv, str):
                problems.append(
                    f"manifest parent_files entry for {_pfk} is malformed")
    csv_name = "preliminary_registration.csv" if phase == "preliminary" else "registration.csv"
    csv_path = os.path.join(pkg_dir, csv_name)
    if not os.path.isfile(csv_path):
        raise gc.GrainError("missing_input",
                            f"registration CSV missing: {csv_path}")
    try:
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames is None or any(c not in reader.fieldnames for c in REG_COLUMNS):
                problems.append("registration CSV is missing required columns")
                return [], manifest, problems, {}
            rows = [dict(r) for r in reader]
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(f"registration CSV unreadable: {e}")
        return [], manifest, problems, {}

    if phase == "closing":
        prelim = os.path.join(pkg_dir, "preliminary_registration.csv")
        if not os.path.isfile(prelim) or _safe_sha256(prelim) != _safe_sha256(csv_path):
            problems.append("closing registration differs from preliminary registration")

    seen_img, seen_panel = set(), set()
    _seen_ids = {}
    for row in rows:
        # identifier discipline (spec 2.9): components are joined with
        # "/" into row identities and mapped to directory names, so a
        # component carrying the separator would merge two distinct
        # tuples into one identity before any later encoding runs;
        # the grammar also excludes the characters Windows forbids in
        # file names, and case-only collisions are refused for the
        # case-insensitive filesystems section 6 executes on.
        # Identifiers are canonicalized (stripped) in place, like the
        # enum fields. Excluded ledger rows are exempt for panel_id:
        # section 2.9 documents the blank panel of an excluded row.
        _role0 = (row.get("role") or "").strip()
        for _idf in ("paper_id", "condition_id", "panel_id"):
            _idv = (row.get(_idf) or "").strip()
            row[_idf] = _idv
            if _idf == "panel_id" and _role0 == "excluded":
                continue
            if not _idv or _idv in (".", "..") or "/" in _idv \
                    or "\\" in _idv \
                    or any(ch in '<>:"|?*' or ord(ch) < 32
                           for ch in _idv):
                problems.append(
                    f"{_idf}={row.get(_idf)!r}: identifier is empty or "
                    f"contains a path separator / reserved character "
                    f"(spec 2.9)")
            _fold = (_idf, _idv.casefold())
            if _fold in _seen_ids and _seen_ids[_fold] != _idv:
                problems.append(
                    f"identifiers {_seen_ids[_fold]!r} and {_idv!r} "
                    f"differ only by case (spec 2.9)")
            _seen_ids[_fold] = _idv
        rid = row_id_of(row)
        row["role"] = (row["role"] or "").strip()  # canonical token
        for _pk in ("image_path", "roi_file", "calibration_file",
                    "second_calibration_file"):
            _pv = (row.get(_pk) or "").strip()
            if not _pv:
                continue
            # the validated spelling IS the consumed spelling (r83):
            # execution joins the row's fields, so the stripped
            # value is written back before any consumer reads it
            row[_pk] = _pv
            _base_real = os.path.realpath(pkg_dir)
            _full = os.path.realpath(os.path.join(pkg_dir, _pv))
            try:
                _inside = os.path.commonpath(
                    [_full, _base_real]) == _base_real
            except ValueError:
                _inside = False
            if os.path.isabs(_pv) or not _inside:
                problems.append(
                    f"{rid}: {_pk} escapes the registration package "
                    f"({_pv}) (spec 2.9: registered inputs live inside "
                    f"the package and its committed tree)")
        if row["role"] not in ("primary", "secondary", "excluded"):
            problems.append(f"{rid}: unknown role {row['role']!r}")
            continue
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
            # enumeration contracts (spec 2.9): the judge's caps key
            # off these tokens, so a misspelling must be a registration
            # failure, never a silently skipped safeguard (a basis of
            # "documented" once suppressed the population cap)
            for field, allowed in (
                    ("statistic", {"mean_ecd", "intercept"}),
                    ("population", {"border_excluded", "border_included",
                                    "all_labels"}),
                    ("population_basis", {"confirmed", "defaulted"}),
                    ("distribution_evidence", {"published", "none"}),
                    ("reported_source", {"printed", "digitized"})):
                val = (first.get(field) or "").strip()
                if field == "reported_source" and val == "":
                    val = "printed"  # spec: omitted means printed
                if val not in allowed:
                    problems.append(f"{key}: {field} {val!r} is not one of "
                                    f"{sorted(allowed)}")
                else:
                    # canonicalize in place: validation strips for the
                    # check, but dispatch later compares the stored
                    # string -- the two must be the same token (r68)
                    for grow in grows:
                        grow[field] = val
            # combination contract (spec 2.9): all_labels is an
            # intercept-only population -- an ECD row naming it would
            # reach execution and crash on the missing summary block
            if (first.get("statistic") or "").strip() == "mean_ecd" \
                    and (first.get("population") or "").strip() == "all_labels":
                problems.append(f"{key}: population all_labels is "
                                f"intercept-only (spec 2.9)")
            if (first.get("distribution_evidence") or "").strip() == "published":
                # the section 4.1 cross-check is mandatory when a
                # distribution is published: the sub-90 fraction must
                # be recorded (a number in [0, 1] or "indeterminate"),
                # otherwise the condition could claim distribution
                # backing with no cross-check ever performed
                sub = (first.get("sub90_fraction_reported") or "").strip()
                ok_sub = sub == "indeterminate"
                if not ok_sub:
                    try:
                        ok_sub = 0.0 <= float(sub) <= 1.0
                    except (TypeError, ValueError):
                        ok_sub = False
                if not ok_sub:
                    problems.append(
                        f"{key}: distribution_evidence=published requires "
                        f"sub90_fraction_reported in [0, 1] or "
                        f"'indeterminate', got {sub!r}")
            if first["aggregation"] == "single_field" and len(grows) > 1:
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
        if row["role"] == "excluded":
            continue  # excluded rows carry only paper/condition/reason
            # (spec 2.9); their empty statistic/population/series
            # fields must not pollute series consistency (r67)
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
        if row["statistic"] == "intercept" \
                and row["population"] != "all_labels":
            problems.append(f"{rid}: intercept rows register "
                            f"population=all_labels -- the intercept "
                            f"estimand is defined on all labels, so a "
                            f"border population declaration is a "
                            f"misdeclared estimand (spec 2.9)")
        if row["statistic"] == "mean_ecd" \
                and row["population"] == "all_labels":
            problems.append(f"{rid}: all_labels is the intercept "
                            f"population; ECD rows register "
                            f"border_excluded or border_included "
                            f"(spec 2.9)")
        if (row.get("pixel_aspect") or "") != "square_attested":
            problems.append(f"{rid}: measured row lacks "
                            "pixel_aspect=square_attested (spec 2.2)")
        # file bindings: a row-level input deviation, NOT a frame
        # problem (spec 4.4) -- the batch records it as that row's
        # deviation entry and proceeds; diagnose alone refuses on it
        # (its precondition requires every binding intact)
        for path_key, hash_key, code in (
                ("image_path", "image_sha256", "image_changed"),
                ("roi_file", "roi_sha256", "roi_changed"),
                ("calibration_file", "calibration_sha256",
                 "calibration_changed"),
                ("second_calibration_file", "second_calibration_sha256",
                 "second_calibration_changed")):
            if rid in row_input:
                break
            if not (row.get(path_key) or "").strip():
                if path_key == "second_calibration_file":
                    continue  # the one optional binding
                row_input[rid] = ("input_missing",
                                  f"missing file {path_key}")
                break
            p = os.path.join(base, row[path_key])
            if not os.path.isfile(p):
                row_input[rid] = ("input_missing",
                                  f"missing file {row[path_key]}")
            elif _safe_sha256(p) != row[hash_key]:
                row_input[rid] = (code, f"{path_key} hash mismatch")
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
                col_unit = (row["reported_unit"] or "").strip()
                if col_unit and col_unit not in ("nm",) + gc.MICRO_UNITS:
                    problems.append(f"{rid}: reported_unit {col_unit!r} is "
                                    f"not nm or a micro-unit spelling")
                if vunit and col_unit and \
                        gc.unit_factor_nm(vunit) != gc.unit_factor_nm(col_unit):
                    problems.append(
                        f"{rid}: reported_unit {col_unit!r} disagrees with "
                        f"the unit printed in reported_verbatim {vunit!r}")
                if not vunit and not col_unit:
                    problems.append(
                        f"{rid}: the reported value's unit is not "
                        f"established -- reported_unit is empty and "
                        f"reported_verbatim carries no unit (a value "
                        f"printed in micrometres would silently be "
                        f"judged as nanometres)")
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
        # calibration recomputation (skipped for a row whose inputs
        # already deviated: its content checks are moot, and letting
        # them append frame problems would defeat the row-level
        # isolation of spec 4.4)
        row["_nm_per_px"] = None
        row["_u"] = None
        row["_cal_method"] = None
        cal_path = os.path.join(base, row["calibration_file"])
        img_path = os.path.join(base, row["image_path"])
        if rid in row_input:
            continue
        if os.path.isfile(cal_path) and os.path.isfile(img_path):
            try:
                gray_head = Image.open(img_path)
                # a header-only check lets a hash-matching image
                # with undecodable pixels through registration;
                # force the decode here (r104)
                gray_head.load()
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
                    _sha2 = (row.get("second_calibration_sha256")
                             or "").strip()
                    _p2 = os.path.join(base, second_rel)
                    if not _sha2:
                        problems.append(f"{rid}: second calibration file "
                                        f"is not hash-bound "
                                        f"(second_calibration_sha256 "
                                        f"empty, spec 2.9)")
                    elif not os.path.isfile(_p2) or \
                            gc.file_sha256(_p2) != _sha2:
                        problems.append(f"{rid}: second calibration hash "
                                        f"mismatch (spec 2.9)")
                    try:
                        cal2 = _load_json(os.path.join(base, second_rel))
                        nm2, u2, _m2, _b2 = gc.compute_calibration(
                            cal2, row["image_sha256"], W, H)
                        if bar_only and _m2 != "bar":
                            problems.append(
                                f"{rid}: second calibration method "
                                f"{_m2!r} is not the bar method "
                                f"(spec 2.9 bar-only)")
                        _ep1 = (cal_doc.get("bar") or {}).get("endpoints")
                        _ep2 = (cal2.get("bar") or {}).get("endpoints")
                        if _ep1 and _ep2:
                            _v1 = (float(_ep1[1][0]) - float(_ep1[0][0]),
                                   float(_ep1[1][1]) - float(_ep1[0][1]))
                            _v2 = (float(_ep2[1][0]) - float(_ep2[0][0]),
                                   float(_ep2[1][1]) - float(_ep2[0][1]))
                            _n1 = math.hypot(*_v1)
                            _n2 = math.hypot(*_v2)
                            if _n1 > 0 and _n2 > 0 and abs(
                                    _v1[0] * _v2[1] - _v1[1] * _v2[0]
                                    ) / (_n1 * _n2) < 0.5 - 1e-9:
                                problems.append(
                                    f"{rid}: second scale bar is not "
                                    f"in a different direction (spec "
                                    f"2.2: at least 30 degrees apart)")
                        lo = max(nm_per_px / (1 + u), nm2 / (1 + u2))
                        hi = min(nm_per_px / (1 - u), nm2 / (1 - u2))
                        if lo > hi:
                            problems.append(f"{rid}: orthogonal scale bars "
                                            "disagree (anisotropy check, spec 2.2)")
                    except gc.GrainError as e:
                        problems.append(f"{rid}: second calibration: {e.message}")
            except gc.GrainError as e:
                problems.append(f"{rid}: calibration: {e.message}")
            except Exception as e:
                problems.append(f"{rid}: calibration: image "
                                f"unreadable: {e}")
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
            _pf = manifest.get("parent_files")
            if _pf is not None and not isinstance(_pf, dict):
                problems.append(
                    f"{rid}: manifest parent_files is not an object")
                _pf = {}
            parent_rel = (_pf or {}).get(row["parent_sha256"])
            if parent_rel is not None and not isinstance(parent_rel, str):
                problems.append(f"{rid}: parent_files entry is malformed")
                parent_rel = None
            parent_path = os.path.join(base, parent_rel) if parent_rel else ""
            if parent_rel:
                _pbase = os.path.realpath(base)
                _pfull = os.path.realpath(parent_path)
                try:
                    _pinside = os.path.commonpath(
                        [_pfull, _pbase]) == _pbase
                except ValueError:
                    _pinside = False
                if os.path.isabs(parent_rel) or not _pinside:
                    problems.append(
                        f"{rid}: parent figure path escapes the "
                        f"registration package ({parent_rel})")
            if not parent_rel or not os.path.isfile(parent_path):
                problems.append(f"{rid}: parent figure file missing from package")
            else:
                if _safe_sha256(parent_path) != row["parent_sha256"]:
                    problems.append(f"{rid}: parent hash mismatch")
                elif not (row["panel_bbox"] or "").strip():
                    problems.append(f"{rid}: panel_bbox is mandatory when a parent figure exists")
                else:
                    try:
                        bbox = json.loads(row["panel_bbox"])
                    except ValueError:
                        bbox = None
                    try:
                        # decoded pixels in a LOSSLESS common
                        # representation, never raw palette indices:
                        # palette images can share every index while
                        # showing different colours (r114), and an
                        # 8-bit conversion collapses distinct 16-bit
                        # intensities into false equality (r116)
                        with Image.open(parent_path) as _pim, \
                                Image.open(img_path) as _iim:
                            _ints = ("I;16", "I;16B", "I;16L",
                                     "I;16N", "I")
                            _cols = ("RGB", "RGBA", "L", "LA",
                                     "P", "PA")
                            if _pim.mode in _ints and \
                                    _iim.mode in _ints:
                                parent = np.asarray(_pim.convert("I"))
                                panel = np.asarray(_iim.convert("I"))
                            elif _pim.mode == "F" and _iim.mode == "F":
                                parent = np.asarray(_pim.convert("F"))
                                panel = np.asarray(_iim.convert("F"))
                            elif _pim.mode in _cols and \
                                    _iim.mode in _cols:
                                parent = np.asarray(_pim.convert("RGBA"))
                                panel = np.asarray(_iim.convert("RGBA"))
                            else:
                                raise ValueError(
                                    "panel cannot be authenticated "
                                    "across image families "
                                    f"({_pim.mode} vs {_iim.mode})")
                    except Exception as e:
                        problems.append(f"{rid}: parent/panel image "
                                        f"unreadable: {e}")
                        parent = None
                    if parent is None:
                        bbox = None
                        parent = np.zeros((0, 0))
                        panel = np.zeros((0, 0))
                    # the bbox must be four integer coordinates inside
                    # the parent -- unvalidated values would slice
                    # with NumPy wrap-around semantics and could
                    # "validate" an unintended crop (r68)
                    if not (isinstance(bbox, list) and len(bbox) == 4
                            and all(isinstance(v, int)
                                    and not isinstance(v, bool)
                                    for v in bbox)
                            and 0 <= bbox[0] < bbox[2] <= parent.shape[1]
                            and 0 <= bbox[1] < bbox[3] <= parent.shape[0]):
                        problems.append(f"{rid}: panel_bbox {row['panel_bbox']!r} "
                                        f"is not an in-bounds integer box")
                    else:
                        crop = parent[bbox[1]:bbox[3], bbox[0]:bbox[2]]
                        if crop.shape != panel.shape or not np.array_equal(crop, panel):
                            problems.append(f"{rid}: panel pixels differ from parent crop")

    # condition inventory completeness: the inventory is the frozen
    # ledger of ALL conditions (spec 4.1) -- every registered
    # condition must appear in it, and every inventory entry must be
    # registered or carry its exclusion. A header-only inventory
    # therefore fails, it does not pass vacuously (r68)
    inv_path = os.path.join(pkg_dir, "condition_inventory.csv")
    if os.path.isfile(inv_path):
        try:
            with open(inv_path, newline="", encoding="utf-8-sig") as f:
                inv = [dict(r) for r in csv.DictReader(f)]
        except (OSError, UnicodeDecodeError, csv.Error) as e:
            problems.append(f"condition_inventory.csv unreadable: {e}")
            return [], manifest, problems, {}
        registered = {(r["paper_id"], r["condition_id"]) for r in rows}
        inv_keys = {(i.get("paper_id"), i.get("condition_id")) for i in inv}
        if len(inv_keys) != len(inv):
            problems.append("condition_inventory.csv has duplicate "
                            "(paper_id, condition_id) rows (spec 4.1)")
        for item in inv:
            key = (item.get("paper_id"), item.get("condition_id"))
            if key in registered and (
                    not (item.get("axis_label") or "").strip()
                    or not (item.get("axis_quote") or "").strip()):
                problems.append(
                    f"inventory condition {key} lacks an axis_label / "
                    f"axis_quote citation (spec 4.1: series and trend "
                    f"comparisons rest on this record)")
        for item in inv:
            key = (item.get("paper_id"), item.get("condition_id"))
            if key not in registered:
                problems.append(
                    f"inventory condition {key} has no registration row "
                    f"-- an omitted condition is represented by exactly "
                    f"one role=excluded registration row (spec 2.9/4.1), "
                    f"not by an inventory note alone")
        for key in sorted(registered):
            if key not in inv_keys:
                problems.append(f"registered condition {key} is missing "
                                f"from condition_inventory.csv (spec 4.1)")
        axis_series = {}
        series_axes = {}
        for r in rows:
            if r["role"] == "excluded":
                continue  # minimal excluded rows carry no series (2.9)
            inv_match = [i for i in inv if (i.get("paper_id"), i.get("condition_id"))
                         == (r["paper_id"], r["condition_id"])]
            if inv_match:
                ak = (r["paper_id"], inv_match[0].get("axis_label"))
                if ak in axis_series and axis_series[ak] != r["series_id"]:
                    problems.append(f"{ak}: one axis split across two series")
                axis_series[ak] = r["series_id"]
                sk = (r["paper_id"], r["series_id"])
                series_axes.setdefault(sk, set()).add(inv_match[0]["axis_label"])
        for sk, axes in series_axes.items():
            if len(axes) > 1:
                problems.append(f"{sk}: one series spans multiple axes {sorted(axes)}")
        # candidate-register join (spec 4.1, r75): the register's
        # candidate values ARE paper_ids, and the register is the
        # batch's scope ledger -- an included candidate must reach
        # the inventory/registration, an excluded one must not, and
        # a registered paper must have been screened. Without the
        # join, a candidate omitted from BOTH other files passed
        # every check and the scope was unaudited.
        _reg_path = os.path.join(pkg_dir, "candidate_register.csv")
        if os.path.isfile(_reg_path):
            try:
                with open(_reg_path, newline="",
                          encoding="utf-8-sig") as f:
                    _reg_rows = [dict(r) for r in csv.DictReader(f)]
            except Exception:
                _reg_rows = []
            _inv_papers = {p for (p, _c) in inv_keys}
            _reg_papers = {r["paper_id"] for r in rows}
            _seen_cand = set()
            for _rr in _reg_rows:
                _cand = (_rr.get("candidate") or "").strip()
                _st = (_rr.get("status") or "").strip()
                if not _cand:
                    continue
                _seen_cand.add(_cand)
                if _st == "include" and _cand not in _inv_papers \
                        and _cand not in _reg_papers:
                    problems.append(
                        f"candidate register includes {_cand} but it "
                        f"never reaches the condition inventory or "
                        f"registration (spec 4.1 scope join)")
                if _st == "exclude" and _cand in _reg_papers:
                    problems.append(
                        f"candidate register excludes {_cand} but it "
                        f"is registered (spec 4.1 scope join)")
            for _p in sorted(_reg_papers - _seen_cand):
                problems.append(
                    f"registered paper {_p} has no candidate register "
                    f"row (spec 4.1 scope join)")
    else:
        problems.append("condition_inventory.csv missing")

    # persistent paper identity (r97): paper_id is a package-local
    # label; the cross-batch identity of a paper is its DOI,
    # normalized. A paper with primary rows must carry one DOI,
    # consistently on every row, or the fresh-paper rule of spec
    # 4.4 could be defeated by relabeling alone.
    _doi_by_paper = {}
    _primary_papers = set()
    for r in rows:
        _pid = r["paper_id"]
        _d = canonical_doi(r.get("doi") or "")
        if _d:
            _doi_by_paper.setdefault(_pid, set()).add(_d)
        if r.get("role") == "primary":
            _primary_papers.add(_pid)
    for _pid in sorted(_doi_by_paper):
        if len(_doi_by_paper[_pid]) > 1:
            problems.append(
                f"paper {_pid} carries inconsistent DOIs "
                f"{sorted(_doi_by_paper[_pid])} (spec 2.9 identity)")
    # one bibliographic paper, one label: the same DOI under two
    # paper_ids would let one paper fill the two-paper primary
    # requirement (r98)
    _papers_by_doi = {}
    for _pid, _ds in _doi_by_paper.items():
        for _d in _ds:
            _papers_by_doi.setdefault(_d, set()).add(_pid)
    for _d in sorted(_papers_by_doi):
        if len(_papers_by_doi[_d]) > 1:
            problems.append(
                f"DOI {_d} is carried by multiple paper_ids "
                f"{sorted(_papers_by_doi[_d])}; one bibliographic "
                f"paper must have one label (spec 2.9 identity)")
    for _pid in sorted(_primary_papers):
        _ds = _doi_by_paper.get(_pid) or set()
        if len(_ds) != 1:
            problems.append(
                f"primary paper {_pid} has no single DOI; the "
                f"persistent bibliographic identity is required "
                f"(spec 2.9/4.4)")
        elif not next(iter(_ds)).startswith("10."):
            problems.append(
                f"primary paper {_pid} DOI {next(iter(_ds))!r} is "
                f"not a DOI (spec 2.9 identity)")
        else:
            _want = next(iter(_ds))
            for r in rows:
                if r["paper_id"] == _pid and \
                        canonical_doi(r.get("doi") or "") != _want:
                    problems.append(
                        f"primary paper {_pid} has a row without "
                        f"its DOI {_want}; the identity is carried "
                        f"on every row (spec 2.9 identity)")
                    break

    return rows, manifest, problems, row_input


def verify_g1_report(manifest, pkg_dir):
    """G1 report authentication at batch parity (spec 2.9/4.4). The
    manifest may bind one report per platform (spec 2.9, v62): the
    running platform's report is selected, since one platform's
    environment lock cannot satisfy another platform's check."""
    ref = manifest.get("g1_report") or {}
    if not isinstance(ref, dict):
        return ["manifest's G1 report reference is malformed"]
    if "reports" in ref and not isinstance(ref["reports"], dict):
        return ["manifest's G1 report reference is malformed"]
    per_platform = ref.get("reports") or {}
    if per_platform:
        tag = runtime_record()["platform_tag"]
        entry = per_platform.get(tag) or {}
        if not entry:
            return [f"manifest binds no G1 report for platform {tag}"]
        if not isinstance(entry, dict):
            return [f"manifest's G1 report entry for platform {tag} "
                    f"is malformed"]
        path, sha = entry.get("path"), entry.get("sha256")
    else:
        path, sha = ref.get("path"), ref.get("sha256")
    if not path:
        return ["manifest has no G1 report reference"]
    if not isinstance(path, str) or not isinstance(sha, str):
        return ["manifest's G1 report reference is malformed "
                "(path and sha256 must be strings)"]
    full = path if os.path.isabs(path) else os.path.join(pkg_dir, path)
    if not os.path.isfile(full):
        return ["G1 report file missing"]
    try:
        _actual_sha = gc.file_sha256(full)
    except OSError as e:
        return [f"G1 report unreadable: {e}"]
    if _actual_sha != sha:
        return ["G1 report hash mismatch"]
    try:
        report = _load_json(full)
    except gc.GrainError as e:
        return [f"G1 report unreadable: {e.message}"]
    if not isinstance(report, dict):
        return ["G1 report is not a JSON object"]
    problems = []
    _baseline_problem = []

    def _try_baseline():
        try:
            return _load_json(BASELINE_PATH)
        except gc.GrainError as e:
            if not _baseline_problem:
                _baseline_problem.append(
                    f"FIXTURE_BASELINE unreadable: {e.message}")
            return {}

    def _baseline_sha():
        try:
            return gc.file_sha256(BASELINE_PATH)
        except OSError as e:
            if not _baseline_problem:
                _baseline_problem.append(
                    f"FIXTURE_BASELINE unreadable: {e}")
            return None
    if report.get("verdict") != "PASS":
        problems.append("G1 report verdict is not PASS")
    if report.get("core_set_hash") != core_set_hash(core_file_set()):
        problems.append("G1 report core hash differs from the running core set")
    if manifest.get("core_set_hash") != core_set_hash(core_file_set()):
        problems.append("registration core set differs from the running core set")
    if report.get("config_hash") != gc.config_hash(gc.default_config()):
        problems.append("G1 report config is not the standard config")
    _bsha = _baseline_sha() if os.path.isfile(BASELINE_PATH) else None
    if _bsha is None or \
            report.get("fixture_baseline_hash") != _bsha:
        problems.append("G1 report baseline hash differs from current FIXTURE_BASELINE")
    if report.get("libraries") != library_versions():
        problems.append("G1 report library versions differ from the running environment")
    if report.get("env_lock_sha256") != env_lock_hash():
        problems.append("G1 report environment lock hash differs from the running "
                        "environment (spec 2.9: G1 must be rerun)")
    # the runtime identity layer (spec 4.4): implementation, version
    # and ABI must match the interpreter asking -- an interpreter swap
    # that keeps package versions must not inherit G1 eligibility
    # (hostname is deliberately not compared: a platform's report is
    # shared across that platform's machines)
    # both suites must be present, successful, and source-identical
    # to the running suites AND to the suite sources frozen in the
    # baseline entry for the report's platform (spec 2.6/6): a PASS
    # report with missing or failed suites authenticates nothing
    # (r72)
    _suites = report.get("suites") or {}
    if not isinstance(_suites, dict):
        _suites = {}
    _entry_suites = {}
    _rt = report.get("runtime")
    _tag = _rt.get("platform_tag") if isinstance(_rt, dict) else None
    if not isinstance(_tag, str):
        problems.append("G1 report runtime carries no valid "
                        "platform_tag (spec 2.6)")
        _tag = None
    if os.path.isfile(BASELINE_PATH):
        _bdoc = _try_baseline()
        _bplats = (_bdoc.get("platforms")
                   if isinstance(_bdoc, dict) else None)
        _bentry = (_bplats.get(_tag)
                   if isinstance(_bplats, dict) else None)
        if isinstance(_bentry, dict) and isinstance(
                _bentry.get("suite_sources"), dict):
            _entry_suites = _bentry["suite_sources"]
    problems.extend(_baseline_problem)
    if not _entry_suites and not _baseline_problem:
        problems.append("FIXTURE_BASELINE has no frozen suite sources for "
                        "the G1 report's platform (spec 2.6: the gate "
                        "does not exist on that platform)")
    # the fixture evidence itself (spec 2.6: all twelve images, every
    # criterion): a verdict string over an absent or failing
    # per-image record authenticates nothing (r76 CRITICAL)
    _expected_names = set()
    if os.path.isfile(BASELINE_PATH):
        _bt_doc = _try_baseline()
        _bt_plats = (_bt_doc.get("platforms")
                     if isinstance(_bt_doc, dict) else None)
        _bt_entry = (_bt_plats.get(_tag)
                     if isinstance(_bt_plats, dict) else None)
        _bt_arts = (_bt_entry.get("artifacts")
                    if isinstance(_bt_entry, dict) else None)
        if isinstance(_bt_arts, dict):
            _expected_names = {
                os.path.splitext(os.path.basename(k))[0]
                for k in _bt_arts if isinstance(k, str)
                and k.endswith(".png")}
    if not _expected_names:
        problems.append("the baseline entry for the G1 report's "
                        "platform carries no fixture image set; the "
                        "report's fixture evidence cannot be "
                        "authenticated (spec 2.6)")
    _per_image = report.get("per_image")
    if not isinstance(_per_image, list) or not _per_image:
        problems.append("G1 report carries no per-image fixture results "
                        "(spec 2.6)")
    else:
        _pi_names = [e.get("name") if isinstance(e, dict) else None
                     for e in _per_image]
        if (
                len(_per_image) != len(_expected_names)
                or any(not isinstance(_n, str) for _n in _pi_names)
                or set(_pi_names) != _expected_names):
            problems.append("G1 report's fixture set does not match the "
                            "baseline's fixture images (spec 2.6)")
        if any(not isinstance(e, dict) or e.get("pass") is not True
               for e in _per_image):
            problems.append("G1 report contains a failing fixture image "
                            "(spec 2.6: all twelve must pass)")
    for _sname, _script in (("units", "test_grain_units.py"),
                            ("judge", "test_grain_judge.py")):
        _srec = _suites.get(_sname)
        if _srec is None:
            problems.append(f"G1 report has no {_sname} suite record "
                            f"(spec 6: a fixture PASS without suite "
                            f"results is not a G1 verdict)")
            continue
        if not isinstance(_srec, dict):
            problems.append(f"G1 report {_sname} suite record is "
                            f"malformed")
            continue
        if _srec.get("passed") is not True or _srec.get("exit_code") != 0:
            problems.append(f"G1 report {_sname} suite did not pass "
                            f"(spec 2.6/6)")
        _skips = _srec.get("skips")
        if not isinstance(_skips, int) or isinstance(_skips, bool) \
                or _skips < 0:
            problems.append(f"G1 report {_sname} suite record has no "
                            f"valid capability-skip count (spec 2.6/6: "
                            f"the report must distinguish a fully "
                            f"exercised suite from a skipped one)")
        _sp = os.path.join(REPO_ROOT, "tests", _script)
        if not os.path.isfile(_sp) \
                or _srec.get("sha256") != gc.file_sha256(_sp):
            problems.append(f"G1 report suite {_sname} source differs "
                            f"from the running suite (spec 2.6/6: G1 "
                            f"must be rerun)")
        if _entry_suites and _srec.get("sha256") != _entry_suites.get(_sname):
            problems.append(f"G1 report suite {_sname} source differs "
                            f"from the baseline's frozen suite sources "
                            f"(spec 2.6)")
    # the baseline the gate used must be the baseline AS COMMITTED
    # (spec 2.6): the report names the commit, and the baseline blob
    # in that commit must hash to the gated bytes (r72)
    _bcommit = report.get("baseline_commit")
    if not _bcommit:
        problems.append("G1 report does not bind a committed baseline "
                        "(spec 2.6: baseline_commit missing)")
    else:
        _top = subprocess.run(["git", "-C", REPO_ROOT, "rev-parse",
                               "--show-toplevel"],
                              capture_output=True, text=True)
        _blob = None
        if _top.returncode == 0:
            _rel = os.path.relpath(BASELINE_PATH,
                                   _top.stdout.strip()).replace(os.sep, "/")
            _r = subprocess.run(["git", "-C", _top.stdout.strip(),
                                 "cat-file", "blob",
                                 f"{_bcommit}:{_rel}"],
                                capture_output=True)
            if _r.returncode == 0:
                _blob = hashlib.sha256(_r.stdout).hexdigest()
        if _blob != report.get("fixture_baseline_hash"):
            problems.append("G1 report baseline bytes are not the bytes "
                            "committed in its baseline_commit (spec 2.6)")
    rep_rt = report.get("runtime") or {}
    if not isinstance(rep_rt, dict):
        rep_rt = {}
    cur_rt = runtime_record()
    for field in ("implementation", "python", "soabi", "abiflags",
                  "platform_tag"):
        if rep_rt.get(field) != cur_rt.get(field):
            problems.append(f"G1 report runtime {field} differs from the "
                            f"running interpreter (spec 4.4)")
    return problems


def verify_lock(manifest, pkg_dir):
    """Spec 4.4: the installed-file manifest is a file COMMITTED
    inside the registration package, and the lock declares its
    SHA-256 in the frozen set. A path escaping the package, a
    missing hash declaration, or a hash mismatch is a problem --
    package-tree verification cannot preserve bytes located
    outside that tree (r97)."""
    ref = manifest.get("lock")
    if ref is None:
        ref = {}
    if not isinstance(ref, dict):
        return ["manifest lock is not a JSON object"]
    problems = []
    per_platform = ref.get("installed_manifests") or {}
    if not isinstance(per_platform, dict):
        return ["environment lock's installed_manifests is not an object"]
    tag = runtime_record()["platform_tag"]
    entry = None
    if per_platform:
        entry = per_platform.get(tag)
        if entry is None:
            return [f"environment lock has no installed manifest for "
                    f"platform {tag}"]
    else:
        entry = ref.get("installed_manifest")
    if entry is None:
        return ["manifest has no environment lock"]
    if isinstance(entry, dict):
        man_file = entry.get("file")
        declared = entry.get("sha256")
    else:
        man_file = entry
        declared = None
    if declared is None:
        sha_map = ref.get("installed_manifest_sha256s") or {}
        if isinstance(sha_map, dict):
            declared = sha_map.get(tag)
        if declared is None:
            declared = ref.get("installed_manifest_sha256")
    if not isinstance(man_file, str) or not man_file:
        return ["environment lock's installed manifest entry is malformed"]
    if os.path.isabs(man_file):
        return ["installed-file manifest must be a package-relative "
                "path (spec 4.4: committed inside the package)"]
    pkg_real = os.path.realpath(pkg_dir)
    full = os.path.realpath(os.path.join(pkg_real, man_file))
    if full != pkg_real and not full.startswith(pkg_real + os.sep):
        return ["installed-file manifest path escapes the "
                "registration package"]
    if not os.path.isfile(full):
        return ["installed-file manifest missing"]
    if not declared:
        return ["environment lock does not declare the installed "
                "manifest's SHA-256 (spec 4.4 frozen set)"]
    if _safe_sha256(full) != declared:
        return ["installed-file manifest hash differs from the "
                "lock's declared SHA-256"]
    try:
        committed = _load_json(full)
    except gc.GrainError as e:
        return [f"installed-file manifest unreadable: {e.message}"]
    if not isinstance(committed, dict):
        return ["installed-file manifest is not a JSON object"]
    for _name, _rec in committed.items():
        if not isinstance(_rec, dict) \
                or not isinstance(_rec.get("version"), str) \
                or not (_rec.get("files") is None
                        or (isinstance(_rec.get("files"), dict)
                            and all(isinstance(_v, str)
                                    for _v in _rec["files"].values()))):
            return [f"installed-file manifest record for {_name} "
                    f"is malformed (spec 4.4 lock hygiene)"]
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
                                             "subgate_area": 0.0, "total_area": 0.0,
                                             "failed_reasons": []})
        img_path = os.path.join(base, row["image_path"])
        gray = gc.load_image_gray(img_path)
        H, W = gray.shape
        nm_per_px = row["_nm_per_px"]
        roi_doc = _load_json(os.path.join(base, row["roi_file"]))
        if not isinstance(roi_doc, dict):
            raise gc.GrainError("bad_roi",
                                "ROI input must be a JSON object")
        if roi_doc.get("image_sha256") != row["image_sha256"] \
                or roi_doc.get("image_width") != W or roi_doc.get("image_height") != H:
            raise gc.GrainError("roi_image_mismatch",
                                "ROI input binding fields do not match the image")
        rect, _ = gc.validate_roi_input(roi_doc, W, H, primary=(row["role"] == "primary"))
        res = gc.analyze_gray(gray, nm_per_px, cfg_diag, rect,
                              roi_offset=(rect[0], rect[1]))
        if res["status"] == "no_grains_detected":
            # a diagnostic run that terminates without labels is a
            # FAILED diagnostic for the condition (spec 4.1, v66):
            # gate-dependent terminations (foreground_empty) can
            # fire here while the primary run succeeds, so silently
            # recording null ratios would leave the condition uncapped
            acc["failed_reasons"].append(res.get("reason") or "no_grains_detected")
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
            # the band count. Areas pool in PHYSICAL units (nm^2):
            # panels of one condition may carry different calibrations,
            # and a pixel-weighted screen would change with sampling
            # resolution rather than with the film (r73)
            if row["population"] == "border_excluded" and lab in bt:
                continue
            a = tot - groove_area.get(lab, 0)
            acc["total_area"] += a * nm_per_px ** 2
            if a < min_area:
                acc["subgate_area"] += a * nm_per_px ** 2
                continue
            ecd = 2.0 * math.sqrt(a * nm_per_px ** 2 / math.pi)
            acc["retained"] += 1
            if 45.0 <= ecd < 90.0:
                acc["band"] += 1
    out = {}
    for (paper, cond), acc in per_condition.items():
        band_ratio = (acc["band"] / acc["retained"]) if acc["retained"] else None
        area_ratio = (acc["subgate_area"] / acc["total_area"]) if acc["total_area"] else None
        if acc["retained"] == 0:
            # spec 4.1: with no retained grains the condition has no
            # observed ratios at all -- both are null and the cap
            # does not fire (r72)
            band_ratio = area_ratio = None
        if acc["failed_reasons"]:
            # spec 4.1: when any panel's diagnostic fails, the
            # CONDITION's two observed ratios are recorded as null --
            # partial-panel ratios must not survive as if they were
            # the condition's values (the judge caps the condition on
            # the failure either way) (r71)
            band_ratio = area_ratio = None
        cap = (band_ratio is not None and band_ratio > 0.10) or \
              (area_ratio is not None and area_ratio > 0.10)
        out[f"{paper}/{cond}"] = {"band_ratio": band_ratio, "subgate_area_ratio": area_ratio,
                                  "retained_n": acc["retained"], "cap": bool(cap),
                                  "diagnostic_failed": bool(acc["failed_reasons"]),
                                  "diagnostic_failure_reasons":
                                      sorted(set(acc["failed_reasons"]))}
    return out, row_labels


def cmd_diagnose(args):
    pkg = args.registration
    rows, manifest, problems, row_input = load_registration(pkg, phase="preliminary", bar_only=True)
    problems += verify_g1_report(manifest, pkg)
    problems += verify_lock(manifest, pkg)
    _cs_diag = manifest.get("config_set") or {}
    if not isinstance(_cs_diag, dict):
        _cs_diag = {}
    if _cs_diag.get("diagnostic") != config_set_hashes()["diagnostic"]:
        problems.append("diagnostic config hash mismatch")
    repo = _repo_root(pkg)
    prelim_commit = manifest.get("preliminary_commit")
    if not prelim_commit or not git_commit_reachable_from_remote(
            repo, prelim_commit, manifest.get("remote_url")):
        problems.append("preliminary registration commit is not reachable from a remote")
    rh_problem = remote_host_problem(manifest)
    if rh_problem:
        problems.append(rh_problem)
    uw_problem = url_rewrite_problem(repo)
    if uw_problem:
        problems.append(uw_problem)
    ep_problem = expansion_protocol_problem(manifest, pkg, repo=repo,
                                            prelim_commit=prelim_commit)
    if ep_problem:
        problems.append(ep_problem)
    cr_problem = candidate_register_problem(pkg, repo, prelim_commit, prelim_commit)
    if cr_problem:
        problems.append(cr_problem)
    # diagnose measures exactly the committed preliminary package:
    # the working tree must match that commit's tree file for file,
    # the one allowed difference being the manifest's recorded
    # preliminary_commit field itself (added by the record commit)
    tp = _preliminary_tree_problems(pkg, repo, prelim_commit)
    if tp:
        problems.append(tp)
    if row_input:
        # diagnose's own precondition: every row binding intact --
        # the batch's deviation disposition does not apply here
        problems.append("diagnose requires intact row inputs: "
                        + "; ".join(f"{rid} ({d})"
                                    for rid, (_c, d) in row_input.items()))
    if problems:
        print(json.dumps({"diagnose": "refused", "problems": problems}, ensure_ascii=True))
        return 1
    if getattr(args, "config", None):
        given = _load_json(args.config)
        if gc.config_hash(given) != gc.config_hash(_diagnostic_config()):
            print(json.dumps({"diagnose": "refused",
                              "problems": ["--config does not match the frozen "
                                            "diagnostic config"]}, ensure_ascii=True))
            return 1
    # the attempt log is a precondition, not a postscript (spec
    # 4.2): it must exist in the preliminary commit's tree, the
    # on-disk log must start with those committed bytes, and it must
    # be appendable -- a diagnostic whose attempt cannot be recorded
    # does not run at all (r71)
    log_path = attempts_log_path(args, pkg)
    lp = _diagnose_log_problem(pkg, repo, prelim_commit, log_path)
    if lp is None:
        try:
            with open(log_path, "a", encoding="utf-8"):
                pass
        except OSError:
            lp = "attempt log is not appendable (spec 4.2)"
    if lp is not None:
        print(json.dumps({"diagnose": "refused", "problems": [lp]},
                         ensure_ascii=True))
        return 1
    try:
        append_attempt(log_path,
                       {"kind": "diagnostic_start",
                        "preliminary_commit":
                            manifest.get("preliminary_commit")})
    except OSError:
        print(json.dumps({"diagnose": "refused",
                          "problems": ["attempt log append failed "
                                       "(spec 4.2)"]}, ensure_ascii=True))
        return 1
    diag, row_labels = run_diagnostics(rows, pkg, _diagnostic_config())
    _diag_out = getattr(args, "out", None) or os.path.join(pkg, "diagnostics.json")
    _write_json({"diagnostics": diag, "row_labels": row_labels,
                 "core_set_hash": core_set_hash(core_file_set()),
                 "diagnostic_config_hash": config_set_hashes()["diagnostic"]},
                _diag_out)
    append_attempt(log_path,
                   {"kind": "diagnostic",
                    "preliminary_commit": manifest.get("preliminary_commit"),
                    "diagnostics_sha256": gc.file_sha256(_diag_out)})
    print(json.dumps({"diagnose": "ok", "conditions": diag}, ensure_ascii=True))
    return 0


def _diagnose_log_problem(pkg, repo, prelim_commit, log_path):
    """Spec 4.2 gate for diagnose: the selected attempt log must be
    committed in the preliminary registration's tree and the on-disk
    log must begin with exactly those bytes (prefix rule)."""
    if not prelim_commit:
        return "no preliminary commit to bind the attempt log"
    rel = _repo_rel(log_path, repo)
    if rel.startswith(".."):
        return ("attempt log lies outside the registration repo; its "
                "committed bytes cannot be verified (spec 4.2)")
    r = subprocess.run(["git", "-C", repo, "show",
                        f"{prelim_commit}:{rel}"], capture_output=True)
    if r.returncode != 0:
        return ("attempt log does not exist in the preliminary "
                "commit's tree (spec 4.2: no committed log, no "
                "confirmatory diagnose)")
    if not os.path.isfile(log_path):
        return "attempt log file is missing on disk (spec 4.2)"
    with open(log_path, "rb") as f:
        disk = f.read()
    if not disk.startswith(r.stdout):
        return ("on-disk attempt log does not start with the bytes "
                "committed in the preliminary registration (spec 4.2)")
    return None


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



def _safe_dir(rid):
    """Collision-free, portable directory component for a row id
    (spec 2.9): percent-encode (UTF-8 bytes) every character outside
    [A-Za-z0-9.-], so distinct identifiers never map to the same
    output directory on any filesystem the batch runs on, Windows
    included (r70 escaped only %, _ and /; r71 completes the set)."""
    out = []
    for ch in rid:
        if ch.isascii() and (ch.isalnum() or ch in ".-"):
            out.append(ch)
        else:
            for b in ch.encode("utf-8"):
                out.append(f"%{b:02X}")
    s = "".join(out)
    if s.endswith((".", " ")):
        # Windows rejects (and silently strips) trailing periods
        # and spaces in directory names, which would alias two
        # distinct identifiers onto one directory (r88)
        s = s[:-1] + f"%{ord(s[-1]):02X}"
    return s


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
        _changed = _row_inputs_changed(row, base)
        if _changed:
            raise gc.GrainError(
                "registered_input_changed",
                f"row {row_id_of(row)}: registered input(s) changed "
                f"before the {kind} run: {', '.join(_changed)} "
                f"(spec 4.4)")
        cfg, nm_per_px, cal_source = variants[kind]
        out_dir = os.path.join(out_root, _safe_dir(row_id_of(row)), kind)
        code, summary, _res = _run_analyze_with_scale(
            img_path, cal_path, roi_path, cfg, nm_per_px, out_dir,
            primary=(row["role"] == "primary"))
        entries.append({
            "row_id": row_id_of(row), "run_kind": kind,
            "summary_sha256": gc.file_sha256(os.path.join(out_dir, "summary.json")),
            "labels_sha256": summary["labels_sha256"],
            "config_hash": gc.config_hash(cfg),
            "calibration_source": cal_source,
            "dir": os.path.relpath(out_dir, out_root).replace(os.sep, "/"),
            "measured": _condition_panel_value(summary, row),
        })
    return entries


def _run_analyze_with_scale(image_path, cal_path, roi_path, cfg, nm_per_px, out_dir,
                            primary=True, cal_values=None):
    """run_analyze with an explicit nm_per_px (perturbation variants).

    The sidecar is still validated for binding; the scale override is the
    frozen perturbation mechanism, recorded in the summary's calibration.
    cal_values=(u, method, bar_px) replaces the sidecar computation for
    the dataset-default path, whose file has no image binding to check.
    """
    _clear_run_artifacts(out_dir,
                          inputs=(image_path, cal_path, roi_path))
    for pth in (image_path, cal_path, roi_path):
        if not os.path.isfile(pth):
            raise gc.GrainError("missing_input", f"input file not found: {pth}")
    os.makedirs(out_dir, exist_ok=True)
    # the effective scale must satisfy the section 2.2 rule (finite,
    # positive) no matter which path supplied it -- sidecar, dataset
    # default, or an explicit override (an unchecked override of -2.5
    # otherwise yields a negative Lbar reported as ok)
    if not (isinstance(nm_per_px, (int, float))
            and math.isfinite(float(nm_per_px)) and float(nm_per_px) > 0):
        raise gc.GrainError("bad_calibration",
                            f"effective nm_per_px must be finite and "
                            f"positive, got {nm_per_px!r}")
    image_sha = _image_sha256(image_path)
    gray = gc.load_image_gray(image_path)
    H, W = gray.shape
    cal_doc = _load_json(cal_path)
    if cal_values is not None:
        u, method, bar_px = cal_values
    else:
        _nm, u, method, bar_px = gc.compute_calibration(cal_doc, image_sha, W, H)
    roi_doc = _load_json(roi_path)
    if not isinstance(roi_doc, dict):
        raise gc.GrainError("bad_roi",
                            "ROI input must be a JSON object")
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
    # the groove mask is persisted and bound into the run_id (spec
    # 2.5, v81): the audit view recomputes every groove-excluded area
    # and gate membership from labels + mask, so the estimand itself
    # is authenticated rather than trusted from the summary text
    import tifffile as _tf
    _mbuf = io.BytesIO()
    _tf.imwrite(_mbuf, res["groove_mask"].astype(np.uint8))
    with open(os.path.join(out_dir, "groove_mask.tif"), "wb") as f:
        f.write(_mbuf.getvalue())
    groove_hash = gc.labels_canonical_hash(
        res["groove_mask"].astype(np.uint8))
    cfg_h = gc.config_hash(cfg)
    core_h = core_set_hash(core_file_set())
    eff_cal_h = gc.effective_calibration_hash(nm_per_px, u, method)
    roi_h = gc.file_sha256(roi_path)
    # run_id (spec 2.3): SHA-256 over the plain concatenation of the
    # seven component hashes -- each is a fixed-length 64-char hex
    # string, so the concatenation is unambiguous without separators
    run_id = gc.sha256_hex("".join(
        [image_sha, roi_h, eff_cal_h, cfg_h, core_h, labels_hash,
         groove_hash]
    ).encode("ascii"))
    summary = {
        "run_id": run_id,
        "experiment_identity": {"core_set": core_file_set(), "core_set_hash": core_h,
                                "config_hash": cfg_h, "libraries": library_versions(),
                                "runtime": runtime_record()},
        "image": {"path": os.path.basename(image_path),
                  "given_path": image_path, "sha256": image_sha,
                  "width": W, "height": H},
        "roi": {"file_sha256": roi_h, "rect": list(rect),
                "given_path": roi_path},
        "warnings": (["short_scale_bar"]
                     if bar_px is not None and bar_px < 50.0
                     else []),
        "calibration": {"nm_per_px": nm_per_px, "u": u, "method": method,
                        "bar_px": bar_px, "file_sha256": gc.file_sha256(cal_path),
                        "effective_hash": eff_cal_h},
        "config": cfg,
        "pixel_aspect": "square",
        "groove_area_fraction": res["groove_area_fraction"],
        "n_all": res["n_all"], "operating_range": res["operating_range"],
        "ecd": res["ecd"], "lbar": res["lbar"],
        "audit": {"pre": res["ecd"], "post": res["ecd"], "n_excluded": 0},
        "labels_sha256": labels_hash,
        "groove_mask_sha256": groove_hash, "status": res["status"],
        "grains": [{"grain_label": g["grain_label"], "ecd_nm": g["ecd_nm"],
                    "area_nm2": g["area_nm2"],
                    "touches_border": g["touches_border"],
                    "used": g["used"]} for g in res["grains"]],
    }
    # grains.csv (same contract as analyze)
    grains_path = os.path.join(out_dir, "grains.csv")
    with open(grains_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["grain_label", "area_nm2", "ecd_nm", "feret_diameter_max",
                    "axis_major_length", "axis_minor_length", "centroid_x_px",
                    "centroid_y_px", "solidity", "touches_border", "used", "risk_flags"])
        _flags = _grain_flags(res)
        for g in res["grains"]:
            flags = _flags[g["grain_label"]]
            w.writerow([g["grain_label"], g["area_nm2"], g["ecd_nm"],
                        g["feret_diameter_max"], g["axis_major_length"],
                        g["axis_minor_length"], g["centroid_x_px"], g["centroid_y_px"],
                        g["solidity"], g["touches_border"], g["used"], ";".join(flags)])
    # the summary is written LAST: its presence certifies a complete
    # run, so a failure anywhere above leaves no summary (r112)
    _write_json(summary, os.path.join(out_dir, "summary.json"))
    code = 0 if res["status"] == "ok" else 2
    return code, summary, res


def _grain_flags(res):
    """The grains.csv risk_flags rule (spec 2.5/2.9): one
    implementation for the writer and for finalize's full-table
    authentication (r87)."""
    med = res["ecd"]["border_excluded"]["median"]
    sols = sorted(g["solidity"] for g in res["grains"]
                  if g["used"] and not g["touches_border"]
                  and g["solidity"] is not None)
    sol_cut = float(np.percentile(sols, 10)) if sols else None
    out = {}
    for g in res["grains"]:
        flags = []
        if g["used"] and not g["touches_border"]:
            if med and g["ecd_nm"] > 1.8 * med:
                flags.append("large")
            if med and g["ecd_nm"] < 0.4 * med:
                flags.append("small")
            if sol_cut is not None and g["solidity"] is not None \
                    and g["solidity"] < sol_cut:
                flags.append("low_solidity")
        out[g["grain_label"]] = flags
    return out


def _condition_panel_value(summary, row):
    """The registered statistic's value from one panel summary (or None)."""
    if row["statistic"] == "mean_ecd":
        block = summary["ecd"][row["population"]]
        return block["mean"] if block["status"] == "ok" else None
    block = summary["lbar"]
    return block["lbar_nm"] if block["status"] == "ok" else None


def _package_files_match_commit(pkg_dir, repo, commit, exclude_paths=()):
    problems = []
    excluded = {os.path.abspath(p) for p in exclude_paths if p}
    pkg_rel = _repo_rel(pkg_dir, repo)
    prefix = "" if pkg_rel in ("", ".") else pkg_rel + "/"
    seen_repo = set()
    for dirpath, dirs, files in os.walk(pkg_dir):
        dirs[:] = [d for d in dirs if d != ".git"]
        for fn in files:
            full = os.path.join(dirpath, fn)
            if os.path.abspath(full) in excluded:
                continue
            rel_repo = _repo_rel(full, repo)
            seen_repo.add(rel_repo)
            r = subprocess.run(["git", "-C", repo, "show", f"{commit}:{rel_repo}"],
                               capture_output=True)
            if r.returncode != 0:
                problems.append(f"{rel_repo}: not present in commit {commit[:8]}")
            elif hashlib.sha256(r.stdout).hexdigest() != _safe_sha256(full):
                problems.append(f"{rel_repo}: content differs from commit {commit[:8]}")
    # the reverse direction: a file committed in the tree but deleted
    # from the submitted directory is equally a mismatch -- a
    # one-directional walk certified incomplete artifact sets (r67)
    excluded_repo = {_repo_rel(p, repo) for p in exclude_paths if p}
    r = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only",
                        commit], capture_output=True, text=True)
    if r.returncode != 0:
        problems.append(f"cannot list commit {commit[:8]} tree")
    else:
        for line in r.stdout.splitlines():
            if prefix and not line.startswith(prefix):
                continue
            if line in seen_repo or line in excluded_repo:
                continue
            problems.append(f"{line}: present in commit {commit[:8]} "
                            f"but missing from the submitted tree")
    return problems


def _attestation_fields(path):
    """Load an attestation JSON document (it lives OUTSIDE the package
    it certifies). Returns the dict, or None when unreadable."""
    if not path or not os.path.isfile(path):
        return None
    try:
        doc = _load_json(path)
    except Exception:
        return None
    return doc if isinstance(doc, dict) else None


def _git_show_bytes(repo, commit, rel_repo):
    r = subprocess.run(["git", "-C", repo, "show", f"{commit}:{rel_repo}"],
                       capture_output=True)
    return r.stdout if r.returncode == 0 else None


def _preliminary_tree_problems(pkg_dir, repo, prelim_content_commit):
    """Diagnose-time binding (spec 4.1, r67): diagnosis measures the
    committed preliminary registration, not whatever the working
    tree happens to hold -- every package file must equal the
    preliminary content commit's bytes, with one allowed difference:
    the disk manifest may carry the preliminary_commit field the
    record commit added. Returns a problem string or None."""
    if not prelim_content_commit:
        return "no preliminary commit recorded for the diagnose binding"
    pkg_rel = _repo_rel(pkg_dir, repo)
    prefix = "" if pkg_rel in ("", ".") else pkg_rel + "/"
    committed = {}
    r = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only",
                        prelim_content_commit], capture_output=True, text=True)
    if r.returncode != 0:
        return "cannot list the preliminary commit tree"
    for line in r.stdout.splitlines():
        if line.startswith(prefix):
            committed[line[len(prefix):]] = line
    seen = set()
    for root, _dirs, files in os.walk(pkg_dir):
        for name in files:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, pkg_dir).replace(os.sep, "/")
            seen.add(rel)
            data = open(full, "rb").read()
            raw = _git_show_bytes(repo, prelim_content_commit,
                                  prefix + rel)
            if raw is None:
                return (f"package file {rel} is not in the preliminary "
                        f"commit -- diagnose measures the committed "
                        f"registration only (spec 4.1)")
            if rel == "manifest.json":
                try:
                    d_disk = json.loads(data.decode("utf-8"))
                    d_com = json.loads(raw.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    return "manifest.json is not valid JSON"
                d_disk.pop("preliminary_commit", None)
                d_com.pop("preliminary_commit", None)
                if d_disk != d_com:
                    return ("manifest.json differs from the preliminary "
                            "commit beyond the recorded preliminary_commit "
                            "field (spec 4.1)")
            elif data != raw:
                return (f"package file {rel} differs from the preliminary "
                        f"commit (spec 4.1)")
    for rel in committed:
        if rel not in seen:
            return (f"committed package file {rel} is missing from the "
                    f"working tree (spec 4.1)")
    return None


def _closing_transition_problems(pkg_dir, repo, prelim_commit, closing_commit):
    """Spec 4.2 enumerated closing transitions, enforced tree-to-tree
    between the preliminary CONTENT commit and the closing commit:
    the package may change ONLY by (i) diagnostics.json added,
    (ii) manifest.json gaining attempts_log_sha256 (its
    preliminary_commit field was added by the record commit, between
    the two), (iii) registration_index.json gaining the diagnostics
    (and candidate-register) digest entries, (iv) attempts.jsonl
    growing by prefix extension, plus registration.csv appearing with
    bytes identical to preliminary_registration.csv. Every other file
    -- images, ROIs, calibrations, roles, reported values -- must be
    byte-identical; any other difference means the closing
    registration is not the registration that was diagnosed."""
    problems = []
    if not prelim_commit or not closing_commit:
        return ["closing transition check needs both the preliminary "
                "and the closing commit"]
    # the preliminary must be an ANCESTOR of the closing commit
    # (spec 4.2): tree-content equality alone would let an unrelated
    # history with byte-compatible trees pose as this registration's
    # closing (r79)
    if repo and not git_is_ancestor(repo, prelim_commit, closing_commit):
        problems.append(
            "preliminary registration commit is not an ancestor of "
            "the closing registration commit (spec 4.2)")
    pkg_rel = _repo_rel(pkg_dir, repo)
    if pkg_rel == ".":
        pkg_rel = ""

    def tree_files(commit):
        r = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only",
                            commit], capture_output=True, text=True)
        if r.returncode != 0:
            return None
        prefix = (pkg_rel + "/") if pkg_rel else ""
        return {line[len(prefix):] for line in r.stdout.splitlines()
                if line.startswith(prefix)}

    def show(commit, rel):
        path = f"{pkg_rel}/{rel}" if pkg_rel else rel
        return _git_show_bytes(repo, commit, path)

    pre, clo = tree_files(prelim_commit), tree_files(closing_commit)
    if pre is None or clo is None:
        return ["cannot list the preliminary or closing tree"]
    added = clo - pre
    removed = pre - clo
    allowed_added = {"diagnostics.json", "registration.csv"}
    for rel in sorted(added - allowed_added):
        problems.append(f"closing adds an unlisted file: {rel}")
    for rel in sorted(removed):
        problems.append(f"closing removes a preliminary file: {rel}")
    for rel in sorted(pre & clo):
        a, b = show(prelim_commit, rel), show(closing_commit, rel)
        if a is None or b is None:
            problems.append(f"{rel}: unreadable in one of the two commits")
            continue
        if a == b:
            continue
        if rel == "attempts.jsonl":
            if not b.startswith(a):
                problems.append("attempts.jsonl is not a prefix extension "
                                "of the preliminary log")
        elif rel == "manifest.json":
            try:
                ma, mb = json.loads(a), json.loads(b)
                mb2 = {k: v for k, v in mb.items()
                       if k not in ("attempts_log_sha256", "preliminary_commit")}
                ma2 = {k: v for k, v in ma.items()
                       if k != "preliminary_commit"}
                if ma2 != mb2:
                    problems.append("manifest.json changes beyond the "
                                    "enumerated closing transitions")
            except Exception:
                problems.append("manifest.json differs and is not parseable")
        elif rel == "registration_index.json":
            try:
                ia, ib = json.loads(a), json.loads(b)
                ib2 = {k: v for k, v in ib.items()
                       if k not in ("diagnostics", "candidate_register", "digest")}
                ia2 = {k: v for k, v in ia.items() if k != "digest"}
                if ia2 != ib2:
                    problems.append("registration_index.json changes beyond "
                                    "the diagnostics digest addition")
            except Exception:
                problems.append("registration_index.json differs and is "
                                "not parseable")
        else:
            problems.append(f"{rel}: differs between the preliminary and "
                            f"closing commits (not an enumerated transition)")
    if "registration.csv" in added:
        a = show(prelim_commit, "preliminary_registration.csv")
        b = show(closing_commit, "registration.csv")
        if a is None or b is None or a != b:
            problems.append("registration.csv is not byte-identical to "
                            "preliminary_registration.csv")
    return problems


def registration_index_digest(pkg_dir, rows, manifest, closing=True):
    payload = {
        "registration_csv": _safe_sha256(os.path.join(
            pkg_dir, "registration.csv" if closing else "preliminary_registration.csv")),
        "inventory": _safe_sha256(os.path.join(pkg_dir, "condition_inventory.csv"))
                     if os.path.isfile(os.path.join(pkg_dir, "condition_inventory.csv")) else None,
        "core_set_hash": manifest.get("core_set_hash"),
        "config_set": manifest.get("config_set"),
        "inputs": {row_id_of(r): {"image": r["image_sha256"], "roi": r["roi_sha256"],
                                  "calibration": r["calibration_sha256"]}
                   for r in rows if r["role"] != "excluded"},
    }
    # the precision derivation path of every measured row is part
    # of the registration record (spec 2.9, r111): bound by this
    # digest like every other payload field
    _pp = {}
    for _r in rows:
        if _r["role"] == "excluded":
            continue
        if (_r.get("reported_source") or "printed").strip() == "digitized":
            _pp[row_id_of(_r)] = "digitization_uncertainty"
            continue
        try:
            _pp[row_id_of(_r)] = derive_precision(
                _r["reported_verbatim"], _r["reported_unit"])[1]
        except gc.GrainError:
            _pp[row_id_of(_r)] = None
    payload["precision_paths"] = _pp
    if closing:
        cand = os.path.join(pkg_dir, "candidate_register.csv")
        diag = os.path.join(pkg_dir, "diagnostics.json")
        payload["candidate_register"] = _safe_sha256(cand) if os.path.isfile(cand) else None
        payload["diagnostics"] = _safe_sha256(diag) if os.path.isfile(diag) else None
    return gc.sha256_hex(gc.canonical_json_bytes(payload)), payload


def cmd_batch(args):
    pkg = args.registration
    if getattr(args, "config", None):
        supplied = _load_json(args.config)
        if gc.config_hash(supplied) != config_set_hashes()["primary"]:
            raise gc.GrainError("batch_config_not_frozen",
                                "batch executes only the frozen standard "
                                "config set; the supplied config differs")
    rows, manifest, problems, row_input = load_registration(pkg, phase="closing", bar_only=True)
    problems += verify_g1_report(manifest, pkg)
    problems += verify_lock(manifest, pkg)
    problems += verify_config_set(manifest)
    repo = _repo_root(pkg)
    # registration_commit is sourced from the registration ATTESTATION,
    # never from the package manifest: the closing manifest sits
    # inside the closing commit's tree and cannot name that commit (a
    # commit cannot contain its own hash), and the enumerated closing
    # transitions (spec 4.2) include no such field. The attestation
    # lives outside the package precisely to carry the identity.
    att_doc = _attestation_fields(getattr(args, "registration_attestation", None))
    reg_commit = att_doc.get("registration_commit") if att_doc else None
    expected_idx_sha = None
    if not reg_commit:
        problems.append("registration attestation does not name a "
                        "registration_commit")
    else:
        if not git_commit_reachable_from_remote(repo, reg_commit, manifest.get("remote_url")):
            problems.append("registration commit is not reachable from a remote")
        # row input files are governed by the row-level deviation
        # disposition (spec 4.4), not by the frame tree match: a
        # changed image is that row's deviation, not a batch refusal
        _row_inputs = [os.path.join(pkg, r[f]) for r in rows
                       for f in ("image_path", "roi_file",
                                 "calibration_file",
                                 "second_calibration_file")
                       if (r.get(f) or "").strip()]
        problems += _package_files_match_commit(
            pkg, repo, reg_commit, exclude_paths=_row_inputs)
        problems += _closing_transition_problems(
            pkg, repo, manifest.get("preliminary_commit"), reg_commit)
        idx_rel = _repo_rel(os.path.join(pkg, "registration_index.json"),
                            repo)
        committed_idx = _git_show_bytes(repo, reg_commit, idx_rel)
        if committed_idx is not None:
            expected_idx_sha = hashlib.sha256(committed_idx).hexdigest()
    rh_problem = remote_host_problem(manifest)
    if rh_problem:
        problems.append(rh_problem)
    uw_problem = url_rewrite_problem(repo)
    if uw_problem:
        problems.append(uw_problem)
    ep_problem = expansion_protocol_problem(
        manifest, pkg, repo=repo,
        prelim_commit=manifest.get("preliminary_commit"))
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
    if not isinstance(tsa, dict):
        tsa = {}
    idx_path = os.path.join(pkg, "registration_index.json")
    _cf_rel = tsa.get("cert_file", "")
    cert_path = os.path.join(
        pkg, _cf_rel if isinstance(_cf_rel, str) else "")
    tok_path = getattr(args, "registration_token", None) or os.path.join(pkg, "registration_token.tsr")
    att_path = getattr(args, "registration_attestation", None)
    if not os.path.isfile(idx_path):
        problems.append("registration_index.json missing")
    att_prob, _t = attestation_problem(
        tok_path, att_path, cert_path,
        {"registration_commit": reg_commit,
         "index_sha256": expected_idx_sha})
    if att_prob:
        problems.append(f"registration attestation: {att_prob}")
    att_log_prob = attempts_log_problem(attempts_log_path(args, pkg), manifest, pkg, repo)
    if att_log_prob:
        problems.append(att_log_prob)
    att_prefix_prob = attempts_prefix_problem(
        attempts_log_path(args, pkg), repo, manifest.get("preliminary_commit"))
    if att_prefix_prob:
        problems.append(att_prefix_prob)
    att_commit_prob = attempts_log_committed_problem(
        attempts_log_path(args, pkg), repo, reg_commit)
    if att_commit_prob:
        problems.append(att_commit_prob)
    # section 4.1 closure predicate: without two primary papers,
    # three numeric primary conditions, both an ECD and an
    # intercept primary, and an evaluable primary trend pair, the
    # batch has no route to PASS -- refuse before any measurement
    # is consumed (Codex r87 MINOR)
    _prim = [r for r in rows if r.get("role") == "primary"]
    if len({r["paper_id"] for r in _prim}) < 2:
        problems.append("batch closure predicate unmet: fewer "
                        "than two primary papers (spec 4.1)")
    if len({(r["paper_id"], r["condition_id"]) for r in _prim}) < 3:
        problems.append("batch closure predicate unmet: fewer "
                        "than three numeric primary conditions "
                        "(spec 4.1)")
    if not any(r.get("statistic") == "mean_ecd" for r in _prim):
        problems.append("batch closure predicate unmet: no ECD "
                        "primary (spec 4.1)")
    if not any(r.get("statistic") == "intercept" for r in _prim):
        problems.append("batch closure predicate unmet: no "
                        "intercept primary (spec 4.1)")
    _series = {}
    for r in _prim:
        _series.setdefault((r["paper_id"], r.get("series_id")),
                           []).append(r)
    if not any(_trend_pair_evaluable(v) for v in _series.values()):
        problems.append("batch closure predicate unmet: no "
                        "evaluable primary trend pair (spec 4.1)")
    _targets = [os.path.join(args.out, "results_manifest.json")]
    _targets += [os.path.join(args.out, _safe_dir(row_id_of(_r)))
                 for _r in rows]
    _pf = manifest.get("parent_files")
    _parents = ([os.path.join(pkg, _v) for _v in _pf.values()
                 if isinstance(_v, str)] if isinstance(_pf, dict)
                else [])
    _hits = _registered_inputs_under(rows, pkg, _targets,
                                     extra_paths=_parents)
    if _hits:
        problems.append(
            "batch output cleanup would delete registered input(s): "
            + ", ".join(sorted(set(_hits)))
            + " (input_output_alias)")
    if problems:
        print(json.dumps({"batch": "refused", "problems": problems}, ensure_ascii=True))
        return 1
    out_root = args.out
    os.makedirs(out_root, exist_ok=True)
    _stale = os.path.join(out_root, "results_manifest.json")
    if os.path.isfile(_stale):
        # an aborted re-run must not leave a previous batch's manifest
        # behind as if it were this run's output (spec 2.9, v58)
        try:
            os.remove(_stale)
        except OSError as _se:
            raise SystemExit(
                f"batch aborted: cannot remove stale results "
                f"manifest: {_se}")
    # a rerun also clears every registered row's output directory:
    # a row that becomes a deviation on this run must leave NO
    # artifacts behind -- the contract is that a deviated row's
    # summary/label outputs do not exist (spec 2.9, r75)
    import shutil as _shutil
    for _row in rows:
        _rd = os.path.join(out_root, _safe_dir(row_id_of(_row)))
        if os.path.isdir(_rd):
            try:
                _shutil.rmtree(_rd)
            except OSError as _ce:
                raise SystemExit(
                    f"batch aborted: cannot clear stale output "
                    f"for row {row_id_of(_row)}: {_ce}")
    entries = []
    deviations = []
    for row in rows:
        if row["role"] == "excluded":
            continue
        if row_id_of(row) in row_input:
            # row-level input deviation (spec 4.4): recorded for the
            # judge as this row's single deviation entry; the batch
            # proceeds with the remaining rows
            code, detail = row_input[row_id_of(row)]
            deviations.append({"row_id": row_id_of(row), "code": code,
                               "detail": detail})
            continue
        try:
            entries += _run_variants(row, pkg, out_root)
        except gc.GrainError as e:
            # a row that cannot be executed under the registered inputs
            # is a protocol deviation (spec 4.3 stage C), recorded for
            # the judge — it does not abort the rest of the batch.
            # A deviation row has no artifacts by contract (spec
            # 2.9): variants completed before the failure are removed
            # (r106), or finalize would refuse this batch outright.
            _row_out = os.path.join(
                out_root, _safe_dir(row_id_of(row)))
            shutil.rmtree(_row_out, ignore_errors=True)
            if os.path.exists(_row_out):
                # a deviation row whose artifacts cannot be removed
                # would make this batch unfinalizable (r109): the
                # batch aborts instead of certifying a doomed output
                raise SystemExit(
                    f"batch aborted: cannot remove partial output "
                    f"for deviated row {row_id_of(row)}")
            deviations.append({"row_id": row_id_of(row),
                               "code": _deviation_code(e),
                               "detail": f"{e.code}: {e.message}"})
        except Exception as ex:
            # a hard error (spec 4.4): the batch aborts as a whole
            # and writes no results manifest; the failed row's
            # partial output is removed and the failure is reported
            # as a message, not a traceback (r105)
            _row_out = os.path.join(
                out_root, _safe_dir(row_id_of(row)))
            shutil.rmtree(_row_out, ignore_errors=True)
            _left = (" (partial output could not be removed)"
                     if os.path.exists(_row_out) else "")
            raise SystemExit(
                f"batch aborted: unexpected {type(ex).__name__} "
                f"in row {row_id_of(row)}: {ex}{_left}")
    results_manifest = {
        "registration_commit": reg_commit,
        "core_set": core_file_set(), "core_set_hash": core_set_hash(core_file_set()),
        "config_set": config_set_hashes(),
        "entries": entries,
        "deviations": deviations,
        "findings_sha256": None,
    }
    _write_json(results_manifest, os.path.join(out_root, "results_manifest.json"))
    print(json.dumps({"batch": "executed", "entries": len(entries)}, ensure_ascii=True))
    return 0




def _summary_shape_problems(s):
    """Spec 2.9 (v94): every leaf the finalize comparisons consume
    must exist with the right type -- ECD population blocks
    (status/N/mean/median/sd), the intercept block, and every
    grain record. Returns a list of problems (empty = well
    formed). Behavioral counterpart of the loader's container
    guard; the reviewer's payload {ecd pops {}, lbar {},
    grains [{}]} must be refused here, never crash downstream."""
    probs = []
    ecd = s.get("ecd") or {}
    for pop in ("border_excluded", "border_included"):
        blk = ecd.get(pop)
        if not isinstance(blk, dict):
            probs.append(f"ecd.{pop} is not an object")
            continue
        if not isinstance(blk.get("status"), str):
            probs.append(f"ecd.{pop}.status is not a string")
        if not isinstance(blk.get("N"), int) \
                or isinstance(blk.get("N"), bool):
            probs.append(f"ecd.{pop}.N is not an integer")
        for f_ in ("mean", "median", "sd"):
            if f_ not in blk:
                probs.append(f"ecd.{pop}.{f_} is missing")
                continue
            v = blk.get(f_)
            if v is not None and (isinstance(v, bool)
                                  or not isinstance(v, (int, float))):
                probs.append(f"ecd.{pop}.{f_} is not numeric/null")
    lbar = s.get("lbar")
    if not isinstance(lbar, dict):
        probs.append("lbar is not an object")
    else:
        if not isinstance(lbar.get("status"), str):
            probs.append("lbar.status is not a string")
        for f_ in ("line_count", "segment_total"):
            if not isinstance(lbar.get(f_), int) \
                    or isinstance(lbar.get(f_), bool):
                probs.append(f"lbar.{f_} is not an integer")
        for f_ in ("lbar_nm", "line_length_total"):
            if f_ not in lbar:
                probs.append(f"lbar.{f_} is missing")
                continue
            v = lbar.get(f_)
            if v is not None and (isinstance(v, bool)
                                  or not isinstance(v, (int, float))):
                probs.append(f"lbar.{f_} is not numeric/null")
    if not isinstance(s.get("n_all"), int) \
            or isinstance(s.get("n_all"), bool):
        probs.append("n_all is not an integer")
    _gaf = s.get("groove_area_fraction")
    if isinstance(_gaf, bool) or not isinstance(_gaf, (int, float)):
        probs.append("groove_area_fraction is not numeric")
    grains = s.get("grains")
    if not isinstance(grains, list):
        probs.append("grains is not a list")
    else:
        for g in grains:
            if not isinstance(g, dict):
                probs.append("a grain record is not an object")
                break
            if not isinstance(g.get("grain_label"), int) \
                    or isinstance(g.get("grain_label"), bool):
                probs.append("a grain record label is not an integer")
                break
            bad = False
            for f_ in ("ecd_nm", "area_nm2"):
                if f_ not in g:
                    probs.append(f"a grain record {f_} is missing")
                    bad = True
                    break
                v = g.get(f_)
                if v is not None and (isinstance(v, bool)
                                      or not isinstance(v, (int, float))):
                    probs.append(f"a grain record {f_} is not "
                                 f"numeric/null")
                    bad = True
                    break
            if bad:
                break
            if not isinstance(g.get("touches_border"), bool) \
                    or not isinstance(g.get("used"), bool):
                probs.append("a grain record flag is not boolean")
                break
    return probs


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
    _seen_findings = set()
    fsha = results.get("findings_sha256")
    if fsha is None:
        return problems, deviations
    fpath = os.path.join(results_dir, "eligibility_findings.json")
    if not os.path.isfile(fpath) or _safe_sha256(fpath) != fsha:
        problems.append("eligibility findings file missing or hash mismatch")
        return problems, deviations
    try:
        fdoc = _load_json(fpath)
    except gc.GrainError:
        problems.append("eligibility findings file unreadable")
        return problems, deviations
    if not isinstance(fdoc, dict) \
            or not isinstance(fdoc.get("findings"), list):
        problems.append("eligibility findings document is "
                        "malformed")
        return problems, deviations
    for f in fdoc.get("findings") or []:
        if not isinstance(f, dict) or not all(
                isinstance(f.get(_k), str) and f.get(_k)
                for _k in ("paper_id", "condition_id", "detail")):
            problems.append(
                "eligibility finding entry is malformed (paper_id, "
                "condition_id and detail are required strings)")
            continue
        key = (f["paper_id"], f["condition_id"])
        if f.get("criterion") not in ("grooves_continuous", "full_coverage"):
            problems.append(f"eligibility finding for {key} lacks a valid "
                            "criterion (spec 4.4)")
            continue
        if not isinstance(f.get("note"), str) \
                or not f.get("note").strip():
            problems.append(f"eligibility finding for {key} has no "
                            f"observation note (spec 4.4)")
        valid = [e["labels_sha256"] for e in entries
                 if e["row_id"].startswith(f"{key[0]}/{key[1]}/")
                 and e["run_kind"] == "primary"]
        if f["detail"] not in valid:
            problems.append(f"eligibility finding for {key} is not bound to "
                            "an executed primary labels hash")
        elif (key, f.get("criterion")) in _seen_findings:
            problems.append(f"duplicate eligibility finding for {key}")
        else:
            _seen_findings.add((key, f.get("criterion")))
            deviations.setdefault(key, set()).add(
                "eligibility_deviation")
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
    if not isinstance(manifest, dict) \
            or not isinstance(manifest.get("entries"), list) \
            or any(not isinstance(e, dict)
                   or not isinstance(e.get("row_id"), str)
                   or not isinstance(e.get("labels_sha256"), str)
                   or not isinstance(e.get("run_kind"), str)
                   for e in manifest.get("entries") or []):
        print(json.dumps({"findings": "refused",
                          "reason": "results manifest is malformed"},
                         ensure_ascii=True))
        return 1
    key_prefix = f"{args.paper}/{args.condition}/"
    labels = [e["labels_sha256"] for e in manifest.get("entries") or []
              if e["row_id"].startswith(key_prefix)
              and e["run_kind"] == "primary"]
    if not labels:
        print(json.dumps({"findings": "refused",
                          "reason": "condition has no executed primary run "
                                    "in the results manifest"},
                         ensure_ascii=True))
        return 1
    fpath = os.path.join(rdir, "eligibility_findings.json")
    doc = ({"findings": []} if not os.path.isfile(fpath)
           else _load_json(fpath))
    if not isinstance(doc, dict) \
            or not isinstance(doc.get("findings"), list):
        print(json.dumps({"findings": "refused",
                          "reason": "eligibility findings document "
                                    "is malformed"},
                         ensure_ascii=True))
        return 1
    if any(not isinstance(f, dict)
           or not isinstance(f.get("paper_id"), str)
           or not isinstance(f.get("condition_id"), str)
           or not isinstance(f.get("criterion"), str)
           or not isinstance(f.get("detail"), str)
           or not isinstance(f.get("note"), str)
           for f in doc["findings"]):
        print(json.dumps({"findings": "refused",
                          "reason": "eligibility findings entries "
                                    "are malformed"},
                         ensure_ascii=True))
        return 1
    if any(f["paper_id"] == args.paper and f["condition_id"] == args.condition
           and f.get("criterion") == args.criterion
           for f in doc["findings"]):
        print(json.dumps({"findings": "refused",
                          "reason": "finding already recorded for the "
                                    "condition and criterion"},
                         ensure_ascii=True))
        return 1
    if not (getattr(args, "note", "") or "").strip():
        print(json.dumps({"findings": "refused",
                          "reason": "an eligibility finding requires an "
                                    "observation note (--note)"},
                         ensure_ascii=True))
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
                     ensure_ascii=True))
    return 0

# ------------------------------------------------------------------- judging

def _panel_measurement(summary, row):
    # a summary whose analysis TERMINATED (top-level status is a
    # no-result reason) is not a panel with an empty gated
    # population: spec 4.2 ends the whole condition as no_result.
    # The distinction rides on this flag through every aggregate
    # (r74 CRITICAL)
    # completion vocabulary of the frozen core: "ok" and "partial"
    # (a completed analysis in which some block is below its floor
    # -- e.g. ECD reportable with insufficient intercepts, or panels
    # that must pool) are COMPLETED; the core's terminations carry
    # status "no_grains_detected" with a reason. A summary WITHOUT a
    # status is not a production summary at all -- it fails closed
    # as a termination, like any unknown status (r75, r76)
    no_result = summary.get("status") not in ("ok", "partial")
    if row["statistic"] == "mean_ecd":
        out = {"no_result": no_result}
        grains = summary.get("grains") or []
        for pop in ("border_excluded", "border_included"):
            b = summary["ecd"][pop]
            if b["status"] == "ok":
                mean = b["mean"]
            else:
                # the summary block suppresses a sub-threshold
                # population, but the PANEL statistic exists whenever
                # grains do -- pooled conditions report on the pooled
                # total (spec 4.3 B2), so the panel mean is derived
                # from the grain list here and the N >= 30 decision is
                # made once, at the condition level (stage A)
                vals = [g["ecd_nm"] for g in grains
                        if g["used"] and (pop == "border_included"
                                          or not g["touches_border"])]
                mean = (sum(vals) / len(vals)) if vals else None
            out[pop] = {"mean": mean, "n": b["N"]}
        return out
    b = summary["lbar"]
    val = b["lbar_nm"] if b["status"] == "ok" else (
        b["line_length_total"] / b["segment_total"]
        if b["segment_total"] else None)
    return {"lbar": val, "no_result": no_result,
            "segments": b["segment_total"], "length": b["line_length_total"]}


def _aggregate(panels, row):
    """Condition value from panel measurements, registered aggregation."""
    agg = row["aggregation"]
    if agg == "multi_field_unknown":
        return None
    if any(p.get("no_result") for p in panels):
        return None
    if row["statistic"] == "mean_ecd":
        pop = row["population"]
        vals = [p[pop] for p in panels]
        if agg == "multi_field_pooled":
            # pooled = the pooled total (spec 4.3 B2): a panel whose
            # gated population is empty contributes zero objects --
            # the same semantics the calibration envelope uses. A
            # panel with a count but no mean is an inconsistent
            # summary and poisons the value (r73)
            if any(v["mean"] is None and v["n"] for v in vals):
                return None
            tot_n = sum(v["n"] for v in vals)
            return (sum((v["mean"] or 0.0) * v["n"] for v in vals)
                    / tot_n) if tot_n else None
        if any(v["mean"] is None for v in vals):
            return None
        return sum(v["mean"] for v in vals) / len(vals)
    vals = [p for p in panels]
    if agg == "multi_field_pooled":
        if any(v["lbar"] is None and v["segments"] for v in vals):
            return None
        tot_s = sum(v["segments"] for v in vals)
        return sum(v["length"] for v in vals) / tot_s if tot_s else None
    if any(v["lbar"] is None for v in vals):
        return None
    return sum(v["lbar"] for v in vals) / len(vals)


def _aggregate_population(panels, row, pop):
    if any(p.get("no_result") for p in panels):
        return None
    vals = [p[pop] for p in panels]
    agg = row["aggregation"]
    if agg == "multi_field_pooled":
        if any(v["mean"] is None and v["n"] for v in vals):
            return None
        tot_n = sum(v["n"] for v in vals)
        return (sum((v["mean"] or 0.0) * v["n"] for v in vals)
                / tot_n) if tot_n else None
    if any(v["mean"] is None for v in vals):
        return None
    if agg == "multi_field_unknown":
        return None
    return sum(v["mean"] for v in vals) / len(vals)


def _reportable(panels, row):
    """The condition-level reporting floor (spec 2.3/2.4), applied
    consistently to every aggregate a verdict touches -- primary,
    alternative-population and variant alike (r69: reconstructed
    panel means once let sub-floor variants and alternative
    populations judge as if reported). Pooled conditions judge the
    pooled total; every other aggregation needs each panel at the
    floor (30 grains / 50 segments)."""
    if row["statistic"] == "mean_ecd":
        pop = row["population"]
        ns = [p[pop]["n"] for p in panels]
        rep = sum(ns) if row["aggregation"] == "multi_field_pooled" \
            else (min(ns) if ns else 0)
        return rep >= 30
    segs = [p["segments"] for p in panels]
    rep = sum(segs) if row["aggregation"] == "multi_field_pooled" \
        else (min(segs) if segs else 0)
    return rep >= 50


def _aggregate_judged(panels, row):
    v = _aggregate(panels, row)
    if v is None or not _reportable(panels, row):
        return None
    return v


def _aggregate_population_judged(panels, row, pop):
    v = _aggregate_population(panels, row, pop)
    if v is None:
        return None
    ns = [p[pop]["n"] for p in panels]
    rep = sum(ns) if row["aggregation"] == "multi_field_pooled" \
        else (min(ns) if ns else 0)
    return v if rep >= 30 else None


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
            if s_lo <= b <= s_hi:
                cand.add(b)
            # probes on BOTH sides of the breakpoint: float
            # division does not guarantee cut / (cut / e) == e, so
            # evaluating only at and below b can skip the
            # population that exists immediately above it and lose
            # a reachable branch (r69). Probes must stay inside
            # the admissible interval (r70). A breakpoint AT an
            # interval endpoint still needs its interior side probe:
            # without it the adjacent branch collapses to its far
            # endpoint evaluation and its supremum at the boundary
            # is lost (r79 CRITICAL -- a 60-grain branch whose small
            # grains enter exactly at s_hi lost its 222.2 nm upper
            # extreme and a trend reversal went undetected).
            for probe in (b * (1 - 1e-9), b * (1 + 1e-9)):
                if s_lo < probe < s_hi:
                    cand.add(probe)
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
        _finite = [e for e in envs if e[0] is not None]
        if not _finite:
            # every panel's gated population is empty at every
            # attainable scale: the pooled population can vanish
            return (None, None, True, False)
        fb_lo = sum(e[3] for e in envs) / sum(e[6] for e in envs)
        fb_hi = sum(e[4] for e in envs) / sum(e[5] for e in envs)
        # the independent-extrema pairing above bounds the FULL set of
        # panels, but a panel that can vanish also admits SUBSET
        # states, whose pooled mean can leave that range (dropping a
        # low panel raises the mean). Every attainable subset mean
        # lies between the smallest and largest per-row attainable
        # means, so the fallback takes the wider of the two bounds
        # and stays an outer bound in all cases (r70 CRITICAL)
        fb_lo = min(fb_lo, min(e[0] for e in _finite))
        fb_hi = max(fb_hi, max(e[1] for e in _finite))
        return (fb_lo, fb_hi, all(e[2] for e in envs), False)
    if any(e[2] for e in envs):
        return (None, None, True, True)
    return (sum(e[0] for e in envs) / len(envs),
            sum(e[1] for e in envs) / len(envs), False, True)


def _row_attainable_branches(summary, row):
    """(branches, can_vanish) for one row, or None when no scale model
    applies. branches is a list of (mean_lo, mean_hi, sum_lo, sum_hi, n)
    -- one entry per gate-population branch (spec 4.3 B2, v65). The
    registered population is nested in the scale factor and its size
    changes only at gate breakpoints; within a branch the population
    is fixed and the mean is monotone in s, so the branch's attainable
    mean set is the closed interval between its bounding candidate
    evaluations. Candidate scales already sample both sides of every
    breakpoint, so grouping candidate evaluations by population size
    recovers the branches. The min-max hull over all branches is NOT
    attainable when branches are disjoint -- B2 must test the union."""
    model = _row_scale_model(summary, row)
    if model is None:
        return None
    cand, _at = model
    evals = []
    vanish = False
    for s_ in cand:
        r = _at(s_)
        if r is None:
            vanish = True
            continue
        evals.append((r[0], r[1], r[2]))
    if not evals:
        return ([], True)
    branches = []
    cur_n = None
    cur = []
    for mean_, sum_, n_ in evals:
        if n_ != cur_n:
            if cur:
                branches.append(cur)
            cur = []
            cur_n = n_
        cur.append((mean_, sum_))
    if cur:
        branches.append(cur)
    out = []
    idx = 0
    for br in branches:
        n_ = evals[idx][2]
        idx += len(br)
        out.append((min(m for m, _s in br), max(m for m, _s in br),
                    min(s for _m, s in br), max(s for _m, s in br), n_))
    return (out, vanish)


def _condition_attainable_branches(c, summaries):
    """(branches, can_vanish, can_unreportable, exact) in mean space
    for stage B2, or None when no ECD envelope applies (spec 4.3,
    v65 branches, v66 reportability). branches is a list of
    (lo, hi, reportable) attainable-mean intervals under the
    registered aggregation: pooled conditions combine per-panel
    branches over their Cartesian product and mean-of-means averages
    branch combinations (same 200,000 combination budget as stage E;
    beyond it, the outer-bound hull as a single inexact branch), a
    single row contributes its own branches. A branch is reportable
    when its population meets the section 2.3 reporting threshold
    (pooled total N >= 30; every row N >= 30 for an average) -- a
    branch below it has no reportable mean and can never rescue a
    FAIL. can_unreportable marks that some attainable population
    drops below the threshold (for the hull fallback, that the
    attainable N range reaches below it). can_vanish follows the
    envelope semantics: pooled empties only when every panel can
    empty at once; an averaged aggregate is undefined when any row
    can vanish."""
    if c["meta"]["statistic"] != "mean_ecd":
        return None
    per_row = []
    for r in c["rows"]:
        rb = _row_attainable_branches(
            summaries[(row_id_of(r), "primary")], r)
        if rb is None:
            return None
        per_row.append(rb)
    import itertools

    def _fallback():
        env = _condition_calibration_envelope(c, summaries)
        if env is None:
            return None
        if env[0] is None:
            return ([], True, True, False)
        # reportability range from the per-row envelopes: pooled
        # totals add, an averaged aggregate needs every row >= 30
        unrep = False
        for r in c["rows"]:
            renv = _row_calibration_envelope(
                summaries[(row_id_of(r), "primary")], r)
            if renv is None:
                unrep = True
                break
            if c["meta"]["aggregation"] == "multi_field_pooled" \
                    and len(per_row) > 1:
                continue  # pooled range decided below from the sums
            if renv[5] < 30:
                unrep = True
        if c["meta"]["aggregation"] == "multi_field_pooled" \
                and len(per_row) > 1:
            n_min = 0
            for r in c["rows"]:
                renv = _row_calibration_envelope(
                    summaries[(row_id_of(r), "primary")], r)
                if renv is None:
                    unrep = True
                    break
                n_min += renv[5]
            else:
                unrep = n_min < 30
        return ([(env[0], env[1], True)], env[2], unrep, False)

    if c["meta"]["aggregation"] == "multi_field_pooled" and len(per_row) > 1:
        vanish = all(v for _b, v in per_row)
        total = 1
        for branches, v in per_row:
            total *= max(1, len(branches) + (1 if v else 0))
        if total <= 200000:
            out = []
            unrep = False
            # a panel that can vanish contributes its EMPTY outcome
            # to the product as a zero branch -- omitting it loses
            # attainable pooled states (the surviving panels' pooled
            # mean at total N >= 30), which once let a pooled FAIL
            # stand against an in-band attainable value (r67)
            for combo in itertools.product(
                    *[(b + [(0.0, 0.0, 0.0, 0.0, 0)]) if v else b
                      for b, v in per_row]):
                n_tot = sum(br[4] for br in combo)
                if n_tot == 0:
                    continue
                if n_tot < 30:
                    unrep = True
                out.append((sum(br[2] for br in combo) / n_tot,
                            sum(br[3] for br in combo) / n_tot,
                            n_tot >= 30))
            if not out:
                return ([], True, True, True)
            return (out, vanish, unrep, True)
        return _fallback()
    if any(v for _b, v in per_row):
        return ([], True, True, True)
    total = 1
    for branches, _v in per_row:
        total *= max(1, len(branches))
    if total > 200000:
        return _fallback()
    out = []
    unrep = False
    for combo in itertools.product(*[b for b, _v in per_row]):
        k = len(combo)
        rep = all(br[4] >= 30 for br in combo)
        if not rep:
            unrep = True
        out.append((sum(br[0] for br in combo) / k,
                    sum(br[1] for br in combo) / k, rep))
    return (out, False, unrep, True)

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
                          "u": max((r["_u"] for r in crows if r["_u"] is not None), default=None), "panels": None,
                          "codes": [], "status": None, "candidate": None}
            continue
        panels = {kind: [_panel_measurement(summaries[(row_id_of(r), kind)], r)
                         for r in crows]
                  for kind in RUN_KINDS}
        m = _aggregate(panels["primary"], meta)
        v = _f(meta["reported_value"])
        p = _f(meta["reported_precision"])
        u = max((r["_u"] for r in crows if r["_u"] is not None), default=None)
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
            _dv = deviations[key]
            c["status"] = "INCONCLUSIVE"
            c["codes"].extend(sorted(_dv) if isinstance(
                _dv, (set, frozenset, list, tuple)) else [_dv])
            continue
        # stage A / A2
        if meta["aggregation"] == "multi_field_unknown":
            c["status"] = "INCONCLUSIVE"; c["codes"].append("aggregation_unmatched")
            continue
        if c["m"] is None:
            c["status"] = "INCONCLUSIVE"; c["codes"].append("no_result")
            continue
        # the reporting floor is a CONDITION-level rule (spec 2.3/2.4
        # via 4.3 stage A), enforced through the same _reportable
        # predicate the variant and alternative-population paths use
        # -- a sub-floor condition is stage-A no_result, exactly as a
        # suppressed summary was.
        if not _reportable(c["panels"]["primary"], meta):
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
            if diag.get("cap") or diag.get("diagnostic_failed") or \
                    sub90 == "indeterminate" or \
                    (sub90_num is not None and sub90_num > 0.10):
                caps.append("population_mismatch")
            if meta["population_basis"] == "defaulted":
                excl = _aggregate_population_judged(c["panels"]["primary"], meta, "border_excluded")
                incl = _aggregate_population_judged(c["panels"]["primary"], meta, "border_included")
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
                # per-condition trend evidence (spec 4.3): a secondary's
                # trend record may rest ONLY on ordering comparisons
                # that were actually evaluated for a pair involving it
                a["trend_evaluated"] = True
                b["trend_evaluated"] = True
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
                        c["trend_reversed_eval"] = True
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
    order_flip_map = {}
    for key in survivors:
        c = conds[key]
        flip_kinds = set()
        order_kinds = set()
        if c["m"] is not None:
            if env_map.get(key) is not None and env_map[key][2]:
                # the condition's own value can vanish inside its
                # calibration envelope (gate membership empties it)
                flip_kinds.add("perturb_oppose")
                order_kinds.add("perturb_oppose")
            base_cat = _point_category(c["m"], c["v"])
            for kind in RUN_KINDS[1:]:
                mv = _aggregate_judged(c["panels"][kind], c["meta"])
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
                c["trend_evaluated"] = True
                for kind in RUN_KINDS[1:]:
                    mv_c = _aggregate_judged(c["panels"][kind], c["meta"])
                    mv_o = _aggregate_judged(o["panels"][kind], o["meta"])
                    if mv_c is None or mv_o is None:
                        flip_kinds.add(kind)
                        order_kinds.add(kind)
                        continue
                    if _sign(mv_c - mv_o) != rel_p:
                        flip_kinds.add(kind)
                        order_kinds.add(kind)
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
                        order_kinds.add("perturb_oppose")
                    elif (_sign(env_c[0] - env_o[1]) != rel_p
                          or _sign(env_c[1] - env_o[0]) != rel_p):
                        # a flip shown only by the conservative outer
                        # bound (combination budget exceeded) is not a
                        # demonstrated reversal (spec 4.3, v60)
                        flip_kinds.add("perturb_oppose" if (env_c[3] and env_o[3])
                                       else "perturb_oppose_inexact")
                        if env_c[3] and env_o[3]:
                            order_kinds.add("perturb_oppose")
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
                            if len(c["rows"]) == 1 and len(o["rows"]) == 1:
                                order_kinds.add("perturb_oppose")
        flip_map[key] = flip_kinds
        order_flip_map[key] = order_kinds
    for key in survivors:
        c = conds[key]
        cand = c["candidate"]
        # stage B2 (spec 4.3, v61; branch-aware v65): numerical
        # acceptance envelope for ECD primaries. The two perturbation
        # runs act in a common direction on every panel, so opposite
        # per-panel calibration errors escape them; with gate
        # nonlinearity they can move the pooled mean outside the
        # acceptance band while the nominal comparison, the priors and
        # both common endpoints pass. The gate-aware attainable set
        # (independent per-panel scales) is therefore applied to
        # numerical acceptance as well: a PASS candidate with an
        # attainable branch outside the band, a FAIL candidate with an
        # attainable branch reaching it, or a population that can
        # vanish under allowed calibration cannot stand. The attainable
        # set is a union of branch intervals, not its min-max hull
        # (r63 counterexample: disjoint branches straddling the band
        # rescued a definite FAIL through the hull alone).
        b2_capped = False
        if (c["meta"]["role"] == "primary"
                and c["meta"]["statistic"] == "mean_ecd"
                and cand in ("PASS", "FAIL")
                and "trend_reversed" not in c["codes"]):
            cb = _condition_attainable_branches(c, summaries)
            if cb is not None:
                branches, b2_vanish, b2_unrep, b2_exact = cb
                # ratio interval per attainable branch, against the
                # reported-value interval (the same denominators as
                # the stage B comparison, spec 4.3 v62). The attainable
                # set is the UNION of branch intervals (v65): a FAIL
                # candidate is rescued only when an actually attainable
                # branch reaches the band -- the min-max hull fills
                # gaps between disjoint branches and must not rescue;
                # a PASS candidate falls when any branch leaves it.
                # Branch reportability (v66): a branch whose population
                # is below the section 2.3 reporting threshold has no
                # reportable mean -- it never rescues a FAIL, and its
                # existence defeats a PASS (under that calibration the
                # condition reports insufficient_grains, not a number).
                _p = c["p"] or 0.0
                den_hi = c["v"] + _p / 2
                den_lo = c["v"] - _p / 2
                b2_fire = False
                if cand == "PASS":
                    b2_fire = b2_vanish or b2_unrep or any(
                        blo / den_hi < 0.80 or bhi / den_lo > 1.20
                        for blo, bhi, _rep in branches)
                else:
                    # a FAIL candidate is just as calibration-dependent
                    # when the population can vanish inside the envelope
                    # (spec 4.3 B2 states the vanish rule for candidates
                    # generally): the measured value the FAIL rests on
                    # is not robust to the calibration either
                    b2_fire = b2_vanish or any(
                        rep and blo / den_hi <= 1.20
                        and bhi / den_lo >= 0.80
                        for blo, bhi, rep in branches)
                if b2_fire:
                    # record the B2 reason and fall through: stage
                    # D/E reasons that also fired are accumulated
                    # too (spec 4.3, r95 -- the v98 accumulation
                    # stopped at this earlier continue)
                    if not b2_vanish and not b2_exact:
                        c["codes"].append("calibration_unresolved")
                    else:
                        c["codes"].append("calibration_sensitive")
                    b2_capped = True
        sd = _f(c["meta"]["reported_sd"])
        sd_fire = cand != "FAIL" and sd is not None \
            and abs(c["m"] - c["v"]) > sd
        flip_kinds = flip_map[key]
        if sd_fire or (flip_kinds and cand != "FAIL"):
            # every triggered reason is recorded (spec 4.3: 걸린
            # 사유 코드를 전부 기록한다) -- the sd cap no longer
            # discards simultaneously computed flip reasons (r94)
            if sd_fire:
                c["codes"].append("sd_outside")
            if flip_kinds and cand != "FAIL":
                # cap codes split by variant family (spec 4.4):
                # d_expected sensitivity flips vs calibration
                # perturbation flips
                if flip_kinds & {"sensitivity_0.7", "sensitivity_1.4"}:
                    c["codes"].append("sensitivity_flip")
                if flip_kinds & {"perturb_plus", "perturb_minus",
                                 "perturb_oppose"}:
                    c["codes"].append("calibration_sensitive")
                elif "perturb_oppose_inexact" in flip_kinds:
                    c["codes"].append("calibration_unresolved")
            c["status"] = "INCONCLUSIVE"
            continue
        c["status"] = "INCONCLUSIVE" if b2_capped else cand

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
            # conforms exactly, and only the latter is its claim.
            # Conformity rests ONLY on ordering comparisons actually
            # evaluated for pairs involving this condition -- numerical
            # category flips (sensitivity/calibration codes) are not
            # ordering evidence, and a series whose pairs were all
            # reported ties evaluated nothing.
            if c.get("trend_evaluated") and (
                    c.get("trend_reversed_eval")
                    or order_flip_map.get((paper, cond))):
                # a demonstrated ORDER reversal -- at nominal, in a
                # variant run, or under opposing calibrations -- is
                # ordering evidence against conformity (spec 4.3);
                # a merely numerical category flip is not (r66)
                entry["trend_conform"] = "non_conform"
            elif c.get("trend_evaluated"):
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

_TSA_FRAC_RE = None


def _normalize_tsa_fraction(s):
    """strptime's %f accepts at most six digits; RFC 3161 permits
    longer fractions. Truncate (never round) beyond microseconds --
    ordering semantics are unaffected at TSA accuracy scales, and a
    valid timestamp must not become unparseable (r76)."""
    import re as _re
    m = _re.match(r"^(.*\.)(\d{7,})( .*)$", s)
    if m:
        return m.group(1) + m.group(2)[:6] + m.group(3)
    return s


def _parse_tsa_time(s):
    from datetime import datetime
    if s is None:
        return None
    s = " ".join(s.replace("GMT", "").split())
    s = _normalize_tsa_fraction(s)
    for fmt in ("%b %d %H:%M:%S.%f %Y", "%b %d %H:%M:%S.%f %Y %Z",
                "%b %d %H:%M:%S %Y", "%b %d %H:%M:%S %Y %Z"):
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
            # the report obeys the same reporting floor as the judge
            # (spec 4.4): a sub-floor variant aggregate is a variant
            # no-result here too, not a reconstructed number (r70)
            return _aggregate_judged(
                [_panel_measurement(summaries[(row_id_of(r), kind)], r)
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
        pert = {}
        for kind in ("perturb_plus", "perturb_minus"):
            v_all = agg(kind)
            ratio = (v_all / p_all) if (v_all is not None and p_all) else None
            # normalization is PER PANEL (spec 4.4): the perturbation
            # was injected per row with that row's own u, so each
            # panel's perturbed value is divided by its own factor
            # before the registered aggregation. Dividing the
            # condition ratio by one (max) panel factor misreports
            # heterogeneous conditions (r68). ECD means, intercept
            # lengths and Lbar all scale linearly with nm_per_px, so
            # the per-panel division is exact.
            def agg_norm(_crows=crows, _meta=meta, _kind=kind):
                panels = []
                for r in _crows:
                    pm = _panel_measurement(
                        summaries[(row_id_of(r), _kind)], r)
                    f_r = gc.perturb_nm_per_px(1.0, r["_u"], _kind) \
                        if r["_u"] is not None else 1.0
                    if _meta["statistic"] == "mean_ecd":
                        pop = _meta["population"]
                        pm = {**pm, pop: {
                            "mean": (pm[pop]["mean"] / f_r
                                     if pm[pop]["mean"] is not None
                                     else None),
                            "n": pm[pop]["n"]}}
                    else:
                        pm = {**pm,
                              "lbar": (pm["lbar"] / f_r
                                       if pm["lbar"] is not None
                                       else None),
                              "length": pm["length"] / f_r}
                    panels.append(pm)
                return _aggregate_judged(panels, _meta)
            v_norm = agg_norm()
            pert[kind] = {"ratio": ratio,
                          "normalized_ratio": (v_norm / p_all)
                          if (v_norm is not None and p_all) else None,
                          "normalization": "per_panel"}
        entry["perturbations"] = pert
        report[f"{key[0]}/{key[1]}"] = entry
    return report


def _g1_ref_present(doc):
    """True when a registration manifest declares a G1 report
    reference (single path or per-platform reports map)."""
    if not isinstance(doc, dict):
        return False
    ref = doc.get("g1_report")
    if not isinstance(ref, dict):
        return False
    if isinstance(ref.get("path"), str) and ref["path"]:
        return True
    reps = ref.get("reports")
    return isinstance(reps, dict) and len(reps) > 0


def _manifest_env_locks(doc, load_bytes):
    """The env_lock_sha256 values bound by a registration
    manifest's G1 report reference(s) (single or per-platform).
    load_bytes(rel_path) returns report bytes or None. Returns
    None when a DECLARED reference cannot be resolved -- a
    partially unresolved environment map is not a resolved one
    (r99)."""
    locks = set()
    ref = doc.get("g1_report") if isinstance(doc, dict) else None
    if not isinstance(ref, dict):
        # a PRESENT but non-object g1_report declaration is
        # unresolved, not absent (r102); only a truly absent key
        # compares on the core alone
        if isinstance(doc, dict) and "g1_report" in doc:
            return None
        return locks
    refs = []
    if isinstance(ref.get("path"), str):
        refs.append(ref["path"])
    elif "path" in ref:
        return None
    reps = ref.get("reports")
    if isinstance(reps, dict):
        for v in reps.values():
            if isinstance(v, dict) and isinstance(v.get("path"), str):
                refs.append(v["path"])
            else:
                # a declared reports entry that is not an object
                # with a string path is a malformed declaration:
                # the environment identity is unresolved, not
                # absent (r100)
                return None
    elif "reports" in ref:
        return None
    if isinstance(doc, dict) and "g1_report" in doc and not refs:
        # a present declaration that binds no reference at all is
        # unresolved, not a legacy absence (r104)
        return None
    for rel in refs:
        raw = load_bytes(rel)
        if raw is None:
            return None
        try:
            rep_doc = json.loads(raw)
        except Exception:
            return None
        if not isinstance(rep_doc, dict):
            return None
        v = rep_doc.get("env_lock_sha256")
        if not (isinstance(v, str) and v):
            return None
        locks.add(v)
    return locks


def _prior_exposure_problems(repo, entries, current_prelim,
                             current_keys, current_core_hash,
                             current_env_locks=None):
    """Spec 4.4 fresh-paper rule (r95-r97): confirmatory status
    after a frozen-identity change can only be re-established
    with NEW papers. The frozen identity is the PAIR (core set,
    dependency environment lock) -- a dependency change after
    seeing results is a frozen change too (r97). A paper's
    identity across packages is its normalized DOI (paper_id is
    a package-local label; relabeling does not launder exposure,
    r97), falling back to paper_id for legacy rows without one.
    For every OTHER preliminary in the attempts log, EVERY
    package present in that preliminary's committed TREE is
    examined; where a package's frozen identity differs from the
    current one, its papers are exposed, and reusing any of them
    is a problem (one per paper). Packages that cannot be read
    contribute nothing here -- reachability and binding of those
    preliminaries are the log gate's own checks."""
    problems = []
    reported = set()
    seen = set()
    for e in entries:
        if not isinstance(e, dict):
            continue
        pc = e.get("preliminary_commit")
        if not isinstance(pc, str) or not pc or pc == current_prelim \
                or pc in seen:
            continue
        seen.add(pc)
        r = subprocess.run(
            ["git", "-C", repo, "ls-tree", "-r", "--name-only", pc],
            capture_output=True, text=True)
        if r.returncode != 0:
            continue
        names = [n for n in r.stdout.splitlines()
                 if n.endswith("preliminary_registration.csv")]
        for csv_path in sorted(names):
            prefix = csv_path[: -len(
                "preliminary_registration.csv")]
            raw = _git_show_bytes(repo, pc, prefix + "manifest.json")
            if raw is None:
                continue
            try:
                doc = json.loads(raw)
            except Exception:
                continue
            if not isinstance(doc, dict):
                continue
            prior_core = doc.get("core_set_hash")
            core_differs = (prior_core is not None
                            and prior_core != current_core_hash)
            prior_env = _manifest_env_locks(
                doc, lambda rel: _git_show_bytes(
                    repo, pc, prefix + rel))
            # the environment half of the frozen identity counts
            # as changed when it DIFFERS, or when a side DECLARES
            # a G1 report reference whose environment identity
            # cannot be resolved from the committed record (e.g.
            # an absolute historical report path): an unavailable
            # identity is not evidence of an unchanged one (r98).
            # A package declaring no report reference at all is a
            # legacy record and compares on the core alone.
            if prior_env is None:
                env_differs = True
            elif prior_env and current_env_locks is None:
                env_differs = True
            elif prior_env and current_env_locks:
                env_differs = prior_env != set(current_env_locks)
            else:
                env_differs = False
            if not (core_differs or env_differs):
                continue
            craw = _git_show_bytes(repo, pc, csv_path)
            if craw is None:
                continue
            try:
                rd = csv.DictReader(io.StringIO(craw.decode("utf-8")))
                rows = list(rd)
            except Exception:
                continue
            keys = {}
            for row in rows:
                pid = (row.get("paper_id") or "").strip()
                if not pid:
                    continue
                # a paper's identity key set carries BOTH its
                # label and its DOI: a legacy record without a
                # DOI must still match a current record that
                # gained one, and vice versa (r99)
                ks = keys.setdefault(pid, set())
                ks.add(pid)
                doi = canonical_doi(row.get("doi") or "")
                if doi:
                    ks.add(doi)
            for pid in sorted(keys):
                if keys[pid] & set(current_keys) and pid not in reported:
                    reported.add(pid)
                    what = ("core" if core_differs
                            else "environment lock (or its "
                                 "unresolvable historical record)")
                    problems.append(
                        f"paper {pid} (identity "
                        f"{sorted(keys[pid])}) was already exposed "
                        f"under a different frozen {what} "
                        f"(preliminary {pc[:12]}); spec 4.4 "
                        f"requires fresh papers after a frozen "
                        f"change")
    return problems


def cmd_finalize_entry(args):
    """Spec 2.9/4.4: the verdict record is ALWAYS written (r116) --
    any unexpected failure inside finalize still refuses by record,
    never by a bare traceback."""
    try:
        return cmd_finalize(args)
    except Exception as e:
        record = {"verdict": None, "status": "DEVELOPMENT",
                  "refusals": [f"finalize failed unexpectedly: "
                               f"{type(e).__name__}: {e}"]}
        _write_json(record, args.out)
        print(json.dumps(record, ensure_ascii=True))
        return 1


def cmd_finalize(args):
    pkg = args.registration
    refusals = []
    try:
        rows, manifest, problems, row_input = load_registration(
            pkg, phase="closing", bar_only=True)
    except gc.GrainError as e:
        # the verdict record is always written (r115): even a
        # registration that cannot be loaded at all refuses BY
        # RECORD, never by a bare error exit
        record = {"verdict": None, "status": "DEVELOPMENT",
                  "refusals": [f"registration could not be loaded: "
                               f"{e.code}: {e.message}"]}
        _write_json(record, args.out)
        print(json.dumps(record, ensure_ascii=True))
        return 1
    refusals += problems
    if core_set_hash(core_file_set()) != manifest.get("core_set_hash"):
        refusals.append("running core set differs from the registered core set (DEVELOPMENT)")
    refusals += verify_lock(manifest, pkg)
    refusals += verify_config_set(manifest)
    refusals += verify_g1_report(manifest, pkg)

    results_dir = os.path.dirname(os.path.abspath(args.results_manifest))
    try:
        results = _load_json(args.results_manifest)
    except gc.GrainError as e:
        refusals.append(f"results manifest unreadable: {e.message}")
        results = {}
    if not isinstance(results, dict):
        # not an early return: the refusal flows through the
        # normal path so callers get the documented verdict
        # record (Codex r86 MINOR)
        results = {}
        _manifest_not_object = True
    else:
        _manifest_not_object = False
    # as in batch, the registration commit's identity comes from the
    # registration attestation; the results manifest (written by batch
    # after the attestation existed) must AGREE with it, and the
    # package manifest never sources it (spec 4.2)
    if _manifest_not_object:
        refusals.append("results manifest is not a JSON object")
    reg_att = _attestation_fields(getattr(args, "registration_attestation", None))
    reg_commit = reg_att.get("registration_commit") if reg_att else None
    if not reg_commit:
        refusals.append("registration attestation does not name a "
                        "registration_commit")
    elif results.get("registration_commit") != reg_commit:
        refusals.append("results manifest does not name the registration "
                        "commit of the registration attestation (spec 2.9)")
    # manifest-level identity (spec 2.9): the results package must
    # carry the registration's core set and config set -- per-entry
    # checks below cannot see a manifest that disowns them wholesale
    if results.get("core_set_hash") != manifest.get("core_set_hash"):
        refusals.append("results manifest core set differs from the "
                        "registration (spec 2.9)")
    if results.get("config_set") != manifest.get("config_set"):
        refusals.append("results manifest config set differs from the "
                        "registration (spec 2.9)")
    try:
        repo = _repo_root(pkg)
    except gc.GrainError as e:
        # not a bare crash: the verdict record is always written
        # (r108) -- downstream git calls against the plain
        # directory fail soft into further refusals
        refusals.append(
            f"registration package is not inside a git work tree: "
            f"{e.message}")
        repo = pkg
    try:
        results_repo = _repo_root(results_dir)
    except gc.GrainError as e:
        refusals.append(
            f"results directory is not inside a git work tree: "
            f"{e.message}")
        results_repo = results_dir
    head = subprocess.run(["git", "-C", results_repo, "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    results_commit = args.results_commit or head
    if reg_commit and results_commit:
        # the certified results must BE the committed results: every
        # file of the results tree on disk must match its bytes in
        # results_commit (the attestation/token inputs themselves are
        # finalize inputs, not results artifacts, and are excluded)
        refusals += _package_files_match_commit(
            results_dir, results_repo, results_commit,
            exclude_paths=(getattr(args, "results_attestation", None),
                           getattr(args, "results_token", None),
                           getattr(args, "registration_attestation", None),
                           getattr(args, "registration_token", None)))
    if reg_commit:
        refusals += _closing_transition_problems(
            pkg, repo, manifest.get("preliminary_commit"), reg_commit)
    if not reg_commit or not git_is_ancestor(repo, reg_commit, results_commit):
        refusals.append("results commit is not a descendant of the registration commit")
    for commit, what in ((reg_commit, "registration"), (results_commit, "results")):
        if commit and not git_commit_reachable_from_remote(repo, commit, manifest.get("remote_url")):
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
        _row_inputs = [os.path.join(pkg, r[f]) for r in rows
                       for f in ("image_path", "roi_file",
                                 "calibration_file",
                                 "second_calibration_file")
                       if (r.get(f) or "").strip()]
        refusals += _package_files_match_commit(
            pkg, repo, reg_commit, exclude_paths=_row_inputs)

    # tokens
    fp_problem = tsa_fingerprint_problem(manifest, pkg)
    if fp_problem:
        refusals.append(fp_problem)
    tsa = manifest.get("tsa") or {}
    if not isinstance(tsa, dict):
        tsa = {}
    _cf_rel = tsa.get("cert_file", "")
    cert_path = os.path.join(
        pkg, _cf_rel if isinstance(_cf_rel, str) else "")
    idx_path = os.path.join(pkg, "registration_index.json")
    digest, _payload = registration_index_digest(pkg, rows, manifest, closing=True)
    if os.path.isfile(idx_path):
        try:
            idx_doc = _load_json(idx_path)
            _idx_unreadable = False
        except gc.GrainError as e:
            refusals.append(
                f"registration index unreadable: {e.message}")
            idx_doc = None
            _idx_unreadable = True
        if not _idx_unreadable:
            # a decoded JSON null lands here as None and is a
            # non-object like any other (r102)
            if not isinstance(idx_doc, dict):
                refusals.append(
                    "registration index is not a JSON object")
            elif idx_doc.get("digest") != digest:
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
    att_commit_prob = attempts_log_committed_problem(
        attempts_log_path(args, pkg), repo, reg_commit)
    if att_commit_prob:
        refusals.append(att_commit_prob)
    # fresh-paper enforcement (spec 4.4, r95): papers exposed under
    # an earlier, different frozen core cannot reappear here
    try:
        _entries = read_attempts(attempts_log_path(args, pkg))
    except Exception:
        _entries = []
    _cur_keys = set()
    for r in rows:
        _cur_keys.add(r["paper_id"])
        _d = canonical_doi(r.get("doi") or "")
        if _d:
            _cur_keys.add(_d)

    def _disk_bytes(rel):
        try:
            with open(os.path.join(pkg, rel), "rb") as _bf:
                return _bf.read()
        except OSError:
            return None

    _cur_env = _manifest_env_locks(manifest, _disk_bytes)
    if _cur_env is None and "g1_report" not in manifest:
        # legacy packages declare no G1 reference at all; a
        # present-but-malformed declaration stays unresolved
        # (r103)
        _cur_env = set()
    refusals += _prior_exposure_problems(
        repo, _entries, manifest.get("preliminary_commit"),
        _cur_keys, manifest.get("core_set_hash"), _cur_env)
    _committed_idx = _git_show_bytes(
        repo, reg_commit,
        _repo_rel(idx_path, repo)) if reg_commit else None
    prob_r, info_reg = attestation_problem(
        args.registration_token, getattr(args, "registration_attestation", None),
        cert_path,
        {"registration_commit": reg_commit,
         "index_sha256": hashlib.sha256(_committed_idx).hexdigest()
         if _committed_idx is not None else None})
    prob_s, info_res = attestation_problem(
        args.results_token, getattr(args, "results_attestation", None),
        cert_path,
        {"results_commit": results_commit,
         "results_manifest_sha256": _safe_sha256(
             os.path.abspath(args.results_manifest))})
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
    entries = results.get("entries")
    if not isinstance(entries, list):
        refusals.append("results manifest entries is not a list")
        entries = []
    _entries_ok = []
    for e in entries:
        if not isinstance(e, dict) or any(
                not isinstance(e.get(_f), str) or not e.get(_f)
                for _f in ("row_id", "run_kind", "dir",
                           "summary_sha256", "labels_sha256",
                           "config_hash", "calibration_source")):
            refusals.append("results manifest carries a malformed "
                            "entry (an entry must be an object with "
                            "string row_id, run_kind, dir, "
                            "summary_sha256, labels_sha256, "
                            "config_hash and calibration_source)")
            continue
        _rd = os.path.realpath(os.path.join(results_dir,
                                            e.get("dir", "")))
        if _rd != os.path.realpath(results_dir) and not _rd.startswith(
                os.path.realpath(results_dir) + os.sep):
            refusals.append("results manifest entry dir escapes "
                            "the results tree whose committed bytes "
                            "were checked (spec 4.2)")
            continue
        e["dir"] = os.path.relpath(_rd, os.path.realpath(
            results_dir)).replace(os.sep, "/")
        _entries_ok.append(e)
    entries = _entries_ok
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
        if e["run_kind"] not in RUN_KINDS:
            refusals.append(f"results entry with unknown run_kind "
                            f"{e['run_kind']!r} (spec 2.9: the entry set "
                            f"is exactly the required executions)")
    # recorded protocol deviations (spec 4.3 stage C): a deviated row has
    # no run entries; finalize re-derives the deviation below before it
    # may reach the judge
    dev_by_row = {}
    _devs_in = results.get("deviations") or []
    if not isinstance(_devs_in, list):
        refusals.append("results manifest deviations is not a list")
        _devs_in = []
    for d in _devs_in:
        if not isinstance(d, dict) or not all(
                isinstance(d.get(_k), str) and d.get(_k)
                for _k in ("row_id", "code", "detail")):
            refusals.append("results manifest carries a malformed "
                            "deviation (not an object with string "
                            "row_id, code and detail)")
            continue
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
            if not os.path.isfile(s_path) or _safe_sha256(s_path) != e["summary_sha256"]:
                refusals.append(f"{rid}/{kind}: summary file hash mismatch")
                continue
            try:
                s = _load_json(s_path)
            except gc.GrainError as e:
                refusals.append(f"{rid}/{kind}: summary unreadable: "
                                f"{e.message}")
                continue
            if not isinstance(s, dict):
                refusals.append(f"{rid}/{kind}: summary is not a "
                                f"JSON object")
                continue
            if not all(isinstance(s.get(_k), dict) for _k in
                       ("image", "roi", "calibration",
                        "experiment_identity")):
                refusals.append(f"{rid}/{kind}: summary nested "
                                f"structure is malformed")
                continue
            _ecd = s.get("ecd")
            if not (isinstance(s.get("labels_sha256"), str)
                    and s.get("labels_sha256")
                    and all(isinstance(s[_c].get(_kf), str)
                            and s[_c].get(_kf)
                            for _c, _kf in (("image", "sha256"),
                                            ("roi", "file_sha256"),
                                            ("calibration",
                                             "file_sha256"),
                                            ("experiment_identity",
                                             "config_hash")))
                    and isinstance(_ecd, dict)
                    and all(isinstance(_ecd.get(_pop), dict)
                            for _pop in ("border_excluded",
                                         "border_included"))
                    and isinstance(s.get("lbar"), dict)
                    and isinstance(s.get("grains"), list)):
                refusals.append(f"{rid}/{kind}: summary fields "
                                f"are malformed")
                continue
            _shape = _summary_shape_problems(s)
            if _shape:
                refusals.append(f"{rid}/{kind}: summary records "
                                f"are malformed ({_shape[0]})")
                continue
            summaries[(rid, kind)] = s
            if s["image"]["sha256"] != row["image_sha256"] or \
                    s["roi"]["file_sha256"] != row["roi_sha256"] or \
                    s["calibration"]["file_sha256"] != row["calibration_sha256"] or \
                    s["labels_sha256"] != e["labels_sha256"] or \
                    s["experiment_identity"]["config_hash"] != e["config_hash"]:
                refusals.append(f"{rid}/{kind}: summary identity fields mismatch")
            # labels_sha256 is DEFINED as the canonical hash of the
            # accompanying labels.tif array (spec 2.3) -- decode the
            # submitted artifact and verify that identity instead of
            # trusting the JSON field alone (r67)
            lab_path = os.path.join(results_dir, e["dir"], "labels.tif")
            if not os.path.isfile(lab_path):
                refusals.append(f"{rid}/{kind}: labels.tif missing")
            else:
                try:
                    import tifffile as _tf
                    if gc.labels_canonical_hash(_tf.imread(lab_path)) \
                            != s["labels_sha256"]:
                        refusals.append(
                            f"{rid}/{kind}: labels.tif array does not "
                            f"match the summary labels_sha256")
                except Exception as ex:
                    refusals.append(f"{rid}/{kind}: labels.tif unreadable "
                                    f"({type(ex).__name__})")
            # the groove mask is a run artifact of the same standing
            # as labels.tif (spec 2.5, v81): present, and its array
            # hashes to the summary's recorded component (r79)
            gm_path = os.path.join(results_dir, e["dir"], "groove_mask.tif")
            if not s.get("groove_mask_sha256"):
                refusals.append(f"{rid}/{kind}: summary lacks groove_mask_sha256")
            elif not os.path.isfile(gm_path):
                refusals.append(f"{rid}/{kind}: groove_mask.tif missing")
            else:
                try:
                    import tifffile as _tf2
                    if gc.labels_canonical_hash(_tf2.imread(gm_path)) \
                            != s["groove_mask_sha256"]:
                        refusals.append(
                            f"{rid}/{kind}: groove_mask.tif array does "
                            f"not match the summary groove_mask_sha256")
                except Exception as ex:
                    refusals.append(f"{rid}/{kind}: groove_mask.tif "
                                    f"unreadable ({type(ex).__name__})")
            if rid not in row_input:
                # an input-deviated row has no registered scale to
                # compare against (its _nm_per_px is None); its
                # disposition is the deviation machinery below (r111)
                nm_expected = row["_nm_per_px"]
                if kind in ("perturb_plus", "perturb_minus"):
                    nm_expected = gc.perturb_nm_per_px(nm_expected, row["_u"], kind)
                _cal = s.get("calibration")
                _nm_sub = _cal.get("nm_per_px") if isinstance(_cal, dict) else None
                try:
                    _nm_ok = math.isfinite(float(_nm_sub))
                except (TypeError, ValueError):
                    _nm_ok = False
                if not _nm_ok or abs(float(_nm_sub) - nm_expected) > 1e-9 * nm_expected:
                    refusals.append(f"{rid}/{kind}: summary calibration scale mismatch")

    # deviated rows own no artifacts in the certified tree (spec
    # 2.9): any summary/labels/grains file under a deviated row's
    # output directory is a refusal, however it got committed (r75)
    _tree = subprocess.run(
        ["git", "-C", results_repo, "ls-tree", "-r", "--name-only",
         results_commit], capture_output=True, text=True)
    if _tree.returncode == 0:
        _dev_dirs = {_safe_dir(rid) for rid in dev_by_row}
        _prefix = _repo_rel(results_dir, results_repo)
        for _path in _tree.stdout.splitlines():
            if _prefix and _path != _prefix and \
                    not _path.startswith(_prefix + "/"):
                continue  # outside the submitted results subtree:
                        # preserved history of earlier batches is not
                        # this batch's artifact set (r76)
            _parts = _path.split("/")
            if any(part in _dev_dirs for part in _parts) and \
                    _parts[-1] in ("summary.json", "labels.tif",
                                   "grains.csv", "groove_mask.tif"):
                refusals.append(
                    f"deviated row artifacts present in the results "
                    f"tree: {_path} (spec 2.9)")
                break

    # deviation re-derivation: a recorded deviation reaches the judge
    # only if it reproduces from the registered inputs -- for a
    # row-level INPUT deviation (spec 4.4) reproduction is the load
    # comparison itself (the registered binding no longer matches the
    # package files); for the rest it is re-attempting the primary run
    judge_deviations = {}
    for rid, (code, _detail) in row_input.items():
        if rid not in dev_by_row:
            refusals.append(f"{rid}: row input changed against the "
                            f"registration but no deviation is recorded")
        elif dev_by_row[rid]["code"] != code:
            refusals.append(f"{rid}: recorded deviation "
                            f"{dev_by_row[rid]['code']} != load-derived "
                            f"input deviation {code}")
        else:
            row = next(r for r in rows if row_id_of(r) == rid)
            key = (row["paper_id"], row["condition_id"])
            # rows of one condition may deviate for different
            # reasons (spec 4.4): the condition carries the SET of
            # its rows' deviation codes and terminates at stage C;
            # differing codes are not a batch-level conflict (r80)
            judge_deviations.setdefault(key, set()).add(code)
    if not refusals and dev_by_row:
        import tempfile
        tmp_dev = tempfile.mkdtemp(prefix="grain_finalize_dev_")
        for row in live_rows:
            rid = row_id_of(row)
            if rid not in dev_by_row or rid in row_input:
                continue
            try:
                _run_analyze_with_scale(
                    os.path.join(pkg, row["image_path"]),
                    os.path.join(pkg, row["calibration_file"]),
                    os.path.join(pkg, row["roi_file"]), gc.default_config(),
                    row["_nm_per_px"], os.path.join(tmp_dev, _safe_dir(rid)),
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
                    judge_deviations.setdefault(key, set()).add(
                        dev_by_row[rid]["code"])
            except Exception as ex:
                # unexpected failures take the refusal path too
                # (r106) -- the verdict record is always written
                refusals.append(
                    f"{rid}: deviation re-derivation raised "
                    f"{type(ex).__name__}")

    pair_store = {}
    replay_summaries = {}
    replay_full = {}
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
                out_dir = os.path.join(tmp, _safe_dir(rid), kind)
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
                except Exception as ex:
                    # unexpected runtime/IO failures take the same
                    # refusal path (r105) -- the verdict record is
                    # always written
                    refusals.append(
                        f"{rid}/{kind}: re-execution raised "
                        f"{type(ex).__name__}")
                    continue
                if s2["labels_sha256"] != e["labels_sha256"]:
                    refusals.append(f"{rid}/{kind}: re-executed labels differ")
                    continue
                replay_summaries[(rid, kind)] = s2
                replay_full[(rid, kind)] = _r
                if kind in ("primary", "sensitivity_0.7", "sensitivity_1.4"):
                    row_res[kind] = _r
                s1 = summaries[(rid, kind)]
                def _dig(doc, *_keys):
                    _cur = doc
                    for _k in _keys:
                        if not isinstance(_cur, dict):
                            return None
                        _cur = _cur.get(_k)
                    return _cur
                if s1.get("status") != s2.get("status"):
                    refusals.append(f"{rid}/{kind}: re-executed status differs")
                _cal1 = (s1.get("calibration")
                         if isinstance(s1.get("calibration"), dict)
                         else {})
                try:
                    _prov_ok = (
                        math.isfinite(float(_cal1.get("nm_per_px")))
                        and math.isfinite(float(_cal1.get("u")))
                        and isinstance(_cal1.get("method"), str)
                        and gc.effective_calibration_hash(
                            _cal1.get("nm_per_px"), _cal1.get("u"),
                            _cal1.get("method"))
                        == _cal1.get("effective_hash"))
                except (TypeError, ValueError):
                    _prov_ok = False
                if not _prov_ok:
                    refusals.append(
                        f"{rid}/{kind}: submitted calibration "
                        f"provenance inconsistent")
                _cfg1 = s1.get("config")
                if not isinstance(_cfg1, dict) or \
                        gc.config_hash(_cfg1) != _dig(
                            s1, "experiment_identity", "config_hash"):
                    refusals.append(
                        f"{rid}/{kind}: submitted config record "
                        f"inconsistent with its config hash")
                for _what, _v1, _v2 in (
                        ("run_id", s1.get("run_id"), s2.get("run_id")),
                        ("config hash",
                         _dig(s1, "experiment_identity", "config_hash"),
                         _dig(s2, "experiment_identity", "config_hash")),
                        ("calibration effective hash",
                         _dig(s1, "calibration", "effective_hash"),
                         _dig(s2, "calibration", "effective_hash")),
                        ("calibration file hash",
                         _dig(s1, "calibration", "file_sha256"),
                         _dig(s2, "calibration", "file_sha256")),
                        ("roi file hash",
                         _dig(s1, "roi", "file_sha256"),
                         _dig(s2, "roi", "file_sha256")),
                        ("image hash",
                         _dig(s1, "image", "sha256"),
                         _dig(s2, "image", "sha256"))):
                    if _v1 != _v2:
                        refusals.append(
                            f"{rid}/{kind}: re-executed {_what} differs")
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
                if s1["lbar"]["status"] != s2["lbar"]["status"]:
                    refusals.append(f"{rid}/{kind}: re-executed Lbar status differs")
                if s1["lbar"]["segment_total"] != s2["lbar"]["segment_total"]:
                    refusals.append(f"{rid}/{kind}: re-executed segment_total differs")
                if s1["lbar"]["line_count"] != s2["lbar"]["line_count"]:
                    refusals.append(f"{rid}/{kind}: re-executed line_count differs")
                _num_eq(s1["lbar"]["line_length_total"],
                        s2["lbar"]["line_length_total"], "line_length_total")
                # the per-grain records are part of the certified
                # artifact (spec 2.9): labels, flags exactly; ECD and
                # area within the numeric tolerance
                _g1 = {g["grain_label"]: g for g in s1["grains"]}
                _g2 = {g["grain_label"]: g for g in s2["grains"]}
                if len(s1["grains"]) != len(s2["grains"]):
                    refusals.append(f"{rid}/{kind}: re-executed grain "
                                    f"record count differs")
                if set(_g1) != set(_g2):
                    refusals.append(f"{rid}/{kind}: re-executed grain "
                                    f"label set differs")
                else:
                    for _lab, _a in _g1.items():
                        _b = _g2[_lab]
                        _bad = (_a["used"] != _b["used"]
                                or _a["touches_border"] != _b["touches_border"])
                        if not _bad:
                            for _fld in ("ecd_nm", "area_nm2"):
                                _va, _vb = _a[_fld], _b[_fld]
                                if (_va is None) != (_vb is None):
                                    _bad = True
                                    break
                                if _va is not None:
                                    _d = _sym_diff(_va, _vb)
                                    if _d is None or _d > 0.001:
                                        _bad = True
                                        break
                        if _bad:
                            refusals.append(
                                f"{rid}/{kind}: re-executed grain "
                                f"{_lab} record differs")
                            break
                # the submitted grains.csv is a certified
                # deliverable too (Codex r85 MAJOR): it must agree
                # with the replayed grain records under the same
                # rules as the summary records
                _e_csv = by_key.get((rid, kind)) or {}
                _csv_path = os.path.join(
                    results_dir, _e_csv.get("dir", ""), "grains.csv")
                _csv_rows = None
                try:
                    with open(_csv_path, newline="",
                              encoding="utf-8") as _fh:
                        _rd_csv = csv.DictReader(_fh)
                        if _rd_csv.fieldnames != [
                                "grain_label", "area_nm2", "ecd_nm",
                                "feret_diameter_max",
                                "axis_major_length",
                                "axis_minor_length", "centroid_x_px",
                                "centroid_y_px", "solidity",
                                "touches_border", "used",
                                "risk_flags"]:
                            _csv_rows = None
                        else:
                            _csv_rows = list(_rd_csv)
                except (OSError, UnicodeDecodeError, csv.Error):
                    _csv_rows = None
                if _csv_rows is None:
                    refusals.append(f"{rid}/{kind}: submitted "
                                    f"grains.csv is missing or "
                                    f"unreadable")
                else:
                    _cg = {}
                    _csv_bad = False
                    for _r in _csv_rows:
                        try:
                            if _r["touches_border"] not in ("True",
                                                            "False") \
                                    or _r["used"] not in ("True",
                                                          "False"):
                                raise ValueError("boolean token")
                            _lab = int(_r["grain_label"])
                            _cg[_lab] = {
                                _fld: (float(_r[_fld])
                                       if _r[_fld] else None)
                                for _fld in ("ecd_nm", "area_nm2", "feret_diameter_max", "axis_major_length", "axis_minor_length", "centroid_x_px", "centroid_y_px", "solidity")}
                            _cg[_lab]["touches_border"] = \
                                _r["touches_border"] == "True"
                            _cg[_lab]["used"] = _r["used"] == "True"
                            _cg[_lab]["risk_flags"] = \
                                _r["risk_flags"]
                        except (KeyError, TypeError, ValueError):
                            _csv_bad = True
                            break
                    _full = replay_full.get((rid, kind)) or {}
                    _fg = {g["grain_label"]: g
                           for g in _full.get("grains", [])}
                    _fflags = _grain_flags(_full) if _full else {}
                    if _csv_bad or len(_cg) != len(_csv_rows) \
                            or set(_cg) != set(_fg):
                        refusals.append(f"{rid}/{kind}: submitted "
                                        f"grains.csv grain set "
                                        f"differs from the "
                                        f"re-executed records")
                    else:
                        for _lab, _a in _cg.items():
                            _b = _fg[_lab]
                            _bad = (_a["used"] != _b["used"]
                                    or _a["touches_border"]
                                    != _b["touches_border"]
                                    or _a["risk_flags"] != ";".join(
                                        _fflags.get(_lab, [])))
                            if not _bad:
                                for _fld in ("ecd_nm", "area_nm2", "feret_diameter_max", "axis_major_length", "axis_minor_length", "centroid_x_px", "centroid_y_px", "solidity"):
                                    _va, _vb = _a[_fld], _b[_fld]
                                    if (_va is None) != (_vb is None):
                                        _bad = True
                                        break
                                    if _va is not None:
                                        _d = _sym_diff(_va, _vb)
                                        if _d is None or _d > 0.001:
                                            _bad = True
                                            break
                            if _bad:
                                refusals.append(
                                    f"{rid}/{kind}: submitted "
                                    f"grains.csv record for grain "
                                    f"{_lab} differs from the "
                                    f"re-executed record")
                                break
                if s1["n_all"] != s2["n_all"]:
                    refusals.append(f"{rid}/{kind}: re-executed n_all differs")
                if s1["groove_area_fraction"] != s2["groove_area_fraction"]:
                    refusals.append(f"{rid}/{kind}: re-executed groove_area_fraction differs")
                if s1.get("groove_mask_sha256") != s2.get("groove_mask_sha256"):
                    refusals.append(f"{rid}/{kind}: re-executed groove_mask_sha256 differs")
            # matched-pair capture for the 4.4 effect decomposition
            if row["statistic"] == "mean_ecd" and "primary" in row_res:
                pop = row["population"]
                rp = row_res["primary"]
                p_ecd = {g["grain_label"]: g["ecd_nm"] for g in rp["grains"]}
                for kind in ("sensitivity_0.7", "sensitivity_1.4"):
                    if kind not in row_res:
                        continue
                    rv = row_res[kind]
                    if "population_ids" not in rp or "population_ids" not in rv:
                        # a no-result run has no populations to match;
                        # the decomposition records this kind through
                        # its aggregation path (not_decomposable), it
                        # must not crash the verdict (spec 4.4)
                        continue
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
            try:
                recorded = _load_json(diag_path)
            except gc.GrainError as e:
                refusals.append(
                    f"diagnostics.json unreadable: {e.message}")
                recorded = None
            if recorded is not None and not isinstance(recorded, dict):
                refusals.append("diagnostics.json is not a JSON object")
                recorded = None
            if recorded is None:
                pass
            elif recorded.get("core_set_hash") != core_set_hash(core_file_set()) or \
                    recorded.get("diagnostic_config_hash") != config_set_hashes()["diagnostic"]:
                refusals.append("recorded diagnostics core/config binding mismatch")
            rec_labels = (recorded.get("row_labels")
                          if isinstance(recorded, dict) else None)
            if not isinstance(rec_labels, dict):
                refusals.append("recorded diagnostics lack row label bindings")
            else:
                # deviated rows are outside the diagnostic's scope at
                # finalize: their recorded diagnostic evidence is
                # superseded by the stage-C deviation disposition, and
                # re-executing them (their inputs changed -- that IS
                # the deviation) could only manufacture a mismatch
                _dev_rids = set(dev_by_row) | set(row_input)
                _live_diag_rows = [r for r in rows
                                   if row_id_of(r) not in _dev_rids]
                _dev_conds = {(r["paper_id"], r["condition_id"])
                              for r in rows
                              if row_id_of(r) in _dev_rids}
                try:
                    re_diag, re_labels = run_diagnostics(
                        _live_diag_rows, pkg, _diagnostic_config())
                except gc.GrainError as ge:
                    refusals.append(f"diagnostic re-execution raised {ge.code}")
                    re_diag, re_labels = None, {}
                except Exception as ex:
                    refusals.append(
                        f"diagnostic re-execution raised "
                        f"{type(ex).__name__}")
                    re_diag, re_labels = None, {}
                rec_diag = recorded.get("diagnostics", {})
                if not isinstance(rec_diag, dict):
                    refusals.append(
                        "diagnostics.json diagnostics member is not "
                        "an object")
                    rec_diag = {}
                if re_diag is None:
                    # re-execution already refused above; skip comparisons
                    rec_diag = {}
                    rec_labels = {}
                for key, rv in rec_labels.items():
                    if key in _dev_rids:
                        continue
                    if re_labels.get(key) != rv:
                        refusals.append(f"diagnostic re-execution: labels differ for {key}")
                # completeness in the other direction (spec 2.9): a
                # submitted document that OMITS entries compares
                # nothing for them and authenticates nothing (r72)
                for key in re_labels:
                    if key not in _dev_rids and key not in rec_labels:
                        refusals.append(
                            f"diagnostic re-execution: submitted labels "
                            f"omit {key}")
                for key in (re_diag or {}):
                    _kp = key.split("/", 1)
                    if len(_kp) == 2 and tuple(_kp) in _dev_conds:
                        continue
                    if key not in rec_diag:
                        refusals.append(
                            f"diagnostic re-execution: submitted "
                            f"diagnostics omit {key}")
                for key, cv in rec_diag.items():
                    if not isinstance(cv, dict):
                        refusals.append(
                            f"diagnostic re-execution: submitted "
                            f"diagnostics entry {key} is not an object")
                        continue
                    _parts = key.split("/", 1)
                    if len(_parts) == 2 and tuple(_parts) in _dev_conds:
                        continue
                    rv = re_diag.get(key)
                    if rv is None:
                        refusals.append(f"diagnostic re-execution: condition {key} missing")
                        continue
                    if rv["retained_n"] != cv.get("retained_n") or rv["cap"] != cv.get("cap"):
                        refusals.append(f"diagnostic re-execution: {key} counts/cap differ")
                    if rv["diagnostic_failed"] != cv.get("diagnostic_failed") \
                            or rv["diagnostic_failure_reasons"] != cv.get(
                                "diagnostic_failure_reasons"):
                        refusals.append(f"diagnostic re-execution: {key} "
                                        f"failure state differs")
                    for field in ("band_ratio", "subgate_area_ratio"):
                        if field not in cv:
                            refusals.append(
                                f"diagnostic re-execution: {key} "
                                f"omits {field}")
                            continue
                        if (cv.get(field) is None) != (rv[field] is None):
                            refusals.append(f"diagnostic re-execution: "
                                            f"{key}.{field} nullness differs")
                            continue
                        d = _sym_diff(cv.get(field), rv[field])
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
    for _fk, _fcodes in _f_devs.items():
        judge_deviations.setdefault(_fk, set()).update(_fcodes)

    if refusals:
        record = {"verdict": None, "status": "DEVELOPMENT", "refusals": refusals}
        _write_json(record, args.out)
        print(json.dumps(record, ensure_ascii=True))
        return 1

    try:
        diag_doc = _load_json(os.path.join(pkg, "diagnostics.json")) \
            if os.path.isfile(os.path.join(pkg, "diagnostics.json")) else {}
        if not isinstance(diag_doc, dict):
            raise gc.GrainError("bad_json",
                                "diagnostics.json is not a JSON object")
    except gc.GrainError as e:
        record = {"verdict": None, "status": "DEVELOPMENT",
                  "refusals": [f"diagnostics unreadable: {e.message}"]}
        _write_json(record, args.out)
        print(json.dumps(record, ensure_ascii=True))
        return 1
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
                     ensure_ascii=True))
    return 0


# ---------------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(prog="grain_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("analyze")
    p.add_argument("--image", required=True)
    p.add_argument("--calibration",
                   help="per-image sidecar; required unless "
                        "--dataset-calibration is given")
    p.add_argument("--dataset-calibration",
                   help="dataset-default calibration.json (spec 2.2 "
                        "fallback for images without a sidecar)")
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
    p.add_argument("--baseline-path",
                   help="fixture baseline file (default: the repo baseline)")
    p.add_argument("--write-baseline", action="store_true",
                   help="create FIXTURE_BASELINE.json if absent (a deliberate "
                        "baseline-update act, never a gating side effect)")

    p = sub.add_parser("diagnose")
    p.add_argument("--registration", required=True)
    p.add_argument("--config")
    p.add_argument("--out")
    p.add_argument("--attempts-log")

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
            _clear_run_artifacts(
                args.out, inputs=(args.image, args.calibration,
                                  args.dataset_calibration, args.roi,
                                  args.config))
            cfg = _load_json(args.config) if args.config else gc.default_config()
            if not args.calibration and not args.dataset_calibration:
                raise gc.GrainError(
                    "missing_input",
                    "analyze requires --calibration (sidecar) or "
                    "--dataset-calibration (dataset default)")
            if args.nm_per_px_override is not None:
                if args.calibration:
                    code, _s, _r = _run_analyze_with_scale(
                        args.image, args.calibration, args.roi, cfg,
                        args.nm_per_px_override, args.out,
                        primary=not args.secondary)
                else:
                    _dnm, _du, _dm, _dbp = gc.compute_dataset_calibration(
                        _load_json(args.dataset_calibration))
                    code, _s, _r = _run_analyze_with_scale(
                        args.image, args.dataset_calibration, args.roi, cfg,
                        args.nm_per_px_override, args.out,
                        primary=not args.secondary,
                        cal_values=(_du, "dataset_default", _dbp))
                return code
            if args.calibration:
                code, _s, _r = run_analyze(args.image, args.calibration,
                                           args.roi, cfg, args.out,
                                           primary=not args.secondary)
            else:
                code, _s, _r = run_analyze_dataset_default(
                    args.image, args.dataset_calibration, args.roi, cfg,
                    args.out, primary=not args.secondary)
            return code
        if args.cmd == "fixture":
            return cmd_fixture(args)
        if args.cmd == "diagnose":
            return cmd_diagnose(args)
        if args.cmd == "batch":
            return cmd_batch(args)
        if args.cmd == "finalize":
            return cmd_finalize_entry(args)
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
                                         ensure_ascii=True))
                        return 1
                    if not os.path.isfile(args.from_log):
                        print(json.dumps({"error": "previous lineage log "
                                                   "not found"},
                                         ensure_ascii=True))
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
                                 ensure_ascii=True))
                return 1
            print(json.dumps({"attempts": "appended"}, ensure_ascii=True))
            return 0
        if args.cmd == "env-manifest":
            _write_json(installed_file_manifest(), args.out)
            print(json.dumps({"env-manifest": args.out}, ensure_ascii=True))
            return 0
    except gc.GrainError as e:
        print(json.dumps({"error": e.code, "message": e.message}, ensure_ascii=True))
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
