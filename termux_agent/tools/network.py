"""Network tools: HTTP API requests, webpage text extraction, file download."""

from __future__ import annotations

import html
import re
from typing import Any

import httpx

from termux_agent.tools.base import Tool, ToolContext


_SCRIPT_STYLE_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"[ \t]+")
_NEWLINES_RE = re.compile(r"\n{3,}")


def _html_to_text(raw_html: str) -> str:
    cleaned = _SCRIPT_STYLE_RE.sub(" ", raw_html)
    cleaned = re.sub(r"</?(p|div|br|li|h[1-6]|tr)[^>]*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = _SPACE_RE.sub(" ", cleaned)
    cleaned = "\n".join(line.strip() for line in cleaned.splitlines())
    return _NEWLINES_RE.sub("\n\n", cleaned).strip()


async def _http_request(args: dict[str, Any], ctx: ToolContext) -> str:
    url = str(args.get("url", "")).strip()
    method = str(args.get("method") or "GET").strip().upper()
    if not url.startswith(("http://", "https://")):
        return "Error: URL must start with `http://` or `https://`."
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"):
        return f"Unsupported HTTP method: {method}"

    headers = args.get("headers") if isinstance(args.get("headers"), dict) else {}
    body = args.get("body")
    timeout = max(1, min(int(args.get("timeout") or 30), 120))

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        kwargs: dict[str, Any] = {"headers": headers}
        if isinstance(body, dict):
            kwargs["json"] = body
        elif body is not None:
            kwargs["content"] = str(body).encode("utf-8")
        resp = await client.request(method, url, **kwargs)

    return f"HTTP {resp.status_code} {resp.reason_phrase}\nURL: {resp.url}\n\n{resp.text}"


async def _fetch_webpage(args: dict[str, Any], ctx: ToolContext) -> str:
    url = str(args.get("url", "")).strip()
    if not url.startswith(("http://", "https://")):
        return "Error: URL must start with `http://` or `https://`."

    async with httpx.AsyncClient(
        timeout=30,
        follow_redirects=True,
        headers={"User-Agent": "Termux-AI-Agent/0.1 (+https://github.com/Nedomyzekant/Termux-AI-Agent)"},
    ) as client:
        resp = await client.get(url)

    if resp.status_code >= 400:
        return f"Failed to fetch page: HTTP {resp.status_code}"
    ctype = resp.headers.get("content-type", "").lower()
    if "html" in ctype:
        return _html_to_text(resp.text)
    return resp.text


async def _download_file(args: dict[str, Any], ctx: ToolContext) -> str:
    url = str(args.get("url", "")).strip()
    dest_str = str(args.get("destination", "")).strip()
    if not url.startswith(("http://", "https://")) or not dest_str:
        return "Error: provide a valid `url` and `destination`."

    dest = ctx.security.check_path(dest_str, ctx.workspace)
    dest.parent.mkdir(parents=True, exist_ok=True)
    max_bytes = 50 * 1024 * 1024
    total = 0

    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        async with client.stream("GET", url) as resp:
            if resp.status_code >= 400:
                return f"Download failed: HTTP {resp.status_code}"
            with dest.open("wb") as fh:
                async for chunk in resp.aiter_bytes(65536):
                    total += len(chunk)
                    if total > max_bytes:
                        fh.close()
                        dest.unlink(missing_ok=True)
                        return "Error: file exceeds the 50 MB safety limit."
                    fh.write(chunk)

    return f"Downloaded to {dest} ({total} bytes)."


def build_network_tools() -> list[Tool]:
    return [
        Tool(
            name="http_request",
            category="network",
            description="Perform an HTTP/REST request (GET, POST, PUT, PATCH, DELETE, HEAD).",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Request URL"},
                    "method": {"type": "string", "enum": ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"]},
                    "headers": {"type": "object", "description": "HTTP headers"},
                    "body": {"type": "string", "description": "Request body (string or JSON)"},
                    "timeout": {"type": "integer", "description": "Timeout in seconds"},
                },
                "required": ["url"],
            },
            handler=_http_request,
        ),
        Tool(
            name="fetch_webpage",
            category="network",
            description="Fetch a webpage and extract clean readable text without HTML tags.",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string", "description": "Webpage URL"}},
                "required": ["url"],
            },
            handler=_fetch_webpage,
        ),
        Tool(
            name="download_file",
            category="network",
            description="Download a file from a URL to a local path (up to 50 MB).",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "File URL"},
                    "destination": {"type": "string", "description": "Destination file path"},
                },
                "required": ["url", "destination"],
            },
            handler=_download_file,
        ),
    ]
