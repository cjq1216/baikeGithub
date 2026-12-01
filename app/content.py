from html import unescape
from html.parser import HTMLParser
import re

import bleach
from flask import url_for
from markupsafe import Markup, escape


MAX_TITLE_LENGTH = 40
MAX_CONTENT_BYTES = 60_000  # MySQL TEXT 的上限按字节计。
_TAGS = ('p', 'b', 'i', 'u', 'strong', 'em', 'a', 'ul', 'ol', 'li',
         'h1', 'h2', 'h3', 'br', 'blockquote', 'pre', 'code')
_WIKILINK = re.compile(r'\[\[([^\[\]\n]{1,80})\]\]')
_LITERAL_TAGS = {'a', 'code', 'pre'}


def clean_content(content):
    """清理编辑器 HTML 或历史正文，仅保留百科支持的格式。"""
    return bleach.clean(content or '', tags=_TAGS, attributes={'a': ['href']},
                        protocols=('http', 'https'), strip=True)


def validate_content(content):
    """返回清理后的正文及可展示的校验错误；不写库。"""
    cleaned = clean_content(content)
    if len(cleaned.encode('utf-8')) > MAX_CONTENT_BYTES:
        return cleaned, '正文过长，请缩短后再保存（最多 60 KB）。'
    if not unescape(bleach.clean(cleaned, tags=(), strip=True)).strip():
        return cleaned, '请输入词条正文。'
    return cleaned, None


class _WikilinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.titles = set()
        self.literal_depth = 0

    def handle_starttag(self, tag, attrs):
        self.parts.append(self.get_starttag_text())  # 输入已由 Bleach 清理。
        if tag in _LITERAL_TAGS:
            self.literal_depth += 1

    def handle_endtag(self, tag):
        self.parts.append(f'</{tag}>')
        if tag in _LITERAL_TAGS:
            self.literal_depth -= 1

    def handle_data(self, data):
        start = 0
        if not self.literal_depth:
            for match in _WIKILINK.finditer(data):
                title = match[1].strip()
                if not 1 <= len(title) <= MAX_TITLE_LENGTH:
                    continue
                self.parts.append(escape(data[start:match.start()]))
                self.parts.append((title,))
                self.titles.add(title)
                start = match.end()
        self.parts.append(escape(data[start:]))


def render_wikilinks(content):
    """在清理后的正文文本节点中生成词条链接；不修改 HTML 属性。"""
    cleaned = clean_content(content)
    if '[[' not in cleaned:
        return Markup(cleaned)

    from app.api.model import Lemma, db

    parser = _WikilinkParser()
    parser.feed(cleaned)
    parser.close()
    if not parser.titles:
        return Markup(''.join(parser.parts))

    existing = set(db.session.scalars(
        db.select(Lemma.title).where(Lemma.title.in_(parser.titles))
    ))
    links = {}
    for title in parser.titles:
        label = escape(title)
        if title in existing:
            href = escape(url_for('apple.detail', title=title))
            links[title] = f'<a href="{href}">{label}</a>'
        else:
            href = escape(url_for('apple.add', title=title))
            links[title] = f'<a class="wikilink-missing" href="{href}">{label}（待创建）</a>'
    return Markup(''.join(links[part[0]] if isinstance(part, tuple) else part
                          for part in parser.parts))
