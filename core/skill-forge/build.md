# 构建扩展协议

**ID**: yunshu-sf-build  
**触发关键词**: 新建云舒模块 / 扩展云舒 / 添加能力 / 重构云舒 / 云舒蓝图

---

## 入参

| 参数 | 类型 | 必填 | 取值 |
|------|------|------|------|
| intent | string | 是 | 用户意图描述 |
| target_layer | enum | 是 | core / roles / loop / modules / infrastructure / domain-templates / references |
| mode | enum | 是 | new / refactor / extend |

## 出参

| 参数 | 类型 | 说明 |
|------|------|------|
| created_files | array | 创建/修改的文件清单 |
| build_report | object | 构建报告（含[CP]通过记录） |
| layer_assignment | object | 目标层级分配 |

---

## 执行步骤

1. 读取 intent、target_layer、mode 三个入参
2. [CP] 确认层级归属：目标属于五层中的哪一层？
3. 收集需求字段（需求卡模板）
4. [FP] 第一性原理验证：这个扩展真的需要吗？从基本事实推导，不套用类比
5. 按蓝图模板填充，落盘到 .yunshu/sf-blueprint.md
6. 按五层架构标准骨架创建目录树与基础文件
7. 按层级内容规范填充
8. [CP] 检查：文件结构是否符合五层架构？
9. 按表达规则裁剪语句
10. 检查是否触发硬门禁（架构变更→🛑暂停等待用户确认）
11. [CP] 最终检查 + 输出 build_report

---

## 五层架构标准骨架

### 新建 core/ 组件
```
core/
  {component-name}.md    # 核心协议文件
```
规范：系统设定/检查点/模板/协议定义。入口在 SKILL.md 的 core/ 目录树中注册。

### 新建 roles/ 组件
```
roles/
  {role-name}.md         # 角色能力手册
```
规范：能力清单 + 沉迷信号 + 能力详述。在 SKILL.md 角色定义中注册。

### 新建 loop/ 扩展
```
loop/
  {extension-name}.md    # Phase扩展规范
```
规范：低耦合，按需加载，不加载不影响核心功能。在 SKILL.md Loop扩展引用中注册。

### 新建 modules/ 模块
```
modules/
  {module-name}/
    _module.md           # 接口规范+特化加成机制（7必填字段）
    providers/           # 提供者目录（可放入第三方skill）
      _index.md          # 提供者注册+推荐方向
    site-profiles/       # 配置文件（可选，按模块类型）
```
规范：三层特化机制（通用层→专业层→配置层）。在 modules/_index.md 和 SKILL.md 模块表中注册。

### 新建 infrastructure/ 连接器
```
infrastructure/
  {connector-name}.md    # 统一连接器规范
```
规范：外部工具连接接口。在 SKILL.md infrastructure/ 中注册。

### 新建 domain-templates/ 模板
```
domain-templates/
  _index.md              # 模板索引（更新）
  {category}/
    _base.md             # 基类模板
    {subcategory}.md     # 子类模板
```
规范：6大类16+子类。在 domain-templates/_index.md 中注册。

### 新建 references/ 参考
```
references/
  {topic}.md             # 参考清单
```
规范：安全/可观测性/性能/测试。在 references/_index.md 中注册。

---

## 层级内容规范

| 层级 | 文件内容 | 禁止内容 |
|------|---------|---------|
| core/ | 协议定义、规则、模板、协议执行步骤（如"读取入参→[CP]确认→收集需求"） | 具体操作步骤（如"用Write工具创建文件""用Grep搜索"——下沉到roles或modules） |
| roles/ | 能力清单、沉迷信号、能力详述 | 系统级规则（属于core/） |
| loop/ | Phase扩展规范、跨会话协议 | 核心执行流程（属于core/） |
| modules/ | 接口规范、特化机制、providers注册 | 角色定义（属于roles/） |
| infrastructure/ | 连接器接口、工具配置 | 业务逻辑（属于modules/） |

> **区分规则**：协议执行步骤（允许在core/）= 描述"做什么决策、按什么顺序检查"；具体操作步骤（禁止在core/）= 描述"用什么工具、执行什么命令"。

---

## 需求卡模板

```md
# 云舒扩展需求卡
- 扩展名称：
- 当前模式：新建 / 扩展 / 重构
- 目标层级：core / roles / loop / modules / infrastructure / domain-templates / references
- 触发词：
- 目标用户：（云舒系统自身/最终用户）
- 目标结果：
- 输入：
- 输出：
- 主来源：（唯一落点文件）
- 保留项：
- 删除项：
- 本轮交付物：
- 完成判据：
- [FP] 推导：从基本事实推导为何需要此扩展
- [2nd] 二阶追问：此扩展可能引发的连锁后果
```

## 蓝图模板

```md
# 云舒扩展蓝图
- 扩展目录：
- 入口文件：
- 目标层级：
- 主来源：
- 核心文件：
- 接口文件：（如为模块，_module.md的字段）
- providers方向：（如为模块，推荐接入的提供者）
- 新建文件：
- 修改文件：（含SKILL.md注册、_index.md注册）
- 删除文件：
- 验收方式：[AR]对抗式审查
- 硬门禁检查：是否触发架构变更门禁？
```

---

## 模块新建完整流程（modules/ 特化）

新建 modules/ 模块时，额外执行：

1. 创建 `_module.md`，包含7必填字段：
   - 模块名称、接口定义（输入/输出）、三层特化机制、提供者路由规则、配置文件规范、依赖声明、版本号
2. 创建 `providers/_index.md`，包含：
   - 提供者注册表、推荐接入方向（≥3个方向）、接口规范
3. 创建 `site-profiles/`（如需要配置文件）
4. 在 `modules/_index.md` 注册新模块
5. 在 SKILL.md 模块表中添加一行
6. [CP] 检查：模块接口是否与其他模块重叠？（工程控制论：互不影响控制）

---

## 路由规则

1. 每个新建组件必须在对应层级的注册点注册（SKILL.md 或 _index.md）
2. 新建模块必须定义统一接口（外模型优先）
3. 新建组件不得跨层引用（工程控制论：分散控制+局部信息）

---

## 脚本门禁

满足以下任一条件才允许新增 Hook 脚本：
- 需要强制阻断某个协议步骤
- 需要自动注入状态或提示
- 需要自动验证结构完整性

仅解释规则、列清单、写模板时，不新增 Hook 脚本。

---

## 核心规则

1. 先定需求卡（含[FP]推导），再动手
2. 五层架构标准骨架：core/ → roles/ → loop/ → modules/ → infrastructure/
3. Hook只做强制阻断，不替代文档
4. 渐进式披露：SKILL.md入口 → core/协议 → modules/执行
5. 架构变更触发硬门禁（🛑暂停等待用户确认）
6. 维护/扩展/自愈是 skill-forge 的改造路径，不是云舒默认执行步骤
