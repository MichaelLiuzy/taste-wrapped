import json

import pytest

from taste_wrapped import cli, mailer
from taste_wrapped.mailer import MailError, markdown_to_html, send

MD = """# 2026 年 11 月影音报告

这个月你听了 **12** 首歌，
来自 *3* 位艺人 & 朋友。

## 🎧 听歌

1. Star · 5 次
2. Other <b> · 2 次

- 单曲循环之王：《Hit》

<sub>注释 **小字**</sub>
"""


def test_markdown_to_html():
    out = markdown_to_html(MD)
    assert "<h1>2026 年 11 月影音报告</h1>" in out and "<h2>🎧 听歌</h2>" in out
    assert "<p>这个月你听了 <strong>12</strong> 首歌， 来自 <em>3</em> 位艺人 &amp; 朋友。</p>" in out
    assert "<ol>\n<li>Star · 5 次</li>\n<li>Other &lt;b&gt; · 2 次</li>\n</ol>" in out
    assert "<ul>\n<li>单曲循环之王：《Hit》</li>\n</ul>" in out
    assert 'font-size:12px' in out and "<strong>小字</strong>" in out
    assert '<a href="https://x.y/1">https://x.y/1</a>' in markdown_to_html("[https://x.y/1](https://x.y/1)")


def test_send_posts_to_resend():
    calls = []
    def post(url, headers, body):
        calls.append((url, headers, json.loads(body)))
        return 200, b'{"id": "abc"}'
    assert send("re_key", ["me@example.com"], "Subj", MD, http_post=post) == "abc"
    url, headers, payload = calls[0]
    assert url == "https://api.resend.com/emails" and headers["Authorization"] == "Bearer re_key"
    assert payload["from"] == mailer.DEFAULT_FROM and payload["to"] == ["me@example.com"]
    assert payload["text"] == MD and "<h1>" in payload["html"]


def test_send_errors():
    with pytest.raises(MailError, match="EMAIL_TO"):
        send("k", [], "s", MD, http_post=lambda *a: (200, b"{}"))
    with pytest.raises(MailError, match="signed up with"):
        send("k", ["a@b.c"], "s", MD, http_post=lambda *a: (403, b'{"message": "You can only send testing emails"}'))


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "config.yaml").write_text("letterboxd:\n  username: alice\ntimezone: UTC\n", encoding="utf-8")
    (tmp_path / "reports/2026-11").mkdir(parents=True)
    (tmp_path / "reports/2026-11/email.md").write_text("# hi\n", encoding="utf-8")
    return tmp_path


def test_cli_email(repo, monkeypatch, capsys):
    root = ["--root", str(repo)]
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    assert cli.main(root + ["email", "--month", "2026-11"]) == 0
    assert "skipping" in capsys.readouterr().out

    sent = {}
    def fake_send(key, to, subject, body, sender):
        sent.update(key=key, to=to, subject=subject, body=body, sender=sender)
        return "id1"
    monkeypatch.setattr(mailer, "send", fake_send)
    monkeypatch.setenv("RESEND_API_KEY", "re_x")
    monkeypatch.setenv("EMAIL_TO", "a@b.c, d@e.f")
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    assert cli.main(root + ["email", "--month", "2026-11", "--link", "https://github.com/o/r/issues/1"]) == 0
    assert sent["to"] == ["a@b.c", "d@e.f"] and sent["subject"] == "🎧 2026-11 影音月报"
    assert sent["body"].endswith("[https://github.com/o/r/issues/1](https://github.com/o/r/issues/1)\n")
    assert sent["sender"] == mailer.DEFAULT_FROM
    assert cli.main(root + ["email", "--month", "2026-10"]) == 1  # no report on file
