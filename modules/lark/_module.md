# 飞书操作模块

**ID**: module-lark
**Layer**: 能力模块层
**状态**: ✅ 可用

---

## 接口规范（外模型）

### input_schema

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| operation | enum | ✅ | 操作类型：im/doc/sheet/base/calendar/task/drive/mail/wiki/vc |
| action | string | ✅ | 具体动作（如 send/read/create/list/update/delete） |
| target | string | ❌ | 操作目标（如 chat_id/doc_token/sheet_token/calendar_id/task_id） |
| params | object | ❌ | 操作参数（如 消息内容/文档标题/表格范围/日程时间等） |
| body | string | ❌ | 内容（如 消息正文/文档内容/表格数据） |
| options | object | ❌ | 扩展选项（如 消息类型/文档格式/提醒设置等） |

### output_schema

| 字段 | 类型 | 说明 |
|------|------|------|
| success | boolean | 操作是否成功 |
| data | object | 操作返回数据（结构因operation而异） |
| data.url | string | 资源URL（如 文档URL/日历事件URL） |
| data.token | string | 资源token（如 doc_token/sheet_token） |
| data.items | object[] | 列表数据（list操作） |
| data.message_id | string | 消息ID（im操作） |
| error | string | 错误信息（失败时） |

### capabilities

- 即时通讯(IM)：发送/接收/搜索消息，管理群聊/表情回复/交互卡片
- 云文档(Doc)：读取/编辑/创建文档，管理文档图片附件
- 电子表格(Sheet)：创建/操作表格，读写单元格/公式/样式/图表
- 多维表格(Base)：建表/字段/记录/视图/公式/仪表盘
- 日历(Calendar)：查看/创建/更新日程，管理参会人/会议室
- 任务(Task)：创建/查看/更新任务，管理清单/子任务/协作成员
- 云空间(Drive)：上传/下载/管理文件，文件夹/复制/移动/删除
- 邮箱(Mail)：发送/回复/转发邮件，搜索/管理邮件文件夹
- 知识库(Wiki)：管理知识空间/节点/成员，文档层级结构
- 视频会议(VC)：搜索历史会议/查询纪要/参会人/妙记

### dependencies

- lark-cli（飞书CLI工具，需要已安装并授权）
- 飞书开放平台API（通过lark-cli调用）
- `providers/` 下的特化飞书工作流skill（可选）

### fallback

lark-cli不可用或未授权时：标注"飞书操作不可用，需安装lark-cli并授权"，建议用户手动操作飞书。

---

## 特化加成机制

本模块支持接入外部优质飞书工作流skill，实现"专业特化加成"。

### 三层架构

```
通用层（基础）: lark-cli → 基础飞书操作
    ↓ 按 operation 路由
专业层（特化）: providers/ 下的第三方飞书skill → 专业工作流
    ↓ 按场景配置
配置层（优化）: app-configs/ 下的应用配置 → 标准化流程
```

### 提供者路由

当任务匹配特定场景时，优先使用对应的专业提供者：

| 场景 | 提供者 | 说明 |
|------|--------|------|
| 通用操作 | (内置lark-cli) | 基础飞书操作 |
| 会议纪要 | `providers/` 下会议纪要skill | 会议纪要自动整理/分发 |
| 日报周报 | `providers/` 下日报skill | 日程待办自动汇总报告 |
| 文档同步 | `providers/` 下文档同步skill | 文档双向同步/版本管理 |
| 数据看板 | `providers/` 下数据看板skill | 多维表格/仪表盘自动生成 |
| 审批流程 | `providers/` 下审批skill | 审批流自动化/通知 |

未匹配场景或无对应提供者时，回退到内置lark-cli操作。

### 接入第三方飞书工作流skill

将第三方飞书skill放入 `providers/` 目录，在 `providers/_index.md` 注册即可。

接入要求：
1. 提供者必须接受 `{operation, action, target?, params?, body?}` 输入
2. 提供者必须返回 `{success, data?, error?}` 输出
3. 提供者必须在 `providers/_index.md` 注册

---

## 使用示例

### 发送消息
```
input: { operation: "im", action: "send", target: "chat_id_xxx", body: "任务已完成", options: { msg_type: "text" } }
output: { success: true, data: { message_id: "msg_xxx" } }
```

### 创建文档
```
input: { operation: "doc", action: "create", params: { title: "项目周报" }, body: "周报内容..." }
output: { success: true, data: { url: "https://xxx.feishu.cn/docx/xxx", token: "doccnxxx" } }
```

### 创建日程
```
input: { operation: "calendar", action: "create", params: { summary: "项目评审会", start: "2026-08-08T10:00:00+08:00", end: "2026-08-08T11:00:00+08:00" } }
output: { success: true, data: { url: "https://xxx.feishu.cn/calendar/xxx" } }
```

### 创建任务
```
input: { operation: "task", action: "create", params: { summary: "完成API开发", due_date: "2026-08-10" } }
output: { success: true, data: { url: "https://xxx.feishu.cn/task/xxx" } }
```

---

## 与L0的交互协议

1. L0在 2-plan / 3-execute / 5-deliver 阶段读取 `modules/_index.md` 发现飞书模块
2. L0按需调用飞书模块，传入 input_schema 参数
3. 飞书模块返回 output_schema 结构化结果
4. L0将结果用于消息通知/文档协作/日程管理/任务跟踪

飞书模块不直接调用其他模块（去耦原则）。
飞书模块与其他模块的协调示例：
- github模块创建PR → L0协调 → lark模块发送通知消息
- file-ops生成报告 → L0协调 → lark模块创建文档分享
- search搜索结果 → L0协调 → lark模块写入多维表格

---

## 控制论映射

| 控制论概念 | 本模块应用 |
|-----------|-----------|
| 外模型优先 | 先定义operation-based接口，飞书实现可替换（lark-cli/API/第三方） |
| 分散控制 | 只依赖operation+target输入+L0协调信息，不依赖全局状态 |
| 互不影响 | 不直接调用search/file-ops/browser/github等模块 |
| 容错冗余 | lark-cli失败时标注不可用，建议手动操作 |
| 协调控制 | 通过L0协调飞书与其他模块（如代码提交→飞书通知→日程创建） |
| 自适应 | providers/可动态接入新工作流skill，无需修改核心 |
