# 飞书工作流提供者索引

> 本目录用于放置第三方优质飞书工作流skill，实现专业场景特化加成。
> 每个提供者是一个独立的飞书工作流skill，接受统一接口。

---

## 已注册提供者

| 提供者 | 场景 | 路径 | 状态 | 说明 |
|--------|------|------|------|------|
| (空) | — | — | — | 暂无第三方提供者 |

---

## 接入新提供者

1. 将飞书工作流skill文件放入本目录（如 `meeting-summary.md`）
2. 在上表注册（填写提供者名称/场景/路径/说明）
3. 确保skill接受 `{operation, action, target?, params?, body?}` 输入
4. 确保skill返回 `{success, data?, error?}` 输出
5. 在 `_module.md` 的提供者路由表中确认对应场景映射

---

## 接入示例：会议纪要skill

1. 获取优质会议纪要skill（如基于飞书妙记API的自动整理skill）
2. 放入 `providers/meeting-summary.md`
3. 在本索引注册：
   ```
   | meeting-summary | 会议纪要 | providers/meeting-summary.md | ✅ | 飞书会议纪要自动整理分发 |
   ```
4. 在 `_module.md` 路由表中确认 `场景=会议纪要 → meeting-summary`

---

## 推荐接入的提供者方向

| 方向 | 说明 | 参考工具/API |
|------|------|-------------|
| 会议纪要 | 会议纪要自动整理/分发/待办提取 | 飞书妙记API, VC API |
| 日报周报 | 日程待办自动汇总/定时报告 | Calendar API, Task API |
| 文档同步 | 文档双向同步/版本管理/变更通知 | Doc API, Drive API |
| 数据看板 | 多维表格/仪表盘自动生成/数据更新 | Base API, Sheet API |
| 审批流程 | 审批流自动化/通知/状态跟踪 | Approval API |
| 消息机器人 | 自动消息推送/交互卡片/回调处理 | IM API, Card API |
| 知识管理 | 知识库自动归档/分类/检索 | Wiki API, Drive API |
| 考勤管理 | 考勤数据查询/统计/异常提醒 | Attendance API |

---

## 提供者接口规范

每个提供者文件必须包含：

```markdown
# <提供者名称>

## 接口
- input: { operation: string, action: string, target?: string, params?: object, body?: string }
- output: { success: boolean, data?: object, error?: string }

## 能力
- <列出该提供者的飞书工作流专长>

## 依赖
- <列出依赖的工具/库/API>

## 使用方法
- <如何调用该提供者>
```
