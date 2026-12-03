import unittest

from geo_audit.checks import parse_html, robots_blocks_ai


SAMPLE = """
<!doctype html>
<html lang="zh-CN">
<head>
  <title>网站GEO诊断 · AI 可见度检测</title>
  <meta name="description" content="输入一个网址，检查六家 AI 能不能搜到、读懂并引用你的网站，生成一份可核对的报告。" />
  <link rel="canonical" href="https://example.com/" />
  <script type="application/ld+json">
  {"@context":"https://schema.org","@graph":[{"@type":"Organization","name":"示例"},{"@type":"FAQPage","mainEntity":[{"@type":"Question","name":"Q"}]}]}
  </script>
</head>
<body>
  <h1>你的网站，AI 看得见吗？</h1>
  <h2>AI 能搜到吗</h2>
  <h2>AI 能读懂吗</h2>
  <h2>AI 会引用吗</h2>
  <p>这是一段用于测试的正文。</p>
  <a href="/a">A</a>
  <a href="/b">B</a>
  <img src="/x.png" />
  <img src="/y.png" alt="有 alt" />
</body>
</html>
"""


class ParseHtmlTest(unittest.TestCase):
    def test_basic_fields(self) -> None:
        page = parse_html(SAMPLE)
        self.assertEqual(page["lang"], "zh-CN")
        self.assertEqual(page["h1_count"], 1)
        self.assertEqual(page["h2_count"], 3)
        self.assertEqual(page["links"], 2)
        self.assertEqual(page["images"], 2)
        self.assertEqual(page["images_missing_alt"], 1)
        self.assertIn("https://example.com/", page["canonical"])
        self.assertIn("Organization", page["jsonld_types"])
        self.assertIn("FAQPage", page["jsonld_types"])
        self.assertGreater(page["text_length"], 10)

    def test_robots_blocks_ai(self) -> None:
        robots = "User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
        self.assertEqual(robots_blocks_ai(robots), ["gptbot"])

    def test_robots_allows_ai(self) -> None:
        robots = "User-agent: *\nDisallow: /api/\n"
        self.assertEqual(robots_blocks_ai(robots), [])


if __name__ == "__main__":
    unittest.main()
