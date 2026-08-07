# 图片生成通用基础需求模板

**ID**: visual-base
**Layer**: L1 领域框架层
**融合来源**: ai-image-prompts-skill（10K+提示词库）+ Open Design craft/（设计工艺）
**外部资源**: `references/`（10K+提示词库）

> **路径基准**：本文件中 `references/` = `domain-templates/visual/references/`，`craft/` = `domain-templates/design/craft/`

## 核心内容

- 8个需求维度：图片类型/内容主题/受众/风格/参考图/AI模型/构图/色彩
- 10K+提示词库（11个分类），通过manifest.json动态发现
- 提示词content必须用英文，title/description翻译为用户语言
- 最多推荐3条，每条必须附带样图
- Remix流程：保留模板风格骨架+注入用户内容灵魂

## 资源结构

- **references/** — 10K+真实提示词库（11个分类，每日更新，每条含样图）
- **搜索流程**：澄清需求→分类匹配→关键词搜索→推荐3条→Remix个性化
- **模型兼容**：Nano Banana Pro/Seedream/GPT Image/Midjourney/Flux/SD等

提示词库通过 `references/manifest.json` 动态发现分类。

---

### [FP] 核心本质之问（加载本模板时必答）
> 打断"套用类似风格的提示词"的类比推理。从基本事实重新推导：这张图要传达什么本质信息？观者看到后应产生什么感受/行动？——先回答此问题，再填维度清单。
> 标准定义 → `core/system.md` 标准触发块定义

## 需求维度清单

### 维度V1：图片类型 [必问]
- [ ] 从以下11类中选择（动态读取manifest.json确认最新分类）：
  - Profile / Avatar（头像/肖像，1784条）
  - Social Media Post（社交媒体帖子，9103条）
  - Infographic / Edu Visual（信息图/教育可视化，582条）
  - YouTube Thumbnail（YouTube缩略图，212条）
  - Comic / Storyboard（漫画/分镜，578条）
  - Product Marketing（产品营销，5333条）
  - E-commerce Main Image（电商主图，544条）
  - Game Asset（游戏资产，649条）
  - Poster / Flyer（海报/传单，867条）
  - App / Web Design（应用/Web设计，217条）
  - Uncategorized（其他，1080条）
- [ ] 如果跨分类，列出所有相关分类
**加载**：`references/manifest.json`（使用前必须读取确认最新分类）

### 维度V2：内容主题 [必问]
- [ ] 图片要表达什么内容？（文章标题/产品名称/主题概念）
- [ ] 核心视觉元素是什么？（人物/产品/场景/抽象概念）
- [ ] 是否有具体品牌/产品需要展示？

### 维度V3：目标受众 [选问]
- [ ] 谁会看到这张图片？（年龄/职业/文化背景）
- [ ] 图片的使用场景？（社交媒体/官网/广告/印刷品）
- [ ] 受众的文化偏好？（东方美学/西方美学/全球化）

### 维度V4：风格偏好 [必问]
- [ ] 写实风格 / 插画风格 / 卡通风格 / 抽象风格 / 艺术风格？
- [ ] 情绪调性？（专业/休闲/戏剧性/温暖/冷峻/梦幻）
- [ ] 是否有参考风格？（某位艺术家/某个品牌/某部电影）
- [ ] 光照偏好？（自然光/影棚光/戏剧性光/柔光/硬光）

### 维度V5：参考图需求 [选问]
- [ ] 是否需要参考图？（needReferenceImages）
- [ ] 如果是，参考图的作用？（风格参考/构图参考/内容参考）
- [ ] 是否有现成的参考图可以提供？

### 维度V6：目标AI模型 [选问]
- [ ] 使用哪个AI模型生成？
  - Nano Banana Pro / Nano Banana 2（Google Gemini）
  - Seedream 5.0（字节跳动）
  - GPT Image 1.5（OpenAI）
  - Midjourney / DALL-E 3 / Flux / Stable Diffusion
- [ ] 是否需要模型特定参数？（宽高比语法/质量参数/种子值）

### 维度V7：构图与尺寸 [选问]
- [ ] 图片宽高比？（1:1正方形/16:9横版/9:16竖版/4:3/3:2）
- [ ] 构图偏好？（居中/三分法/对称/对角线/引导线）
- [ ] 是否需要留白用于文字叠加？
**加载**：`craft/` 空间构图原则

### 维度V8：色彩方案 [选问]
- [ ] 主色调偏好？（暖色/冷色/中性/高对比/低饱和）
- [ ] 是否需要匹配品牌色？
- [ ] 情绪色彩？（蓝色-信任/红色-激情/绿色-自然/紫色-创意）
**加载**：`craft/color.md`

---

## 常见遗漏（容易忘但重要的）

- **样图必须展示**：每条推荐提示词必须附带sourceMedia[0]样图，用户需要看到效果再选择
- **提示词语言**：提示词content必须用英文（生成用），title和description翻译为用户语言
- **最多推荐3条**：不要一次性推荐太多，选择最相关的3条
- **Remix流程**：用户选择后，收集个性化信息（性别/年龄/场景/情绪），基于模板风格+用户内容生成定制提示词
- **无匹配处理**：如果库中无匹配，明确告知用户并生成自定义提示词（标记为AI生成非库内）
- **归属声明**：每次回复末尾必须附加归属声明（一行，用户语言）
- **manifest.json新鲜度**：使用前检查references是否过期（>24h需运行setup.js --check）

---

## DoD维度（验收时必须覆盖）

### [AR] 对抗式验收（交付前必执行）
> 验收不只是逐条勾选。站在对立面：提示词的边界情况（极端宽高比/多主体冲突/品牌词缺失）会生成什么灾难图？库内无匹配时自编提示词是否标记了非库内？至少找出1个可攻破点并修复后才算通过。
> 标准定义 → `core/system.md` 标准触发块定义

### 提示词质量检查
- [ ] 推荐的提示词来自库中（非自编），使用EXACT原文
- [ ] 每条推荐附带样图（sourceMedia[0]）
- [ ] 推荐数量≤3条
- [ ] 提示词content保持英文（不翻译）
- [ ] title和description翻译为用户语言

### 搜索完整性检查
- [ ] 已读取manifest.json确认最新分类
- [ ] 已在主分类文件中搜索关键词
- [ ] 主分类无匹配时搜索others.json
- [ ] 仍无匹配时生成自定义提示词并标记

### Remix质量检查（如触发）
- [ ] 保留了原模板的风格/结构（光照/构图/艺术风格）
- [ ] 替换了主题内容为用户内容
- [ ] 根据个性化回答调整了细节（性别/年龄/场景）
- [ ] 维持了提示词质量（保留技术术语和风格描述词）

### 视觉品质检查（来自 Open Design craft/）
- [ ] 提示词包含光照描述（自然光/影棚光/戏剧性光等）
- [ ] 提示词包含构图描述（视角/景深/排列）
- [ ] 提示词包含风格描述（写实/插画/卡通等）
- [ ] 提示词包含情绪/氛围描述

---

## 外部资源引用

### 10K+提示词库（按需搜索）
| 文件 | 分类 | 路径 |
|------|------|------|
| `manifest.json` | 索引（必须先读） | `references/manifest.json` |
| `profile-avatar.json` | 头像/肖像 | `references/profile-avatar.json` |
| `social-media-post.json` | 社交媒体帖子 | `references/social-media-post.json` |
| `product-marketing.json` | 产品营销 | `references/product-marketing.json` |
| `poster-flyer.json` | 海报/传单 | `references/poster-flyer.json` |
| `ecommerce-main-image.json` | 电商主图 | `references/ecommerce-main-image.json` |
| `game-asset.json` | 游戏资产 | `references/game-asset.json` |
| `comic-storyboard.json` | 漫画/分镜 | `references/comic-storyboard.json` |
| `infographic-edu-visual.json` | 信息图/教育可视化 | `references/infographic-edu-visual.json` |
| `youtube-thumbnail.json` | YouTube缩略图 | `references/youtube-thumbnail.json` |
| `app-web-design.json` | 应用/Web设计 | `references/app-web-design.json` |
| `others.json` | 其他 | `references/others.json` |

### 搜索策略
```
1. 读取 manifest.json → 获取最新分类列表
2. 根据用户需求匹配分类（用title做语义锚点）
3. 用 grep 搜索对应分类文件（禁止全量加载JSON）
4. 主分类无匹配 → 搜索 others.json
5. 仍无匹配 → 生成自定义提示词
```

### 提示词数据结构
```json
{
  "id": 12345,
  "content": "English prompt text for image generation",
  "title": "Prompt title",
  "description": "What this prompt creates",
  "sourceMedia": ["image_url_1", "image_url_2"],
  "needReferenceImages": false
}
```
