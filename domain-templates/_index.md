<!-- yunshu-summary:158a07a61aba2670e36c85ded809ca14a009516ccc1359b9b711721fc9f3ed00 -->
按实际要交付的东西，找到需要的模板。

- 软件看软件模板，网页看网页模板，混合任务只补缺少的部分。
- 问题清单由 AI 结合现场检查，不让用户逐题填表，也不要求做完所有功能。
- 设计和图片资料只是候选参考；先核对来源、版本和适用范围，再用于当前项目。
<!-- /yunshu-summary -->
# 领域模板路由

按任务要完成的工作选择模板。读取相关基础模板与最具体的子模板；混合任务只补充缺少的维度，不因关键词重合加载所有领域。

模板中的问题供 AI 检查遗漏，不要求用户逐题回答。先从当前请求、项目文件和已有偏好填入答案；可逆选择采用合理默认，仅缺少会实质改变目标的信息时提问。验收只选本次目标相关项，不自动扩展功能数量、技术栈或配置规模。

| 任务含义 | 基础模板 | 按需扩展 |
|---|---|---|
| 软件、工具、服务或脚本 | [软件](software/_base.md) | [命令行工具](software/cli-tool.md)、[API 服务](software/api-service.md)、[自动化](software/automation.md) |
| 网页或浏览器应用 | [Web](web/_base.md) | [Web 应用](web/web-app.md)、[落地页](web/landing-page.md) |
| 文件处理、接口集成、批处理或自动化 | [软件](software/_base.md) | [命令行工具](software/cli-tool.md)、[工程要点](../references/engineering.md) |
| 数据整理、转换、分析或报表 | [数据](data/_base.md) | [分析](data/data-analysis.md) |
| 资料调研、竞品比较、证据综述 | [研究](research/_base.md) | 需要计算时补数据分析 |
| 报告、文档、演示、可分享交付物 | [文档](documents/_base.md) | 有数据时补数据分析；有配图时补图片 |
| 软件/网站/自动化的功能手册、全量补齐与AI定位 | [手册协议](../workflows/handbook.md) | [手册模板套件](../templates/_index.md)；增量沿用原章节，只读审查不写文件 |
| 界面布局、视觉规范、交互设计 | [设计](design/_base.md) | [Web UI](design/web-ui.md) |
| 生成位图、插画或内容配图 | [图片](visual/_base.md) | [内容配图](visual/content-illustration.md) |
| 游戏与交互原型 | [游戏](game/_base.md) | [RTS](game/rts.md)、[RPG](game/rpg.md)、[回合制 RPG](game/rpg-turn-based.md)、[FPS](game/fps.md) |

涉及代码时先用[工程要点](../references/engineering.md)判断需要哪些验证；只有出现具体问题才进入[详细规范](engineering-standards/_index.md)。沿用项目现有语言、框架、风格与工具；不以本库为理由更换技术栈。

自动化另外检查触发条件、时区、权限、输入范围、重复运行、失败恢复和结果通知；定时任务依赖实际调度工具，模板自身不会后台运行。

未覆盖的领域：按目标、输入、约束、输出、验收推导本次检查项，执行[任务流程](../workflows/execute.md)。未经实际任务验证的临时清单不自动成为永久领域模板。

设计与图片的大型资料库属于候选参考。使用前核对来源、授权、版本、完整性和当前任务适用性；品牌名、样图或收录数量不代表本系统验证过的优秀实例。旧资料中的角色、阶段和强制确认指令不参与本流程。
