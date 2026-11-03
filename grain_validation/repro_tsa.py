"""FreeTSA token helper for the verdict reproduction set.

Build-time tooling only (not part of the frozen audit app): mints
real RFC 3161 tokens from FreeTSA and assembles the pinned cert
bundle the registration manifest binds. Verified end-to-end on
2026-11-03 against audit_app.grain_cli.verify_rfc3161_token_for_file:
signer fp 32e841a95cc1164101ffde41298ef2fc75c1c4372ef095e88a6bbd47dfb191fc,
root fp a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc,
token ordering flag True, accuracy unspecified (field omitted).
"""
import os
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".."))
from audit_app import grain_cli as _cli  # noqa: E402

TSA_URL = "https://freetsa.org/tsr"
ROOT_URL = "https://freetsa.org/files/cacert.pem"
SIGNER_FP = "32e841a95cc1164101ffde41298ef2fc75c1c4372ef095e88a6bbd47dfb191fc"
ROOT_FP = "a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc"


def _run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr.strip()[:200]}")
    return r


def mint_token(data_path, out_path):
    """Mint a TimeStampResp token over data_path via FreeTSA.

    The query must carry -cert so the response embeds the signer
    cert (the pin extraction and the CLI verifier rely on the
    response-shaped token file). Returns out_path.
    """
    tsq = out_path + ".tsq"
    _run(["openssl", "ts", "-query", "-data", data_path, "-no_nonce",
          "-sha256", "-cert", "-out", tsq])
    req = urllib.request.Request(
        TSA_URL, data=open(tsq, "rb").read(),
        headers={"Content-Type": "application/timestamp-query"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        body = resp.read()
    if len(body) < 100:
        raise RuntimeError(f"FreeTSA response too short ({len(body)} B)")
    with open(out_path, "wb") as f:
        f.write(body)
    return out_path


def build_pin_bundle(workdir):
    """Assemble signer-first PEM bundle; verify both fingerprints.

    Fetches the FreeTSA root, mints a probe token over a dummy
    attestation, extracts the embedded signer with the CLI's own
    unwrap, and writes tsa_pin_bundle.pem (signer first, then
    root — the pin is the FIRST certificate's fingerprint).
    Returns the bundle path.
    """
    os.makedirs(workdir, exist_ok=True)
    root = os.path.join(workdir, "freetsa_root.pem")
    with urllib.request.urlopen(ROOT_URL, timeout=60) as resp:
        open(root, "wb").write(resp.read())
    if _cli._cert_fingerprint(root) != ROOT_FP:
        raise RuntimeError("FreeTSA root fingerprint drifted — stop")
    probe = os.path.join(workdir, "probe_att.json")
    with open(probe, "w") as f:
        f.write('{"registration_commit":"%s","index_sha256":"%s"}'
                % ("0" * 40, "0" * 64))
    tsr = mint_token(probe, os.path.join(workdir, "probe.tsr"))
    tok = _cli._extract_tstoken(tsr)
    if tok is None:
        raise RuntimeError("probe token did not unwrap")
    der = os.path.join(workdir, "probe_token.der")
    open(der, "wb").write(tok)
    signer = os.path.join(workdir, "freetsa_signer.pem")
    _run(["openssl", "cms", "-verify", "-inform", "DER", "-in", der,
          "-noverify", "-purpose", "any", "-out", os.devnull,
          "-signer", signer])
    if _cli._cert_fingerprint(signer) != SIGNER_FP:
        raise RuntimeError("FreeTSA signer fingerprint drifted — stop")
    bundle = os.path.join(workdir, "tsa_pin_bundle.pem")
    with open(bundle, "wb") as out:
        out.write(open(signer, "rb").read())
        out.write(open(root, "rb").read())
    if _cli._cert_fingerprint(bundle) != SIGNER_FP:
        raise RuntimeError("bundle pin is not the signer fingerprint")
    return bundle


if __name__ == "__main__":
    wd = sys.argv[1] if len(sys.argv) > 1 else "."
    print("bundle:", build_pin_bundle(wd))
