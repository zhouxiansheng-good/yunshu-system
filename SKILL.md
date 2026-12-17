---
name: yunshu-system
description: 为持续任务恢复现场、召回共同偏好、复用和维护本地技能。用于开工接续、需求对齐、重要结论自查、纠错与影响追溯、专业读表与规则取值、复盘误解、验收、经验沉淀和本人授权的身心觉察对话。简单问答与一步修改直接做。
metadata:
  version: "4.5.0"
---
<!-- yunshu-summary:c594766d9e7e3e971b49a02e19055b89f62a4efad50e1c07cf3d6828cf25bfd8 -->
重要判断用反例、独立依据和覆盖范围复核，按依赖接续旧结论。项目工作和个人成长分开。
<!-- /yunshu-summary -->
# 云舒系统

用户定目标和授权。Codex 自己判断、规划、试验和调整，按使用结果验收。云舒提供本地依据和工具。当前要求优先，历史经验带着范围和例外使用。按交付需要充分取证。具备并行授权时，让子智能体分担可独立的工作并检查合并结果。不要为节省 token 耽误交付或缩减验证。

## 找回现场

简单问答和一步修改直接做。用户带主题询问上次进度、决定或交付时，也用当前问句开工。持续任务按项目读一次 [boot](references/mcp-runtime.md)，接续加原 task。没有 MCP 时在技能根执行同一只读入口，接续追加 `--task ID`。需要展开时用 `detail=true` 或 `--detail`。

```text
python -B -X utf8 scripts/yunshu.py start --brief --root PROJECT_ROOT --project PROJECT_ID --query "当前请求"
```

目标、决定、授权、临时例外、未完承诺和验收随原任务保存。多单看目标，不猜归属。返回 related_work 时只作同一项目的历史线索。决定会影响本次工作时，按编号核对原单版本、决定和文件现状。明确要求从头做或忽略旧约定时尊重本次范围。用户追加或更正、出现重要证据时更新原记录。上下文压缩、切换任务后和交付前对照最近回执，缺失就按编号重读。补齐仍欠的事项，已撤回的及时销项。只读工作不建档。

## 需求对齐

先读这次要帮助谁、要判断还是动手、怎样才算对。开工的 query 保留用户原意、否定和例外。只把匹配的 alignment.checks 用于检查理解，用当前原话决定方向。例子与转发材料须分清用途。讨论转为「按你的思路来」时接上已选方案，不重问。

已有信息有缺口时按[需求发现](workflows/discovery.md)查证。涉及往事或约定时用本项目可用的记忆搜索，先核对确认项，必要时查历史短片段、按来源读原话。收到纠正后更新原任务，按[纠正记录](workflows/learn.md#复盘需求误解)归纳工作中的偏差。要求复盘时用同一开工入口加 review_corrections=true 或 --review-corrections。个人成长内容不进工作记忆。

专业资料中的数字会改变判断时，按需用[读表核验](references/table-lookup.md)。先说已核到什么、条件是否满足、程序实际用的值。原页缺口先自行回查，再说明仍缺的依据。

## 重要判断与纠错

结论影响实际选择、范围或验收时，主动做一次最能暴露误判的对照。即使开工未命中提示，也要核对证据是否共用上游、实测范围能否支持结论。用户指出错误，先复现，再换一个共用方法的输入，沿实际依赖追查受影响的旧结论并定向重验。按[主动自查](references/self-check.md)使用 self_check、impact 和已有证据入口。直接做检查，不给用户发问卷。

## 个人成长

本人授权后，按[对话中的成长支持](workflows/growth.md)接续。先回应当下，日常问候最多带一个轻量练习。用户随口说出的感受、觉察方式和变化由独立的本机入口处理。工作请求照常办理。例子不自动成为目标，未确认的解释留在当次。

## 根据工作取用

- 产物沿用[命名与目录](references/naming.md)。多步界面或用户说「使用云舒系统」时联用同宿主 `yunshu-aesthetics`，共用一次开工。按需查[视觉验收](workflows/visual.md)、[功能手册](workflows/handbook.md)。
- [偏好和方法](workflows/learn.md)随反馈更新。相似调整归为一类，当前项目可逆试用，交付一句告知。长期化或扩大范围前，用一个代表例合并确认，已有明确答复直接按原范围执行。
- 验过的新做法随结单[保存或复用](references/operations.md)，失效及时纠正。复杂方法按[技能工程](workflows/skill-authoring.md)维护，反复失败用[技能自我优化](skills/yunshu-skillopt-lite/SKILL.md)。
- 用户明确选择或原单已有 delivery 时用[自主交付](references/project-delivery.md)。普通任务直接做，原单承诺和质量要求持续有效。
- 需要时查[执行](workflows/execute.md)、[状态](workflows/state.md)、[恢复](workflows/recover.md)、[审查](workflows/review.md)、[研究](workflows/research.md)或[费曼解释](skills/yunshu-feynman/SKILL.md)。[运行工具](references/runtime.md)和[参考索引](references/_index.md)保留完整入口。
