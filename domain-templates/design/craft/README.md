<!-- yunshu-summary:c434c25b01c858173c8caf8968cc1ec9231ed5cfac3f77c373323eb26c86f74e -->
这是界面工艺资料的目录，帮助按具体问题查阅排版、颜色、动效、表单和交互状态。

- 做长文再看阅读层级，做表单再看验证与可访问性，不必整库加载。
- 资料改编自 Refero 的开源内容，保留了历史英文规范。
- 其中的“通用硬规则”和旧工具要求，须按云舒当前设计入口与项目实际重新判断。
<!-- /yunshu-summary -->
# Craft references

Brand-agnostic craft knowledge. Each file is a small, dense rulebook on one
dimension of professional UI craft (typography, color, motion, …). 按需加载由
`domain-templates/design/_base.md` 的"加载：`craft/<file>.md`"指令驱动——模板
命中哪个工艺维度就加载哪个文件，无需全量读取。

## Why a third axis next to `design-systems/` and `_base.md`

| Axis | Scope | Example |
|---|---|---|
| `_base.md` / `web-ui.md` 等模板 | Artifact shape | landing, dashboard, pricing-page |
| `design-systems/` | Brand visual language (the 9-section `DESIGN.md`) | `linear-app`, `apple`, `notion` |
| `craft/` | **Universal** craft knowledge — true regardless of brand | letter-spacing rules, accent-overuse caps, anti-AI-slop |

`DESIGN.md` tells the agent which colors and fonts a brand uses. `craft/`
tells the agent the universal rules a competent designer applies on top —
e.g. ALL CAPS always needs ≥0.06em tracking, regardless of the brand.

## Files

| File | When to load |
|---|---|
| `typography.md` | Any skill that emits typed content (~all skills) |
| `typography-hierarchy.md` | Any skill that emits typed content where hierarchy must feel authored, not assembled — especially surfaces with a strong entry point, varied levels, or intentional rhythm. Compose with `typography`. |
| `typography-hierarchy-editorial.md` | Skills whose primary artifact is a sustained reading surface: `blog-post`, `docs-page`, `digital-eguide`. Load after `typography` + `typography-hierarchy`. |
| `color.md` | Any skill that emits styled output (~all skills) |
| `anti-ai-slop.md` | Marketing pages, landing pages, decks |
| `state-coverage.md` | Any skill with stateful UI (dashboards, mobile apps, forms, list/table views) |
| `animation-discipline.md` | Any skill that ships motion: mobile apps, multi-screen flows, gamified UI, transitions, microinteractions |
| `accessibility-baseline.md` | Any skill that ships interactive UI: dashboards, forms, mobile flows, anything with focus/labels/keyboard paths |
| `rtl-and-bidi.md` | Any skill that ships localized text or layout: blogs, docs, financial tables, mobile apps, anything that may render Arabic / Hebrew / Persian |
| `form-validation.md` | Any skill whose primary artifact contains an interactive form: lead capture, sign-in, signup, settings, multi-step intake |
| `laws-of-ux.md` | Any skill whose composition decisions hit named cognitive limits: pricing pages (Hick's, Choice Overload, Von Restorff), dashboards (Pareto, Selective Attention, Working Memory), onboarding (Goal-Gradient, Zeigarnik, Peak-End), modals (Fitts's, Tesler's). Sibling axis to the rendering-rule files above — covers what to compose, not how to render. |

**Partial-stateful skills.** A skill that's mostly static but contains an
embedded form, data table, or query surface should opt in. State-coverage
rules apply to the stateful component, not the whole page.

## Attribution

Craft content is adapted from the MIT-licensed
[refero_skill](https://github.com/referodesign/refero_skill) project
(© Refero Design), with edits to reference generic CSS custom properties
(`var(--accent)` etc.) instead of Tailwind-specific hex values.
