"""Send the monthly report by email through Resend (https://resend.com).

Optional: used when the RESEND_API_KEY secret is set. The recipient comes
from the EMAIL_TO secret, never from config.yaml, so the address does not
end up in a public repository. Without a domain of your own, Resend sends
from onboarding@resend.dev, and only to the address you signed up with.
"""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.request
from typing import Callable

from taste_wrapped import __version__

API_URL = "https://api.resend.com/emails"
DEFAULT_FROM = "taste-wrapped <onboarding@resend.dev>"
USER_AGENT = f"taste-wrapped/{__version__} (+https://github.com/MichaelLiuzy/taste-wrapped)"

HttpPost = Callable[[str, dict[str, str], bytes], tuple[int, bytes]]


class MailError(Exception):
    pass


def _inline(text: str) -> str:
    """Inline Markdown used by the report: **bold**, *italic*, `code`, [links](url), <sub>."""
    sub = re.fullmatch(r"<sub>(.*)</sub>", text.strip(), re.S)
    if sub:
        return f'<span style="font-size:12px;color:#888">{_inline(sub.group(1))}</span>'
    out = html.escape(text, quote=False)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", out)
    out = re.sub(r"`(.+?)`", r"<code>\1</code>", out)
    out = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', out)
    return out


def markdown_to_html(md: str) -> str:
    """Enough Markdown for the report template: headings, lists, paragraphs."""
    parts: list[str] = []
    list_tag: str | None = None
    para: list[str] = []

    def flush_para() -> None:
        if para:
            parts.append(f"<p>{_inline(' '.join(para))}</p>")
            para.clear()

    def close_list() -> None:
        nonlocal list_tag
        if list_tag:
            parts.append(f"</{list_tag}>")
            list_tag = None

    for line in md.splitlines():
        stripped = line.strip()
        heading = re.match(r"(#{1,3})\s+(.*)", stripped)
        bullet = re.match(r"[-*]\s+(.*)", stripped)
        number = re.match(r"\d+\.\s+(.*)", stripped)
        if not stripped:
            flush_para()
            close_list()
        elif heading:
            flush_para()
            close_list()
            level = len(heading.group(1))
            parts.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
        elif bullet or number:
            flush_para()
            tag = "ul" if bullet else "ol"
            if list_tag != tag:
                close_list()
                parts.append(f"<{tag}>")
                list_tag = tag
            parts.append(f"<li>{_inline((bullet or number).group(1))}</li>")
        else:
            close_list()
            para.append(stripped)
    flush_para()
    close_list()
    body = "\n".join(parts)
    return (
        '<div style="font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif;'
        'max-width:560px;margin:0 auto;padding:16px;line-height:1.6;color:#222">\n'
        f"{body}\n</div>"
    )


def _urllib_post(url: str, headers: dict[str, str], body: bytes) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read() or b""


def send(
    api_key: str,
    to: list[str],
    subject: str,
    markdown: str,
    *,
    sender: str = DEFAULT_FROM,
    http_post: HttpPost = _urllib_post,
) -> str:
    """Send one email. Returns Resend's message id."""
    if not to:
        raise MailError("no recipient: set the EMAIL_TO secret to your email address")
    payload = {"from": sender, "to": to, "subject": subject, "html": markdown_to_html(markdown), "text": markdown}
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    status, body = http_post(API_URL, headers, json.dumps(payload).encode())
    if status in (200, 201):
        return json.loads(body).get("id", "")
    try:
        message = json.loads(body).get("message", "")
    except ValueError:
        message = body[:200].decode(errors="replace")
    hint = ""
    if status in (401, 403):
        hint = (" (check RESEND_API_KEY; without your own verified domain Resend only delivers"
                " to the address you signed up with)")
    raise MailError(f"Resend answered HTTP {status}: {message}{hint}")
