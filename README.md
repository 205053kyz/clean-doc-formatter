# 纯净文档排版助手 (clean-doc-formatter)

面向 **Antigravity** 的全局文档排版插件。用于解决 AI 生成的阅读类文档中出现大量 Markdown 原始符号（`#`、`|`、`:---`、`**`、反引号）与无意义横线（`===`、`---`、`···`），以及在 Windows 记事本非等宽字体（微软雅黑 `Microsoft YaHei UI`）下仅靠字符数算 Tab 导致列错位的问题。

## 核心特性

- **零原始符号、零装饰横线**：自动去除 Markdown 标记符号与装饰线，保持极简清晰的纯文本层级。
- **0 偏差多列对齐（v1.2.0）**：通过 Windows GDI32 实测 `Microsoft YaHei UI`（或自定义记事本字体）的真实矢量字形宽度，采用**全角空格 + 半角空格精准补齐 + 末尾单 Tab 吸附**算法，确保从第 2 列到第 N 列在不同字号与缩放比例下严格垂直对齐。
- **智能豁免开发文件**：仅作用于面向人类直接阅读的文档，自动放行代码文件（`.cs`、`.py`、`.xaml`、`.json`、`.sql` 等）与系统配置文件。
- **多格式输出与旧文件转换**：默认输出 Windows 零乱码 `.txt`（UTF-8 BOM + CRLF），也支持一键生成带真表格边框的 `.html`，并支持将已有 `.md` 转换为纯净对齐文档。

## 安装方式

将本仓库克隆至 Antigravity 全局插件目录即可自动加载生效：

```bash
git clone https://github.com/kyz205053-dsh/clean-doc-formatter.git ~/.gemini/config/plugins/clean-doc-formatter
```

Windows PowerShell：

```powershell
git clone https://github.com/kyz205053-dsh/clean-doc-formatter.git "$env:USERPROFILE\.gemini\config\plugins\clean-doc-formatter"
```

## 目录结构

```text
clean-doc-formatter/
├── plugin.json                                           # 插件清单
├── README.md                                             # 说明文档
├── rules/
│   └── AGENTS.md                                         # 全局常驻排版规则
└── skills/
    └── clean-doc-formatter/
        ├── SKILL.md                                      # 技能调用说明
        └── scripts/
            └── format_clean_doc.py                       # 零依赖 Python 排版引擎（仅用标准库）
```
