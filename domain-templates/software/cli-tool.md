# CLI工具需求模板

**ID**: software-cli-tool
**Layer**: L2 专业流程层
**继承**: `domain-templates/software/_base.md`（基础6维度见父模板）
**参考来源**: git/npm/docker/kubectl/rust的cargo/go的cobra

### [FP] 核心本质之问（加载本模板时必答）
> 打断"套用常见CLI框架"的类比推理。从基本事实重新推导：这个CLI工具解决什么命令行场景下不可替代的问题？为什么不是GUI？
> 标准定义 → `core/system.md` 标准触发块定义

## 需求维度清单

### 维度C1：命令结构 [必问]
- [ ] 命令格式？（`tool <command> [flags] [args]` / `tool [flags] [args]`）
- [ ] 有子命令吗？（如 `git remote add`）
- [ ] 有命令别名吗？（如 `git co` = `git checkout`）
- [ ] 命令命名规范？（kebab-case/snake_case）
- [ ] 有命令分组吗？（如 `docker image`/`docker container`）

### 维度C2：参数与选项 [必问]
- [ ] 有位置参数吗？（`tool <source> <dest>`）
- [ ] 有flag选项吗？（`--verbose`/`-v`）
- [ ] flag有短格式和长格式吗？（`-v` / `--verbose`）
- [ ] 有默认值吗？
- [ ] 有必填参数吗？
- [ ] 参数有类型校验吗？（string/int/path/enum）
- [ ] 支持环境变量配置吗？

### 维度C3：输出格式 [必问]
- [ ] 默认输出格式？（表格/列表/JSON/纯文本）
- [ ] 支持`--format`选项吗？（json/yaml/table/csv）
- [ ] 有颜色输出吗？（彩色/无色模式`--no-color`）
- [ ] 有进度条吗？（长时间操作）
- [ ] 有verbose模式吗？（`-v`/`-vv`/`-vvv`）
- [ ] 输出到stdout还是stderr？（结果→stdout，日志→stderr）

### 维度C4：退出码 [必问]
- [ ] 退出码规范？（0=成功/1=一般错误/2=参数错误）
- [ ] 有特定错误码吗？（如130=Ctrl+C中断）
- [ ] 退出码有文档吗？

### 维度C5：帮助系统 [必问]
- [ ] 有`--help`/`-h`吗？
- [ ] 有`man page`吗？
- [ ] 有使用示例吗？（`tool --example`）
- [ ] 有交互式引导吗？（首次运行引导配置）
- [ ] 有shell补全吗？（bash/zsh/fish/powershell）
- [ ] 有版本信息吗？（`--version`/`-V`）

### 维度C6：配置与状态 [必问]
- [ ] 有配置文件吗？（`.toolrc`/`~/.config/tool/config.toml`）
- [ ] 配置文件格式？（TOML/YAML/JSON/INI）
- [ ] 有全局配置和项目配置吗？（如git的global和local）
- [ ] 有状态文件吗？（缓存/锁文件/历史记录）
- [ ] 有数据目录吗？（`~/.local/share/tool/`）

---

## 常见遗漏（容易忘但重要的）

- **信号处理**：Ctrl+C/SIGTERM的优雅退出
- **管道支持**：stdin输入/stdout输出，支持`|`管道
- **幂等性**：重复执行相同命令结果一致
- **dry-run模式**：`--dry-run`只显示不执行
- **确认提示**：危险操作需要`-y`跳过确认
- **日志文件**：操作日志写入文件供审计
- **插件系统**：允许第三方扩展命令
- **自动更新**：检查新版本/自动升级
- **多平台**：Windows/macOS/Linux二进制
- **安装方式**：brew/apt/npm/cargo/scoop/winget

---

## DoD维度（验收时必须覆盖）

### [AR] 对抗式验收（交付前必执行）
> 验收不只是逐条勾选。站在对立面：恶意输入会怎样？路径遍历/命令注入/超大stdin/恶意管道——至少找出1个可攻破点并修复后才算通过。
> 标准定义 → `core/system.md` 标准触发块定义

- [ ] 命令结构清晰（主命令+子命令+参数+选项）
- [ ] `--help`输出完整且可读
- [ ] 支持至少2种输出格式（如table+json）
- [ ] 退出码正确（0成功/非0失败）
- [ ] 有版本信息
- [ ] 有配置文件支持
- [ ] 错误信息友好（不是stack trace）
- [ ] 支持管道操作（stdin/stdout）
- [ ] 有使用示例
- [ ] 至少在一种OS上可安装运行
