"""Shell execution and system monitoring tools."""

from __future__ import annotations

import asyncio
import os
import platform
import shutil
from pathlib import Path
from typing import Any

from termux_agent.security import CommandDecision
from termux_agent.tools.base import Tool, ToolContext


async def _run_shell(args: dict[str, Any], ctx: ToolContext) -> str:
    command = str(args.get("command", "")).strip()
    if not command:
        return "Error: `command` parameter is required."

    cwd_str = str(args.get("cwd") or "").strip()
    cwd = ctx.security.check_path(cwd_str, ctx.workspace) if cwd_str else ctx.workspace
    if not cwd.is_dir():
        return f"Working directory not found: {cwd}"

    evaluation = ctx.security.evaluate_command(command)
    if evaluation.decision == CommandDecision.DENY:
        return f"Blocked by security policy: {evaluation.reason}"

    if evaluation.decision == CommandDecision.CONFIRM:
        approved = await ctx.request_confirmation("shell", f"Execute shell command:\n`{command}`\n({evaluation.reason})")
        if not approved:
            return f"Command execution denied: `{command}`"

    timeout = max(1, min(int(args.get("timeout") or ctx.config.security.shell_timeout), 300))
    proc = await asyncio.create_subprocess_shell(
        command,
        cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return f"Command timed out ({timeout}s) and was terminated: `{command}`"

    stdout = stdout_b.decode("utf-8", errors="replace").strip()
    stderr = stderr_b.decode("utf-8", errors="replace").strip()

    parts = [f"Exit code: {proc.returncode}"]
    if stdout:
        parts.append(f"STDOUT:\n{stdout}")
    if stderr:
        parts.append(f"STDERR:\n{stderr}")
    if not stdout and not stderr:
        parts.append("(no output)")
    return "\n\n".join(parts)


def _read_proc_meminfo() -> dict[str, int]:
    info: dict[str, int] = {}
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return info
    try:
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            parts = val.strip().split()
            if parts and parts[0].isdigit():
                info[key.strip()] = int(parts[0])
    except OSError:
        pass
    return info


def _system_info(args: dict[str, Any], ctx: ToolContext) -> str:
    disk_target = str(args.get("path") or ctx.workspace)
    disk = shutil.disk_usage(disk_target)
    gb = 1024**3
    lines = [
        f"Platform: {platform.system()} {platform.release()} ({platform.machine()})",
        f"Termux: {'yes' if os.environ.get('PREFIX', '').startswith('/data/data/com.termux') else 'no'}",
        f"Python: {platform.python_version()}",
        f"CPU cores: {os.cpu_count() or 'unknown'}",
        f"Disk ({disk_target}): {disk.free / gb:.2f} GB free / {disk.total / gb:.2f} GB total ({disk.used / disk.total * 100:.1f}% used)",
    ]

    if hasattr(os, "getloadavg"):
        try:
            l1, l5, l15 = os.getloadavg()
            lines.append(f"Load average: {l1:.2f}, {l5:.2f}, {l15:.2f}")
        except OSError:
            pass

    mem = _read_proc_meminfo()
    if "MemTotal" in mem:
        total_mb = mem["MemTotal"] / 1024
        avail_mb = mem.get("MemAvailable", mem.get("MemFree", 0)) / 1024
        used_mb = total_mb - avail_mb
        lines.append(f"RAM: {used_mb:.0f} MB used / {total_mb:.0f} MB total ({avail_mb:.0f} MB free)")

    uptime_file = Path("/proc/uptime")
    if uptime_file.is_file():
        try:
            secs = float(uptime_file.read_text(encoding="utf-8").split()[0])
            hours = int(secs // 3600)
            mins = int((secs % 3600) // 60)
            lines.append(f"Uptime: {hours}h {mins}m")
        except (OSError, ValueError):
            pass

    return "\n".join(lines)


async def _list_processes(args: dict[str, Any], ctx: ToolContext) -> str:
    limit = max(1, min(int(args.get("limit") or 25), 100))
    filter_name = str(args.get("filter") or "").strip().lower()

    cmd = "tasklist" if platform.system() == "Windows" else "ps -eo pid,pcpu,pmem,comm --sort=-pcpu"

    proc = await asyncio.create_subprocess_shell(
        cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=15)
    out = stdout_b.decode("utf-8", errors="replace").splitlines()
    if not out:
        return stderr_b.decode("utf-8", errors="replace") or "Failed to list running processes."

    header = out[:1]
    body = out[1:]
    if filter_name:
        body = [line for line in body if filter_name in line.lower()]
    return "\n".join(header + body[:limit])


def build_shell_tools() -> list[Tool]:
    return [
        Tool(
            name="run_shell",
            category="system",
            description="Execute a shell command in the terminal with security policy checks and timeout.",
            parameters={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command"},
                    "cwd": {"type": "string", "description": "Working directory (optional)"},
                    "timeout": {"type": "integer", "description": "Timeout in seconds (max 300)"},
                },
                "required": ["command"],
            },
            handler=_run_shell,
        ),
        Tool(
            name="system_info",
            category="system",
            description="Return system diagnostics: OS, CPU, RAM, disk usage, and uptime.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path for checking free disk space"},
                },
            },
            handler=_system_info,
        ),
        Tool(
            name="list_processes",
            category="system",
            description="List running processes with optional substring filtering.",
            parameters={
                "type": "object",
                "properties": {
                    "filter": {"type": "string", "description": "Filter by process name"},
                    "limit": {"type": "integer", "description": "Maximum rows (default 25)"},
                },
            },
            handler=_list_processes,
        ),
    ]
