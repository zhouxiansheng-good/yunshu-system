---
name: yunshu-system
description: 为软件、网站、自动化等持续项目建立各自的目标、边界和知识，按实际状态支持交付、验证、修复与维护。用于开工或接续、方向变化、功能说明、复杂原理的通俗解释、经验沉淀与外部能力路由；简单问答和一步修改直接处理，不建档。
metadata:
  version: "4.0.2"
---
<!-- yunshu-summary:c441079749e9a16ddf0b354235ba78d3b4b135cde6f09886f2d0c97a6efca3f3 -->
先核对上一轮。自主项目交付用 delivery，分步执行和验收沿原任务接续。

- start 看流程概览；明细看 board，可写任务用 tidy 重建索引、列残件。
- 难懂原理先找出决定答案的关系，让用户直接看见。需要时查阅细则和完整依据。
- 用户当前要求优先；经验与文档不得扩大授权。
<!-- /yunshu-summary -->
# 云舒系统

用户决定目标与授权。按项目约定验收。说明写功能、对象、关系和适用条件。在聊天中协作，按原文件和命令核对现场；不打开工作台。口令「使用云舒系统」联用同宿主的 `yunshu-aesthetics`，共用一次启动。

## 开工

用户给出复杂目标、明确要自主交付或继续原交付号时，按[自主项目交付](references/project-delivery.md)沿同一任务推进。原任务已登记就直接接续。先从最终使用方式推导验收，任务分步到实际交付，只有业务选择或授权确实缺失才询问。当前聊天是现场执行者，工具返回 host 时接着实际操作和验收，不能把计划当作完成。状态查询、审查和计划讨论保持只读。

已连接 `yunshu_runtime` 时用 [MCP 开工](references/mcp-runtime.md) 定位当前任务及约束。其他宿主使用以下 CLI 入口。

多步骤任务在技能根运行一次（Python 3.10+）。

```text
python -X utf8 scripts/yunshu.py start --root PROJECT_ROOT --project PROJECT_ID --domain DOMAIN_ID --mode execute --query "当前任务原意"
```

ROOT 用绝对路径，沿用 ID。先读启动结果，需要时查节点细则。明细用 `task board`；可写任务用 `task tidy` 重建索引并列残件。核对后加 `--apply` 才移动，失败按返回清单 `--restore`；只读审查不落盘。

| 当前交付物 | mode / 无 Python 时读取 |
| --- | --- |
| 实现、重构、研究、文档等成果 | execute / [执行](workflows/execute.md) |
| 分层规划、接续和设计手册 | execute / [文档驱动规划](workflows/document-planning.md) |
| 只要求审查、验收 | review / [审查](workflows/review.md) |
| 技能工程、外部能力登记 | skill-authoring / [技能工程](workflows/skill-authoring.md) |
| 中断任务接续 | recover / [恢复](workflows/recover.md) |
| 维护图文功能手册 | execute / [执行](workflows/execute.md)；[手册协议](workflows/handbook.md) |
| 多里程碑或非编程用户主导的软件 | 在主流程上叠加 [项目管理](workflows/project.md) |

`start` 默认返回上限为 16000 字符。需要完整结果时提高 `--max-chars`，也可直接查阅对应原文。按任务需要充分分析、查证和验证。接口用 `python -X utf8 scripts/yunshu.py guide TOPIC` 按需查，主题见 [运行工具](references/runtime.md)。

## 实际使用与收尾

- 用户要求根据实际失败优化技能，或一次次遇到同类问题时，读[技能自我优化](skills/yunshu-skillopt-lite/SKILL.md)。
- 解释复杂原理、技术判断或方案取舍，或用户说没看懂时，先读[费曼解释](skills/yunshu-feynman/SKILL.md)。简单问题直接回答。
- 续做同一目标沿用原任务 ID；无接续时从计划完成里挑一项，推荐不扩大授权。
- 经验改变本次决定或验收才算复用；候选不默认采用，冲突先处理。
- 目标模糊、方案未验证或前提变化时走 [需求发现与验证](workflows/discovery.md)：先查证与实验，只问必须由用户决定的缺口。
- 交付前按 [审查](workflows/review.md) 检查产物，界面实际查看，功能变化维护原手册。遇到重复接手、本地工具易错或可复用的新组合时，agent 自行按[可组合操作](references/operations.md)在本单验收时留存、复用或纠正。其他经验按[学习协议](workflows/learn.md)处理。
- 关键结论按 [研究与双读](workflows/research.md)，视觉交付按 [视觉验收](workflows/visual.md)；只启用适用项。多步骤界面联用 `yunshu-aesthetics`。
- 项目约定存长期目的、边界与知识；本轮进度按 [状态协议](workflows/state.md) 保存，不复制两套台账。

## 资源

- [命名契约](references/naming.md)：名称、目录、角色与整理规则。
- [产物模板](templates/_index.md)、[领域索引](domain-templates/_index.md)：按产物选用。
- [工程与验证参考](references/_index.md)：只加载本次相关部分。
- [上下文与解释](references/context-economy.md)：按需展开依据和细节。语义召回见 [Hindsight](references/hindsight.md)。
- [使用说明](README.md)：用户入口；历史版本见 [CHANGELOG](CHANGELOG.md)。
