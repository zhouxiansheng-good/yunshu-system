# Web UI设计需求模板

**ID**: design-web-ui
**Layer**: L2 专业流程层
**继承**: `domain-templates/design/_base.md`
**融合来源**: Open Design craft/ + design-systems/ + frontend-design 技能

> **路径基准**：本文件中 `craft/` = `domain-templates/design/craft/`，`design-systems/` = `domain-templates/design/design-systems/`，`frames/` = `domain-templates/design/frames/`

## 核心内容

- 6个扩展维度：页面类型/组件库/响应式/交互模式/深度层次/圆角系统
- 反AI模板信号：标准Hero→Features→Pricing→FAQ→CTA需引入非传统章节
- 响应式断点参考Apple设计系统（7个断点）
- 触摸目标：iOS 44×44pt / Material 48×48dp
- 深度系统L0-L3：平面→边框→阴影→暗色阶梯

### [FP] 核心本质之问（加载本模板时必答）
> 打断"参考某个好看的设计"的类比推理。从基本事实重新推导：这个界面的核心任务是什么？用户来这里要完成什么不可替代的操作？
> 标准定义 → `core/system.md` 标准触发块定义

## 需求维度清单

### 维度W1：页面类型与结构 [必问]
- [ ] 页面类型？
  - 落地页/官网（展示型，重氛围）
  - SaaS后台/Dashboard（功能型，重效率）
  - 电商页面（交易型，重转化）
  - 博客/文档（阅读型，重排版）
  - Web应用（交互型，重状态）
- [ ] 页面结构骨架？（Hero→Features→Pricing→FAQ→CTA 是AI模板骨架，需至少一个非传统章节）
**规则**：标准Hero→Features→Pricing→FAQ→CTA序列无变化=AI模板信号。需引入至少一个非传统章节（全幅引言证言墙/对比现状的定价/内嵌迷你产品演示）。
**加载**：`craft/anti-ai-slop.md`

### 维度W2：组件库与技术栈 [必问]
- [ ] 技术框架？（HTML/CSS原生 / React / Vue / Svelte）
- [ ] CSS方案？（Tailwind v4 / CSS Modules / Styled Components / 原生CSS变量）
- [ ] 是否使用Open Design的tokens.css？（品牌设计系统提供的CSS自定义属性）
- [ ] 动效库？（CSS-only / Motion(React) / GSAP / 无）
**规则**：极简设计需克制精确；极繁设计需大量动效代码。

### 维度W3：响应式策略 [必问]
- [ ] 断点系统？（参考Apple设计系统断点）
  - Small Mobile: ≤374px
  - Mobile: 375-640px
  - Tablet: 641-833px
  - Tablet Wide: 834-1023px
  - Desktop: 1024-1240px
  - Desktop Wide: 1241-1440px
  - Large Desktop: 1441px+
- [ ] 移动优先还是桌面优先？
- [ ] 触摸目标在移动端是否≥44×44pt（iOS HIG）/ 48×48dp（Material 3）？
**加载**：`design-systems/apple/DESIGN.md`、`craft/accessibility-baseline.md`

### 维度W4：交互模式 [选问]
- [ ] 核心交互模式？
  - 表单驱动（需加载 form-validation.md）
  - 数据展示（需加载 state-coverage.md）
  - 导航驱动（需加载 laws-of-ux.md 的 Serial Position Effect）
  - 内容阅读（需加载 typography-hierarchy-editorial.md）
- [ ] 是否需要多步流程？（需加载 laws-of-ux.md 的 Goal-Gradient + Zeigarnik）

### 维度W5：深度与层次 [选问]
- [ ] 深度系统？
  - L0: 平面中性表面（无阴影）
  - L1: 细微边框包含
  - L2: 柔和阴影（rgba(0,0,0,0.08-0.22)）
  - L3: 暗色表面阶梯（如Apple的#272729→#2a2a2c）
- [ ] 是否使用玻璃态/毛玻璃效果？（适度使用，不作为主要层次手段）
**加载**：`design-systems/apple/DESIGN.md`（Depth & Elevation节）

### 维度W6：圆角系统 [选问]
- [ ] 圆角分级？（参考Apple设计系统）
  - 5px: 微小工具链接/标签
  - 8-12px: 标准控件和紧凑字段
  - 16-18px: 卡片/模块框架
  - 28-36px: 大型模块和聚光灯容器
  - 56px/100px/980px: 胶囊/大药丸/签名级CTA
  - 50%: 圆形媒体和选择控件
- [ ] 是否按组件类别分配圆角？（而非一刀切圆角）
**加载**：`design-systems/apple/DESIGN.md`

---

## 常见遗漏（容易忘但重要的）

- **加载状态分级**：不是所有加载都用Spinner，按预期时长选择指示器（0-300ms无/300ms-2s微妙Spinner/2-10s骨架屏/10-60s进度条+取消）
- **错误恢复路径**：错误不只是显示，要有重试退避策略（立即→2s→4s→8s→联系支持）
- **暗色主题边框**：暗色表面用半透明白色边框 rgba(255,255,255,0.08) 而非实色暗边框
- **胶囊CTA几何**：Apple签名级CTA使用极端药丸形（56px-980px半径）
- **章节节奏**：交替密度（一个紧凑章节+一个呼吸章节）比均匀间距更有意图感
- **背景纹理**：不要默认纯色背景，添加渐变网格/噪点纹理/几何图案/分层透明度/戏剧性阴影
- **自定义光标**：高冲击时刻可考虑自定义光标增强体验

---

## DoD维度（验收时必须覆盖）

### [AR] 对抗式验收（交付前必执行）
> 验收不只是逐条勾选。站在对立面：极端内容/用户会怎样？超长字符串撑爆布局/键盘用户卡死/屏幕阅读器无语义——至少找出1个可攻破点并修复后才算通过。
> 标准定义 → `core/system.md` 标准触发块定义

### 结构与布局检查
- [ ] 页面结构有至少一个非传统章节（非标准Hero→Features→Pricing→FAQ→CTA序列）
- [ ] 响应式在所有断点正常（不溢出/不变形）
- [ ] 圆角按组件类别分级（非一刀切）
- [ ] 章节密度有交替（非均匀间距）

### 交互完整性检查
- [ ] 所有交互元素在移动端触摸目标≥44×44pt
- [ ] 所有表单验证在blur后触发（非首次按键）
- [ ] 所有数据表面有5种状态（Loading/Empty/Error/Populated/Edge）
- [ ] 所有动画遵守prefers-reduced-motion

### 视觉品质检查
- [ ] 背景有纹理/层次（非纯色）
- [ ] 有至少一个"灵魂"细节（大胆视觉动作/独特微文案/记忆微交互）
- [ ] 字体选择有意图性（非Inter/Roboto/system-ui默认）
- [ ] 强调色每屏≤2处可见使用

---

## 外部资源引用（Web UI特有）

### 品牌设计系统加载
当维度D3选择了品牌后，加载对应DESIGN.md：
```
design-systems/<brand>/DESIGN.md
design-systems/<brand>/tokens.css
design-systems/<brand>/components.html
```

### 设备框架（用于预览）
```
frames/browser-chrome.html
frames/iphone-15-pro.html
frames/ipad-pro.html
frames/macbook.html
frames/android-pixel.html
```
