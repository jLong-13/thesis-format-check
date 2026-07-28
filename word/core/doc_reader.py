"""
文档读取与段落格式提取。

沿 Word 样式链解析继承属性，提取每个段落的：
  - 字体名（含东亚字体感知）、字号、加粗/斜体
  - 对齐方式、行距规则/值、段首缩进
  - 页码估算
"""
from __future__ import annotations
from typing import Optional, List, Dict, Tuple
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Length

from .models import (
    ParagraphInfo, RunInfo, SectionType,
    ALIGNMENT_NAMES, LINE_SPACING_RULE_NAMES,
)

# OOXML 命名空间
NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'


# ═══════════════════════════════════════════════════════
# 样式链解析
# ═══════════════════════════════════════════════════════

def _walk_style_chain(paragraph, attr_reader, default=None):
    """
    沿样式链（style → base_style → ...）查找第一个非 None 的属性值。

    Args:
        paragraph: docx Paragraph 对象
        attr_reader: callable(style) → value
        default: 默认返回值

    Returns:
        (value, source_style_name)
    """
    visited = set()
    style = paragraph.style
    while style is not None:
        style_id = id(style)
        if style_id in visited:
            break
        visited.add(style_id)
        try:
            value = attr_reader(style)
        except (AttributeError, TypeError):
            value = None
        if value is not None:
            return (value, style.name)
        style = style.base_style
    return (default, "unresolved")


# ═══════════════════════════════════════════════════════
# 字体提取（核心——含东亚字体感知）
# ═══════════════════════════════════════════════════════

def _extract_font_names_from_run(run) -> Dict[str, str]:
    """
    从 run 的 XML 元素中提取各区域的字体名。

    Word 将字体按文字区域分开存储：
      - ascii:   拉丁字母字体
      - hAnsi:   高位 ANSI 字体
      - eastAsia: 东亚字体（中文/日文/韩文）
      - cs:       复杂脚本字体

    Returns:
        dict: 区域名 → 字体名
    """
    names: Dict[str, str] = {}
    rPr = run._element.find(f'{{{NS}}}rPr')
    if rPr is not None:
        rFonts = rPr.find(f'{{{NS}}}rFonts')
        if rFonts is not None:
            for attr in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
                val = rFonts.get(f'{{{NS}}}{attr}')
                if val:
                    names[attr] = val

    # python-docx 的 run.font.name 通常返回 ascii 字体
    if run.font.name and 'ascii' not in names:
        names['ascii'] = run.font.name

    return names


def _extract_font_names_from_style(style) -> Dict[str, str]:
    """
    从样式 XML 元素中提取各区域的字体名。

    样式中的字体定义在 w:rPr/w:rFonts 中。
    """
    names: Dict[str, str] = {}
    try:
        el = style._element
        # 查找 rPr → rFonts（样式可以有多层嵌套）
        for rPr in el.iter(f'{{{NS}}}rPr'):
            rFonts = rPr.find(f'{{{NS}}}rFonts')
            if rFonts is not None:
                for attr in ('ascii', 'hAnsi', 'eastAsia', 'cs'):
                    val = rFonts.get(f'{{{NS}}}{attr}')
                    if val:
                        names[attr] = val
    except AttributeError:
        pass
    return names


def _resolve_font_name_for_run(run, paragraph) -> str:
    """
    解析单个 run 的字体名。

    优先级：
      1. run 直接设置的字体（含 eastAsia / ascii 区域）
      2. run.font.name（仅非 CJK 文本可信任，CJK 需确认 eastAsia）
      3. 样式链 XML 中的 eastAsia 字体（对于 CJK 文本）
      4. 样式链 XML 中的 ascii 字体
      5. 样式链 style.font.name
      6. 默认值：CJK 文本 → "宋体"，非 CJK → "Times New Roman"
    """
    # 1. 检查 run 直接设置
    run_fonts = _extract_font_names_from_run(run)

    text_has_cjk = any('一' <= c <= '鿿' or '㐀' <= c <= '䶿'
                       for c in run.text)

    if run_fonts:
        # 中文文本必须取东亚字体；若 run 只设了 ascii 则不能直接用
        if text_has_cjk and 'eastAsia' in run_fonts:
            return run_fonts['eastAsia']
        if not text_has_cjk:
            # 纯英文/数字：取 ascii 字体
            if 'ascii' in run_fonts:
                return run_fonts['ascii']
            return next(iter(run_fonts.values()))
        # CJK 文本但 run 无 eastAsia → 跳过 run 级别，走样式链

    # 2. run.font.name（仅非 CJK 文本可直接信任）
    if run.font.name and not text_has_cjk:
        return run.font.name

    # 3. 沿样式链查找（含 eastAsia 感知）
    if text_has_cjk:
        # CJK 文本：优先查样式 XML 中的 eastAsia 字体
        visited = set()
        style = paragraph.style
        while style is not None:
            sid = id(style)
            if sid in visited:
                break
            visited.add(sid)

            style_fonts = _extract_font_names_from_style(style)
            if 'eastAsia' in style_fonts:
                return style_fonts['eastAsia']

            style = style.base_style

        # 样式链无 eastAsia → 尝试 run.font.name（可能是中文全宋体文档）
        if run.font.name:
            return run.font.name

    # 4. 样式链 ascii 字体
    def _style_font_name(style):
        style_fonts = _extract_font_names_from_style(style)
        if 'ascii' in style_fonts:
            return style_fonts['ascii']
        if 'hAnsi' in style_fonts:
            return style_fonts['hAnsi']
        return style.font.name if style.font.name else None

    value, _ = _walk_style_chain(paragraph, _style_font_name)
    if value and not text_has_cjk:
        return value

    # 5. 最终兜底
    if text_has_cjk:
        return "宋体"
    if run.font.name:
        return run.font.name
    return "Times New Roman"


def _resolve_font_size(run, paragraph) -> Optional[float]:
    """解析字号(pt)：run → 样式链 → None。"""
    if run.font.size:
        return run.font.size.pt

    def _style_font_size(style):
        return style.font.size.pt if style.font.size else None

    value, _ = _walk_style_chain(paragraph, _style_font_size)
    return value


def _resolve_bold(run, paragraph) -> bool:
    """解析加粗：run → 样式链 → False。"""
    if run.font.bold is not None:
        return run.font.bold

    def _style_bold(style):
        return style.font.bold

    value, _ = _walk_style_chain(paragraph, _style_bold)
    return bool(value)


def _resolve_italic(run, paragraph) -> bool:
    """解析斜体：run → 样式链 → False。"""
    if run.font.italic is not None:
        return run.font.italic

    def _style_italic(style):
        return style.font.italic

    value, _ = _walk_style_chain(paragraph, _style_italic)
    return bool(value)


# ═══════════════════════════════════════════════════════
# 段落格式提取
# ═══════════════════════════════════════════════════════

def _resolve_alignment(paragraph) -> str:
    """解析对齐方式：段落直接设置 → 样式链继承。"""
    if paragraph.alignment is not None:
        return ALIGNMENT_NAMES.get(paragraph.alignment, f"对齐({paragraph.alignment})")

    def _style_align(style):
        if style.paragraph_format and style.paragraph_format.alignment is not None:
            return ALIGNMENT_NAMES.get(style.paragraph_format.alignment)
        return None

    value, _ = _walk_style_chain(paragraph, _style_align)
    return value if value else "继承默认"


def _resolve_line_spacing(paragraph) -> Tuple[str, Optional[float], str]:
    """
    解析行距。

    Returns:
        (rule_label, value_in_pt_or_multiplier, description)
    """
    ls = paragraph.paragraph_format.line_spacing
    ls_rule = paragraph.paragraph_format.line_spacing_rule

    # 段落未设置 → 沿样式链查找
    if ls is None and ls_rule is None:
        def _style_ls(style):
            pf = style.paragraph_format
            if pf and pf.line_spacing is not None:
                return (pf.line_spacing, pf.line_spacing_rule)
            return None

        pair, _ = _walk_style_chain(paragraph, _style_ls)
        if pair:
            ls, ls_rule = pair

    # 构造描述
    rule_label = LINE_SPACING_RULE_NAMES.get(ls_rule, "继承默认") if ls_rule is not None else "继承默认"
    raw_value: Optional[float] = None
    desc = rule_label

    if ls is not None:
        if ls_rule in (3, 4):  # AT_LEAST(3) 或 EXACTLY(4)：ls 是 EMU ➜ 转为 pt
            pt_val = ls.pt if hasattr(ls, 'pt') else (ls / 12700)
            tag = "固定值" if ls_rule == 4 else "最小值"
            desc = f"{tag}{pt_val:.0f}pt"
            raw_value = pt_val
        elif isinstance(ls, (int, float)):
            # 倍数
            raw_value = float(ls)
            if ls == 1.0 and ls_rule not in (5,):
                desc = "单倍行距"
            elif ls == 1.5:
                desc = "1.5倍行距"
            elif ls == 2.0:
                desc = "2倍行距"
            else:
                desc = f"{ls}倍行距"
        else:
            desc = str(ls)
    else:
        desc = rule_label

    return (rule_label, raw_value, desc)


def _resolve_first_line_indent(paragraph) -> Optional[float]:
    """解析段首缩进，返回毫米值。None 表示未设置。"""
    indent = paragraph.paragraph_format.first_line_indent
    if indent is not None:
        try:
            if hasattr(indent, 'mm'):
                return round(indent.mm, 1)
            # 兜底：EMU → mm（1mm = 36000 EMU）
            return round(float(indent) / 36000, 1)
        except (TypeError, ValueError):
            return None

    # 沿样式链查找
    def _style_indent(style):
        pf = style.paragraph_format
        if pf and pf.first_line_indent is not None:
            try:
                if hasattr(pf.first_line_indent, 'mm'):
                    return round(pf.first_line_indent.mm, 1)
                return round(float(pf.first_line_indent) / 36000, 1)
            except (TypeError, ValueError):
                return None
        return None

    value, _ = _walk_style_chain(paragraph, _style_indent)
    return value


# ═══════════════════════════════════════════════════════
# 段落信息汇总
# ═══════════════════════════════════════════════════════

def extract_paragraph_info(paragraph, para_idx: int) -> Optional[ParagraphInfo]:
    """
    提取单个段落的完整格式信息。

    Returns:
        ParagraphInfo 或 None（空段落）。
    """
    text = paragraph.text.strip() if paragraph.text else ""
    if not text:
        return None

    style_name = paragraph.style.name if paragraph.style else "None"

    # 段落级格式
    alignment = _resolve_alignment(paragraph)
    ls_rule, ls_value, ls_desc = _resolve_line_spacing(paragraph)
    first_line_indent_mm = _resolve_first_line_indent(paragraph)

    # Run 级格式
    runs_info: List[RunInfo] = []
    for run_idx, run in enumerate(paragraph.runs):
        run_text = run.text.strip()
        if not run_text:
            continue
        runs_info.append(RunInfo(
            index=run_idx,
            text=run_text,
            font_name=_resolve_font_name_for_run(run, paragraph),
            font_size_pt=_resolve_font_size(run, paragraph),
            bold=_resolve_bold(run, paragraph),
            italic=_resolve_italic(run, paragraph),
        ))

    # 段落级汇总
    font_names = list(dict.fromkeys(r.font_name for r in runs_info))
    font_sizes = [r.font_size_pt for r in runs_info if r.font_size_pt is not None]
    has_bold = any(r.bold for r in runs_info)
    has_italic = any(r.italic for r in runs_info)

    return ParagraphInfo(
        index=para_idx,
        text=text[:200],
        text_full=text,
        char_count=len(text),
        style_name=style_name,
        alignment=alignment,
        line_spacing_rule=ls_rule,
        line_spacing_value=ls_value,
        line_spacing_desc=ls_desc,
        runs=runs_info,
        font_names=font_names,
        avg_font_size_pt=round(sum(font_sizes) / len(font_sizes), 1) if font_sizes else None,
        has_bold=has_bold,
        has_italic=has_italic,
        first_line_indent_mm=first_line_indent_mm,
    )


# ═══════════════════════════════════════════════════════
# 页码估算
# ═══════════════════════════════════════════════════════

def calculate_page_numbers(doc: Document) -> Dict[int, int]:
    """
    估算每个段落的页码。

    检测分页信号：
      1. 段落属性中的分节符（w:sectPr in w:pPr）
      2. Run 中的显式分页符（w:br type="page"）
      3. lastRenderedPageBreak（Word 打开的自动分页记录）

    Returns:
        dict: para_idx → page_number (从1开始)
    """
    page = 1
    page_map: Dict[int, int] = {}

    for idx, para in enumerate(doc.paragraphs):
        page_map[idx] = page

        # 检查分节符
        pPr = para._element.find(f'{{{NS}}}pPr')
        if pPr is not None:
            sectPr = pPr.find(f'{{{NS}}}sectPr')
            if sectPr is not None:
                page += 1
                continue

        # 检查显式分页符和 lastRenderedPageBreak
        for run in para.runs:
            for br in run._element.iter(f'{{{NS}}}br'):
                if br.get(f'{{{NS}}}type') == 'page':
                    page += 1
                    break

            if 'lastRenderedPageBreak' in run._element.xml:
                page += 1
                break

    return page_map


# ═══════════════════════════════════════════════════════
# 主入口：读取文档并提取所有段落信息
# ═══════════════════════════════════════════════════════

def read_document(doc_path: str) -> Tuple[Document, List[ParagraphInfo], Dict[int, int]]:
    """
    读取 Word 文档，提取所有非空段落的格式信息。

    注意：python-docx 的 doc.paragraphs 仅遍历文档正文（<w:body>）中的段落，
    不会包含页眉（header）和页脚（footer）的内容，因此页眉页脚不会被检测。

    Args:
        doc_path: .docx 文件路径

    Returns:
        (doc, paragraphs, page_map)
        - doc: python-docx Document 对象（供后续分类使用）
        - paragraphs: 所有非空段落的 ParagraphInfo 列表
        - page_map: para_idx → page_number
    """
    doc = Document(doc_path)
    page_map = calculate_page_numbers(doc)

    paragraphs: List[ParagraphInfo] = []
    for para_idx, para in enumerate(doc.paragraphs):
        info = extract_paragraph_info(para, para_idx)
        if info is None:
            continue
        info.page = page_map.get(para_idx, 1)
        paragraphs.append(info)

    return doc, paragraphs, page_map


def extract_table_paragraphs(doc: Document) -> List[ParagraphInfo]:
    """
    提取文档中所有表格内的文本段落。

    注意：python-docx 的 doc.tables 仅返回文档正文中的表格，
    不会包含页眉/页脚中的表格。

    Returns:
        ParagraphInfo 列表（section_type 标记为 TABLE）
    """
    table_paras: List[ParagraphInfo] = []
    seen_cells = set()

    for table_idx, table in enumerate(doc.tables):
        for row_idx, row in enumerate(table.rows):
            for cell_idx, cell in enumerate(row.cells):
                tc_id = id(cell._tc)
                if tc_id in seen_cells:
                    continue  # 跳过合并单元格导致的重复
                seen_cells.add(tc_id)

                for para_idx, para in enumerate(cell.paragraphs):
                    info = extract_paragraph_info(para, para_idx)
                    if info is None:
                        continue
                    info.section_type = SectionType.TABLE
                    info.section_reason = f"表格{table_idx}行{row_idx}列{cell_idx}"
                    table_paras.append(info)

    return table_paras
