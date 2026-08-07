# 领域需求模板库 — 索引与路由

**ID**: domain-templates-index
**Layer**: L1 领域框架层
**触发**: explorer.md 能力7 触发时读取本文件

> **路径基准**：本文件中所有模板路径（如 `game/rts.md`）相对于 `domain-templates/` 目录解析。完整路径 = `domain-templates/` + 路径

### 双元准则声明（加载任何领域模板时强制携带）
> **[FP]第一性原理**：加载任何_base/子类模板时，先回答该模板的"[FP] 核心本质之问"，打断类比推理，从基本事实重新推导需求。→ 标准定义见 `core/system.md`
> **[AR]对抗式审查**：验收时执行该模板的"[AR] 对抗式验收"，站在对立面找可攻破点，偏向证伪不偏批准。→ 标准定义见 `core/system.md`

## 核心内容

- 关键词→领域映射路由表（6大类、16+子类模板）
- 加载规则：子类优先，分层继承（_base + 子类合并）
- 触发流程：AI识别后推荐+用户确认
- 无匹配时支持动态生成（基于_base框架+领域特征词）
- 动态生成有质量门禁（可检查维度+优先级标注+常见遗漏+DoD）

## 领域识别路由表

### 关键词→领域映射

| 大类 | 子类 | 触发关键词 | 模板路径 |
|------|------|-----------|---------|
| game | rts | 红警、星际、帝国时代、RTS、即时战略、warcraft、command&conquer、starcraft、age of empires | `game/rts.md` |
| game | rpg | RPG、角色扮演、仙侠、魔兽世界、原神、final fantasy、elder scrolls、diablo | `game/rpg.md` |
| game | rpg-turn-based | 阴阳师、回合制、turn-based、onmyoji、二次元手游、式神、FGO、命运冠位指定、梦幻西游、复刻、1:1还原、高保真 | `game/rpg-turn-based.md` |
| game | fps | FPS、射击、CS、使命召唤、call of duty、counter-strike、valorant、apex、battlefield | `game/fps.md` |
| game | (通用) | 游戏、game、小游戏 | `game/_base.md` |
| web | web-app | Web应用、网站、后台管理、dashboard、SaaS、管理后台、CRM、ERP | `web/web-app.md` |
| web | landing-page | 落地页、官网、宣传页、landing page、营销页、产品展示页 | `web/landing-page.md` |
| web | (通用) | 网页、前端、H5、页面 | `web/_base.md` |
| software | cli-tool | CLI、命令行、脚本工具、terminal、shell tool、命令行工具 | `software/cli-tool.md` |
| software | api-service | API、后端服务、微服务、REST、GraphQL、接口服务、backend | `software/api-service.md` |
| software | (通用) | 程序、软件、APP、应用、系统、工具 | `software/_base.md` |
| data | data-analysis | 数据分析、报表、可视化、BI、dashboard、数据看板、统计 | `data/data-analysis.md` |
| data | (通用) | 数据、data、数据处理 | `data/_base.md` |
| design | web-ui | 前端设计、UI设计、网页设计、界面设计、landing page设计、dashboard设计、web design、UI/UX、前端美化、设计系统、design system、品牌设计语言、排版设计、配色方案 | `design/web-ui.md` |
| design | (通用) | 设计、design、美化、视觉、UI、界面、排版、色彩、动效、可访问性、a11y、响应式 | `design/_base.md` |
| visual | content-illustration | 配图、文章配图、内容配图、插图、illustration for、image for my article、video cover、podcast cover、为文章/视频/播客配图 | `visual/content-illustration.md` |
| visual | (通用) | 图片生成、AI绘图、提示词、prompt、生图、画图、AI image、生成图片、nano banana、midjourney、dall-e、flux、stable diffusion、seedream、头像生成、海报生成、产品图 | `visual/_base.md` |

### 识别优先级

1. **子类优先**：先匹配子类关键词，匹配到则加载子类+_base
2. **大类fallback**：子类未匹配但大类匹配→只加载_base
3. **通用fallback**：无匹配→向用户推荐最接近的领域或走通用澄清流程

### 歧义处理

- 多领域同分时，向用户列出候选："检测到可能属于[RTS游戏/Web应用/CLI工具]，请确认"
- 业务类型 > 交付形式（如"电商网站"→web/web-app，不是software）
- **design vs web**："写代码实现网页"→web/web-app；"设计网页的视觉方案/UI规范"→design/web-ui
- **design vs visual**："代码实现的前端界面"→design；"AI生成图片"→visual
- **visual vs web**："生成图片"→visual；"做网页"→web

---

## 触发流程（决策2：AI识别后推荐+用户确认）

```
用户输入任务描述
│
├─ 1. AI扫描关键词，匹配路由表
│
├─ 2a. 匹配到子类
│   ├─ 向用户推荐："检测到<子类>任务，将加载<大类>需求模板（含<子类>扩展维度）进行需求澄清，确认？"
│   ├─ 用户确认 → 加载 _base.md + 子类.md，合并维度清单
│   └─ 用户否认 → 列出其他候选 或 走通用澄清
│
├─ 2b. 只匹配到大类
│   ├─ 向用户推荐："检测到<大类>任务，加载<大类>通用模板？或选择子类：[候选列表]"
│   └─ 用户选择 → 加载对应模板
│
└─ 2c. 无匹配
    ├─ 向用户说明："未找到匹配的领域模板"
    ├─ 触发动态生成（见下方）
    └─ 或走通用澄清流程（explorer.md能力2）
```

---

## 加载规则（分层继承，决策1：C）

```
加载子类模板时：
  1. 先加载 大类/_base.md → 获得基础维度
  2. 再加载 大类/子类.md → 获得扩展维度
  3. 合并：基础维度 + 扩展维度 = 完整需求清单
  4. 子类中标注"覆盖_base"的维度，以子类为准
```

---

## 动态生成机制（决策4：C混合）

当无匹配模板时：

```
1. AI向用户说明："未找到<XX>领域的专用模板，我将基于通用框架动态生成需求清单"
2. AI选择最接近的_base.md作为框架（如无→用explorer.md能力2的通用5题）
3. AI根据任务描述生成领域特有维度（8-12个）
4. 向用户展示生成的维度清单，请求确认/修改
5. 用户确认后：
   ├─ 存档到 domain-templates/<新大类>/<新子类>.md
   ├─ 更新本_index.md路由表（添加新关键词→新模板路径）
   └─ 下次同类任务可直接复用
```

### 动态生成质量门禁

- 生成的维度必须可检查（不能是"优化体验"这种模糊词）
- 每个维度必须标注优先级：[必问]/[选问]/[可跳过]
- 必须包含"[FP] 核心本质之问"section
- 必须包含"常见遗漏"section（至少5条）
- 必须包含"DoD维度"section，且DoD内必须含"[AR] 对抗式验收"section
- 用户确认前不存档

### 动态生成决策逻辑

```
步骤1：分析任务特征
├─ 提取任务关键词
├─ 判断任务类型（开发/分析/设计/写作）
├─ 判断交付形式（代码/文档/数据/设计稿）
└─ 判断目标平台（浏览器/桌面/移动/服务器）

步骤2：匹配最接近的_base
├─ 开发+代码+浏览器 → web/_base.md
├─ 开发+代码+服务器 → software/_base.md
├─ 开发+代码+交互式 → software/_base.md
├─ 分析+数据 → data/_base.md
├─ 开发+游戏 → game/_base.md
└─ 无法判断 → explorer.md 能力2 的通用5题

步骤3：基于_base框架生成领域特有维度
├─ 分析任务描述中的领域特征词
├─ 搜索该领域的标准需求维度（WebSearch）
├─ 生成8-12个领域特有维度
├─ 每个维度附3-5个checkbox项
└─ 标注优先级

步骤4：用户确认
├─ 向用户展示生成的维度清单
├─ 请求确认/修改/补充
└─ 确认后存档

步骤5：存档
├─ 创建 domain-templates/<新大类>/ 目录（如不存在）
├─ 写入 <新子类>.md
├─ 如果是新大类，创建 _base.md
├─ 更新本_index.md路由表
└─ 下次同类任务可直接复用
```

### 动态生成示例

输入："帮我做一个智能家居控制App"

```
步骤1分析：开发+代码+移动端+IoT控制
步骤2匹配：software/_base.md
步骤3生成IoT特有维度：
  - 设备发现与连接（WiFi/蓝牙/Zigbee/MQTT）
  - 设备控制协议（开关/调节/状态查询）
  - 场景模式（回家/离家/睡眠/观影）
  - 自动化规则（条件触发/时间触发）
  - 语音控制集成
  - 多用户与家庭共享
  - 设备分组与房间管理
  - 通知与告警
步骤4：向用户展示，请求确认
步骤5：存档为 domain-templates/iot/smart-home.md；更新_index.md路由表
```

---

## 模板文件标准结构

每个模板文件（_base.md和子类.md）必须包含：

```markdown
# <领域>需求模板

**ID**: <domain>-<subclass>

---

## 继承关系（子类才写）
继承 `<大类>/_base.md`，本文件只定义<子类>特有的扩展维度。

---

### [FP] 核心本质之问（加载本模板时必答）
> [领域特定的本质问题] ——先回答此问题，再填维度清单。
> 标准定义 → `core/system.md` 标准触发块定义

## 需求维度清单

### 维度1：<维度名> [优先级]
- [ ] <具体需求项1>
- [ ] <具体需求项2>
- [ ] <具体需求项3>

### 维度2：...

---

## 常见遗漏（容易忘但重要的）
- <遗漏点1>
- <遗漏点2>

---

## DoD维度（验收时必须覆盖）

### [AR] 对抗式验收（交付前必执行）
> [领域特定的对抗视角] ——至少找出1个可攻破点并修复后才算通过。
> 标准定义 → `core/system.md` 标准触发块定义

- [ ] <DoD项1>
- [ ] <DoD项2>
```
