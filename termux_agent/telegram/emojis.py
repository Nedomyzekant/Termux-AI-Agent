"""Curated Telegram custom emoji catalog (`<tg-emoji>`) with strict English metadata.

All entries render as animated custom emojis on supported Telegram clients when sent
with `parse_mode="HTML"`, and gracefully fall back to the inner Unicode glyph otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CustomEmoji:
    key: str
    emoji_id: str
    fallback: str
    category: str
    description: str

    def html(self, enabled: bool = True) -> str:
        if not enabled:
            return self.fallback
        return f'<tg-emoji emoji-id="{self.emoji_id}">{self.fallback}</tg-emoji>'


EMOJI_CATALOG: dict[str, CustomEmoji] = {
    # Status & Feedback
    "check": CustomEmoji("check", "5447242579827523388", "✔️", "status", "Completed action / success checkmark"),
    "check_outline": CustomEmoji("check_outline", "5444987348334965906", "✅", "status", "Outlined confirmation checkmark"),
    "check_confirm": CustomEmoji("check_confirm", "5445210909972655435", "☑️", "status", "Confirm addition / verified checkbox"),
    "check_alt": CustomEmoji("check_alt", "5445163158526261598", "☑️", "status", "Alternative confirmation checkmark"),
    "double_check": CustomEmoji("double_check", "5445189224682779974", "✔️", "status", "Double check / message read"),
    "cross": CustomEmoji("cross", "5447647474984449520", "🚫", "status", "Error / rejected / cross mark"),
    "blocked": CustomEmoji("blocked", "5447385112612208213", "🚫", "status", "Prohibited / access denied"),
    "user_blocked": CustomEmoji("user_blocked", "5445092669522996408", "❌", "status", "Blocked user / access revoked"),
    "warning": CustomEmoji("warning", "5447381715293074599", "⚠️", "status", "Warning triangle"),
    "alert_circle": CustomEmoji("alert_circle", "5447592907424955482", "⚠️", "status", "Alert exclamation in circle"),
    "lightning": CustomEmoji("lightning", "5445388803223091254", "⚡️", "status", "Fast execution / power / processing"),
    "pulse_dot": CustomEmoji("pulse_dot", "5444883062234053429", "▶️", "status", "Active recording / live status indicator"),
    "pulse_wave": CustomEmoji("pulse_wave", "5445027583588593750", "🌐", "status", "System heartbeat / health monitor"),
    "pulsing": CustomEmoji("pulsing", "5447653032672129347", "▶️", "status", "Pulsing activity indicator"),
    "typing": CustomEmoji("typing", "5447429226221303478", "⚫️", "status", "Typing / thinking ellipsis"),
    "clock": CustomEmoji("clock", "5445350406215465190", "⏰", "status", "Time / latency / timeout"),
    "stars": CustomEmoji("stars", "5444939047132755535", "⭐️", "status", "AI / highlight / featured"),
    "medal": CustomEmoji("medal", "5444931419270839381", "🏅", "status", "Achievement / top result"),
    "task_done": CustomEmoji("task_done", "5447298551841322535", "📄", "status", "Task completed"),
    "task_failed": CustomEmoji("task_failed", "5445283164207479914", "📄", "status", "Task cancelled or failed"),
    "info": CustomEmoji("info", "5247236071795754971", "ℹ️", "status", "Information"),
    "info_alt": CustomEmoji("info_alt", "5247029067256987229", "ℹ️", "status", "Information badge (variant)"),

    # System, Terminal & Controls
    "terminal": CustomEmoji("terminal", "5445224894386172410", "👩‍💻", "system", "Terminal / shell command execution"),
    "settings": CustomEmoji("settings", "5444869180899752137", "⚙️", "system", "Settings button / configuration"),
    "gear": CustomEmoji("gear", "5445347129155419150", "⚙️", "system", "System gear / engine"),
    "wrench": CustomEmoji("wrench", "5447611706496808621", "⚙️", "system", "Parameters / tools / maintenance"),
    "toggle_on": CustomEmoji("toggle_on", "5445349654596189741", "📴", "system", "Enabled / switch on"),
    "toggle_off": CustomEmoji("toggle_off", "5445279663809130789", "🔛", "system", "Disabled / switch off"),
    "apps_grid": CustomEmoji("apps_grid", "5445137435967126342", "🔠", "system", "Applications / modules"),
    "ui_grid": CustomEmoji("ui_grid", "5447588260270341594", "🖼", "system", "Interface dashboard grid"),
    "helm": CustomEmoji("helm", "5447629406057034342", "🪙", "system", "Control / orchestration"),
    "cube_3d": CustomEmoji("cube_3d", "5445104308884370368", "🖥", "system", "3D cube / model / container"),
    "chart_pie": CustomEmoji("chart_pie", "5445146408153806223", "📊", "system", "Usage statistics / analytics"),
    "brightness": CustomEmoji("brightness", "5447425115937602108", "☀️", "system", "Display brightness / light theme"),
    "bell": CustomEmoji("bell", "5445333299360723379", "🔔", "system", "Notifications"),
    "bell_heart": CustomEmoji("bell_heart", "5447621159719827951", "🔔", "system", "Favorite notification"),
    "key": CustomEmoji("key", "5445373775132522312", "🔑", "system", "API key / authentication"),
    "briefcase": CustomEmoji("briefcase", "5444924349754667822", "💼", "system", "Workspace / project"),
    "briefcase_lock": CustomEmoji("briefcase_lock", "5445219272273990067", "💼", "system", "Locked workspace / security"),
    "briefcase_key": CustomEmoji("briefcase_key", "5447395373289079503", "💼", "system", "Authenticated workspace"),
    "storage": CustomEmoji("storage", "5447257461889202335", "🗄", "system", "Local storage / memory / sessions"),
    "shimmer_box": CustomEmoji("shimmer_box", "5445385947069838800", "🔲", "system", "Loading / placeholder block"),
    "speed_1x": CustomEmoji("speed_1x", "5447135467638125511", "▶️", "system", "1x playback / standard speed"),

    # Files, Documents & Editing
    "folder": CustomEmoji("folder", "5447408120752013199", "📁", "files", "Directory / folder"),
    "folder_add": CustomEmoji("folder_add", "5444908424015934570", "📁", "files", "Create directory"),
    "cloud_download": CustomEmoji("cloud_download", "5447282724886839705", "📂", "files", "Download from cloud"),
    "download": CustomEmoji("download", "5444961234933806330", "⬇️", "files", "Download file"),
    "upload": CustomEmoji("upload", "5447389837076231920", "📁", "files", "Upload / export file"),
    "upload_arrow": CustomEmoji("upload_arrow", "5444988177263654261", "⬆️", "files", "Upload / export upward"),
    "doc_import": CustomEmoji("doc_import", "5444965220663458467", "📁", "files", "Import or attach document"),
    "doc_search": CustomEmoji("doc_search", "5445255929819854310", "🔎", "files", "Search inside files / grep"),
    "search": CustomEmoji("search", "5444989577422993015", "🔍", "files", "Search"),
    "search_alt": CustomEmoji("search_alt", "5445023138297447592", "🔎", "files", "Lookup / inspect"),
    "edit": CustomEmoji("edit", "5445128296276718145", "✍️", "files", "Edit text or file"),
    "brush": CustomEmoji("brush", "5447226864542190055", "👨‍🎨", "files", "Design / styling"),
    "eraser": CustomEmoji("eraser", "5445373981290952548", "®️", "files", "Clear / reset"),
    "trash": CustomEmoji("trash", "5445005936953424165", "🗑", "files", "Delete / remove"),
    "trash_minimal": CustomEmoji("trash_minimal", "5445184667722477677", "🗑", "files", "Delete (minimalist)"),
    "list_notes": CustomEmoji("list_notes", "5444889156792646660", "📝", "files", "Notes / list"),
    "clipboard_list": CustomEmoji("clipboard_list", "5445260044398524944", "📋", "files", "Structured list / checklist"),
    "crumpled_list": CustomEmoji("crumpled_list", "5445203741672243391", "📑", "files", "Draft / raw notes"),
    "article": CustomEmoji("article", "5447421246172069841", "📄", "files", "Document / article / README"),
    "attachment": CustomEmoji("attachment", "5447479640547428304", "🔗", "files", "File attachment / link"),
    "bookmark": CustomEmoji("bookmark", "5447460764166158313", "🔖", "files", "Saved / bookmark / favorites"),
    "image": CustomEmoji("image", "5447637214307579793", "🖼", "files", "Image / screenshot"),
    "gallery": CustomEmoji("gallery", "5447471097857473538", "🖼", "files", "Image gallery"),
    "panel_import": CustomEmoji("panel_import", "5445386127458465652", "📲", "files", "Incoming item / import to panel"),
    "device_download": CustomEmoji("device_download", "5447607759421863856", "🖥", "files", "Save to device / screen cast"),

    # Programming Languages & Web
    "lang_js": CustomEmoji("lang_js", "5444854925903295394", "📔", "code", "JavaScript"),
    "lang_php": CustomEmoji("lang_php", "5447190164046639079", "🖥", "code", "PHP"),
    "lang_css": CustomEmoji("lang_css", "5447609176761071706", "🖥", "code", "CSS"),
    "lang_html": CustomEmoji("lang_html", "5447180161067808631", "🖥", "code", "HTML"),
    "lang_hls": CustomEmoji("lang_hls", "5444901350204798672", "🖥", "code", "HLS / media streaming"),
    "color_wheel": CustomEmoji("color_wheel", "5447642819239903347", "🎨", "code", "Color palette / theme"),

    # Network, Communication & Device
    "globe": CustomEmoji("globe", "5447602197439218445", "🌐", "network", "Internet / web request"),
    "link": CustomEmoji("link", "5445326466067754897", "🌐", "network", "URL / web link"),
    "wifi": CustomEmoji("wifi", "5447448489149625830", "📡", "network", "Wi-Fi connectivity"),
    "sync_traffic": CustomEmoji("sync_traffic", "5447213996820168272", "↕️", "network", "Data sync / network traffic"),
    "hotspot": CustomEmoji("hotspot", "5444979432710242887", "💦", "network", "Hotspot / local transfer"),
    "airplane": CustomEmoji("airplane", "5447213867971144371", "✈️", "network", "Airplane mode / offline"),
    "location": CustomEmoji("location", "5447187153274567373", "📍", "network", "GPS geolocation"),
    "telegram_send": CustomEmoji("telegram_send", "5445059250382469069", "📲", "network", "Telegram send / outgoing message"),
    "telegram": CustomEmoji("telegram", "5445163772706582819", "📬", "network", "Telegram"),
    "instagram": CustomEmoji("instagram", "5445146833355568172", "📲", "network", "Instagram"),
    "qr_scan": CustomEmoji("qr_scan", "5445033158456145975", "📲", "network", "QR code scanner"),
    "phone_call": CustomEmoji("phone_call", "5445046442789999895", "📲", "network", "Phone call"),
    "phone_off": CustomEmoji("phone_off", "5447604619800770047", "📟", "network", "Phone muted / disconnected"),
    "message_new": CustomEmoji("message_new", "5445140257760639304", "💬", "network", "New message / chat"),
    "message_bubble": CustomEmoji("message_bubble", "5447510826304959724", "💬", "network", "Chat / compose"),
    "share": CustomEmoji("share", "5445371412900508977", "💬", "network", "Share"),
    "fragment": CustomEmoji("fragment", "5260681660189408650", "💎", "network", "Fragment / TON platform"),

    # Media & Audio
    "mic": CustomEmoji("mic", "5447321534211323909", "🎙", "media", "Microphone / voice input"),
    "mic_recording": CustomEmoji("mic_recording", "5445030469806618301", "🔊", "media", "Active voice recording"),
    "sound": CustomEmoji("sound", "5445180664812968189", "🔊", "media", "Audio / TTS output"),
    "equalizer": CustomEmoji("equalizer", "5445276884965291212", "🎧", "media", "Audio equalizer"),
    "camera_video": CustomEmoji("camera_video", "5445344161333015312", "📹", "media", "Video camera"),
    "video": CustomEmoji("video", "5445158077579952110", "📹", "media", "Video clip"),
    "captions": CustomEmoji("captions", "5447210891558814377", "🗃", "media", "Closed captions / transcription"),

    # Navigation & Gestures
    "arrow_left": CustomEmoji("arrow_left", "5447506720316225765", "⬅️", "nav", "Previous / left arrow"),
    "arrow_right": CustomEmoji("arrow_right", "5445350109862720603", "➡️", "nav", "Next / right arrow"),
    "arrow_left_pulse": CustomEmoji("arrow_left_pulse", "5447389832781264371", "⬅️", "nav", "Animated left arrow"),
    "arrow_right_pulse": CustomEmoji("arrow_right_pulse", "5447181973544008180", "➡️", "nav", "Animated right arrow"),
    "back": CustomEmoji("back", "5445365692004071819", "↪️", "nav", "Return / undo"),
    "door": CustomEmoji("door", "5447434637880098257", "🚪", "nav", "Sign in / sign out / exit"),
    "plus": CustomEmoji("plus", "5447224884562263112", "➕", "nav", "Add / create"),
    "minus": CustomEmoji("minus", "5447155993286832278", "➖", "nav", "Remove / decrease"),
    "crossroads": CustomEmoji("crossroads", "5447554042265891906", "↔️", "nav", "Branch / switch / routing"),
    "scroll_vertical": CustomEmoji("scroll_vertical", "5445088739627924307", "↕️", "nav", "Vertical scroll"),
    "scroll_left": CustomEmoji("scroll_left", "5447512780515078098", "📲", "nav", "Horizontal scroll left"),
    "panel_down": CustomEmoji("panel_down", "5445358884480916784", "🔽", "nav", "Expand / dropdown panel"),
    "panel_up": CustomEmoji("panel_up", "5445307250384075361", "🔼", "nav", "Collapse / pull up panel"),
    "drawer": CustomEmoji("drawer", "5447198504873129855", "🔽", "nav", "Drawer / menu"),
    "click": CustomEmoji("click", "5445408306669582934", "▶️", "nav", "Tap / click action"),
    "swipe_left": CustomEmoji("swipe_left", "5447651546613449378", "◀️", "nav", "Swipe left gesture"),
    "swipe_right": CustomEmoji("swipe_right", "5445364025556759279", "➡️", "nav", "Swipe right gesture"),
    "swipe_up": CustomEmoji("swipe_up", "5445362436418859744", "↩️", "nav", "Swipe up gesture"),

    # User, Reactions, Schedule & Commerce
    "user_id": CustomEmoji("user_id", "5445372439397691719", "🫂", "user", "User profile / identity verification"),
    "user_profile": CustomEmoji("user_profile", "5445174334031166029", "🫂", "user", "User avatar / account"),
    "passport": CustomEmoji("passport", "5447311106030726740", "👨‍🦰", "user", "Identifier / credentials"),
    "calendar": CustomEmoji("calendar", "5447332224384925505", "📲", "user", "Calendar / schedule"),
    "calendar_add": CustomEmoji("calendar_add", "5444933979071348347", "🗓", "user", "Add calendar event"),
    "like": CustomEmoji("like", "5447153029759397673", "👍", "reaction", "Approve / thumbs up"),
    "dislike": CustomEmoji("dislike", "5447128406711891434", "👎", "reaction", "Disapprove / thumbs down"),
    "heart": CustomEmoji("heart", "5444887644964159628", "❤️", "reaction", "Favorite / appreciation"),
    "heart_check": CustomEmoji("heart_check", "5444862970377040012", "❤️", "reaction", "Liked and verified"),
    "heart_remove": CustomEmoji("heart_remove", "5445053099989303899", "💔", "reaction", "Removed from favorites"),
    "receipt": CustomEmoji("receipt", "5444860552310457690", "💰", "commerce", "Receipt / usage cost"),
    "dollar": CustomEmoji("dollar", "5447579253723918909", "💲", "commerce", "Billing / currency"),
    "wallet": CustomEmoji("wallet", "5444903695256941915", "👛", "commerce", "Wallet / balance"),
    "wallet_empty": CustomEmoji("wallet_empty", "5444960062407732826", "👛", "commerce", "Empty balance"),
    "cart": CustomEmoji("cart", "5447319442562251569", "🛒", "commerce", "Shopping cart"),
    "cart_checkout": CustomEmoji("cart_checkout", "5445146945024720188", "🛒", "commerce", "Checkout"),
    "basket": CustomEmoji("basket", "5447253390260207116", "🛒", "commerce", "Basket"),
    "shopper": CustomEmoji("shopper", "5447387942995655277", "🛍", "commerce", "Order bag"),
    "bag_check": CustomEmoji("bag_check", "5447420365703773550", "💼", "commerce", "Confirmed item / package"),
    "bag_cross": CustomEmoji("bag_cross", "5447320219951332670", "💼", "commerce", "Cancelled item / package"),
    "card": CustomEmoji("card", "5447453226498552490", "💳", "commerce", "Payment card"),
}


# Curated subset exposed to the LLM so it stays token-efficient and consistent.
LLM_RECOMMENDED_KEYS: tuple[str, ...] = (
    "check",
    "cross",
    "warning",
    "info",
    "lightning",
    "stars",
    "terminal",
    "settings",
    "wrench",
    "folder",
    "article",
    "search",
    "edit",
    "trash_minimal",
    "download",
    "upload",
    "globe",
    "link",
    "wifi",
    "location",
    "pulse_wave",
    "chart_pie",
    "storage",
    "key",
    "briefcase_lock",
    "clock",
    "bell",
    "mic",
    "image",
    "clipboard_list",
    "task_done",
    "task_failed",
)


def em(key: str, enabled: bool = True) -> str:
    """Return HTML `<tg-emoji>` tag (or fallback glyph when disabled) for a catalog key."""
    item = EMOJI_CATALOG.get(key)
    if item is None:
        return ""
    return item.html(enabled=enabled)


def build_llm_emoji_guide(enabled: bool = True) -> str:
    """Return compact English instructions teaching the LLM how to use Telegram HTML and custom emojis."""
    lines = [
        "Telegram formatting rules (MANDATORY):",
        "- Format your reply using valid Telegram HTML ONLY. Do NOT use Markdown syntax (no **, __, ```, or # headers).",
        "- Supported tags: <b>bold</b>, <i>italic</i>, <u>underline</u>, <s>strike</s>, <code>inline code</code>, "
        '<pre><code class="language-python">code block</code></pre>, <blockquote>quote</blockquote>, '
        '<blockquote expandable>collapsible output</blockquote>, <a href="https://...">link</a>.',
        "- Always escape literal <, >, and & inside normal text and code blocks as &lt;, &gt;, &amp;.",
    ]
    if enabled:
        lines.append(
            "- You may optionally use these Telegram custom emojis sparingly (0-3 per reply, only where semantically helpful — never spam):"
        )
        for key in LLM_RECOMMENDED_KEYS:
            item = EMOJI_CATALOG[key]
            lines.append(f"  {item.html(True)} — {item.description}")
    return "\n".join(lines)
