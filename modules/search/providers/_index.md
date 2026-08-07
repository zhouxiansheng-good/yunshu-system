# 搜索提供者索引

> 本目录用于放置第三方优质搜索skill，实现专业特化加成。
> 每个提供者是一个独立的搜索skill，接受统一接口。

---

## 已注册提供者

| 提供者 | domain | 路径 | 状态 | 说明 |
|--------|--------|------|------|------|
| (空) | — | — | — | 暂无第三方提供者 |

---

## 接入新提供者

1. 将搜索skill文件放入本目录（如 `academic-search.md`）
2. 在上表注册（填写提供者名称/domain/路径/说明）
3. 确保skill接受 `{query: string}` 输入，返回 `{results: [{title, url, snippet}]}` 输出
4. 在 `_module.md` 的提供者路由表中确认对应 domain 映射

---

## 接入示例：学术搜索skill

1. 获取优质学术搜索skill（如基于Google Scholar API的skill）
2. 放入 `providers/academic-search.md`
3. 在本索引注册：
   ```
   | academic-search | academic | providers/academic-search.md | ✅ | Google Scholar学术搜索 |
   ```
4. 在 `_module.md` 路由表中确认 `domain=academic → academic-search`

---

## 推荐接入的提供者方向

| 方向 | 说明 | 参考工具/API |
|------|------|-------------|
| 学术搜索 | 论文/学术资源/引用关系搜索 | Google Scholar, Semantic Scholar, arXiv |
| 代码搜索 | 代码/技术文档/Stack Overflow搜索 | Sourcegraph, GitHub Code Search, grep.app |
| 法律搜索 | 法律法规/案例/条文搜索 | 北大法宝, 中国裁判文书网, Westlaw |
| 新闻搜索 | 时效性新闻/热点事件搜索 | Google News, Bing News, 百度新闻 |
| 医学搜索 | 医学文献/药品/疾病搜索 | PubMed, ClinicalTrials, UpToDate |
| 元搜索 | 聚合多搜索引擎结果 | SearXNG, SerpAPI, Brave Search API |
| 实时搜索 | 社交媒体/实时动态搜索 | Twitter API, 微博搜索, Reddit |
| 企业搜索 | 企业内部知识库/文档搜索 | Elasticsearch, Algolia, Meilisearch |

---

## 提供者接口规范

每个提供者文件必须包含：

```markdown
# <提供者名称>

## 接口
- input: { query: string, max_results?: int }
- output: { results: [{ title: string, url: string, snippet: string }] }

## 能力
- <列出该提供者的搜索专长>

## 依赖
- <列出依赖的工具/API>

## 使用方法
- <如何调用该提供者>
```
