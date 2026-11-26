"""Tests for Telegram HTML formatting, sanitization, safe chunking, and custom emoji catalog."""

from __future__ import annotations

import unittest

from termux_agent.telegram.emojis import EMOJI_CATALOG, LLM_RECOMMENDED_KEYS, build_llm_emoji_guide, em
from termux_agent.telegram.formatting import render_telegram_html, split_telegram_html, strip_html_tags


class FormattingAndEmojiTests(unittest.TestCase):
    def test_markdown_to_telegram_html_conversion(self) -> None:
        md = (
            "# Summary\n"
            "Use **bold**, *italic*, ~~old~~, `x < y & z`, and [Docs](https://example.com).\n"
            "> Quoted line\n"
            "```python\n"
            "if a < b:\n"
            "    print('hi')\n"
            "```"
        )
        rendered = render_telegram_html(md)
        self.assertIn("<b>Summary</b>", rendered)
        self.assertIn("<b>bold</b>", rendered)
        self.assertIn("<i>italic</i>", rendered)
        self.assertIn("<s>old</s>", rendered)
        self.assertIn("<code>x &lt; y &amp; z</code>", rendered)
        self.assertIn('<a href="https://example.com">Docs</a>', rendered)
        self.assertIn("<blockquote>Quoted line</blockquote>", rendered)
        self.assertIn('<pre><code class="language-python">if a &lt; b:\n    print(\'hi\')</code></pre>', rendered)

    def test_preserves_native_html_and_tg_emoji(self) -> None:
        raw = (
            '<tg-emoji emoji-id="5447242579827523388">✔️</tg-emoji> <b>Done</b> '
            'with <code>a * b * c</code> and <blockquote expandable>details</blockquote>'
        )
        rendered = render_telegram_html(raw)
        self.assertIn('<tg-emoji emoji-id="5447242579827523388">✔️</tg-emoji>', rendered)
        self.assertIn("<b>Done</b>", rendered)
        self.assertIn("<code>a * b * c</code>", rendered)
        self.assertNotIn("<i> b </i>", rendered)
        self.assertIn("<blockquote expandable>details</blockquote>", rendered)

    def test_escapes_stray_angle_brackets_and_balances_tags(self) -> None:
        raw = "<b>Unclosed bold with 1 < 2 & 3 > 1 and <script>alert(1)</script>"
        rendered = render_telegram_html(raw)
        self.assertTrue(rendered.endswith("</b>"))
        self.assertIn("1 &lt; 2 &amp; 3 &gt; 1", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertNotIn("<script>", rendered)

    def test_html_safe_chunking_closes_and_reopens_tags(self) -> None:
        long_pre = "<pre>" + ("line of code output\n" * 60) + "</pre>"
        chunks = split_telegram_html(long_pre, limit=350)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 350)
            self.assertEqual(chunk.count("<pre>"), chunk.count("</pre>"))

    def test_strip_html_tags(self) -> None:
        self.assertEqual(strip_html_tags("<b>Hi</b> &amp; <code>ok</code>"), "Hi & ok")

    def test_emoji_catalog_integrity_and_guide(self) -> None:
        self.assertGreaterEqual(len(EMOJI_CATALOG), 100)
        for key, item in EMOJI_CATALOG.items():
            self.assertEqual(key, item.key)
            self.assertTrue(item.emoji_id.isdigit(), f"Non-numeric ID for {key}")
            self.assertTrue(item.description.isascii(), f"Non-ASCII description for {key}: {item.description}")
        for rec_key in LLM_RECOMMENDED_KEYS:
            self.assertIn(rec_key, EMOJI_CATALOG)

        self.assertIn('emoji-id="5445224894386172410"', em("terminal", enabled=True))
        self.assertEqual(em("terminal", enabled=False), "👩‍💻")

        guide = build_llm_emoji_guide(enabled=True)
        self.assertIn("valid Telegram HTML ONLY", guide)
        self.assertIn("<tg-emoji emoji-id=", guide)


if __name__ == "__main__":
    unittest.main()
