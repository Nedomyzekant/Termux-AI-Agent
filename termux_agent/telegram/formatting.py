"""Telegram HTML formatter, Markdown-to-HTML converter, sanitizer, and safe chunker."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser


TELEGRAM_MAX_MESSAGE_LENGTH = 4096

ALLOWED_TAGS = {
    "b", "strong",
    "i", "em",
    "u", "ins",
    "s", "strike", "del",
    "code", "pre",
    "a",
    "blockquote",
    "tg-spoiler",
    "tg-emoji",
}

_FENCED_CODE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n?(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_MD_HEADING_RE = re.compile(r"(?m)^#{1,6}\s+(.+?)\s*$")
_MD_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_MD_BOLD_UNDER_RE = re.compile(r"__(.+?)__")
_MD_STRIKE_RE = re.compile(r"~~(.+?)~~")
_MD_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)")
_MD_QUOTE_RE = re.compile(r"(?m)^>\s?(.*)$")

# Matches allowed Telegram HTML tags (opening or closing) so we can preserve them while escaping text
_HTML_TAG_TOKEN_RE = re.compile(
    r"</?(?:b|strong|i|em|u|ins|s|strike|del|code|pre|a|blockquote|tg-spoiler|tg-emoji)(?:\s+[^<>]*?)?>",
    re.IGNORECASE,
)


def escape_html(text: str) -> str:
    """Escape raw text for Telegram HTML."""
    return html.escape(text, quote=False)


def render_telegram_html(text: str) -> str:
    """Convert mixed Markdown / Telegram HTML LLM output into clean, valid Telegram HTML.

    - Preserves valid Telegram HTML tags (`<b>`, `<i>`, `<code>`, `<pre>`, `<blockquote>`,
      `<a href="...">`, `<tg-emoji emoji-id="...">`, `<tg-spoiler>`).
    - Converts stray Markdown (`**bold**`, `` `code` ``, fenced code blocks, `# headings`,
      `[label](url)`, `~~strike~~`, `> quote`) into equivalent Telegram HTML.
    - Escapes stray `<`, `>`, `&` outside tags and balances unclosed tags so Telegram never
      rejects the message with a parse error.
    """
    if not text:
        return "(empty response)"

    placeholders: list[str] = []

    def stash(fragment: str) -> str:
        idx = len(placeholders)
        placeholders.append(fragment)
        return f"\x00PH{idx}\x00"

    # 1. Extract fenced Markdown code blocks first so inner symbols are never altered
    def _replace_fenced(match: re.Match[str]) -> str:
        lang = match.group(1).strip()
        body = escape_html(match.group(2).strip("\n"))
        if lang:
            return stash(f'<pre><code class="language-{escape_html(lang)}">{body}</code></pre>')
        return stash(f"<pre>{body}</pre>")

    working = _FENCED_CODE_RE.sub(_replace_fenced, text)

    # 2. Extract existing HTML <pre>...</pre> and <code>...</code> blocks verbatim (escaping raw inner text)
    def _replace_html_pre(match: re.Match[str]) -> str:
        open_tag, inner, close_tag = match.group(1), match.group(2), match.group(3)
        # Preserve nested <code ...>...</code> if present
        code_m = re.fullmatch(r"(<code(?:\s+class=\"[^\"]+\")?>)(.*)(</code>)", inner, flags=re.DOTALL | re.IGNORECASE)
        if code_m:
            return stash(f"{open_tag}{code_m.group(1)}{_escape_non_entities(code_m.group(2))}{code_m.group(3)}{close_tag}")
        return stash(f"{open_tag}{_escape_non_entities(inner)}{close_tag}")

    working = re.sub(r"(<pre>)(.*?)(</pre>)", _replace_html_pre, working, flags=re.DOTALL | re.IGNORECASE)

    # 2b. Extract existing HTML <code>...</code> spans verbatim so Markdown rules never alter code
    working = re.sub(
        r"(<code(?:\s+class=\"[^\"]+\")?>)(.*?)(</code>)",
        lambda m: stash(f"{m.group(1)}{_escape_non_entities(m.group(2))}{m.group(3)}"),
        working,
        flags=re.DOTALL | re.IGNORECASE,
    )

    # 3. Stash inline Markdown code spans
    working = _INLINE_CODE_RE.sub(lambda m: stash(f"<code>{escape_html(m.group(1))}</code>"), working)

    # 4. Stash allowed existing Telegram HTML tags (sanitizing attributes)
    def _stash_allowed_tag(match: re.Match[str]) -> str:
        sanitized = _sanitize_single_tag(match.group(0))
        return stash(sanitized) if sanitized else ""

    working = _HTML_TAG_TOKEN_RE.sub(_stash_allowed_tag, working)

    # 5. Escape all remaining raw `<`, `>`, `&` (preserving already-valid HTML entities like &lt;)
    working = _escape_non_entities(working)

    # 6. Convert remaining Markdown formatting to Telegram HTML
    working = _MD_LINK_RE.sub(lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', working)
    working = _MD_HEADING_RE.sub(r"<b>\1</b>", working)
    working = _MD_BOLD_RE.sub(r"<b>\1</b>", working)
    working = _MD_BOLD_UNDER_RE.sub(r"<b>\1</b>", working)
    working = _MD_STRIKE_RE.sub(r"<s>\1</s>", working)
    working = _MD_ITALIC_RE.sub(r"<i>\1</i>", working)
    working = _convert_markdown_blockquotes(working)

    # 7. Restore stashed placeholders
    for idx, frag in enumerate(placeholders):
        working = working.replace(f"\x00PH{idx}\x00", frag)

    # 8. Balance any unclosed HTML tags
    return _balance_html_tags(working).strip()


def _escape_non_entities(text: str) -> str:
    # Escape `&` unless it already starts a valid entity (&lt; &gt; &amp; &quot; &#123; &#x1f;)
    text = re.sub(r"&(?!(?:lt|gt|amp|quot|#\d+|#x[0-9a-fA-F]+);)", "&amp;", text)
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    return text


def _convert_markdown_blockquotes(text: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    quote_buf: list[str] = []

    def flush() -> None:
        if quote_buf:
            out.append("<blockquote>" + "\n".join(quote_buf) + "</blockquote>")
            quote_buf.clear()

    for line in lines:
        if line.startswith("&gt; "):
            quote_buf.append(line[5:])
        elif line == "&gt;":
            quote_buf.append("")
        else:
            flush()
            out.append(line)
    flush()
    return "\n".join(out)


def _sanitize_single_tag(raw_tag: str) -> str:
    """Keep only Telegram-approved tags and attributes."""
    m = re.match(r"^<(/?)([a-zA-Z0-9-]+)([^>]*)>$", raw_tag.strip())
    if not m:
        return ""
    closing, name, attrs = m.group(1), m.group(2).lower(), m.group(3)
    if name not in ALLOWED_TAGS:
        return ""
    if closing:
        return f"</{name}>"

    if name == "a":
        href = re.search(r'href\s*=\s*["\']([^"\']+)["\']', attrs, re.IGNORECASE)
        if not href:
            return ""
        return f'<a href="{href.group(1)}">'
    if name == "tg-emoji":
        eid = re.search(r'emoji-id\s*=\s*["\'](\d+)["\']', attrs, re.IGNORECASE)
        if not eid:
            return ""
        return f'<tg-emoji emoji-id="{eid.group(1)}">'
    if name == "code":
        cls = re.search(r'class\s*=\s*["\'](language-[a-zA-Z0-9_+-]+)["\']', attrs, re.IGNORECASE)
        return f'<code class="{cls.group(1)}">' if cls else "<code>"
    if name == "blockquote":
        if "expandable" in attrs.lower():
            return "<blockquote expandable>"
        return "<blockquote>"
    return f"<{name}>"


class _TagBalancer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.lower()
        if name not in ALLOWED_TAGS:
            return
        attr_str = ""
        for k, v in attrs:
            if v is None:
                attr_str += f" {k}"
            else:
                attr_str += f' {k}="{v}"'
        self.out.append(f"<{name}{attr_str}>")
        self.stack.append(name)

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name not in self.stack:
            return
        # Close tags in LIFO order up to matching `name`
        while self.stack:
            top = self.stack.pop()
            self.out.append(f"</{top}>")
            if top == name:
                break

    def handle_data(self, data: str) -> None:
        self.out.append(data)

    def handle_entityref(self, name: str) -> None:
        self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.out.append(f"&#{name};")

    def finalize(self) -> str:
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        return "".join(self.out)


def _balance_html_tags(text: str) -> str:
    parser = _TagBalancer()
    parser.feed(text)
    parser.close()
    return parser.finalize()


def strip_html_tags(text: str) -> str:
    """Plain-text fallback when Telegram HTML parsing fails."""
    plain = re.sub(r"<[^>]+>", "", text)
    return html.unescape(plain)


def split_telegram_html(text: str, limit: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """Split HTML text into Telegram-safe chunks without splitting inside a tag or leaving tags unclosed."""
    if not text:
        return ["(empty response)"]
    if len(text) <= limit:
        return [text]

    # Reserve headroom for closing/reopening tags
    soft_limit = max(200, limit - 120)
    chunks: list[str] = []
    remaining = text

    while len(remaining) > limit:
        cut = remaining.rfind("\n", 0, soft_limit)
        if cut < soft_limit // 3:
            cut = remaining.rfind(" ", 0, soft_limit)
        if cut < soft_limit // 3:
            cut = soft_limit

        # Avoid cutting in the middle of an `<...>` HTML tag
        last_open = remaining.rfind("<", 0, cut)
        last_close = remaining.rfind(">", 0, cut)
        if last_open > last_close:
            cut = last_open if last_open > 0 else cut

        part = remaining[:cut].rstrip()
        remaining = remaining[cut:].lstrip("\n")

        # Track open tags in `part` so we close them and reopen in the next chunk
        open_tags = _find_unclosed_opening_tags(part)
        if open_tags:
            closing = "".join(f"</{name}>" for name, _ in reversed(open_tags))
            reopening = "".join(raw for _, raw in open_tags)
            part = part + closing
            remaining = reopening + remaining

        chunks.append(part)

    if remaining:
        chunks.append(_balance_html_tags(remaining))
    return chunks


def _find_unclosed_opening_tags(fragment: str) -> list[tuple[str, str]]:
    stack: list[tuple[str, str]] = []
    for m in _HTML_TAG_TOKEN_RE.finditer(fragment):
        raw = m.group(0)
        if raw.startswith("</"):
            name = raw[2:-1].strip().lower()
            for i in range(len(stack) - 1, -1, -1):
                if stack[i][0] == name:
                    del stack[i:]
                    break
        else:
            name_m = re.match(r"^<([a-zA-Z0-9-]+)", raw)
            if name_m:
                stack.append((name_m.group(1).lower(), raw))
    return stack
