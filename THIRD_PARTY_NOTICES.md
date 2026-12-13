<!-- yunshu-summary:76bc6777a519d24153b02bb5fad4efccb5b120a13e7e7cac9f58fedc379c72ef -->
记录云舒借鉴过的项目、出处、版本与许可，以及实际采用和没有采用的部分。

包含测量优化、复用顺序、证据、语义记忆和控制论等来源。引用不等于装了上游系统；原作者收益也不能直接当作云舒收益。许可原文须保留。
<!-- /yunshu-summary -->
# Third-party notices

The on-demand measured-optimization workflow is informed by Anthropic's
2026-09-23 engineering post and huashu-flash:
https://claude.dev/blog/how-we-made-claude-ai-faster/
https://github.com/alchaincyf/huashu-flash
Reviewed huashu-flash commit: 94a06d0e954836226ca54b0d67a2f4c41f4ea1d3.
Yunshu adapts measurement, paired comparisons and regression protection to its
existing task state. Upstream scripts, role prompts, deployment requirements
and indefinite optimization loops are not installed. Results reported by those
authors do not establish Yunshu's speedup. The local retrieval change and tests
are new implementations.

MIT License

Copyright (c) 2026 花叔 Huashu

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

The reuse-first decision order in workflows/execute.md is informed by Ponytail:
https://github.com/DietrichGebert/ponytail
Reviewed commit: e3ba2aa6f1e6f0bc4d69eb09c9f0d0a93af56156.
No upstream installers, hooks, persistence modes or bundled skill bodies are installed.

MIT License

Copyright (c) 2026 DietrichGebert

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

The conditional claims, targeted dual-reading, visual evidence and independent
review workflows are informed by seanswarm:
https://github.com/ccai40359-wq/seanswarm
Reviewed commit: 25f584e14c7757eac94feac8b3e03dab2d8954f0 (v0.1.0).
Yunshu's evidence implementation is new. Upstream hooks, role rosters and
installers are not installed. Its concepts are adapted to Yunshu's task state.

MIT License

Copyright (c) 2026 seanswarm contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

The task evaluation and failure replay workflow was informed by these reviewed
sources (concepts only; no upstream implementation is bundled):

- Anthropic, Demystifying evals for AI agents (2026-01-09):
  https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents
- Anthropic, infrastructure noise (2026-02-05):
  https://www.anthropic.com/engineering/infrastructure-noise
- darwin-skill, commit 8a8b66258e3c45d6ae4aea39719468c6428fcb0a:
  https://github.com/alchaincyf/darwin-skill
- SkillOpt, commit 343db229dbd5ddaf9df6b1d5540d8bcdb2604d5c:
  https://github.com/microsoft/SkillOpt

Yunshu uses its existing task state and experience store. It does not install
upstream backends, invoke a model, upload derived data, or schedule optimization.

The optional Hindsight HTTP integration was checked against:
https://github.com/vectorize-io/hindsight
Reviewed release: v0.10.1, commit f8950b0c07d9e34c76493dba802bb309f0ce60fd.
The Hindsight repository's root LICENSE is MIT. Its OpenAPI metadata says Apache
2.0; that inconsistency is recorded in the Yunshu research receipt. Yunshu does
not bundle Hindsight, its models, or its service; the optional compose template
references the upstream digest and remains disabled by default.

MIT License

Copyright (c) 2025 Vectorize AI, Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is furnished
to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


## Engineering Cybernetics — design reference (3.1, extended 3.4.0)

3.4.0 复核了原书目录与正文（21 章，目录位于 OCR 第 622–1368 行，正文自 1373 行起），
在已引用的 §1.1–1.7、§4.10、§20.1、§21.1–21.4 之外，增补以下仍然成立的原则，并明确不采用的部分：

| 章节 | 采用的原则 | 落实位置 |
| --- | --- | --- |
| §20.1 | 信号到消息的单值对应 | 命名契约：一个名字只指一件事，`scripts/naming.py` 为唯一来源 |
| §4.10 | 测量充分性：方法不匹配时换方法，而非重复采样 | 审查协议：证据不足时改变测量手段，不靠重复取样充数 |
| §11.2 | 时滞：历史进入当前动力学 | 审查协议：证据时效与旧结论复验要求 |
| §19.1–19.5 | 冗余有规模门槛；同源材料不算独立 | 审查协议：独立来源须换工具、换读者；一份强证据优于两份同源弱证据 |
| §21.5–21.8 | 局部最优不等于全局稳定；指标不可加权 | 项目培育协议：指标逐条判断不折算总分；审查加"条件通过" |
| §20.2 / §20.7 | 信息量不等于字节量；冗余分可压缩与保护性 | 上下文协议：按是否改变决定取舍，保护性重复不压缩 |
| §4.11 | 能控性：动作触及不到的分量先排除 | 项目培育协议：动工前先判断现有手段是否够得着 |

**明确不采用**：§18.1–18.4 的自行镇定依赖"尝试成本极低、时间近无穷"，跨会话任务不满足，不据此加入随机探索；§12 分布参数、§13 摄动制导、§17 逻辑自动机（其中 §17.11 为 1980 年代人工智能综述）判定为无可直接采用的机制。数值层（传递函数、秩条件、指数可靠性模型）只作定性类比，不搬运公式。

本包不包含原书、扫描或大段转录；引文为设计依据，不构成对原书结论的复算。

### 原记录（3.1）

钱学森、宋健，《工程控制论》修订版，用户提供的合订扫描与OCR。扫描含多个卷册；下册扉页为科学出版社1983年，不据此推断整份合订本出版年。本包不包含原书、扫描或大段转录。

选读并核对§1.1–1.7（条件、状态、任务特定质量指标）、§4.10（测量充分性）、§20.1（信号到消息的单值对应）、§21.1–21.4（分层、信息抽取与现场状态）；独立读者另查反馈、时滞、滤波、自适应、冗余及多指标的相关限制。不是全文精读或数学复算。

落实为稳定知识角色、定位与验证分离、保留漂移诊断、单次读取复用、按当前任务选择有限支持，以及明确测量单位/范围/环境/失效条件。具体CLI和JSON契约由本项目设计并以软件行为验证；这些工程类比不是Agent稳定性、收敛或最优性定理。不采用物理PID/Kalman参数、统一健康分、默认全局自适应、固定轮询或额外控制台账。原书历史社会表述不作为当代事实。

## 历史：已移除的单页节点界面

本地执行图参考了节点操作、数据契约与草稿状态分离的设计思路；没有复制第三方源码，也不引入这些框架作为运行依赖。

- n8n，Working with nodes：https://docs.n8n.io/build/understand-workflows/workflow-components/work-with-nodes
- React Flow，Computing Flows：https://reactflow.dev/learn/advanced-use/computing-flows

当前节点读取命令以云舒原有快照为准，不依赖该界面。

## Anatomy：按需交互解释

来源：https://github.com/wheresryan22/anatomy ，核对提交 e9488296a44211c42701ff71705b7901470ec78f；MIT，安装目录保留上游 LICENSE。

通过现有外部路由选用独立安装的技能，未将整套图库或样例复制进云舒本体。采用机制映射、同一模型驱动画面与读数、可操作解释和实际看图验证；按需要使用 SVG/WebGL/3D。不采用固定零件数量、满屏细节或大型制作时长，不自动发布、改宿主权限或额外联网。

已阅读入口、核心投影/审计与代表模型，重建并运行最小仪表示例；不等于全仓审计、物理模型认证或任意生成页已验收。交付页保留复制代码的 MIT 声明，范围与失败路径见 references/context-economy.md。

## Refero Design

`domain-templates/design/craft/` 中的部分界面设计资料改编自 [refero_skill](https://github.com/referodesign/refero_skill)。这部分上游材料沿用 [MIT 许可](https://github.com/referodesign/refero_skill/blob/master/LICENSE)，允许依照该许可使用和再分发。

MIT License

Copyright (c) 2026 Refero

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
