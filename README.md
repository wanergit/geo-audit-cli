# geo-audit

一个零依赖的 GEO（生成式引擎优化）就绪度检查 CLI。

它只做**静态信号检查**：能不能抓、标题/描述、H1/H2、正文长度、canonical、JSON-LD、llms.txt、robots.txt、sitemap.xml、图片 alt。

> 这不是六家 AI 的实测。要看 DeepSeek、豆包、元宝、Kimi、智谱、千问的真实搜索召回和回答引用，请用
> [网站GEO诊断](https://geo.youjianai.top)。

## 安装

```bash
cd cli
python3 -m pip install -e .
```

## 使用

```bash
geo-audit https://example.com
geo-audit https://example.com --json
```

输出包括：总分、逐项检查、优先修的 3 件事，以及完整诊断入口。

## 检查项

- HTTP 状态、HTTPS、最终 URL
- title 长度、meta description 长度
- H1/H2 数量、正文可见字数
- canonical、html lang、meta robots
- JSON-LD 类型（FAQPage / Article / Organization / BreadcrumbList）
- llms.txt、robots.txt、sitemap.xml
- 常见 AI 爬虫是否被 robots 全站禁止
- 图片 alt 覆盖率

## 边界

- 单页面静态检查，不爬全站
- 不调用任何 AI API，不产生搜索/回答费用
- 不保证排名、收录或引用
- 任何站点都可以被抓取前，请确认你有权检查它

## 测试

```bash
cd cli
python3 -m unittest discover -s tests
```

## What this is not

- It is not the six-engine AI visibility scan.
- It does not call DeepSeek, Doubao, Yuanbao, Kimi, Zhipu or Qwen.
- It does not include the platform's prompts, model routing, report aggregation, pricing logic, accounts or customer data.
- The full, evidence-based report lives at https://geo.youjianai.top.

## License

MIT. See [LICENSE](LICENSE).
