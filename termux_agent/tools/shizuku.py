"""Shizuku (`rish`) integration for privileged ADB-level Android actions without root."""

from __future__ import annotations

import asyncio
import os
import re
import shlex
import shutil
from pathlib import Path
from typing import Any

from termux_agent.security import SHELL_CHAIN_OPERATORS, SUBSHELL_PATTERN
from termux_agent.tools.base import Tool, ToolContext


SHIZUKU_SETUP_HINT = (
    "Shizuku `rish` binary was not found.\n"
    "Setup instructions for Termux:\n"
    "1. Start the Shizuku service in the Shizuku app (via Wireless Debugging or ADB).\n"
    "2. Open 'Use Shizuku in terminal apps' -> 'Export files' in Shizuku.\n"
    "3. Copy `rish` and `rish_shizuku.dex` into `$PREFIX/bin` (or `~/rish`) and run `chmod +x $PREFIX/bin/rish`.\n"
    "4. Optionally configure `SHIZUKU_RISH_PATH` and `RISH_APPLICATION_ID=com.termux`."
)

RISH_READONLY_COMMANDS: tuple[tuple[str, ...], ...] = (
    ("id",),
    ("whoami",),
    ("uname",),
    ("getprop",),
    ("dumpsys",),
    ("ls",),
    ("cat",),
    ("ps",),
    ("df",),
    ("pm", "list"),
    ("pm", "path"),
    ("pm", "dump"),
    ("settings", "get"),
    ("settings", "list"),
    ("wm", "size"),
    ("wm", "density"),
)

_SAFE_PACKAGE_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
_SAFE_SETTING_KEY_RE = re.compile(r"^[a-zA-Z0-9._:/-]+$")


def find_rish_binary(configured_path: str = "") -> str | None:
    """Locate the Shizuku `rish` executable."""
    if configured_path:
        candidate = Path(configured_path).expanduser()
        if candidate.is_file():
            return str(candidate)

    in_path = shutil.which("rish")
    if in_path:
        return in_path

    candidates: list[Path] = []
    prefix = os.environ.get("PREFIX")
    if prefix:
        candidates.append(Path(prefix) / "bin" / "rish")
    candidates.extend(
        [
            Path.home() / ".local" / "bin" / "rish",
            Path.home() / "bin" / "rish",
            Path.home() / "rish" / "rish",
            Path.home() / "rish",
        ]
    )
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def is_rish_command_readonly(command: str) -> bool:
    """Return True if every chained segment in `command` is a read-only ADB inspection command."""
    cmd = command.strip()
    if not cmd or SUBSHELL_PATTERN.search(cmd) or ">" in cmd:
        return False

    segments = [seg.strip() for seg in SHELL_CHAIN_OPERATORS.split(cmd) if seg.strip()]
    if not segments:
        return False

    for seg in segments:
        try:
            tokens = shlex.split(seg, posix=True)
        except ValueError:
            return False
        if not tokens:
            return False
        head = Path(tokens[0]).name.lower()
        sub = tokens[1].lower() if len(tokens) > 1 else ""
        matched = False
        for rule in RISH_READONLY_COMMANDS:
            if len(rule) == 1 and head == rule[0]:
                matched = True
                break
            if len(rule) == 2 and head == rule[0] and sub == rule[1]:
                matched = True
                break
        if not matched:
            return False
    return True


async def _exec_rish_raw(command: str, ctx: ToolContext, timeout: int | None = None) -> tuple[int, str, str]:
    if not ctx.config.shizuku.enabled:
        return 1, "", "Shizuku support is disabled in configuration (`shizuku.enabled = false`)."

    rish_bin = find_rish_binary(ctx.config.shizuku.rish_path)
    if not rish_bin:
        return 127, "", SHIZUKU_SETUP_HINT

    env = dict(os.environ)
    env.setdefault("RISH_APPLICATION_ID", ctx.config.shizuku.application_id or "com.termux")
    effective_timeout = max(1, min(int(timeout or ctx.config.shizuku.timeout), 300))

    proc = await asyncio.create_subprocess_exec(
        rish_bin,
        "-c",
        command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=effective_timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return 124, "", f"rish command timed out ({effective_timeout}s): `{command}`"

    return (
        int(proc.returncode or 0),
        stdout_b.decode("utf-8", errors="replace").strip(),
        stderr_b.decode("utf-8", errors="replace").strip(),
    )


def _format_rish_result(code: int, stdout: str, stderr: str) -> str:
    if code == 127 and stderr.startswith("Shizuku `rish`"):
        return stderr
    parts = [f"Exit code: {code}"]
    if stdout:
        parts.append(f"STDOUT:\n{stdout}")
    if stderr:
        parts.append(f"STDERR:\n{stderr}")
    if not stdout and not stderr:
        parts.append("(no output)")
    return "\n\n".join(parts)


async def _shizuku_status(args: dict[str, Any], ctx: ToolContext) -> str:
    if not ctx.config.shizuku.enabled:
        return "Shizuku is disabled in configuration (`SHIZUKU_ENABLED=false`)."
    rish_bin = find_rish_binary(ctx.config.shizuku.rish_path)
    if not rish_bin:
        return SHIZUKU_SETUP_HINT
    code, stdout, stderr = await _exec_rish_raw("id", ctx, timeout=10)
    if code != 0:
        return (
            f"Found `rish` binary ({rish_bin}), but the Shizuku service is not responding (exit {code}).\n"
            f"Details: {stderr or stdout or 'no output'}\n"
            "Verify that Shizuku is running and Termux is authorized."
        )
    return (
        f"Shizuku is active and ready.\n"
        f"Binary: {rish_bin}\n"
        f"RISH_APPLICATION_ID: {ctx.config.shizuku.application_id}\n"
        f"Execution identity: {stdout}"
    )


async def _rish_exec(args: dict[str, Any], ctx: ToolContext) -> str:
    command = str(args.get("command", "")).strip()
    if not command:
        return "Error: `command` parameter is required."

    eval_res = ctx.security.evaluate_command(command)
    if eval_res.is_catastrophic:
        return f"Blocked by security policy: {eval_res.reason}"

    readonly = is_rish_command_readonly(command)
    mode = ctx.config.security.mode
    if not readonly:
        if mode == "safe":
            return (
                "Blocked in `safe` mode: only read-only commands are permitted via `rish` "
                "(`pm list`, `dumpsys`, `settings get`, `getprop`, `id`, `wm`)."
            )
        if mode == "confirm":
            approved = await ctx.request_confirmation(
                "rish",
                f"Execute privileged command via Shizuku (`rish`):\n`{command}`",
            )
            if not approved:
                return f"Shizuku command denied: `{command}`"

    timeout = int(args.get("timeout") or ctx.config.shizuku.timeout)
    code, stdout, stderr = await _exec_rish_raw(command, ctx, timeout=timeout)
    return _format_rish_result(code, stdout, stderr)


async def _shizuku_packages(args: dict[str, Any], ctx: ToolContext) -> str:
    action = str(args.get("action", "list")).strip().lower()
    package = str(args.get("package") or "").strip()
    filter_q = str(args.get("filter") or "").strip().lower()

    if action == "list":
        scope = str(args.get("scope") or "third_party").strip().lower()
        flag = {"all": "", "third_party": "-3", "system": "-s", "disabled": "-d", "enabled": "-e"}.get(scope, "-3")
        cmd = f"pm list packages {flag}".strip()
        code, stdout, stderr = await _exec_rish_raw(cmd, ctx)
        if code != 0:
            return _format_rish_result(code, stdout, stderr)
        lines = [line.removeprefix("package:") for line in stdout.splitlines() if line.strip()]
        if filter_q:
            lines = [p for p in lines if filter_q in p.lower()]
        if not lines:
            return "No packages matched the given filter."
        return f"Packages found: {len(lines)}\n" + "\n".join(lines[:200])

    if not package or not _SAFE_PACKAGE_RE.match(package):
        return "Error: provide a valid package name (e.g. `com.example.app`)."

    if action == "info":
        code, stdout, stderr = await _exec_rish_raw(f"pm path {package}", ctx)
        return _format_rish_result(code, stdout, stderr)

    mutating_map = {
        "force_stop": (f"am force-stop {package}", f"Force-stop `{package}`"),
        "enable": (f"pm enable {package}", f"Enable package `{package}`"),
        "disable": (f"pm disable-user --user 0 {package}", f"Disable package `{package}` for current user"),
        "launch": (
            f"monkey -p {package} -c android.intent.category.LAUNCHER 1",
            f"Launch application `{package}`",
        ),
    }
    if action not in mutating_map:
        return "Unsupported action. Available: `list`, `info`, `force_stop`, `enable`, `disable`, `launch`."

    cmd, desc = mutating_map[action]
    approved = await ctx.request_confirmation("shizuku_packages", f"{desc}\nCommand: `rish -c \"{cmd}\"`")
    if not approved:
        return f"Action `{action}` for `{package}` was denied by security policy or user."
    code, stdout, stderr = await _exec_rish_raw(cmd, ctx)
    return _format_rish_result(code, stdout, stderr)


async def _shizuku_settings(args: dict[str, Any], ctx: ToolContext) -> str:
    action = str(args.get("action", "get")).strip().lower()
    namespace = str(args.get("namespace", "system")).strip().lower()
    key = str(args.get("key") or "").strip()
    value = args.get("value")

    if namespace not in ("system", "secure", "global"):
        return "Error: `namespace` must be `system`, `secure`, or `global`."

    if action == "list":
        code, stdout, stderr = await _exec_rish_raw(f"settings list {namespace}", ctx)
        return _format_rish_result(code, stdout, stderr)

    if not key or not _SAFE_SETTING_KEY_RE.match(key):
        return "Error: provide a valid Android setting `key`."

    if action == "get":
        code, stdout, stderr = await _exec_rish_raw(f"settings get {namespace} {key}", ctx)
        return _format_rish_result(code, stdout, stderr)

    if action == "put":
        if value is None:
            return "Error: `put` requires a `value` parameter."
        val_quoted = shlex.quote(str(value))
        cmd = f"settings put {namespace} {key} {val_quoted}"
        approved = await ctx.request_confirmation("shizuku_settings", f"Modify Android setting:\n`{cmd}`")
        if not approved:
            return "Android setting modification denied."
        code, stdout, stderr = await _exec_rish_raw(cmd, ctx)
        return _format_rish_result(code, stdout, stderr)

    return "Unsupported action. Available: `get`, `list`, `put`."


async def _shizuku_input(args: dict[str, Any], ctx: ToolContext) -> str:
    action = str(args.get("action", "")).strip().lower()
    if action == "tap":
        x, y = int(args.get("x", 0)), int(args.get("y", 0))
        cmd = f"input tap {x} {y}"
    elif action == "swipe":
        x1, y1 = int(args.get("x", 0)), int(args.get("y", 0))
        x2, y2 = int(args.get("x2", 0)), int(args.get("y2", 0))
        duration = max(50, min(int(args.get("duration_ms") or 300), 5000))
        cmd = f"input swipe {x1} {y1} {x2} {y2} {duration}"
    elif action == "keyevent":
        key = str(args.get("key", "")).strip()
        if not key or not re.match(r"^[A-Z0-9_]+$", key):
            return "Error: provide a valid `key` (e.g. `KEYCODE_HOME`, `KEYCODE_BACK`, `26`)."
        cmd = f"input keyevent {key}"
    elif action == "text":
        text = str(args.get("text", ""))
        if not text:
            return "Error: `text` parameter is required."
        escaped = text.replace(" ", "%s")
        cmd = f"input text {shlex.quote(escaped)}"
    else:
        return "Unsupported action. Available: `tap`, `swipe`, `keyevent`, `text`."

    approved = await ctx.request_confirmation("shizuku_input", f"Simulate device input:\n`{cmd}`")
    if not approved:
        return "`shizuku_input` action denied."
    code, stdout, stderr = await _exec_rish_raw(cmd, ctx)
    return _format_rish_result(code, stdout, stderr)


async def _shizuku_screencap(args: dict[str, Any], ctx: ToolContext) -> str:
    output = str(args.get("output_path") or "screenshot.png").strip()
    resolved = ctx.security.check_path(output, ctx.workspace)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    cmd = f"screencap -p {shlex.quote(str(resolved))}"
    code, stdout, stderr = await _exec_rish_raw(cmd, ctx, timeout=20)
    if code == 0:
        return f"Screenshot saved: {resolved}"
    return _format_rish_result(code, stdout, stderr)


def build_shizuku_tools() -> list[Tool]:
    return [
        Tool(
            name="shizuku_status",
            category="shizuku",
            description="Check whether `rish` is installed and the Shizuku service is active.",
            parameters={"type": "object", "properties": {}},
            handler=_shizuku_status,
        ),
        Tool(
            name="rish_exec",
            category="shizuku",
            description=(
                "Execute a privileged ADB-shell command via Shizuku (`rish -c <command>`). "
                "Read-only commands (pm list, dumpsys, settings get, getprop) run immediately; "
                "mutating commands require confirmation."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Command to execute via rish -c"},
                    "timeout": {"type": "integer", "description": "Timeout in seconds (max 300)"},
                },
                "required": ["command"],
            },
            handler=_rish_exec,
        ),
        Tool(
            name="shizuku_packages",
            category="shizuku",
            description="Manage Android packages via Shizuku: list, info, force_stop, enable, disable, launch.",
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["list", "info", "force_stop", "enable", "disable", "launch"],
                    },
                    "package": {"type": "string", "description": "Package name (e.g. com.whatsapp)"},
                    "scope": {
                        "type": "string",
                        "enum": ["third_party", "system", "all", "disabled", "enabled"],
                        "description": "Filter scope for action=list",
                    },
                    "filter": {"type": "string", "description": "Substring filter for package names"},
                },
                "required": ["action"],
            },
            handler=_shizuku_packages,
        ),
        Tool(
            name="shizuku_settings",
            category="shizuku",
            description="Read (`get`, `list`) or write (`put`) Android `system`, `secure`, or `global` settings via Shizuku.",
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["get", "list", "put"]},
                    "namespace": {"type": "string", "enum": ["system", "secure", "global"]},
                    "key": {"type": "string", "description": "Setting key (e.g. screen_brightness)"},
                    "value": {"type": "string", "description": "New value (for action=put)"},
                },
                "required": ["action", "namespace"],
            },
            handler=_shizuku_settings,
        ),
        Tool(
            name="shizuku_input",
            category="shizuku",
            description="Simulate taps, swipes, keyevents, or text input on Android via Shizuku (`input`).",
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["tap", "swipe", "keyevent", "text"]},
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                    "x2": {"type": "integer", "description": "End X coordinate (for swipe)"},
                    "y2": {"type": "integer", "description": "End Y coordinate (for swipe)"},
                    "duration_ms": {"type": "integer", "description": "Swipe duration in ms"},
                    "key": {"type": "string", "description": "Keyevent name or code (e.g. KEYCODE_HOME)"},
                    "text": {"type": "string", "description": "Text to type (for action=text)"},
                },
                "required": ["action"],
            },
            handler=_shizuku_input,
        ),
        Tool(
            name="shizuku_screencap",
            category="shizuku",
            description="Capture an Android screenshot via Shizuku (`screencap -p`).",
            parameters={
                "type": "object",
                "properties": {
                    "output_path": {"type": "string", "description": "Output PNG path (default screenshot.png)"},
                },
            },
            handler=_shizuku_screencap,
        ),
    ]
