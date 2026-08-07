# GitHub操作模块

**ID**: module-github
**Layer**: 能力模块层
**状态**: ✅ 可用

---

## 接口规范（外模型）

### input_schema

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| operation | enum | ✅ | 操作类型：repo/issue/pr/action/release/branch/commit/search |
| action | string | ✅ | 具体动作（如 create/list/view/merge/close/comment） |
| repo | string | ❌ | 仓库全名（owner/repo，如 "trae/yunshu"） |
| params | object | ❌ | 操作参数（如 issue编号/PR编号/分支名/文件路径等） |
| body | string | ❌ | 内容（如 issue正文/PR描述/comment内容） |
| options | object | ❌ | 扩展选项（如 label/assignee/milestone/draft等） |

### output_schema

| 字段 | 类型 | 说明 |
|------|------|------|
| success | boolean | 操作是否成功 |
| data | object | 操作返回数据（结构因operation而异） |
| data.url | string | 资源URL（如 issue URL/PR URL） |
| data.number | int | 编号（如 issue编号/PR编号） |
| data.state | string | 状态（如 open/closed/merged） |
| data.items | object[] | 列表数据（list/search操作） |
| error | string | 错误信息（失败时） |

### capabilities

- 仓库管理：创建/克隆/分支/fork/归档仓库
- Issue管理：创建/查看/列表/关闭/标签/分配Issue
- PR管理：创建/查看/列表/合并/关闭/审查PR
- Actions管理：查看/触发/取消Workflow运行
- Release管理：创建/查看/列表/上传资产Release
- 分支管理：创建/删除/保护分支
- 提交管理：查看/比较/cherry-pick提交
- 代码搜索：在GitHub上搜索代码/issue/PR

### dependencies

- gh-cli（GitHub CLI工具）
- Git（版本控制）
- `providers/` 下的特化GitHub工作流skill（可选）

### fallback

gh-cli不可用时：使用GitHub REST API直接调用（通过WebFetch/WebSearch），标注"gh-cli不可用，使用API降级模式"。

---

## 特化加成机制

本模块支持接入外部优质GitHub工作流skill，实现"专业特化加成"。

### 三层架构

```
通用层（基础）: gh-cli → 基础GitHub操作
    ↓ 按 operation 路由
专业层（特化）: providers/ 下的第三方GitHub skill → 专业工作流
    ↓ 按场景配置
配置层（优化）: workflow-templates/ 下的工作流模板 → 标准化流程
```

### 提供者路由

当任务匹配特定场景时，优先使用对应的专业提供者：

| 场景 | 提供者 | 说明 |
|------|--------|------|
| 通用操作 | (内置gh-cli) | 基础GitHub操作 |
| CI/CD | `providers/` 下CI/CD skill | GitHub Actions工作流优化 |
| 代码审查 | `providers/` 下Code Review skill | 自动化代码审查 |
| 安全扫描 | `providers/` 下安全扫描skill | 依赖/代码安全扫描 |
| 项目管理 | `providers/` 下项目管理skill | Issue/PR/里程碑管理 |
| 发布管理 | `providers/` 下发布管理skill | Release/版本/变更日志 |

未匹配场景或无对应提供者时，回退到内置gh-cli操作。

### 接入第三方GitHub工作流skill

将第三方GitHub skill放入 `providers/` 目录，在 `providers/_index.md` 注册即可。

接入要求：
1. 提供者必须接受 `{operation, action, repo?, params?, body?}` 输入
2. 提供者必须返回 `{success, data?, error?}` 输出
3. 提供者必须在 `providers/_index.md` 注册

---

## 使用示例

### 创建Issue
```
input: { operation: "issue", action: "create", repo: "trae/yunshu", body: "发现一个bug", options: { labels: ["bug"] } }
output: { success: true, data: { url: "https://github.com/trae/yunshu/issues/42", number: 42, state: "open" } }
```

### 创建PR
```
input: { operation: "pr", action: "create", repo: "trae/yunshu", params: { head: "feature-branch", base: "main" }, body: "新增搜索模块" }
output: { success: true, data: { url: "https://github.com/trae/yunshu/pull/43", number: 43, state: "open" } }
```

### 查看Workflow运行
```
input: { operation: "action", action: "list", repo: "trae/yunshu" }
output: { success: true, data: { items: [{ name: "CI", status: "completed", conclusion: "success" }] } }
```

### 代码搜索
```
input: { operation: "search", action: "code", params: { q: "yunshu-system", repo: "trae/yunshu" } }
output: { success: true, data: { items: [{ path: "SKILL.md", url: "..." }] } }
```

---

## 与L0的交互协议

1. L0在 2-plan / 3-execute / 5-deliver 阶段读取 `modules/_index.md` 发现GitHub模块
2. L0按需调用GitHub模块，传入 input_schema 参数
3. GitHub模块返回 output_schema 结构化结果
4. L0将结果用于代码管理/CI/CD/发布/协作

GitHub模块不直接调用其他模块（去耦原则）。
GitHub模块与file-ops模块的协调：file-ops修改代码 → L0协调 → github模块提交/推送/创建PR。

---

## 控制论映射

| 控制论概念 | 本模块应用 |
|-----------|-----------|
| 外模型优先 | 先定义operation-based接口，GitHub实现可替换（gh-cli/API/第三方） |
| 分散控制 | 只依赖operation+repo输入+L0协调信息，不依赖全局状态 |
| 互不影响 | 不直接调用search/file-ops/browser等模块 |
| 容错冗余 | gh-cli失败时fallback到GitHub REST API |
| 协调控制 | 通过L0协调GitHub与其他模块（如代码修改→提交→CI→发布） |
| 自适应 | providers/可动态接入新工作流skill，无需修改核心 |
