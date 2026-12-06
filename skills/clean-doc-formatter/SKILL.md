---
name: clean-doc-formatter
description: Formats human-readable documents without raw Markdown symbols (#, |, **, backticks) or meaningless decorative lines (===, ---, ...), using Windows GDI vector glyph-width padding + single-Tab snap so columns 2..N align with zero deviation in Notepad, or clean styled HTML tables. Use whenever creating, converting, or polishing user-facing documents, cheat sheets, notes, lists, or reports.
---

# Clean Document Formatter (v1.2.0)

使用本技能目录下的内置脚本 `scripts/format_clean_doc.py`（位于当前技能目录内，通常为 `~/.gemini/config/plugins/clean-doc-formatter/skills/clean-doc-formatter/scripts/format_clean_doc.py`）将结构化内容渲染为**无任何 Markdown 原始符号**、**无多余装饰横线**、**非等宽字体下 0 偏差多列垂直对齐**的纯净文档。

## 使用步骤

1. 将文档内容组织为 JSON：
   ```json
   {
     "title": "文档主标题",
     "subtitle": "可选副标题（没有则省略或留空）",
     "sections": [
       {
         "heading": "编辑与编写代码",
         "headers": ["快捷键", "说明"],
         "rows": [
           ["Ctrl + .", "快速操作与修复"],
           ["Ctrl + K, Ctrl + D", "格式化整个文档"]
         ],
         "bullets": [],
         "paragraphs": []
       }
     ]
   }
   ```
2. 运行内置格式化脚本（以本技能目录下的 `scripts/format_clean_doc.py` 为准）：
   - **纯文本精准对齐版（默认 `--align smart`，专为 Windows 记事本微软雅黑等非等宽字体优化）**：
     ```powershell
     python "$env:USERPROFILE\.gemini\config\plugins\clean-doc-formatter\skills\clean-doc-formatter\scripts\format_clean_doc.py" --input data.json --output "$env:USERPROFILE\Desktop\文档.txt" --format txt
     ```
   - **精美真表格网页/可打印版（支持浏览器和 Word 直接打开）**：
     ```powershell
     python "$env:USERPROFILE\.gemini\config\plugins\clean-doc-formatter\skills\clean-doc-formatter\scripts\format_clean_doc.py" --input data.json --output "$env:USERPROFILE\Desktop\文档.html" --format html
     ```
   - **转换已有 Markdown 文件**：
     ```powershell
     python "$env:USERPROFILE\.gemini\config\plugins\clean-doc-formatter\skills\clean-doc-formatter\scripts\format_clean_doc.py" --from-markdown "原文件.md" --output "输出文件.txt" --format txt
     ```

## 核心算法说明（`--align smart`）

- 自动读取 Windows 记事本字体配置（默认 `Microsoft YaHei UI`），通过 GDI32 在高分辨率矢量字号（`h=-1000`）下实测每个单元格的真实字形前进宽度（与 Windows 11 新版记事本 DirectWrite 引擎一致）。
- 使用全角空格（`U+3000`）与半角空格（`U+0020`）的最优线性组合，将同一列所有行精确拉齐到同一目标宽度（误差小于 0.05 em），再在末尾统一追加 1 个 `Tab` 吸附到同一制表位，确保在不同字号与缩放比例下第 2 列到第 N 列严格垂直对齐。
- 全文不输出任何 `===`、`---`、`···` 等装饰线，仅靠干净的空行与对齐呈现清爽观感。
