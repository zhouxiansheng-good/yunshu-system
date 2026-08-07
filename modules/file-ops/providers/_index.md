# 文件处理提供者索引

> 本目录用于放置第三方优质文件处理skill，实现专业格式特化加成。
> 每个提供者是一个独立的文件处理skill，接受统一接口。

---

## 已注册提供者

| 提供者 | format | 路径 | 状态 | 说明 |
|--------|--------|------|------|------|
| (空) | — | — | — | 暂无第三方提供者 |

---

## 接入新提供者

1. 将文件处理skill文件放入本目录（如 `pdf-processor.md`）
2. 在上表注册（填写提供者名称/format/路径/说明）
3. 确保skill接受 `{operation, path, content?, format?, options?}` 输入
4. 确保skill返回 `{success, content?, converted_path?, error?}` 输出
5. 在 `_module.md` 的提供者路由表中确认对应 format 映射

---

## 接入示例：PDF处理skill

1. 获取优质PDF处理skill（如基于pdfplumber/PyMuPDF的skill）
2. 放入 `providers/pdf-processor.md`
3. 在本索引注册：
   ```
   | pdf-processor | pdf | providers/pdf-processor.md | ✅ | PDF读取/生成/合并/拆分 |
   ```
4. 在 `_module.md` 路由表中确认 `format=pdf → pdf-processor`

---

## 推荐接入的提供者方向

| 方向 | 说明 | 参考工具 |
|------|------|---------|
| PDF处理 | PDF读取/生成/合并/拆分/表单填写 | pdfplumber, PyMuPDF, pdfskill |
| Excel处理 | Excel创建/数据处理/图表/公式 | openpyxl, xlsxwriter, pandas |
| Word处理 | Word文档创建/编辑/模板填充 | python-docx, docxskill |
| 图片处理 | 格式转换/压缩/裁剪/水印 | Pillow, sharp, imagemagick |
| 压缩解压 | zip/tar/7z/gz压缩解压 | 7z, zipfile, tarfile |
| 编码转换 | GBK/UTF-8/UTF-16等编码转换 | chardet, codecs |
| CSV/JSON | CSV/JSON/YAML/XML互转 | pandas, json, pyyaml |
| Markdown | MD→HTML/PDF/DOCX转换 | markdown, pandoc |

---

## 提供者接口规范

每个提供者文件必须包含：

```markdown
# <提供者名称>

## 接口
- input: { operation: string, path: string, content?: string, format?: string, options?: object }
- output: { success: boolean, content?: string, converted_path?: string, error?: string }

## 能力
- <列出该提供者的文件处理专长>

## 依赖
- <列出依赖的工具/库>

## 使用方法
- <如何调用该提供者>
```
