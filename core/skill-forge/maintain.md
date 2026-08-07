# 维护巡检协议

**ID**: yunshu-sf-maintain  
**触发关键词**: 云舒维护 / 巡检云舒 / 清理冗余 / 统一结构 / 云舒收口

---

## 入参

| 参数 | 类型 | 必填 | 取值 |
|------|------|------|------|
| skill_root_path | string | 是 | 云舒系统根目录路径 |
| maintenance_direction | enum | 是 | structure / ref / terminology / source / hook |

## 出参

| 参数 | 类型 | 说明 |
|------|------|------|
| audit_report | object | 巡检报告，标记问题位置和类型 |
| fixed_files | array | 修复后的文件清单 |
| maintenance_log | object | 本次维护变更清单（含[CP]记录） |

---

## 执行步骤

1. 读取 skill_root_path、maintenance_direction
2. [CP] 确认巡检范围
3. 按 maintenance_direction 取对应巡检清单，逐项扫描
4. 生成 audit_report
5. 按维护规则执行修复：先删无用语句，再补必要规则；先保证主来源唯一，再谈扩展
6. [CP] 检查：修复是否引入新问题？
7. 落盘修复后的文件
8. 记录变更清单到 maintenance_log
9. [CP] 最终检查 + 输出

---

## 巡检清单

### 结构完整性（structure）
- [ ] SKILL.md 存在且精简（入口+路由+协议概要）
- [ ] 五层架构目录存在（core/roles/loop/modules/infrastructure）
- [ ] core/ 下每个 .md 文件职责清晰，无重叠
- [ ] roles/ 下每个角色文件包含能力清单+沉迷信号
- [ ] modules/ 下每个模块包含 _module.md（7必填字段）
- [ ] domain-templates/_index.md 存在且可路由
- [ ] references/_index.md 存在且可路由

### 引用健康度（ref）
- [ ] SKILL.md 中所有 `→` 引用指向存在的文件
- [ ] 所有内部 .md 链接指向存在的文件
- [ ] 没有死链或相对路径错误
- [ ] Hook脚本中的路径引用与实际目录一致
- [ ] hard-gate-validator.ps1 受保护文件列表与实际文件一致

### 术语一致性（terminology）
- [ ] 无 TODO/FIXME/占位标记 残留
- [ ] "云舒系统"名称统一（不混用"yunshu"和"云舒"作为正式名称）
- [ ] [CP]/[FP]/[AR]/[INV]/[2nd] 标记使用规范统一
- [ ] 五层架构术语统一（core/roles/loop/modules/infrastructure）
- [ ] 无重复定义的核心规则

### 主来源一致性（source）
- [ ] 每条核心规则有唯一落点（SKILL.md为概要，详情在core/）
- [ ] 不跨层隐式依赖（modules/不直接引用roles/内部实现）
- [ ] 模块间通过 _module.md 接口签名通信
- [ ] SKILL.md 概要与 core/ 详情不矛盾

### Hook一致性（hook）
- [ ] hooks.json 中注册的脚本都存在
- [ ] Hook脚本中的路径引用与重构后目录一致
- [ ] install-yunshu.ps1 生成的配置与实际一致
- [ ] session-start.ps1 输出的目录结构与实际一致
- [ ] prompt-analyzer.ps1 的复杂度判断与SKILL.md分级激活一致
- [ ] hard-gate-validator.ps1 受保护文件列表覆盖所有核心文件

### 路径锚定（path_anchor）
- [ ] `.trae/yunshu-path-anchor.env` 存在且内容正确（YUNSHU_PROJECT_ROOT/YUNSHU_DIR/MEMORY_DIR）
- [ ] 锚定文件中的路径与实际项目根一致
- [ ] `Get-YunshuHookPaths` 优先读取锚定文件（Priority 0）
- [ ] `Repair-YunshuPaths` 函数存在于 yunshu-hook-lib.ps1
- [ ] `session-start.ps1` 调用 `Repair-YunshuPaths` 并注入绝对路径
- [ ] `checkpoint-validator.ps1` 阻断时输出锚定的绝对路径
- [ ] `install-yunshu.ps1` 安装时创建锚定文件
- [ ] `hard-gate-validator.ps1` 受保护文件列表包含锚定文件
- [ ] SKILL.md 含路径锚定规则（核心规则#12）和路径锚定section
- [ ] core/system.md 含路径锚定规范定义

---

## 维护规则

1. **先删后补**：先删无用语句，再补必要规则
2. **主来源优先**：先保证主来源唯一，再谈扩展
3. **向后兼容**：维护时保持向后兼容，修复后验证
4. **Hook同步**：修改目录结构时，同步更新所有Hook脚本中的路径
5. **注册同步**：新增/删除文件时，同步更新 SKILL.md 和对应 _index.md

---

## 五层架构合规性检查

### core/ 合规
- [ ] 无具体操作步骤（操作步骤属于roles/或modules/）
- [ ] 无角色定义（属于roles/）
- [ ] 无模块接口定义（属于modules/）

### roles/ 合规
- [ ] 无系统级规则（属于core/）
- [ ] 无模块接口定义（属于modules/）
- [ ] 每个角色有沉迷信号定义

### modules/ 合规
- [ ] 每个模块有 _module.md
- [ ] _module.md 含7必填字段
- [ ] providers/ 有 _index.md
- [ ] 无角色定义（属于roles/）
- [ ] 无系统级协议（属于core/）

### loop/ 合规
- [ ] 每个扩展可独立加载
- [ ] 不加载不影响核心功能
- [ ] 无核心执行流程（属于core/）

### infrastructure/ 合规
- [ ] 只有连接器接口定义
- [ ] 无业务逻辑（属于modules/）

---

## 核心规则

1. 定期巡检，断链零容忍
2. 同一概念在云舒中只用一个名称
3. 核心规则不重复出现在多个文件
4. 维护时保持向后兼容，修复后验证
5. 发现 → 修复 → [CP]复验 → 记录
6. 修改目录结构时，必须同步所有Hook脚本
