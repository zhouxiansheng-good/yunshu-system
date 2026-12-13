<!-- yunshu-summary:b53a17c8cdbb6bc17e10de6307eca41343038fb00b951276d2bb54b2bd1691ce -->
按需定位一个品牌或一类视觉提示词。核心可独立使用，资料缺失时沿现有设计规范和实际浏览器验收。
<!-- /yunshu-summary -->
# 可选视觉资料

在技能根运行以下命令。品牌参数使用资料目录名，例如 `linear-app`、`apple` 或 `notion`。

```text
python -X utf8 scripts/yunshu.py assets brand linear-app
python -X utf8 scripts/yunshu.py assets visual manifest
python -X utf8 scripts/yunshu.py assets visual app-web-design
```

本机已有资料时，命令返回所选资料的绝对路径。界面设计可先查选中品牌的样式变量，需要时再读设计说明。视觉任务从分类清单选一类，只打开对应文件，按关键词查候选。将历史素材用于当前项目之前，核对来源、许可和适用性。

外置资料根包含 `design-systems/` 和 `visual-references/`。可在同一台机器的 `~/.yunshu/config.json` 增加 `assets_dir`，值为外置资料的绝对路径，保留已有的 `library` 及其他字段。也可以在单次命令后传 `--assets-dir`。一次性参数优先，未配置外置路径时兼容旧版技能内的目录。

返回 `not_configured` 表示本机无可选资料，返回 `missing` 表示所选资料不在配置位置。普通设计工作可继续使用[界面设计规范](../domain-templates/design/web-ui.md)、现有项目素材和实际浏览器验收。图像任务可沿[图像工作流](../domain-templates/visual/_base.md)自行编写提示词。移动资料库后，将配置指向新绝对路径即可。

本机迁移先核对外置副本和原件。需恢复旧版时，恢复原技能文件、原内置资料目录及原配置。经验库沿用现有位置。
