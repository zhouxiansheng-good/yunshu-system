# 浏览器操作模块

**ID**: module-browser
**Layer**: 能力模块层
**状态**: ✅ 可用

---

## 接口规范（外模型）

### input_schema

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| action | enum | ✅ | 操作类型：navigate/click/type/screenshot/scrape/evaluate/wait/scroll |
| url | string | ❌ | 目标URL（navigate操作时必填） |
| selector | string | ❌ | CSS选择器/XPath（click/type操作时必填） |
| value | string | ❌ | 输入内容（type操作时必填） |
| script | string | ❌ | JavaScript代码（evaluate操作时必填） |
| wait_for | string | ❌ | 等待条件（wait操作时必填，如元素出现/页面加载） |
| timeout | int | ❌ | 超时时间（毫秒，默认30000） |
| options | object | ❌ | 扩展选项（如headless/viewport/user_agent/cookies） |

### output_schema

| 字段 | 类型 | 说明 |
|------|------|------|
| success | boolean | 操作是否成功 |
| content | string | 页面内容/元素文本（scrape操作） |
| screenshot | string | 截图路径（screenshot操作） |
| result | any | JS执行结果（evaluate操作） |
| url | string | 当前页面URL |
| title | string | 当前页面标题 |
| error | string | 错误信息（失败时） |

### capabilities

- 页面导航：导航到指定URL，前进/后退/多标签页管理
- 元素交互：点击/悬停/输入/选择/按键
- 页面截图：全页/区域/元素截图
- 内容抓取：页面快照/DOM结构/文本提取
- JS执行：在页面上下文中执行JavaScript
- 等待机制：等待元素出现/页面加载/网络请求完成
- 表单填写：自动填写表单字段
- 对话框处理：alert/confirm/prompt对话框处理

### dependencies

- integrated_browser MCP（TRAE内置浏览器工具）
- browser_use agent（Task工具启动的浏览器子Agent）
- `providers/` 下的特化浏览器自动化skill（可选）

### fallback

浏览器不可用时：使用WebFetch进行简单页面获取，标注"浏览器自动化不可用，仅支持基础页面抓取"。

---

## 特化加成机制

本模块支持接入外部优质浏览器自动化skill，实现"专业特化加成"。

### 三层架构

```
通用层（基础）: integrated_browser MCP → 基础浏览器操作
    ↓ 按 action+url 路由
专业层（特化）: providers/ 下的第三方浏览器skill → 专业自动化
    ↓ 按场景配置
配置层（优化）: page-profiles/ 下的页面交互模板 → 定向自动化
```

### 提供者路由

当任务匹配特定场景时，优先使用对应的专业提供者：

| 场景 | 提供者 | 说明 |
|------|--------|------|
| 通用浏览 | (内置integrated_browser) | 基础浏览器操作 |
| 网页测试 | `providers/` 下E2E测试skill | 端到端测试自动化 |
| 数据抓取 | `providers/` 下爬虫skill | 结构化数据提取 |
| 表单自动化 | `providers/` 下表单填写skill | 复杂表单自动填写 |
| 截图对比 | `providers/` 下视觉回归skill | UI视觉回归测试 |

未匹配场景或无对应提供者时，回退到内置浏览器操作。

### 接入第三方浏览器自动化skill

将第三方浏览器skill放入 `providers/` 目录，在 `providers/_index.md` 注册即可。

接入要求：
1. 提供者必须接受 `{action, url?, selector?, value?}` 输入
2. 提供者必须返回 `{success, content?, screenshot?, error?}` 输出
3. 提供者必须在 `providers/_index.md` 注册

---

## 使用示例

### 页面导航
```
input: { action: "navigate", url: "https://example.com" }
output: { success: true, url: "https://example.com", title: "Example Domain" }
```

### 元素点击
```
input: { action: "click", selector: "#submit-button" }
output: { success: true }
```

### 页面截图
```
input: { action: "screenshot" }
output: { success: true, screenshot: "/tmp/screenshot_001.png" }
```

### 内容抓取
```
input: { action: "scrape", selector: ".article-content" }
output: { success: true, content: "文章正文内容..." }
```

### JS执行
```
input: { action: "evaluate", script: "document.title" }
output: { success: true, result: "Example Domain" }
```

---

## 与L0的交互协议

1. L0在 1-clarify / 3-execute 阶段读取 `modules/_index.md` 发现浏览器模块
2. L0按需调用浏览器模块，传入 input_schema 参数
3. 浏览器模块返回 output_schema 结构化结果
4. L0将结果用于页面测试/数据抓取/UI验证

浏览器模块不直接调用其他模块（去耦原则）。
浏览器模块与search模块的协调：search模块发现URL → L0协调 → browser模块抓取页面内容。

---

## 控制论映射

| 控制论概念 | 本模块应用 |
|-----------|-----------|
| 外模型优先 | 先定义action-based接口，浏览器实现可替换（MCP/Playwright/Puppeteer） |
| 分散控制 | 只依赖action+url输入+L0协调信息，不依赖全局状态 |
| 互不影响 | 不直接调用search/file-ops等模块 |
| 容错冗余 | 浏览器失败时fallback到WebFetch |
| 协调控制 | 通过L0协调浏览器与其他模块（如搜索→浏览→抓取→存储） |
| 自适应 | providers/可动态接入新自动化skill，无需修改核心 |
