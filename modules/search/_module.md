# 联网搜索模块

**ID**: module-search
**Layer**: 能力模块层
**状态**: ✅ 可用

---

## 接口规范（外模型）

### input_schema

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| query | string | ✅ | 搜索查询词 |
| domain | string | ❌ | 搜索领域（academic/code/legal/news/general） |
| depth | enum | ❌ | 搜索深度：quick（快速）/ deep（深度） |
| max_results | int | ❌ | 最大结果数（默认5） |
| site_filter | string[] | ❌ | 限定搜索网站 |

### output_schema

| 字段 | 类型 | 说明 |
|------|------|------|
| results | object[] | 搜索结果数组 |
| results[].title | string | 标题 |
| results[].url | string | URL |
| results[].snippet | string | 摘要 |
| results[].source_tier | enum | 来源层级(P1权威/P2专业/P3一般/P4低质) |
| summary | string | AI综合摘要 |
| follow_up | string[] | 建议的后续搜索方向 |

### capabilities

- 通用搜索：WebSearch引擎搜索
- 专业搜索：按领域路由到特化提供者
- 文档抓取：WebFetch获取完整页面内容
- 来源分级：P1-P7来源层级评估

### dependencies

- WebSearch（TRAE内置）
- WebFetch（TRAE内置）
- `providers/` 下的特化搜索skill（可选）

### fallback

无网络或搜索不可用时：返回"搜索不可用，基于已有知识回答"，标注信息可能过时。

---

## 特化加成机制

本模块支持接入外部优质搜索skill，实现"专业特化加成"。

### 三层架构

```
通用层（基础）: TRAE内置WebSearch → 通用搜索
    ↓ 按 domain 路由
专业层（特化）: providers/ 下的第三方搜索skill → 专业搜索
    ↓ 按领域配置
配置层（优化）: site-profiles/ 下的权威网站清单 → 定向搜索
```

### 提供者路由

当 input.domain 指定时，优先使用对应的专业提供者：

| domain | 提供者 | 说明 |
|--------|--------|------|
| general | (内置WebSearch) | 通用搜索 |
| academic | `providers/` 下学术搜索skill | 论文/学术资源 |
| code | `providers/` 下代码搜索skill | 代码/技术文档 |
| legal | `providers/` 下法律搜索skill | 法律法规/案例 |
| news | `providers/` 下新闻搜索skill | 时效性新闻 |

未指定 domain 或无对应提供者时，回退到通用搜索。

### 接入第三方搜索skill

将第三方搜索skill放入 `providers/` 目录，在 `providers/_index.md` 注册即可。

接入要求：
1. 提供者必须接受 `{query: string}` 输入
2. 提供者必须返回 `{results: [{title, url, snippet}]}` 输出
3. 提供者必须在 `providers/_index.md` 注册

---

## 使用示例

### 通用搜索
```
input: { query: "React 19新特性" }
→ 使用内置WebSearch
→ output: { results: [...], summary: "React 19引入了..." }
```

### 专业搜索
```
input: { query: "transformer架构原理", domain: "academic" }
→ 路由到学术搜索提供者
→ output: { results: [论文/学术资源], summary: "..." }
```

### 定向搜索
```
input: { query: "Python asyncio", site_filter: ["docs.python.org", "stackoverflow.com"] }
→ 使用内置WebSearch + 网站过滤
→ output: { results: [限定网站的结果], summary: "..." }
```

---

## 与L0的交互协议

1. L0在 1-clarify / 2-plan 阶段读取 `modules/_index.md` 发现搜索模块
2. L0按需调用搜索模块，传入 input_schema 参数
3. 搜索模块返回 output_schema 结构化结果
4. L0将结果用于需求澄清/调研/验证

搜索模块不直接调用其他模块（去耦原则）。

---

## 控制论映射

| 控制论概念 | 本模块应用 |
|-----------|-----------|
| 外模型优先 | 先定义input/output接口，搜索实现可替换 |
| 分散控制 | 只依赖query输入+L0协调信息，不依赖全局状态 |
| 互不影响 | 不直接调用file-ops/browser等模块 |
| 容错冗余 | 搜索失败时返回fallback标注 |
| 协调控制 | 通过L0协调搜索结果与其他模块（如搜索→验证） |
| 自适应 | providers/可动态接入新提供者，无需修改核心 |
