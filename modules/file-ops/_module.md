# 文件操作模块

**ID**: module-file-ops
**Layer**: 能力模块层
**状态**: ✅ 可用

---

## 接口规范（外模型）

### input_schema

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| operation | enum | ✅ | 操作类型：read/write/convert/list/search/move/delete |
| path | string | ✅ | 文件/目录路径（绝对路径） |
| content | string | ❌ | 写入内容（write操作时必填） |
| format | string | ❌ | 目标格式（convert操作时必填，如 pdf/docx/xlsx/csv/json） |
| pattern | string | ❌ | 搜索模式（search操作时必填，支持glob/regex） |
| encoding | string | ❌ | 文件编码（默认utf-8，可选gbk/ascii/utf-16） |
| options | object | ❌ | 扩展选项（如递归、覆盖、创建父目录等） |

### output_schema

| 字段 | 类型 | 说明 |
|------|------|------|
| success | boolean | 操作是否成功 |
| content | string | 文件内容（read操作） |
| files | object[] | 文件列表（list/search操作） |
| files[].path | string | 文件路径 |
| files[].size | int | 文件大小（字节） |
| files[].modified | string | 最后修改时间 |
| converted_path | string | 转换后文件路径（convert操作） |
| error | string | 错误信息（失败时） |

### capabilities

- 文件读取：Read工具读取文本/图片文件
- 文件写入：Write工具创建/覆盖文件
- 文件转换：格式转换（需providers/下的特化skill）
- 文件列表：Glob工具按模式匹配文件
- 文件搜索：Grep工具按内容搜索文件
- 文件移动/删除：Move/Delete操作
- 编码处理：自动检测/转换文件编码

### dependencies

- Read（TRAE内置）
- Write（TRAE内置）
- Glob（TRAE内置）
- Grep（TRAE内置）
- DeleteFile（TRAE内置）
- `providers/` 下的特化文件处理skill（可选，如PDF/Excel/图片处理）

### fallback

文件操作不可用时：标注"文件操作受限"，建议用户手动操作或使用替代方案。

---

## 特化加成机制

本模块支持接入外部优质文件处理skill，实现"专业特化加成"。

### 三层架构

```
通用层（基础）: TRAE内置Read/Write/Glob/Grep → 基础文件操作
    ↓ 按 format 路由
专业层（特化）: providers/ 下的第三方文件处理skill → 专业格式处理
    ↓ 按格式配置
配置层（优化）: format-profiles/ 下的格式配置 → 编码/换行/元数据处理
```

### 提供者路由

当 input.format 指定时，优先使用对应的专业提供者：

| format | 提供者 | 说明 |
|--------|--------|------|
| (无) | (内置Read/Write) | 纯文本文件 |
| pdf | `providers/` 下PDF处理skill | PDF读取/生成/合并/拆分 |
| docx | `providers/` 下Word处理skill | Word文档创建/编辑 |
| xlsx | `providers/` 下Excel处理skill | Excel表格创建/数据处理 |
| image | `providers/` 下图片处理skill | 图片格式转换/压缩/裁剪 |
| archive | `providers/` 下压缩包skill | zip/tar/7z压缩解压 |

未指定 format 或无对应提供者时，回退到内置文件操作。

### 接入第三方文件处理skill

将第三方文件处理skill放入 `providers/` 目录，在 `providers/_index.md` 注册即可。

接入要求：
1. 提供者必须接受 `{operation, path, content?, format?, options?}` 输入
2. 提供者必须返回 `{success, content?, converted_path?, error?}` 输出
3. 提供者必须在 `providers/_index.md` 注册

---

## 使用示例

### 读取文件
```
input: { operation: "read", path: "e:\\project\\config.json" }
output: { success: true, content: '{"key": "value"}' }
```

### 写入文件
```
input: { operation: "write", path: "e:\\project\\output.txt", content: "Hello World" }
output: { success: true }
```

### 格式转换
```
input: { operation: "convert", path: "e:\\report.md", format: "pdf" }
 路由到PDF处理提供者
output: { success: true, converted_path: "e:\\report.pdf" }
```

### 搜索文件
```
input: { operation: "search", path: "e:\\project\\src", pattern: "TODO|FIXME" }
output: { success: true, files: [{path: "...", size: 1024}] }
```

---

## 与L0的交互协议

1. L0在 1-clarify / 2-plan / 3-execute 阶段读取 `modules/_index.md` 发现文件操作模块
2. L0按需调用文件操作模块，传入 input_schema 参数
3. 文件操作模块返回 output_schema 结构化结果
4. L0将结果用于需求澄清/代码调查/文件管理

文件操作模块不直接调用其他模块（去耦原则）。

---

## 控制论映射

| 控制论概念 | 本模块应用 |
|-----------|-----------|
| 外模型优先 | 先定义operation-based接口，文件处理实现可替换 |
| 分散控制 | 只依赖path+operation输入+L0协调信息，不依赖全局状态 |
| 互不影响 | 不直接调用search/browser等模块 |
| 容错冗余 | 文件操作失败时返回fallback标注 |
| 协调控制 | 通过L0协调文件操作与其他模块（如读取文件→搜索内容） |
| 自适应 | providers/可动态接入新格式处理器，无需修改核心 |
