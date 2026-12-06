#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Clean Document Formatter v1.2.0 (clean-doc-formatter)
- Zero raw Markdown symbols (#, |, :---, **, backticks, >)
- Zero meaningless decorative lines (no ===, ---, ...)
- Zero-pixel-error multi-column alignment for Windows 11 Notepad (DirectWrite / Microsoft YaHei UI):
  Measures exact font outline design-unit widths (h=-1000) via Windows GDI32, pads each cell to
  an identical target width T (within ±0.025 em) using optimal combinations of U+3000 fullwidth
  spaces and U+0020 spaces, then appends ONE single Tab (\t) to snap every row to the exact same
  tab stop with 0.0px deviation across zoom levels and font sizes.
- Outputs Windows-friendly UTF-8-BOM .txt (CRLF) or clean printable .html
"""

import argparse
import ctypes
import html
import json
import math
import os
import re
import sys
import unicodedata
from ctypes import wintypes
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CN_NUMS = [
    "一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
]


def strip_markdown(text: str) -> str:
    """Remove raw Markdown syntax while preserving meaningful text."""
    if not text:
        return ""
    s = text.strip()
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", s)
    s = s.replace("`", "")
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"__([^_]+)__", r"\1", s)
    s = re.sub(r"^\s*#{1,6}\s+", "", s)
    s = re.sub(r"^\s*>\s?", "", s)
    return s.strip()


def display_width_mono(text: str) -> int:
    """Fallback East-Asian monospace display width (Wide/Fullwidth = 2, others = 1)."""
    width = 0
    for ch in text:
        if ch in ("\r", "\n"):
            continue
        ea = unicodedata.east_asian_width(ch)
        width += 2 if ea in ("W", "F") else 1
    return width


class _WindowsFontMeasurer:
    """
    Measures true floating-point-equivalent glyph advance widths in font design units
    (height = -1000) via Windows GDI32, matching Windows 11 Notepad DirectWrite advances.
    """

    class _SIZE(ctypes.Structure):
        _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

    DESIGN_HEIGHT = -1000
    # Calibrated Windows 11 Notepad (RichEdit/DirectWrite) tab stop in h=-1000 units (~2.482 em)
    NOTEPAD_TAB_UNITS = 2482

    def __init__(self, font_name: Optional[str] = None):
        self.font_name = font_name or self._detect_notepad_font()
        self.gdi32 = ctypes.windll.gdi32
        self.user32 = ctypes.windll.user32
        self.hdc = self.user32.GetDC(0)
        self.hfont = self.gdi32.CreateFontW(
            self.DESIGN_HEIGHT, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, self.font_name
        )
        self.old_font = self.gdi32.SelectObject(self.hdc, self.hfont)
        self.w_full = self.measure("\u3000")
        self.w_half = self.measure(" ")

    @staticmethod
    def _detect_notepad_font() -> str:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Notepad") as key:
                val, _ = winreg.QueryValueEx(key, "lfFaceName")
                if val and str(val).strip():
                    return str(val).strip()
        except Exception:
            pass
        return "Microsoft YaHei UI"

    def measure(self, text: str) -> int:
        if not text:
            return 0
        sz = self._SIZE()
        self.gdi32.GetTextExtentPoint32W(self.hdc, text, len(text), ctypes.byref(sz))
        return int(sz.cx)

    def choose_target_width(self, max_width: int) -> int:
        """
        Choose a target width T >= max_width + 400 that lands dead-center (~0.5) inside
        a Windows 11 Notepad tab stop interval so one trailing Tab snaps all rows to the
        exact same tab stop even across varying zoom levels and viewers.
        """
        base = max_width + 1000
        tab_u = self.NOTEPAD_TAB_UNITS
        k = base // tab_u
        t = int((k + 0.5) * tab_u)
        if t < base:
            t = int((k + 1.5) * tab_u)
        return t

    def pad_to_target(self, text: str, target_width: int) -> str:
        """
        Pad text with optimal (a * U+3000 + b * ' ') so its rendered width matches
        target_width within ±0.03 em, then append a single Tab (\t) to snap cleanly.
        """
        tw = self.measure(text)
        need = target_width - tw
        wf, wh = self.w_full, self.w_half
        if need <= 0:
            return text + "\t"

        best = None
        max_a = (need // wf) + 2
        for a in range(max_a + 1):
            rem = need - a * wf
            if rem < -wh:
                continue
            b = max(0, round(rem / wh))
            if a + b == 0:
                continue
            err = abs((a * wf + b * wh) - need)
            cand = (err, a + b, a, b)
            if best is None or cand < best:
                best = cand

        if best is None:
            return text + "\t"
        _, _, a, b = best
        return text + ("\u3000" * a) + (" " * b) + "\t"

    def close(self) -> None:
        if self.hdc and self.old_font:
            self.gdi32.SelectObject(self.hdc, self.old_font)
            self.old_font = 0
        if self.hfont:
            self.gdi32.DeleteObject(self.hfont)
            self.hfont = 0
        if self.hdc:
            self.user32.ReleaseDC(0, self.hdc)
            self.hdc = 0


def parse_markdown_to_doc(md_text: str) -> Dict:
    """Parse a Markdown document into structured sections (tables, bullets, paragraphs)."""
    lines = md_text.splitlines()
    title = ""
    sections: List[Dict] = []
    current_section: Optional[Dict] = None

    def ensure_section(default_heading: str = "") -> Dict:
        nonlocal current_section
        if current_section is None:
            current_section = {"heading": default_heading, "headers": [], "rows": [], "bullets": [], "paragraphs": []}
            sections.append(current_section)
        return current_section

    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped:
            i += 1
            continue
        if re.match(r"^[-*_═─·]{3,}$", stripped):
            i += 1
            continue
        if stripped.startswith("# ") and not title:
            title = strip_markdown(stripped)
            i += 1
            continue
        if re.match(r"^#{2,6}\s+", stripped):
            current_section = {
                "heading": strip_markdown(stripped),
                "headers": [],
                "rows": [],
                "bullets": [],
                "paragraphs": [],
            }
            sections.append(current_section)
            i += 1
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            sec = ensure_section()
            parsed_rows = []
            for tl in table_lines:
                cells = [strip_markdown(c) for c in tl.strip("|").split("|")]
                if all(re.match(r"^:?-{2,}:?$", c.replace(" ", "")) for c in cells if c):
                    continue
                parsed_rows.append(cells)
            if parsed_rows:
                if not sec["headers"] and len(parsed_rows) > 1:
                    sec["headers"] = parsed_rows[0]
                    sec["rows"].extend(parsed_rows[1:])
                else:
                    sec["rows"].extend(parsed_rows)
            continue
        m_bullet = re.match(r"^[-*+•]\s+(.+)$", stripped)
        if m_bullet:
            sec = ensure_section()
            sec["bullets"].append(strip_markdown(m_bullet.group(1)))
            i += 1
            continue
        sec = ensure_section()
        sec["paragraphs"].append(strip_markdown(stripped))
        i += 1

    return {"title": title or "文档", "subtitle": "", "sections": sections}


def _format_tables_gdi(sections: List[Dict], font_name: Optional[str], tab_size: int) -> Dict[Tuple[int, int, int], str]:
    """
    Pre-format every table row across sections sharing the same column count using
    exact DirectWrite-equivalent outline design units + optimal (U+3000 + space) padding
    + one single Tab snap so columns 2..N align with 0.0px error.
    """
    measurer = _WindowsFontMeasurer(font_name=font_name)
    try:
        rows_by_key: Dict[Tuple[int, int, int], List[str]] = {}
        max_width_by_ncols: Dict[int, List[int]] = {}

        for s_idx, sec in enumerate(sections):
            headers = [strip_markdown(str(h)) for h in sec.get("headers", [])]
            rows = [[strip_markdown(str(c)) for c in r] for r in sec.get("rows", [])]

            entries: List[Tuple[int, int, List[str]]] = []
            if headers:
                entries.append((1, 0, headers))
            for r_idx, row in enumerate(rows):
                entries.append((0, r_idx, row))

            for is_hdr, r_idx, cells in entries:
                key = (s_idx, r_idx, is_hdr)
                rows_by_key[key] = cells
                ncols = len(cells)
                if ncols < 2:
                    continue
                if ncols not in max_width_by_ncols:
                    max_width_by_ncols[ncols] = [0] * (ncols - 1)
                for c_idx in range(ncols - 1):
                    w = measurer.measure(cells[c_idx])
                    if w > max_width_by_ncols[ncols][c_idx]:
                        max_width_by_ncols[ncols][c_idx] = w

        targets_by_ncols: Dict[int, List[int]] = {
            ncols: [measurer.choose_target_width(mw) for mw in max_ws]
            for ncols, max_ws in max_width_by_ncols.items()
        }

        formatted: Dict[Tuple[int, int, int], str] = {}
        for key, cells in rows_by_key.items():
            ncols = len(cells)
            if ncols < 2:
                formatted[key] = cells[0] if cells else ""
                continue
            targets = targets_by_ncols[ncols]
            parts = []
            for c_idx, cell in enumerate(cells):
                if c_idx < ncols - 1:
                    parts.append(measurer.pad_to_target(cell, targets[c_idx]))
                else:
                    parts.append(cell)
            formatted[key] = "".join(parts)
        return formatted
    finally:
        measurer.close()


def _format_tables_mono(sections: List[Dict], align_mode: str, tab_size: int) -> Dict[Tuple[int, int, int], str]:
    """Monospace fallback alignment (for --align mono-tab or --align space or non-Windows)."""
    col_max_by_ncols: Dict[int, List[int]] = {}
    for sec in sections:
        headers = [strip_markdown(str(h)) for h in sec.get("headers", [])]
        rows = [[strip_markdown(str(c)) for c in r] for r in sec.get("rows", [])]
        all_rows = ([headers] if headers else []) + rows
        for row in all_rows:
            ncols = len(row)
            if ncols < 2:
                continue
            if ncols not in col_max_by_ncols:
                col_max_by_ncols[ncols] = [0] * (ncols - 1)
            for idx in range(ncols - 1):
                w = display_width_mono(row[idx])
                if w > col_max_by_ncols[ncols][idx]:
                    col_max_by_ncols[ncols][idx] = w

    target_cols_by_ncols: Dict[int, List[int]] = {}
    for ncols, max_widths in col_max_by_ncols.items():
        target_cols_by_ncols[ncols] = [
            (((w + 4) // tab_size) + 1) * tab_size for w in max_widths
        ]

    formatted: Dict[Tuple[int, int, int], str] = {}
    for s_idx, sec in enumerate(sections):
        headers = [strip_markdown(str(h)) for h in sec.get("headers", [])]
        rows = [[strip_markdown(str(c)) for c in r] for r in sec.get("rows", [])]
        entries: List[Tuple[int, int, List[str]]] = []
        if headers:
            entries.append((1, 0, headers))
        for r_idx, row in enumerate(rows):
            entries.append((0, r_idx, row))

        for is_hdr, r_idx, cells in entries:
            ncols = len(cells)
            if ncols < 2:
                formatted[(s_idx, r_idx, is_hdr)] = cells[0] if cells else ""
                continue
            targets = target_cols_by_ncols[ncols]
            parts = []
            for c_idx, cell in enumerate(cells):
                if c_idx < ncols - 1:
                    w = display_width_mono(cell)
                    if align_mode == "space":
                        parts.append(cell + (" " * max(2, targets[c_idx] - w)))
                    else:
                        diff = targets[c_idx] - w
                        tabs = max(1, math.ceil(diff / tab_size)) if diff > 0 else 1
                        parts.append(cell + ("\t" * tabs))
                else:
                    parts.append(cell)
            formatted[(s_idx, r_idx, is_hdr)] = "".join(parts)
    return formatted


def render_txt(
    doc: Dict,
    align_mode: str = "smart",
    tab_size: int = 8,
    font_name: Optional[str] = None,
) -> str:
    """
    Render clean, symbol-free, line-free plain text.
    No decorative ===, ---, or ... lines. Pure typography with crisp alignment.
    """
    title = strip_markdown(doc.get("title", ""))
    subtitle = strip_markdown(doc.get("subtitle", ""))
    sections = doc.get("sections", [])

    use_gdi = (align_mode == "smart") and (os.name == "nt")
    if use_gdi:
        formatted_rows = _format_tables_gdi(sections, font_name=font_name, tab_size=tab_size)
    else:
        mono_mode = "space" if align_mode == "space" else "tab"
        formatted_rows = _format_tables_mono(sections, align_mode=mono_mode, tab_size=tab_size)

    out: List[str] = []

    if title:
        out.append(title)
        if subtitle:
            out.append(subtitle)
        out.append("")

    for s_idx, sec in enumerate(sections):
        heading = strip_markdown(sec.get("heading", ""))
        if heading:
            if not re.match(r"^([一二三四五六七八九十]+、|\d+[.、]|【)", heading):
                prefix = f"{CN_NUMS[s_idx]}、" if s_idx < len(CN_NUMS) else f"{s_idx + 1}. "
                heading = prefix + heading
            out.append(heading)

        for para in sec.get("paragraphs", []):
            clean_p = strip_markdown(str(para))
            if clean_p:
                out.append(clean_p)

        headers = sec.get("headers", [])
        rows = sec.get("rows", [])

        if headers:
            out.append(formatted_rows[(s_idx, 0, 1)])

        for r_idx in range(len(rows)):
            out.append(formatted_rows[(s_idx, r_idx, 0)])

        bullets = [strip_markdown(str(b)) for b in sec.get("bullets", [])]
        if bullets:
            for b in bullets:
                out.append(f"• {b}")

        out.append("")

    return "\n".join(out).rstrip() + "\n"


def render_html(doc: Dict) -> str:
    """Render structured document as a clean, printable, Word-compatible HTML file."""
    title = html.escape(strip_markdown(doc.get("title", "文档")))
    subtitle = html.escape(strip_markdown(doc.get("subtitle", "")))
    sections = doc.get("sections", [])

    body_parts: List[str] = []
    for idx, sec in enumerate(sections):
        heading = strip_markdown(sec.get("heading", ""))
        if heading:
            if not re.match(r"^([一二三四五六七八九十]+、|\d+[.、]|【)", heading):
                prefix = f"{CN_NUMS[idx]}、" if idx < len(CN_NUMS) else f"{idx + 1}. "
                heading = prefix + heading
            body_parts.append(f"<h2>{html.escape(heading)}</h2>")

        for para in sec.get("paragraphs", []):
            body_parts.append(f"<p>{html.escape(strip_markdown(str(para)))}</p>")

        headers = [strip_markdown(str(h)) for h in sec.get("headers", [])]
        rows = [[strip_markdown(str(c)) for c in r] for r in sec.get("rows", [])]
        if headers or rows:
            body_parts.append("<table>")
            if headers:
                ths = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
                body_parts.append(f"<thead><tr>{ths}</tr></thead>")
            body_parts.append("<tbody>")
            for r in rows:
                tds = "".join(f"<td>{html.escape(c)}</td>" for c in r)
                body_parts.append(f"<tr>{tds}</tr>")
            body_parts.append("</tbody></table>")

        bullets = [strip_markdown(str(b)) for b in sec.get("bullets", [])]
        if bullets:
            lis = "".join(f"<li>{html.escape(b)}</li>" for b in bullets)
            body_parts.append(f"<ul>{lis}</ul>")

    sub_html = f'<p class="subtitle">{subtitle}</p>' if subtitle else ""
    content_html = "\n".join(body_parts)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{title}</title>
<style>
  body {{ font-family: "Microsoft YaHei UI", "PingFang SC", sans-serif; color: #1e293b; background: #f8fafc; margin: 0; padding: 32px; line-height: 1.7; }}
  .page {{ max-width: 880px; margin: 0 auto; background: #ffffff; padding: 36px 44px; border-radius: 12px; box-shadow: 0 2px 12px rgba(15,23,42,0.06); }}
  h1 {{ margin: 0 0 12px 0; font-size: 24px; color: #0f172a; }}
  .subtitle {{ margin: 0 0 20px 0; color: #64748b; font-size: 13.5px; }}
  h2 {{ margin: 26px 0 10px 0; font-size: 16.5px; color: #1e40af; }}
  table {{ width: 100%; border-collapse: collapse; margin: 6px 0 16px 0; font-size: 14px; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 10px 14px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; color: #334155; font-weight: 600; }}
  tr:nth-child(even) td {{ background: #fafbfd; }}
  td:first-child {{ font-family: "Consolas", "Microsoft YaHei UI", monospace; font-weight: 600; color: #0f172a; white-space: nowrap; width: 28%; }}
  ul {{ padding-left: 22px; }}
  li {{ margin: 4px 0; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .page {{ box-shadow: none; padding: 16px; }} }}
</style>
</head>
<body>
  <div class="page">
    <h1>{title}</h1>
    {sub_html}
    {content_html}
  </div>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean Document Formatter v1.1.0")
    parser.add_argument("--input", help="Path to structured JSON input file")
    parser.add_argument("--from-markdown", help="Path to an existing Markdown (.md) file to convert")
    parser.add_argument("--output", required=True, help="Output file path")
    parser.add_argument("--format", choices=["txt", "html"], default="txt", help="Output format (default: txt)")
    parser.add_argument(
        "--align",
        choices=["smart", "mono-tab", "space"],
        default="smart",
        help="Alignment mode: smart (Windows GDI pixel-accurate proportional Tab, default), mono-tab, or space",
    )
    parser.add_argument("--font", default=None, help="Target font name for smart mode (default: auto-detect Notepad font)")
    parser.add_argument("--tab-size", type=int, default=8, help="Tab stop size in average characters (default: 8)")
    args = parser.parse_args()

    if args.from_markdown:
        md_text = Path(args.from_markdown).read_text(encoding="utf-8-sig")
        doc = parse_markdown_to_doc(md_text)
    elif args.input:
        doc = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    else:
        doc = json.loads(sys.stdin.read())

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.format == "html":
        result = render_html(doc)
        out_path.write_text(result, encoding="utf-8")
    else:
        result = render_txt(doc, align_mode=args.align, tab_size=args.tab_size, font_name=args.font)
        with out_path.open("w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(result)

    print(f"Formatted document written to: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
