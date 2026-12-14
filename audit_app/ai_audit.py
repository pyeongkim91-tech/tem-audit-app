"""AI-assisted Stage-4 audit clients.

Three backends, all returning ``{"decision": "keep"|"force_reject",
"reason": str}`` for one object crop image:

* :class:`OpenAIClient` — OpenAI Chat Completions with a data-URI image,
  plain ``urllib`` (no extra dependency).
* :class:`AnthropicClient` — Anthropic Messages API with a base64 image
  block, plain ``urllib``.
* :class:`CLIClient` — a locally installed / logged-in ``claude`` or
  ``codex`` CLI (found with :func:`shutil.which`), invoked with the same
  prompt; the crop image is passed by path (codex: ``--image`` flag;
  claude: the prompt instructs it to read the file).
* :class:`MockAIClient` — canned responses for tests / offline demos.

The prompt encodes the RUNBOOK Stage-4 discriminator verbatim in substance
and demands a JSON-only answer. Verdict parsing is defensive: code fences,
surrounding prose and minor wording variants are tolerated; anything else
raises :class:`VerdictError`.

API keys live in a per-user settings JSON (QStandardPaths
AppLocalDataLocation — see ``audit_app.settings_read_path``; pre-1.0
next-to-the-app ``app_settings.json`` files are still read as a fallback) —
local only, never transmitted anywhere except the chosen provider's API.
"""
from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import settings_read_path, settings_write_path

# --------------------------------------------------------------------------
# Prompt (RUNBOOK Stage 4 discriminator, verbatim in substance)
# --------------------------------------------------------------------------

DISCRIMINATOR_RULES = """\
You are performing the Stage-4 visual audit of an object-audited TEM/STEM
particle-size analysis. Segmentation (watershed) cannot always split two
touching nanocrystals whose merged envelope is smooth enough to pass the
geometric acceptance gates; those become one oversized merged doublet.
Your job is to decide, for the single object marked at the CENTER of the
crop image, whether it is a genuine single particle or a merged doublet.

Discriminator (apply exactly):
- Genuine single particle -> keep. This INCLUDES cuboidal particles: a
  uniform bright square with aspect ratio about 1.1-1.4 is a real crystal.
  Low circularity alone is NOT a reason to reject - cuboids are real.
- Merged doublet -> force_reject. Signs: two distinct bright cores inside
  one contour, or a visible neck / intensity valley between two lobes
  under one contour; typically aspect ratio >= ~1.6 and equivalent
  diameter >= ~1.4x the condition median.
- If the marked object is ambiguous but shows no clear two-core or neck
  evidence, keep it. Do not reject to hit a number; reject only individual
  objects with positive doublet evidence.

Answer with JSON ONLY, no prose, no markdown fences:
{"decision": "keep" or "force_reject", "reason": "one short sentence citing the visual evidence"}"""


def build_prompt(metrics: dict | None = None) -> str:
    """Full audit prompt; optionally appends the object's measured metrics."""
    prompt = DISCRIMINATOR_RULES
    if metrics:
        lines = ["", "Measured metrics of the marked object (context only;"
                 " the visual evidence decides):"]
        label_map = {
            "image_key": "image",
            "equivalent_diameter_nm": "ECD (nm)",
            "feret_aspect_ratio": "aspect ratio",
            "solidity": "solidity",
            "circularity": "circularity",
            "condition_median_ecd_nm": "condition median ECD (nm)",
            "condition": "condition",
        }
        for key, label in label_map.items():
            if metrics.get(key) is not None:
                value = metrics[key]
                if isinstance(value, float):
                    value = f"{value:.3f}"
                lines.append(f"- {label}: {value}")
        prompt = prompt + "\n" + "\n".join(lines)
    return prompt


# --------------------------------------------------------------------------
# Verdict parsing (defensive)
# --------------------------------------------------------------------------


class VerdictError(ValueError):
    """Raised when a model response cannot be parsed into a verdict."""


def _extract_json_object(text: str) -> dict:
    """Find and decode the first JSON object containing a "decision" key."""
    candidates = []
    stripped = text.strip()
    if stripped:
        candidates.append(stripped)
    # Strip markdown code fences.
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        candidates.insert(0, fence.group(1))
    # Balanced-brace scan for embedded objects.
    start = None
    depth = 0
    in_string = False
    escaped = False
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                candidates.append(text[start : i + 1])
                start = None
    last_error: Exception | None = None
    for candidate in candidates:
        try:
            obj = json.loads(candidate)
        except (json.JSONDecodeError, TypeError) as exc:
            last_error = exc
            continue
        if isinstance(obj, dict) and "decision" in obj:
            return obj
    raise VerdictError(
        f"No JSON verdict found in response (first 200 chars: {text[:200]!r})"
    ) from last_error


def parse_verdict(text: str) -> dict:
    """Parse a model response into {"decision": ..., "reason": ...}."""
    obj = _extract_json_object(text)
    raw = str(obj.get("decision", "")).strip().lower().replace(" ", "_")
    aliases = {
        "keep": "keep",
        "accept": "keep",
        "genuine": "keep",
        "single": "keep",
        "force_reject": "force_reject",
        "reject": "force_reject",
        "force-reject": "force_reject",
        "doublet": "force_reject",
        "merged_doublet": "force_reject",
    }
    if raw not in aliases:
        raise VerdictError(f"Unrecognized decision value: {obj.get('decision')!r}")
    return {"decision": aliases[raw], "reason": str(obj.get("reason", "")).strip()}


# --------------------------------------------------------------------------
# Clients
# --------------------------------------------------------------------------


class AIAuditClient:
    """Base class: audit one crop image, return a verdict dict."""

    name = "base"

    def audit(self, image_path: str | Path, metrics: dict | None = None) -> dict:
        raise NotImplementedError


class MockAIClient(AIAuditClient):
    """Canned-response client for tests and offline demos."""

    name = "mock"

    def __init__(self, responses: list[str] | str):
        if isinstance(responses, str):
            responses = [responses]
        self._responses = list(responses)
        self._index = 0
        self.calls: list[dict] = []

    def audit(self, image_path: str | Path, metrics: dict | None = None) -> dict:
        self.calls.append({"image_path": str(image_path), "metrics": metrics})
        if self._index < len(self._responses):
            raw = self._responses[self._index]
        else:
            raw = self._responses[-1]
        self._index += 1
        return parse_verdict(raw)


def _image_data_uri(image_path: Path) -> str:
    data = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"


class OpenAIClient(AIAuditClient):
    """OpenAI Chat Completions (vision) via urllib."""

    name = "openai"
    API_URL = "https://api.openai.com/v1/chat/completions"

    def __init__(self, api_key: str, model: str = "gpt-4o", timeout: float = 120.0):
        if not api_key:
            raise ValueError("OpenAI API key is empty.")
        self.api_key = api_key
        self.model = model or "gpt-4o"
        self.timeout = timeout

    def audit(self, image_path: str | Path, metrics: dict | None = None) -> dict:
        image_path = Path(image_path)
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": build_prompt(metrics)},
                        {
                            "type": "image_url",
                            "image_url": {"url": _image_data_uri(image_path)},
                        },
                    ],
                }
            ],
            "temperature": 0,
            "max_tokens": 400,
        }
        request = urllib.request.Request(
            self.API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise RuntimeError(f"OpenAI API error (HTTP {exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"OpenAI API connection failed: {exc.reason}") from exc
        try:
            text = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Unexpected OpenAI response shape: {str(body)[:300]}") from exc
        return parse_verdict(text)


class AnthropicClient(AIAuditClient):
    """Anthropic Messages API (vision) via urllib."""

    name = "anthropic"
    API_URL = "https://api.anthropic.com/v1/messages"
    API_VERSION = "2023-06-01"

    def __init__(
        self, api_key: str, model: str = "claude-sonnet-4-5", timeout: float = 120.0
    ):
        if not api_key:
            raise ValueError("Anthropic API key is empty.")
        self.api_key = api_key
        self.model = model or "claude-sonnet-4-5"
        self.timeout = timeout

    def audit(self, image_path: str | Path, metrics: dict | None = None) -> dict:
        image_path = Path(image_path)
        payload = {
            "model": self.model,
            "max_tokens": 400,
            "temperature": 0,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": base64.b64encode(
                                    image_path.read_bytes()
                                ).decode("ascii"),
                            },
                        },
                        {"type": "text", "text": build_prompt(metrics)},
                    ],
                }
            ],
        }
        request = urllib.request.Request(
            self.API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": self.API_VERSION,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise RuntimeError(f"Anthropic API error (HTTP {exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Anthropic API connection failed: {exc.reason}") from exc
        texts = [
            block.get("text", "")
            for block in body.get("content", [])
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        if not texts:
            raise RuntimeError(f"No text in the Anthropic response: {str(body)[:300]}")
        return parse_verdict("\n".join(texts))


def wrap_windows_shim(cmd: list[str], platform: str | None = None) -> list[str]:
    """Wrap a command for Windows batch-file shims.

    On Windows, npm-installed ``claude`` / ``codex`` resolve through
    ``shutil.which`` to ``.cmd`` / ``.bat`` shim scripts, which
    :func:`subprocess.run` cannot execute directly (CreateProcess only
    accepts real executables). Prefixing with ``cmd /c`` runs the shim the
    way a shell would. POSIX platforms are returned unchanged.
    """
    platform = sys.platform if platform is None else platform
    if platform == "win32" and cmd:
        suffix = Path(cmd[0]).suffix.lower()
        if suffix in (".cmd", ".bat"):
            return ["cmd", "/c", *cmd]
    return cmd


class CLIClient(AIAuditClient):
    """Audit via a locally installed, already logged-in AI CLI.

    * ``claude``: invoked in print mode (``-p``); the prompt tells it to
      read the crop image file from disk (Read tool allowed).
    * ``codex``: invoked via ``codex exec --image <path>``.
    """

    name = "cli"

    def __init__(
        self,
        kind: str,
        executable: str | None = None,
        model: str | None = None,
        timeout: float = 300.0,
    ):
        if kind not in ("claude", "codex"):
            raise ValueError(f"Unsupported CLI kind: {kind}")
        self.kind = kind
        self.executable = executable or shutil.which(kind)
        if not self.executable:
            raise ValueError(f"{kind} CLI not found on PATH.")
        self.model = model or None
        self.timeout = timeout

    def build_command(self, image_path: Path, prompt: str) -> list[str]:
        if self.kind == "claude":
            full_prompt = (
                prompt
                + f"\n\nThe object crop image (PNG) is saved at this local path: "
                f"{image_path}\nRead that image file first, then answer with the "
                f"JSON verdict only."
            )
            cmd = [self.executable, "-p", full_prompt, "--allowedTools", "Read"]
            if self.model:
                cmd += ["--model", self.model]
            return wrap_windows_shim(cmd)
        cmd = [self.executable, "exec", "--image", str(image_path)]
        if self.model:
            cmd += ["--model", self.model]
        cmd.append(prompt)
        return wrap_windows_shim(cmd)

    def audit(self, image_path: str | Path, metrics: dict | None = None) -> dict:
        image_path = Path(image_path)
        cmd = self.build_command(image_path, build_prompt(metrics))
        run_kwargs: dict = {}
        if sys.platform == "win32":
            # A windowed (PyInstaller) parent must not flash a console
            # window for the console-subprocess CLI.
            run_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                **run_kwargs,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"{self.kind} CLI timed out ({self.timeout:.0f}s)"
            ) from exc
        except OSError as exc:
            raise RuntimeError(f"{self.kind} CLI execution failed: {exc}") from exc
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "")[:300]
            raise RuntimeError(
                f"{self.kind} CLI exit code {proc.returncode}: {detail}"
            )
        return parse_verdict(proc.stdout)


def available_clis() -> dict[str, str | None]:
    """Detect locally installed AI CLIs: {"claude": path|None, "codex": path|None}."""
    return {"claude": shutil.which("claude"), "codex": shutil.which("codex")}


# --------------------------------------------------------------------------
# Local settings (API key etc.) — per-user app data location, local only.
# --------------------------------------------------------------------------

_SETTINGS_DEFAULTS = {
    "provider": "openai",
    "api_key": "",
    "model": "",
    "cli_choice": "claude",
    "auto_apply": False,
    # i18n spec section 1: "" means unset — the first run falls back
    # to the normalized system locale, then en.
    "locale": "",
}


def load_settings() -> dict:
    """Load the settings JSON (per-user app data); defaults when absent."""
    settings = dict(_SETTINGS_DEFAULTS)
    path = settings_read_path()
    try:
        if path.exists():
            # utf-8-sig: tolerate a BOM if the file was hand-edited.
            stored = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(stored, dict):
                settings.update({k: stored[k] for k in _SETTINGS_DEFAULTS if k in stored})
    except (OSError, json.JSONDecodeError):
        pass
    return settings


def save_settings(settings: dict) -> Path:
    """Persist the settings subset to the per-user settings file.

    Co-existence contract (i18n spec section 1): the file is shared
    between writers (AI panel, language combo). A key missing from
    the caller's dict keeps its CURRENT on-disk value, so no writer
    can erase another writer's key."""
    path = settings_write_path()
    disk: dict = {}
    try:
        if path.exists():
            stored = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(stored, dict):
                disk = stored
    except (OSError, json.JSONDecodeError):
        pass
    subset = {
        k: settings.get(k, disk.get(k, _SETTINGS_DEFAULTS[k]))
        for k in _SETTINGS_DEFAULTS
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(subset, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return path
