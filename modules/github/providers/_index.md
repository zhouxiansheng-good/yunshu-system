# GitHub工作流提供者索引

> 本目录用于放置第三方优质GitHub工作流skill，实现专业场景特化加成。
> 每个提供者是一个独立的GitHub工作流skill，接受统一接口。

---

## 已注册提供者

| 提供者 | 场景 | 路径 | 状态 | 说明 |
|--------|------|------|------|------|
| (空) | — | — | — | 暂无第三方提供者 |

---

## 接入新提供者

1. 将GitHub工作流skill文件放入本目录（如 `auto-review.md`）
2. 在上表注册（填写提供者名称/场景/路径/说明）
3. 确保skill接受 `{operation, action, repo?, params?, body?}` 输入
4. 确保skill返回 `{success, data?, error?}` 输出
5. 在 `_module.md` 的提供者路由表中确认对应场景映射

---

## 接入示例：自动化代码审查skill

1. 获取优质代码审查skill（如基于AI Review的skill）
2. 放入 `providers/auto-review.md`
3. 在本索引注册：
   ```
   | auto-review | 代码审查 | providers/auto-review.md | ✅ | AI驱动的自动化PR审查 |
   ```
4. 在 `_module.md` 路由表中确认 `场景=代码审查 → auto-review`

---

## 推荐接入的提供者方向

| 方向 | 说明 | 参考工具 |
|------|------|---------|
| CI/CD优化 | GitHub Actions工作流优化/模板 | Actions Catalog, act, nektos/act |
| 代码审查 | 自动化PR审查/代码质量检查 | Reviewbot, CodeRabbit, Greptile |
| 安全扫描 | 依赖漏洞/代码安全/密钥泄露扫描 | Dependabot, CodeQL, Trivy |
| 发布管理 | Release自动化/变更日志/版本管理 | semantic-release, release-please |
| 项目管理 | Issue/PR/里程碑/项目板管理 | gh-cli扩展, ZenHub, Projects |
| 分支策略 | 分支保护/PR模板/分支命名规范 | branch-name-lint, husky |
| 文档同步 | 文档自动更新/Wiki同步 | docs-sync, mkdocs-gh-deploy |
| Monorepo | Monorepo管理/变更检测/增量构建 | Turborepo, Nx, Lerna |

---

## 提供者接口规范

每个提供者文件必须包含：

```markdown
# <提供者名称>

## 接口
- input: { operation: string, action: string, repo?: string, params?: object, body?: string }
- output: { success: boolean, data?: object, error?: string }

## 能力
- <列出该提供者的GitHub工作流专长>

## 依赖
- <列出依赖的工具/库/API>

## 使用方法
- <如何调用该提供者>
```
