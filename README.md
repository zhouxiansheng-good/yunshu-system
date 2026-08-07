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
- **模块化能力层**：基于工程控制论的分散控制+外模型优先，可接入外部优质skill实现特化加成

## 目录结构（工程控制论：高内聚低耦合）

```
yunshu-system/
├── SKILL.md              # 主入口（核心路由+协议概要，瘦身版）
├── README.md             # 本文件
├── core/                 # 核心协议层（高内聚：系统设定/检查点/模板/预演/进化/反模式）
│   ├── system.md           # 系统设定+元行为准则+[FP]/[AR]/[INV]/[2nd]定义
│   ├── checkpoint.md       # CHECKPOINT三档模板
│   ├── spec-templates.md   # spec文档模板
│   ├── rehearsal.md        # 脑内预演协议
│   ├── workflow-evolution.md # 工作流进化协议
│   └── anti-patterns.md    # 反模式黑名单27条
├── roles/                # 角色能力层（高内聚：每个角色独立可加载）
│   ├── explorer.md         # 探索者十大能力
│   ├── manager.md          # 管理者六大能力
│   └── firefighter.md      # 消防员四大能力
├── loop/                 # Loop工程层（低耦合：Phase扩展，按需加载）
│   ├── loop-engineering.md # 真 Loop完整规范
│   ├── lark-integration.md # Phase 2：Hook强制阻断+lark集成
│   ├── memory-layer.md     # Phase 4/8：记忆层+跨项目知识库
│   └── worktree-layer.md   # Phase 5/9：Worktree多会话并行
├── modules/              # 能力模块层（低耦合：可接入外部优质skill）
│   ├── _index.md           # 模块注册机制
│   ├── search/             # 联网搜索模块
│   │   ├── _module.md      # 接口规范+特化加成机制
│   │   ├── providers/      # 搜索提供者（可放入第三方skill）
│   │   └── site-profiles/  # 网站定向配置
│   ├── file-ops/           # 文件操作模块
│   │   ├── _module.md      # 接口规范+特化加成机制
│   │   └── providers/      # 文件处理提供者（PDF/Excel/Word/图片）
│   ├── browser/            # 浏览器操作模块
│   │   ├── _module.md      # 接口规范+特化加成机制
│   │   └── providers/      # 浏览器自动化提供者（E2E/爬虫/表单）
│   ├── github/             # GitHub操作模块
│   │   ├── _module.md      # 接口规范+特化加成机制
│   │   └── providers/      # GitHub工作流提供者（CI/CD/审查/安全）
│   └── lark/               # 飞书操作模块
│       ├── _module.md      # 接口规范+特化加成机制
│       └── providers/      # 飞书工作流提供者（纪要/日报/同步）
├── infrastructure/       # 基础设施层（低耦合：外部工具连接器）
│   └── connectors.md       # 统一连接器规范（gh-cli/lark-cli/WebSearch）
├── domain-templates/     # 领域框架层（6大类16+子类模板）
│   ├── _index.md
│   ├── game/               # rts/rpg/rpg-turn-based/fps
│   ├── web/                # web-app/landing-page
│   ├── software/           # cli-tool/api-service
│   ├── data/               # data-analysis
│   ├── design/             # design-systems(72+品牌)/frames/craft
│   └── visual/             # content-illustration + 10K+提示词库
└── references/           # 参考清单库（安全/性能/可观测/测试）
```

## 架构设计原则（工程控制论映射）

| 控制论原则 | 应用 |
|---|---|
| 互不影响控制（去耦） | 能力模块独立化，传递函数矩阵对角线化 |
| 协调控制（保留有益耦合） | 核心执行流程保持内聚，不追求完全解耦 |
| 多级协调型结构 | core/=协调控制器 → roles/=执行单元 → modules/=可替换传感器 |
| 分散控制+局部信息 | 模块只依赖局部信息+协调信息（来自L0） |
| 外模型优先 | 先定义模块接口（黑箱），内部实现可替换 |
| 复合系统分析法 | 先验证各模块孤立稳定，再验证全局耦合 |

## 触发方式

在 TRAE 中对话时使用触发词：`使用云舒系统` / `云舒系统` / `use yunshu` / `start yunshu`

## 技术栈

- TRAE Skill 格式（SKILL.md frontmatter）
- PowerShell Hook 脚本（检查点阻断）
- Markdown 协议文档

## License

Private
