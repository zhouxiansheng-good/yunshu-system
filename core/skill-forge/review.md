# 验收发布协议

**ID**: yunshu-sf-review  
**触发关键词**: 云舒验收 / 云舒评测 / 云舒发布 / 云舒版本

---

## 入参

| 参数 | 类型 | 必填 | 取值 |
|------|------|------|------|
| skill_root_path | string | 是 | 云舒系统根目录路径 |
| review_scope | enum | 是 | structure / routing / expression / layer_compliance / hook_compliance / maintainability |

## 出参

| 参数 | 类型 | 说明 |
|------|------|------|
| review_report | object | [AR]验收报告，逐项审查结果 |
| delivery_summary | object | 交付摘要 |
| version_tag | string | 版本标记 |

---

## 执行步骤

1. 读取 skill_root_path、review_scope
2. [CP] 确认验收范围
3. 校验前置：构建/维护/修复已完成，未满足则提示先完成对应流程
4. 按 review_scope 取对应审查维度，启动[AR]对抗式审查
5. [AR] 审查规则：多Agent并发，攻击者视角，入口到崩溃，偏向证伪不偏批准
6. 按[AR]审查规则逐项判定
7. 生成 review_report
8. [CP] 检查：所有审查维度是否通过？
9. 按交付摘要模板填充 delivery_summary
10. 更新 version_tag
11. [CP] 最终检查 + 输出

---

## [AR]对抗式审查维度

### 结构完整性（structure）
- [ ] SKILL.md 存在且精简（入口+路由+协议概要）
- [ ] 五层架构目录完整（core/roles/loop/modules/infrastructure）
- [ ] core/ 下每个文件职责清晰，无重叠
- [ ] modules/ 下每个模块含 _module.md（7必填字段）
- [ ] domain-templates/_index.md 可路由
- [ ] references/_index.md 可路由

### 路由正确性（routing）
- [ ] 触发词能正确激活对应流程
- [ ] SKILL.md路由表能正确路由到core/对应文件
- [ ] modules/_index.md 能正确路由到对应模块
- [ ] skill-forge路由表能正确路由到build/maintain/recover/review
- [ ] 无遗漏分支
- [ ] 路由优先级正确（recover > maintain > build > review）

### 表达质量（expression）
- [ ] 无花哨修辞
- [ ] 无重复解释
- [ ] 规则可直接指导动作
- [ ] 有明确的输入/输出签名
- [ ] [CP]/[FP]/[AR]/[INV]/[2nd] 标记使用规范

### 五层架构合规性（layer_compliance）
- [ ] core/ 无操作步骤（属于roles/modules）
- [ ] roles/ 无系统级规则（属于core/）
- [ ] loop/ 可独立加载，不影响核心功能
- [ ] modules/ 无角色定义（属于roles/）
- [ ] infrastructure/ 无业务逻辑（属于modules/）
- [ ] 无跨层引用（工程控制论：分散控制+局部信息）

### Hook一致性（hook_compliance）
- [ ] hooks.json 注册的脚本都存在
- [ ] Hook脚本路径与实际目录一致
- [ ] hard-gate-validator 受保护文件列表覆盖所有核心文件
- [ ] install-yunshu.ps1 生成的配置与实际一致
- [ ] session-start.ps1 输出与实际目录结构一致
- [ ] prompt-analyzer.ps1 判断逻辑与SKILL.md分级激活一致

### 可维护性（maintainability）
- [ ] skill-forge 有 build/maintain/recover/review 四个落点
- [ ] 核心规则主来源唯一
- [ ] 每个模块有 providers/ 扩展点
- [ ] 有 .yunshu/ 状态留底机制
- [ ] 有 [CP] 检查点机制

### skill-forge 自身合规（self_compliance）
- [ ] 用 maintain.md 的巡检清单检查 skill-forge 自身（元维护协议自身必须合规）
- [ ] skill-forge 文件内部引用路径正确（`core/skill-forge/` 前缀一致）
- [ ] _index.md 路由表与4个协议文件实际内容一致
- [ ] principles.md 的五层架构映射与 SKILL.md 目录结构一致
- [ ] 无自指矛盾（如 build.md 的层级规范允许 skill-forge 自身的协议步骤存在）

---

## [AR]审查规则

1. **多Agent并发**：启动子Agent从不同维度并发审查
2. **攻击者视角**：假设当前结构有问题，试图找到崩溃路径
3. **入口到崩溃**：从SKILL.md入口出发，跟踪路由链，找到任何断链或死路
4. **偏向证伪**：不偏批准，任何一条不通过即退回
5. **[INV]逆向预演**：预演失败模式，验证结构是否能承受
6. **[2nd]二阶追问**：追问变更后的连锁后果

### 退回条件（任何一条触发即退回）

1. 任何审查维度不通过
2. 发现占位符标记为完成
3. 发现声称完成但无可验证证据
4. 发现假动画/假流程
5. 路由链有断链
6. Hook脚本路径不一致
7. 跨层引用违反五层架构

---

## 硬门禁检查

验收发布前，检查是否触发以下硬门禁：

| 门禁 | 触发条件 | 规则 |
|------|---------|------|
| PR合并 | 任何PR合并/推主分支 | 🛑 暂停，等待用户确认 |
| 架构决策 | 修改SKILL.md/core/*.md/roles/*.md/loop/*.md/infrastructure/*.md | 🛑 暂停，等待用户确认 |
| 对外发布 | 部署/发版/推送发布 | 🛑 暂停，等待用户确认 |

---

## 完成定义

- [AR] 所有审查维度通过
- 路由能把任务送到正确层级
- skill-forge 四个落点（build/maintain/recover/review）各至少一个正式文件
- 五层架构无越界
- Hook脚本路径全部一致
- 无 Layer B 残留（schemas/examples/regression/checklists/runtime/tools/scripts）
- 最终有交付摘要
- 版本号已更新

---

## 交付摘要模板

```md
# 云舒系统交付摘要
- 系统名称：云舒系统（yunshu-system）
- 版本：
- 变更类型：构建 / 维护 / 修复 / 扩展
- 交付物：
- [AR]审查结果：
- Hook一致性：
- 五层架构合规：
- 硬门禁状态：
- 已知限制：
- 后续建议：
```

---

## 核心规则

1. 先[AR]验收后完成，没有验证证据不算完成
2. 每条规则必须能被验证（[CP]/Hook/[AR]之一）
3. 发布时必须有交付物清单和[AR]验证证据
4. 发布时标记版本号
5. 硬门禁触发时必须暂停等待用户确认
6. [AR]偏向证伪，不偏批准
