"""Command line entry point for geo-audit."""

from __future__ import annotations

import argparse
import json
import sys

from .checks import check


def _icon(level: str) -> str:
    return {"ok": "[ok]", "warn": "[!]", "fail": "[x]"}.get(level, "[-]")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="geo-audit",
        description="静态检查一个页面的 GEO 就绪度（不调用 AI，不产生搜索费用）。",
    )
    parser.add_argument("url", help="要检查的公开网址，例如 https://example.com")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--timeout", type=float, default=15.0, help="单次请求超时秒数，默认 15")
    args = parser.parse_args(argv)

    result = check(args.url, timeout=args.timeout)

    if args.json:
        payload = dict(result)
        if "page" in payload:
            payload["page"] = {
                key: value
                for key, value in payload["page"].items()
                if key not in ("text", "h1_texts", "h2_texts")
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if result["status"] else 2

    print("")
    print("网站 GEO 就绪度检查（静态）")
    print("=" * 36)
    print(f"URL:    {result['url']}")
    print(f"最终:   {result['final_url']}")
    print(f"状态:   {result['status'] or '不可访问'}")
    print(f"评分:   {result['score']}/100（{result['label']}）")
    print("")

    if result.get("error") and not result.get("findings"):
        print(f"抓取失败：{result['error']}")
        return 2

    for item in result["findings"]:
        print(f"{_icon(item['level'])} {item['name']}: {item['detail']}")

    if result["top_fixes"]:
        print("")
        print("优先修：")
        for index, item in enumerate(result["top_fixes"], start=1):
            print(f"{index}. {item['name']} — {item['fix']}")

    print("")
    print("这是单页面静态检查，不是六家 AI 实测。")
    print("要看搜索召回、回答引用和完整报告：https://geo.youjianai.top")
    print("")
    return 0 if result["status"] else 2


if __name__ == "__main__":
    sys.exit(main())
