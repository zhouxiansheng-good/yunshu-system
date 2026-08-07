# 前端设计通用基础需求模板

**ID**: design-base
**Layer**: L1 领域框架层
**融合来源**: Open Design craft/ 目录（11个设计工艺文件）+ frontend-design 技能
**外部资源**: `craft/`（品牌无关设计工艺知识库）

> **路径基准**：本文件中 `craft/` = `domain-templates/design/craft/`，`design-systems/` = `domain-templates/design/design-systems/`，`frames/` = `domain-templates/design/frames/`

## 核心内容

- 11个需求维度：设计目的/美学/品牌系统/排版/色彩/动效/状态/可访问性/表单/RTL/UX法则
- 反AI平庸美学：禁用Tailwind默认indigo、紫色渐变、emoji图标
- 色彩四层结构：中性色70-90%+强调色5-10%+语义色+效果色
- 5种必需状态：Loading/Empty/Error/Populated/Edge
- 可访问性法律底线：WCAG 2.2 AA（EU EAA 2025-06-28生效）

## 资源结构

- **craft/** — 品牌无关通用设计工艺（排版/色彩/动效/可访问性）
- **design-systems/** — 品牌视觉语言系统（72+品牌DESIGN.md）
- **skills/** — 功能技能和设计模板

工艺规范按需加载，不内嵌。

---

### [FP] 核心本质之问（加载本模板时必答）
> 打断"参考某个好看的设计"的类比推理。从基本事实重新推导：这个设计的本质目的是什么？用户在这个界面上要完成什么核心任务？——先回答此问题，再填维度清单。
> 标准定义 → `core/system.md` 标准触发块定义

## 需求维度清单

### 维度D1：设计目的与受众 [必问]
- [ ] 这个界面解决什么问题？谁在使用它？
- [ ] 是展示型（落地页/官网）还是功能型（Dashboard/SaaS后台）？
- [ ] 用户的技术熟练度？（开发者/普通用户/混合）
- [ ] 核心用户旅程是什么？（2-3个主导操作）
**加载**：`craft/laws-of-ux.md`（Pareto原则：2-3个操作驱动80%价值）

### 维度D2：美学方向与调性 [必问]
- [ ] 选择一个明确的美学极端（不要"现代简约"这种模糊词）：
  - 极简主义 / 极繁主义混沌 / 复古未来主义 / 有机自然 / 奢华精致 / 趣味玩具感 / 编辑杂志风 / 粗野主义 / 装饰艺术几何 / 柔和粉彩 / 工业实用主义
- [ ] 什么是让人过目不忘的一点？（一个大胆的视觉动作）
- [ ] 暗色还是亮色主题？还是两者都要？
**规则**：80%已验证模式+20%独特选择
**加载**：`craft/anti-ai-slop.md`

### 维度D3：品牌设计系统选择 [必问]
- [ ] 是否参考某个现有品牌的设计语言？（如 Apple/Linear/Stripe/Notion 等）
- [ ] 如果是，从 Open Design 的 72+ 品牌设计系统中选择：
  - AI&LLM: claude/cohere/mistral-ai/replicate/x-ai...
  - 开发工具: cursor/vercel/raycast/warp...
  - 生产力SaaS: linear-app/notion/intercom/resend...
  - 金融加密: stripe/coinbase/revolut/wise...
  - 媒体消费: apple/spotify/uber/nvidia...
  - 汽车: tesla/bmw/ferrari/lamborghini...
- [ ] 如果否，是否需要自定义设计系统？（需定义色彩token、字体、间距系统）
**加载**：`design-systems/<brand>/DESIGN.md`（9节标准格式）+ `design-tokens.json` + `tokens.css`

### 维度D4：排版策略 [必问]
- [ ] 显示字体选择？（避免 Inter/Roboto/Arial/system-ui 等"AI默认字体"）
- [ ] 正文字体选择？是否与显示字体配对？
- [ ] 字号比例系统？（1.2或1.25倍率，上限6-8个字号）
- [ ] 权重系统？（推荐三权重：Read 400/Emphasize 550/Announce 600）
**关键规则**：ALL CAPS 必须 letter-spacing ≥ 0.06em；显示文字(≥32px)必须负字间距；正文限50-75字符/行。
**加载**：`craft/typography.md`

### 维度D5：色彩策略 [必问]
- [ ] 调色板四层结构是否规划好？
  - 中性色（70-90%像素）: --bg/--surface/--fg/--muted/--border
  - 强调色（5-10%，仅一个）: --accent
  - 语义色（0-5%）: --success/--warn/--danger
  - 效果色（<1%）: 渐变/光晕
- [ ] 强调色用量控制？（每屏最多2处可见使用）
- [ ] 对比度目标？（正文4.5:1，大文字3:1，UI组件3:1）
- [ ] 是否需要暗色主题？（避免纯黑#000和纯白#fff）
**禁止**：Tailwind默认indigo(#6366f1)作为强调色；紫色渐变hero；12个以上裸hex值在:root外。
**加载**：`craft/color.md`

### 维度D6：动效级别 [选问]
- [ ] 动效预算级别？
  - L0-无动效（纯静态页面）
  - L1-微交互（hover/press/toggle，≤150ms）
  - L2-入场动效（模态/下拉/卡片入场，200-300ms）
  - L3-跨屏转场（容器变形/页面切换，300-500ms）
- [ ] 是否需要遵守 prefers-reduced-motion？
**关键规则**：非导航微交互≤500ms；动画确认状态变化而非执行状态变化；曲线用于透明度/颜色，弹簧用于位置/缩放。
**加载**：`craft/animation-discipline.md`

### 维度D7：状态覆盖 [必问]
- [ ] 5种必需状态是否全部设计？
  - Loading（加载中）: 骨架屏/Spinner + 15s超时回退
  - Empty（空状态）: 标题+说明+主CTA
  - Error（错误）: 原因+恢复操作+保留用户输入
  - Populated（已填充）: 主状态
  - Edge（边界）: 极端数据量/超长字符串/缺失字段
- [ ] 表单是否有额外3种状态？（Untouched/Dirty/Submitted-pending）
**加载**：`craft/state-coverage.md`

### 维度D8：可访问性级别 [必问]
- [ ] 目标合规级别？
  - WCAG 2.1 AA（EU EAA法律底线，2025-06-28生效）
  - WCAG 2.2 AA（推荐工作目标，覆盖2.1+9个新SC）
  - WCAG 2.2 AAA（最高承诺）
- [ ] 触摸目标尺寸？（AA: 24×24 CSS px；AAA: 44×44 CSS px）
- [ ] 焦点可见性？（禁止 outline:none 无替代；使用 :focus-visible）
- [ ] 表单标签？（禁止 placeholder 作为唯一标签）
- [ ] 键盘可达性？（所有交互元素Tab可达；禁止 tabindex>0）
**法律风险**：EU EAA 2025-06-28生效，US ADA Title II 2027-04-26生效。
**加载**：`craft/accessibility-baseline.md`

### 维度D9：表单需求 [选问]
- [ ] 是否包含交互式表单？（登录/注册/结账/设置/多步收集）
- [ ] 验证时机策略？（首次blur后验证；无效后切换input事件重验）
- [ ] 错误消息策略？（自适应错误：4-7条具体消息/复杂字段）
- [ ] 是否需要错误摘要？（长表单：顶部锚点列表+提交时聚焦）
**关键规则**：用 :user-invalid 而非 :invalid；Server Action返回{errors}而非throw；禁止email-confirm字段（WCAG 3.3.7）。
**加载**：`craft/form-validation.md`

### 维度D10：RTL/多语言 [选问]
- [ ] 是否需要支持阿拉伯语/希伯来语/波斯语/乌尔都语？
- [ ] 是否使用CSS逻辑属性？（margin-inline-start 而非 margin-left）
- [ ] 镜像规则是否明确？（方向箭头必须镜像；时钟/媒体控件不可镜像）
**关键规则**：禁止对阿拉伯语应用letter-spacing；阿拉伯语正文行高1.5-1.75。
**加载**：`craft/rtl-and-bidi.md`

### 维度D11：UX认知法则 [选问]
- [ ] 是否涉及定价页？（Hick法则：3-5个选项；选择过载：3-4档+1推荐）
- [ ] 是否涉及Dashboard？（Pareto：2-3个核心操作；选择性注意：1个最强对比/屏）
- [ ] 是否涉及多步流程？（目标梯度：真实进度指示；Zeigarnik：未完成张力）
- [ ] 是否涉及模态？（Fitts法则：触摸目标；Tesler：复杂度守恒）
**加载**：`craft/laws-of-ux.md`

---

## 常见遗漏（容易忘但重要的）

- **空状态设计**：不是空白，是onboarding时刻（插图+标题+价值句+CTA）
- **错误状态三问**：发生了什么→为什么→用户能做什么
- **加载状态阈值**：0-300ms无指示；300ms-2s微妙Spinner；2-10s骨架屏；10-60s进度条+取消；60s+停止+错误
- **重试纪律**：立即重试→2s/4s/8s退避→3次失败后"联系支持"+错误ID
- **ALL CAPS字间距**：≥0.06em（最常被忽略的排版规则）
- **强调色用量**：每屏最多2处可见使用（最常被违反的色彩规则）
- **暗色主题**：用#0f0f0f不用#000；用#f0f0f0不用#fff
- **语义色命名**：按用途命名(--success)不按色相命名(--green-500)
- **prefers-reduced-motion**：所有transform动画必须遵守
- **ARIA纪律**：原生HTML优先→原生元素自定义样式→APG模式→最近APG+偏差；禁止发明ARIA

---

## DoD维度（验收时必须覆盖）

### [AR] 对抗式验收（交付前必执行）
> 验收不只是逐条勾选。站在对立面：极端内容（超长字符串/0数据/负值/RTL混合）会撑爆哪个布局？色盲/键盘用户/屏幕阅读器会在哪一步卡死？至少找出1个可攻破点并修复后才算通过。
> 标准定义 → `core/system.md` 标准触发块定义

### 反AI平庸美学检查（来自 anti-ai-slop.md）
- [ ] 未使用Tailwind默认indigo(#6366f1/#4f46e5/#4338ca/#3730a3/#8b5cf6/#7c3aed/#a855f7)作为强调色
- [ ] 未使用紫色→蓝色/蓝色→青色/靛蓝→粉色的双停渐变hero
- [ ] 未使用emoji(✨🚀🎯⚡🔥💡)作为功能图标（使用1.6-1.8px描程单线SVG）
- [ ] 未使用Inter/Roboto/system-ui作为标题字体（当设计系统指定serif时）
- [ ] 未使用圆角卡片+彩色左边框强调（"AI Dashboard tile"形状）
- [ ] 未使用虚构指标（"10× faster"/"99.9% uptime"）
- [ ] 未使用填充文案（lorem ipsum/feature one/two/three）
- [ ] 有至少一个"灵魂"细节：大胆视觉动作/独特微文案/记忆微交互/产品特定细节

### 排版检查（来自 typography.md）
- [ ] ALL CAPS文本 letter-spacing ≥ 0.06em
- [ ] 显示文字(≥32px)有负字间距(-0.01em到-0.03em)
- [ ] 折叠以上不超过3个字号
- [ ] 正文行宽限制在50-75字符（max-width: 65ch）
- [ ] 最多2个字族/最多3个权重

### 色彩检查（来自 color.md）
- [ ] 强调色每屏≤2处可见使用
- [ ] 正文对比度≥4.5:1
- [ ] 大文字/UI组件对比度≥3:1
- [ ] :root外裸hex值≤12个
- [ ] 语义色按用途命名

### 状态覆盖检查（来自 state-coverage.md）
- [ ] 每个数据表面有全部5种状态（Loading/Empty/Error/Populated/Edge）
- [ ] 空状态有标题+说明+CTA（不是空白或"No data"）
- [ ] 错误状态有原因+恢复操作+保留用户输入
- [ ] Spinner有超时机制（60s+停止+错误）

### 可访问性检查（来自 accessibility-baseline.md）
- [ ] 触摸目标≥24×24 CSS px（AA）
- [ ] 焦点指示器可见且对比度≥3:1
- [ ] 所有表单输入有<label>关联
- [ ] 所有交互元素Tab可达
- [ ] 页面有<header><nav><main><aside><footer>语义地标
- [ ] <html lang="...">已设置

---

## 外部资源引用

### craft/ 设计工艺文件（按需加载）
| 文件 | 何时加载 | 路径 |
|------|---------|------|
| `anti-ai-slop.md` | 所有前端设计任务 | `craft/anti-ai-slop.md` |
| `typography.md` | 所有含文字的设计 | `craft/typography.md` |
| `typography-hierarchy.md` | 需要层级节奏的设计 | `craft/typography-hierarchy.md` |
| `typography-hierarchy-editorial.md` | 长篇阅读面（博客/文档/电子指南） | `craft/typography-hierarchy-editorial.md` |
| `color.md` | 所有含样式的设计 | `craft/color.md` |
| `animation-discipline.md` | 含动效的设计 | `craft/animation-discipline.md` |
| `accessibility-baseline.md` | 含交互UI的设计 | `craft/accessibility-baseline.md` |
| `state-coverage.md` | 含状态UI的设计 | `craft/state-coverage.md` |
| `form-validation.md` | 含表单的设计 | `craft/form-validation.md` |
| `laws-of-ux.md` | 涉及认知法则的布局 | `craft/laws-of-ux.md` |
| `rtl-and-bidi.md` | 需要RTL支持 | `craft/rtl-and-bidi.md` |

### design-systems/ 品牌设计系统（按选择加载）
- 路径：`design-systems/<brand>/DESIGN.md`
- 每个品牌包含：DESIGN.md（9节规范）+ tokens.css + components.html + design-tokens.json
- 完整品牌列表见：`design-systems/README.md`
