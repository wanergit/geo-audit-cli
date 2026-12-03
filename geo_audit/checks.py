"""Static GEO readiness checks for one public page.

No third-party dependencies. This is intentionally a small checker, not a
replacement for a real six-engine AI visibility scan.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

USER_AGENT = (
    "geo-audit/0.1 (+https://geo.youjianai.top; static GEO readiness checker)"
)
MAX_BYTES = 2_000_000
AI_BOTS = [
    "gptbot",
    "claudebot",
    "anthropic-ai",
    "google-extended",
    "perplexitybot",
    "bytespider",
    "ccbot",
]


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    text: str
    error: str = ""


def _decode(raw: bytes, content_type: str) -> str:
    charset = "utf-8"
    match = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if match:
        charset = match.group(1)
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def fetch(url: str, timeout: float = 15.0) -> FetchResult:
    """Fetch one URL, returning status/body instead of raising for HTTP errors."""
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain,*/*",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
            content_type = response.headers.get("content-type", "")
            text = _decode(raw[:MAX_BYTES], content_type)
            return FetchResult(
                url=url,
                final_url=response.geturl() or url,
                status=getattr(response, "status", 200),
                content_type=content_type,
                text=text,
            )
    except HTTPError as error:
        raw = error.read(MAX_BYTES + 1)
        content_type = error.headers.get("content-type", "") if error.headers else ""
        return FetchResult(
            url=url,
            final_url=error.geturl() or url,
            status=error.code,
            content_type=content_type,
            text=_decode(raw[:MAX_BYTES], content_type),
            error=str(error),
        )
    except (URLError, TimeoutError, OSError) as error:
        return FetchResult(
            url=url,
            final_url=url,
            status=0,
            content_type="",
            text="",
            error=str(error),
        )


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: List[str] = []
        self.text_parts: List[str] = []
        self.h1_texts: List[str] = []
        self.h2_texts: List[str] = []
        self.meta_description = ""
        self.meta_robots = ""
        self.canonical = ""
        self.lang = ""
        self.jsonld_raw: List[str] = []
        self.links = 0
        self.images = 0
        self.images_missing_alt = 0
        self._in_title = False
        self._in_h1 = False
        self._in_h2 = False
        self._in_script = False
        self._in_style = False
        self._in_noscript = False
        self._current_h1: List[str] = []
        self._current_h2: List[str] = []
        self._jsonld_parts: List[str] = []
        self._in_jsonld = False

    def handle_starttag(self, tag: str, attrs: List[tuple]) -> None:
        values = {key.lower(): (value or "") for key, value in attrs}
        if tag == "html" and values.get("lang"):
            self.lang = values["lang"]
        if tag == "title":
            self._in_title = True
        elif tag == "h1":
            self._in_h1 = True
            self._current_h1 = []
        elif tag == "h2":
            self._in_h2 = True
            self._current_h2 = []
        elif tag == "script":
            script_type = values.get("type", "").lower()
            if "ld+json" in script_type:
                self._in_jsonld = True
                self._jsonld_parts = []
            else:
                self._in_script = True
        elif tag == "style":
            self._in_style = True
        elif tag == "noscript":
            self._in_noscript = True
        elif tag == "meta":
            name = (values.get("name") or values.get("property") or "").lower()
            if name == "description":
                self.meta_description = values.get("content", "")
            elif name == "robots":
                self.meta_robots = values.get("content", "")
        elif tag == "link":
            rel = values.get("rel", "").lower().split()
            if "canonical" in rel and values.get("href"):
                self.canonical = values["href"]
        elif tag == "a" and values.get("href"):
            self.links += 1
        elif tag == "img":
            self.images += 1
            if not values.get("alt", "").strip():
                self.images_missing_alt += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_h1 = False
            text = " ".join("".join(self._current_h1).split())
            if text:
                self.h1_texts.append(text)
        elif tag == "h2":
            self._in_h2 = False
            text = " ".join("".join(self._current_h2).split())
            if text:
                self.h2_texts.append(text)
        elif tag == "script":
            if self._in_jsonld:
                self.jsonld_raw.append("".join(self._jsonld_parts).strip())
            self._in_jsonld = False
            self._in_script = False
        elif tag == "style":
            self._in_style = False
        elif tag == "noscript":
            self._in_noscript = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._in_jsonld:
            self._jsonld_parts.append(data)
            return
        if self._in_script or self._in_style or self._in_noscript:
            return
        if self._in_h1:
            self._current_h1.append(data)
        if self._in_h2:
            self._current_h2.append(data)
        self.text_parts.append(data)


def _jsonld_types(raw_items: List[str]) -> List[str]:
    types: List[str] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            item_type = value.get("@type")
            if isinstance(item_type, str):
                types.append(item_type)
            elif isinstance(item_type, list):
                types.extend(str(item) for item in item_type)
            graph = value.get("@graph")
            if isinstance(graph, list):
                for item in graph:
                    visit(item)
            for key in ("mainEntity", "itemListElement"):
                nested = value.get(key)
                if isinstance(nested, list):
                    for item in nested:
                        visit(item)
                elif isinstance(nested, dict):
                    visit(nested)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    for raw in raw_items:
        try:
            visit(json.loads(raw))
        except (ValueError, TypeError):
            continue
    return sorted(set(types))


def parse_html(html: str) -> Dict[str, Any]:
    parser = _PageParser()
    parser.feed(html)
    text = " ".join(" ".join(parser.text_parts).split())
    return {
        "title": " ".join("".join(parser.title_parts).split()),
        "meta_description": " ".join(parser.meta_description.split()),
        "meta_robots": parser.meta_robots.strip(),
        "lang": parser.lang.strip(),
        "canonical": parser.canonical.strip(),
        "h1_count": len(parser.h1_texts),
        "h2_count": len(parser.h2_texts),
        "h1_texts": parser.h1_texts,
        "h2_texts": parser.h2_texts,
        "jsonld_types": _jsonld_types(parser.jsonld_raw),
        "links": parser.links,
        "images": parser.images,
        "images_missing_alt": parser.images_missing_alt,
        "text": text,
        "text_length": len(text),
    }


def robots_blocks_ai(robots_text: str) -> List[str]:
    """Return AI bots that are blocked by a whole-site Disallow: / rule."""
    if not robots_text:
        return []
    groups = re.split(r"\n\s*\n", robots_text.replace("\r\n", "\n"))
    blocked: List[str] = []
    for group in groups:
        lines = [line.strip() for line in group.splitlines() if line.strip()]
        agents: List[str] = []
        disallows_root = False
        for line in lines:
            if line.startswith("#"):
                continue
            key, _, value = line.partition(":")
            key = key.strip().lower()
            value = value.strip()
            if key == "user-agent":
                agents.append(value.lower())
            elif key == "disallow" and value in ("/", "/*"):
                disallows_root = True
        if not disallows_root:
            continue
        for agent in agents:
            if agent == "*":
                blocked.extend(AI_BOTS)
            elif agent in AI_BOTS:
                blocked.append(agent)
    return sorted(set(blocked))


def _finding(level: str, name: str, detail: str, fix: str = "") -> Dict[str, str]:
    return {"level": level, "name": name, "detail": detail, "fix": fix}


def check(url: str, timeout: float = 15.0) -> Dict[str, Any]:
    main = fetch(url, timeout=timeout)
    result: Dict[str, Any] = {
        "url": url,
        "final_url": main.final_url,
        "status": main.status,
        "error": main.error,
        "score": 0,
        "label": "无法检查",
        "findings": [],
        "top_fixes": [],
    }
    if main.error and not main.text:
        result["findings"] = [
            _finding("fail", "抓取", f"无法抓取：{main.error}", "确认 URL 可公开访问、没有防火墙拦截")
        ]
        return result

    page = parse_html(main.text)
    parsed = urlparse(main.final_url)
    base = f"{parsed.scheme}://{parsed.netloc}/"
    assets = {
        "llms.txt": fetch(urljoin(base, "llms.txt"), timeout=timeout),
        "robots.txt": fetch(urljoin(base, "robots.txt"), timeout=timeout),
        "sitemap.xml": fetch(urljoin(base, "sitemap.xml"), timeout=timeout),
    }

    findings: List[Dict[str, str]] = []
    score = 0

    if parsed.scheme == "https":
        score += 5
        findings.append(_finding("ok", "HTTPS", "使用 HTTPS"))
    else:
        findings.append(_finding("fail", "HTTPS", "不是 HTTPS", "全站启用 HTTPS"))

    if main.status == 200:
        score += 10
        findings.append(_finding("ok", "HTTP 状态", "返回 200"))
    else:
        findings.append(
            _finding("fail", "HTTP 状态", f"返回 {main.status}", "确认页面可公开访问")
        )

    title = page["title"]
    if 10 <= len(title) <= 60:
        score += 10
        findings.append(_finding("ok", "标题", f"{len(title)} 字：{title}"))
    else:
        findings.append(
            _finding(
                "warn",
                "标题",
                f"{len(title)} 字，建议 10–60 字",
                "标题写清「品牌 + 页面主题」，不要只写品牌名",
            )
        )

    description = page["meta_description"]
    if 50 <= len(description) <= 160:
        score += 10
        findings.append(_finding("ok", "描述", f"{len(description)} 字"))
    else:
        findings.append(
            _finding(
                "warn",
                "描述",
                f"{len(description)} 字，建议 50–160 字",
                "补一段能独立说明页面内容的 meta description",
            )
        )

    if page["h1_count"] == 1:
        score += 10
        findings.append(_finding("ok", "H1", page["h1_texts"][0]))
    else:
        findings.append(
            _finding(
                "warn",
                "H1",
                f"检测到 {page['h1_count']} 个 H1",
                "每页保留 1 个 H1，直接回答页面主题",
            )
        )

    if page["h2_count"] >= 3:
        score += 5
        findings.append(_finding("ok", "H2", f"{page['h2_count']} 个"))
    else:
        findings.append(
            _finding(
                "warn",
                "H2",
                f"{page['h2_count']} 个，建议至少 3 个",
                "用问题式 H2 拆分内容，方便 AI 抽取",
            )
        )

    if page["text_length"] >= 800:
        score += 10
        findings.append(_finding("ok", "正文", f"{page['text_length']} 字"))
    else:
        findings.append(
            _finding(
                "warn",
                "正文",
                f"{page['text_length']} 字，偏短",
                "补足可读正文；不要只靠图片或 JS 渲染",
            )
        )

    if page["canonical"]:
        score += 5
        findings.append(_finding("ok", "Canonical", page["canonical"]))
    else:
        findings.append(
            _finding("warn", "Canonical", "缺少 canonical", "给页面加 canonical，避免重复 URL")
        )

    jsonld_types = page["jsonld_types"]
    important_schema = {"Organization", "Article", "FAQPage", "WebApplication", "Product"}
    if important_schema.intersection(jsonld_types):
        score += 10
        findings.append(_finding("ok", "结构化数据", ", ".join(jsonld_types)))
    else:
        findings.append(
            _finding(
                "warn",
                "结构化数据",
                "没检测到 Organization / Article / FAQPage 等",
                "补 Organization + Article/FAQPage，明确实体和问答",
            )
        )

    llms = assets["llms.txt"]
    if llms.status == 200 and llms.text.strip():
        score += 10
        findings.append(_finding("ok", "llms.txt", "可访问"))
    else:
        findings.append(
            _finding(
                "warn",
                "llms.txt",
                f"状态 {llms.status if llms.status else '不可访问'}",
                "在根目录放 llms.txt，列出关键页面和一句话介绍",
            )
        )

    sitemap = assets["sitemap.xml"]
    if sitemap.status == 200 and "<urlset" in sitemap.text.lower():
        score += 10
        findings.append(_finding("ok", "sitemap.xml", "可访问"))
    else:
        findings.append(
            _finding(
                "warn",
                "sitemap.xml",
                f"状态 {sitemap.status if sitemap.status else '不可访问'}",
                "生成 sitemap.xml，并在 robots.txt 里声明",
            )
        )

    blocked = robots_blocks_ai(assets["robots.txt"].text)
    if blocked:
        findings.append(
            _finding(
                "fail",
                "AI 爬虫",
                "robots.txt 疑似全站禁止：" + ", ".join(blocked),
                "确认是否真的要禁止这些 AI 爬虫；要被引用就不能全站挡",
            )
        )
    else:
        score += 5
        findings.append(_finding("ok", "AI 爬虫", "robots.txt 没有全站禁止常见 AI 爬虫"))

    if page["images"] == 0:
        findings.append(_finding("ok", "图片 alt", "页面没有图片"))
    else:
        missing = page["images_missing_alt"]
        if missing / page["images"] <= 0.2:
            findings.append(_finding("ok", "图片 alt", f"{page['images']} 张图，{missing} 张缺 alt"))
        else:
            findings.append(
                _finding(
                    "warn",
                    "图片 alt",
                    f"{missing}/{page['images']} 张图缺 alt",
                    "给信息型图片补 alt；装饰图留空即可",
                )
            )

    score = max(0, min(100, score))
    result["score"] = score
    result["label"] = "良好" if score >= 85 else "一般" if score >= 65 else "需要修"
    result["findings"] = findings
    result["top_fixes"] = [
        item for item in findings if item["level"] in ("fail", "warn") and item["fix"]
    ][:3]
    result["page"] = page
    result["assets"] = {
        "llms.txt": llms.status,
        "robots.txt": assets["robots.txt"].status,
        "sitemap.xml": sitemap.status,
    }
    return result
