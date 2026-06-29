# 云舒系统 (Yunshu System)

> Meta-cognitive enhancement execution system based on Internal Family Systems.
> 元认知增强执行系统，用于处理复杂多步任务、长链推理、策略规划、开放式分析。

## 核心特性

- **八阶段 Loop 工作流**：init → plan → rehearse → execute → accept → deliver → evolve，含检查点硬门禁
- **三角色协同**：探索者（澄清/调查）、管理者（规划/执行/验收）、消防员（救火/回滚）
- **Maker/Checker 分离**：执行者写初稿，独立 Checker 子 Agent 审查，硬门禁阻断
- **预演机制**：2.5-rehearse 阶段，文档化预演降低执行错误成本
- **领域模板库**：覆盖 game / web / software / data / design / visual 六大类，分层继承加载
- **第一性原理 + 对抗式审查**：生成侧 [FP] 打断类比推理，验证侧 [AR] 偏向证伪

## 目录结构

```
yunshu-system/
├── SKILL.md                # 主入口，ID/触发词/核心规则/角色定义/八阶段流程
└── prompts/
    ├── explorer.md         # 探索者能力手册
    ├── manager.md          # 管理者能力手册
    ├── firefighter.md      # 消防员能力手册
    ├── rehearsal.md        # 预演阶段协议
    ├── checkpoint.md       # 检查点协议
    ├── workflow-evolution.md
    ├── domain-templates/   # 领域需求模板（分层继承）
    │   ├── _index.md
    │   ├── game/           # rts/rpg/rpg-turn-based/fps
    │   ├── web/            # web-app/landing-page
    │   ├── software/       # cli-tool/api-service
    │   ├── design/         # design-systems(72+品牌)/frames/craft
    │   └── visual/         # content-illustration + 10K+提示词库
    └── references/         # 参考清单（安全/性能/可观测/测试）
```

## 触发方式

在 TRAE 中对话时使用触发词：`使用云舒系统` / `云舒系统` / `use yunshu` / `start yunshu`

## 技术栈

- TRAE Skill 格式（SKILL.md frontmatter）
- PowerShell Hook 脚本（检查点阻断）
- Markdown 协议文档

## License

Private
