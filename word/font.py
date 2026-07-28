"""
Word 文档排版识别工具
功能：
  1. 识别文章结构：封面、声明、中文摘要、英文摘要、目录、大标题(居中)、小标题(靠左)、正文
  2. 提取每个部分的字体、字号、是否居中、行距
  3. 沿样式链解析继承的字体属性
"""
import re
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, Cm, Emu

# ============================================================
# 常量定义
# ============================================================

# 对齐方式标签映射
ALIGNMENT_LABELS = {
    WD_ALIGN_PARAGRAPH.LEFT: "靠左",
    WD_ALIGN_PARAGRAPH.CENTER: "居中",
    WD_ALIGN_PARAGRAPH.RIGHT: "靠右",
    WD_ALIGN_PARAGRAPH.JUSTIFY: "两端对齐",
    WD_ALIGN_PARAGRAPH.DISTRIBUTE: "分散对齐",
}

# 行距规则中文描述
LINE_SPACING_RULE_LABELS = {
    0: "单倍行距",
    1: "1.5倍行距",
    2: "2倍行距",
    5: "多倍行距",
    4: "固定值",
    3: "最小值",
}

# 结构分类标签
class SectionType:
    COVER = "封面"
    DECLARATION = "声明"
    CN_ABSTRACT = "中文摘要"
    EN_ABSTRACT = "英文摘要"
    TOC = "目录"
    MAIN_TITLE = "大标题(居中)"
    SUB_TITLE = "小标题(靠左)"
    BODY = "正文"
    CONCLUSION = "结论"
    REFERENCES = "参考文献"
    ACKNOWLEDGEMENTS = "致谢"
    UNKNOWN = "未知"

# pt → 中文字号映射
PT_TO_CHINESE_SIZE = {
    42: "初号", 36: "小初", 26: "一号", 24: "小一",
    22: "二号", 18: "小二", 16: "三号", 15: "小三",
    14: "四号", 12: "小四", 10.5: "五号", 9: "小五",
    7.5: "六号", 6.5: "小六", 5.5: "七号", 5: "八号",
}

def pt_to_chinese(pt_value):
    """将 pt 值转换为最接近的中文字号"""
    if pt_value is None:
        return "?"
    sorted_pts = sorted(PT_TO_CHINESE_SIZE.keys(), reverse=True)
    for p in sorted_pts:
        if pt_value >= p - 0.5:
            return PT_TO_CHINESE_SIZE[p]
    return "?"

# 关键词集
COVER_KEYWORDS = [
    "毕业设计", "毕业论文", "学位论文", "硕士学位论文", "博士学位论文", "学士学位论文",
    "论文题目", "指导教师", "学院", "专业", "学号", "班级",
    "提交日期", "答辩日期", "学校", "大学", "作者",
    "学生姓名", "学    院", "专业班级", "指导老师",
]

DECLARATION_KEYWORDS = [
    "独创性声明", "原创性声明", "声明", "版权使用授权",
    "学位论文版权", "授权书", "知识产权声明",
]

CN_ABSTRACT_KEYWORDS = ["摘要", "摘  要", "摘    要", "内容摘要", "中文摘要"]

EN_ABSTRACT_KEYWORDS = ["Abstract", "ABSTRACT"]

TOC_KEYWORDS = ["目录", "目  录", "目    录", "目 录"]

CONCLUSION_KEYWORDS = ["结论", "结  论", "结 论", "总结", "总  结", "结束语"]

REFERENCE_KEYWORDS = ["参考文献", "参考 文献", "参考资料"]

ACKNOWLEDGEMENT_KEYWORDS = ["致谢", "致  谢", "致 谢", "鸣谢"]

# 章节标题正则（用于 fallback 识别）
SUBTITLE_PATTERNS = [
    re.compile(r'^第[一二三四五六七八九十百千\d]+章'),      # 第一章 / 第1章
    re.compile(r'^\d+(\.\d+)*[\s、．.\t]+'),                # 1.1 / 1.1.1
    re.compile(r'^[一二三四五六七八九十]+[、．.]'),           # 一、二、
    re.compile(r'^（[一二三四五六七八九十\d]+）'),            # （一）
    re.compile(r'^\([一二三四五六七八九十\d]+\)'),            # (一)
]

# 样式名 → 分类的优先映射
STYLE_TO_SECTION = {
    "标题1": SectionType.MAIN_TITLE,
    "标题2": SectionType.SUB_TITLE,
    "标题3": SectionType.SUB_TITLE,
    "Heading 1": SectionType.MAIN_TITLE,
    "Heading 2": SectionType.SUB_TITLE,
    "Heading 3": SectionType.SUB_TITLE,
    "1 Heading 1": SectionType.MAIN_TITLE,
    "2 Heading 2": SectionType.SUB_TITLE,
    "3 Heading 3": SectionType.SUB_TITLE,
    "toc 1": SectionType.TOC,
    "toc 2": SectionType.TOC,
    "toc 3": SectionType.TOC,
    "TOC 1": SectionType.TOC,
    "TOC 2": SectionType.TOC,
    "TOC 3": SectionType.TOC,
    "TOC Heading": SectionType.TOC,
    "目录": SectionType.TOC,
    "摘要": None,  # 需要结合内容判断是中还是英
    "结论": None,  # 需要结合内容判断是结论/参考文献/致谢
    "标题": None,  # 需要结合内容判断（可能是图表标题或章节标题）
}


# ============================================================
# Layer 1 — 样式链解析
# ============================================================

def _walk_style_chain(paragraph, attr_reader, default=None):
    """
    沿样式链（style → base_style → ...）查找第一个非 None 的属性值。

    Args:
        paragraph: docx Paragraph 对象
        attr_reader: callable(style) → value，取值函数
        default: 如果全部为 None 时的默认值

    Returns:
        (value, source_name) — 属性值和来源样式名
    """
    visited = set()
    style = paragraph.style
    while style is not None:
        style_id = id(style)
        if style_id in visited:
            break  # 防循环
        visited.add(style_id)
        try:
            value = attr_reader(style)
        except (AttributeError, TypeError):
            value = None
        if value is not None:
            return (value, style.name)
        style = style.base_style
    return (default, "unresolved")


def resolve_font_name(run, paragraph):
    """解析字体名：run → 样式链 → 默认"""
    if run.font.name:
        return run.font.name
    value, _ = _walk_style_chain(paragraph, lambda s: s.font.name)
    return value if value else "未设置"


def resolve_font_size(run, paragraph):
    """解析字号(pt)：run → 样式链 → 默认"""
    if run.font.size:
        return run.font.size.pt
    value, _ = _walk_style_chain(paragraph, lambda s: (
        s.font.size.pt if s.font.size else None
    ))
    return value


def resolve_bold(run, paragraph):
    """解析加粗：run → 样式链 → False"""
    if run.font.bold is not None:
        return run.font.bold
    value, _ = _walk_style_chain(paragraph, lambda s: s.font.bold)
    return bool(value)


def resolve_italic(run, paragraph):
    """解析斜体：run → 样式链 → False"""
    if run.font.italic is not None:
        return run.font.italic
    value, _ = _walk_style_chain(paragraph, lambda s: s.font.italic)
    return bool(value)


def resolve_alignment(paragraph):
    """解析对齐方式：段落 → 样式链"""
    if paragraph.alignment is not None:
        return ALIGNMENT_LABELS.get(paragraph.alignment, f"对齐({paragraph.alignment})")
    value, _ = _walk_style_chain(paragraph, lambda s: (
        s.paragraph_format.alignment if s.paragraph_format else None
    ))
    if value is not None:
        return ALIGNMENT_LABELS.get(value, f"对齐({value})")
    return "继承默认"


def resolve_line_spacing(paragraph):
    """解析行距：段落 → 样式链，返回描述字典"""
    ls = paragraph.paragraph_format.line_spacing
    ls_rule = paragraph.paragraph_format.line_spacing_rule

    if ls is None and ls_rule is None:
        # 尝试样式链
        value, _ = _walk_style_chain(paragraph, lambda s: (
            (s.paragraph_format.line_spacing, s.paragraph_format.line_spacing_rule)
            if s.paragraph_format and s.paragraph_format.line_spacing is not None
            else None
        ))
        if value:
            ls, ls_rule = value

    if ls_rule is not None:
        rule_label = LINE_SPACING_RULE_LABELS.get(ls_rule, f"未知({ls_rule})")
    else:
        rule_label = "继承默认"

    if ls is not None:
        if ls_rule == 4 or ls_rule == 3:
            # EXACTLY(4) 或 AT_LEAST(3)：ls 是 EMU 值
            pt_val = ls.pt if hasattr(ls, 'pt') else (ls / 12700)
            desc = f"固定值{pt_val:.0f}pt" if ls_rule == 4 else f"最小值{pt_val:.0f}pt"
            raw_value = pt_val
        elif isinstance(ls, (int, float)):
            # 倍数
            if ls == 1.0 and ls_rule not in (5,):
                desc = "单倍行距"
            elif ls == 1.5:
                desc = "1.5倍行距"
            elif ls == 2.0:
                desc = "2倍行距"
            else:
                desc = f"{ls}倍行距"
            raw_value = ls
        else:
            desc = str(ls)
            raw_value = None
    else:
        desc = rule_label
        raw_value = None

    return {
        "description": desc,
        "rule": rule_label,
        "raw_value": raw_value,
    }


# ============================================================
# Layer 2 — 结构分类
# ============================================================

def _has_chinese(text):
    """检查文本是否包含中文字符"""
    return bool(re.search(r'[一-鿿]', text))


def _has_english(text):
    """检查文本是否包含英文字母"""
    return bool(re.search(r'[a-zA-Z]', text))


def _is_chapter_title(text):
    """检查是否为 '第X章' 格式的章节标题"""
    return bool(re.match(r'^第[一二三四五六七八九十百千\d]+章', text))


def _is_numbered_subtitle(text):
    """检查是否为编号小标题（如 1.1, 2.3.1, 一、等）"""
    for pat in SUBTITLE_PATTERNS:
        if pat.match(text):
            return True
    return False


def _get_abstract_lang(text, style_name):
    """根据内容和样式判断摘要的语言"""
    if _has_chinese(text) and not _has_english(text):
        return SectionType.CN_ABSTRACT
    if _has_english(text) and not _has_chinese(text):
        return SectionType.EN_ABSTRACT
    # 混合情况：看是否以英文字母为主
    eng_chars = sum(1 for c in text if c.isascii() and c.isalpha())
    cn_chars = sum(1 for c in text if '一' <= c <= '鿿')
    if eng_chars > cn_chars:
        return SectionType.EN_ABSTRACT
    return SectionType.CN_ABSTRACT


def _classify_abstract_section(text, style_name):
    """
    判断"摘要"样式段落的中英文类型。
    中文摘要区域的特征文字："摘 要"、"摘要"
    英文摘要区域的特征文字："Abstract"
    """
    clean = text.strip().replace(' ', '')

    # 明确匹配
    for kw in EN_ABSTRACT_KEYWORDS:
        if text.strip() == kw or text.strip().lower() == kw.lower():
            return SectionType.EN_ABSTRACT

    for kw in CN_ABSTRACT_KEYWORDS:
        if kw.replace(' ', '') == clean or kw in text.strip():
            return SectionType.CN_ABSTRACT

    # 内容推断
    return _get_abstract_lang(text, style_name)


def classify_paragraph(para, para_idx, total_paras, text, runs):
    """
    对单个段落进行分类。

    分类优先级：
    1. 样式名直接映射（标题1→大标题，标题2/3→小标题，toc→目录）
    2. "摘要"样式 → 根据内容区分中英文
    3. "结论"样式 → 根据内容区分结论/参考文献/致谢
    4. "目录"样式 → 目录
    5. "标题"样式 → 图表标题或其他
    6. 关键词匹配 → 声明、封面等
    7. Normal 样式 + 编号模式 → 大标题/小标题 fallback
    8. 位置推断 → 封面(前部)、正文(后部)

    Returns:
        (section_type, confidence_reason)
    """
    style_name = para.style.name if para.style else ""
    clean_text = text.strip()
    clean_nospace = clean_text.replace(' ', '').replace('　', '')  # 去空格和全角空格

    # ---- 优先级1: 样式直接映射 ----
    # toc 样式
    if style_name.lower().startswith('toc') or 'toc' in style_name.lower():
        return SectionType.TOC, f"样式名={style_name}"

    # 目录样式（含 "摘目录"、"目录"）
    if "目录" in style_name:
        return SectionType.TOC, f"样式名={style_name}"

    # 标题1 → 大标题（含 "摘标题1"、"标题1"、"Heading 1"）
    if any(h1 in style_name for h1 in ("标题1", "Heading 1")):
        return SectionType.MAIN_TITLE, f"样式名={style_name}"

    # 标题2/3 → 小标题（含 "摘标题2/3"、"标题2/3"、"Heading 2/3"）
    if any(h in style_name for h in ("标题2", "标题3", "Heading 2", "Heading 3")):
        return SectionType.SUB_TITLE, f"样式名={style_name}"

    # ---- 优先级2: "摘要"样式 → 中/英文摘要 ----
    if "摘要" in style_name:
        section = _classify_abstract_section(clean_text, style_name)
        return section, f"样式名={style_name} + 内容推断"

    # ---- 优先级3: "结论"样式 → 结论/参考文献/致谢（需要关键词区分） ----
    if "结论" in style_name:
        # 先检查标题文字本身
        if len(clean_text) <= 10:
            for kw in ACKNOWLEDGEMENT_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.ACKNOWLEDGEMENTS, f"样式名={style_name} + 关键词={kw}"
            for kw in REFERENCE_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.REFERENCES, f"样式名={style_name} + 关键词={kw}"
            for kw in CONCLUSION_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.CONCLUSION, f"样式名={style_name} + 关键词={kw}"
        if _has_chinese(clean_text) and len(clean_text) > 30:
            return SectionType.CONCLUSION, f"样式名={style_name} + 长中文内容推断"
        return SectionType.CONCLUSION, f"样式名={style_name} + 默认"

    # ---- 优先级4: "标题"样式 → 图表标题或特殊标题 ----
    if "标题" in style_name:
        if _is_chapter_title(clean_nospace):
            return SectionType.MAIN_TITLE, f"样式名={style_name} + 章节格式"
        if clean_text.startswith('图') or clean_text.startswith('表'):
            return SectionType.BODY, f"样式名={style_name} + 图表标题"
        if len(clean_text) <= 30:
            return SectionType.SUB_TITLE, f"样式名={style_name} + 短文本"
        return SectionType.BODY, f"样式名={style_name} + 默认body"

    # ---- 优先级5: Normal 段落的关键词匹配 ----
    if style_name in ("Normal", "Normal (Web)", "") or style_name is None:

        # 5a: 致谢关键词（短标题文本，非TOC区域）
        if para_idx > total_paras * 0.5 and len(clean_text) <= 10:
            for kw in ACKNOWLEDGEMENT_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.ACKNOWLEDGEMENTS, f"Normal + 关键词={kw}"

        # 5b: 参考文献关键词
        if para_idx > total_paras * 0.5 and len(clean_text) <= 10:
            for kw in REFERENCE_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.REFERENCES, f"Normal + 关键词={kw}"

        # 5c: 结论关键词
        if para_idx > total_paras * 0.6 and len(clean_text) <= 10:
            for kw in CONCLUSION_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.CONCLUSION, f"Normal + 关键词={kw}"

        # 5d: 声明类关键词
        for kw in DECLARATION_KEYWORDS:
            if kw in clean_text and len(clean_text) <= 30:
                return SectionType.DECLARATION, f"关键词={kw}"

        # 5e: 目录类关键词
        for kw in TOC_KEYWORDS:
            clean_kw = kw.replace(' ', '')
            if clean_kw in clean_nospace and len(clean_text) <= 20:
                return SectionType.TOC, f"关键词={kw}"

        # 5f: 摘要类关键词 (必须短文本)
        for kw in CN_ABSTRACT_KEYWORDS:
            if kw.replace(' ', '') == clean_nospace and len(clean_text) <= 15:
                return SectionType.CN_ABSTRACT, f"关键词={kw}"
        for kw in EN_ABSTRACT_KEYWORDS:
            if clean_text.strip() == kw:
                return SectionType.EN_ABSTRACT, f"关键词={kw}"

        # 5g: 封面关键词（在文档前 20%）
        if para_idx < max(20, total_paras * 0.2):
            for kw in COVER_KEYWORDS:
                if kw.replace(' ', '') in clean_nospace:
                    if len(clean_text) <= 40:
                        return SectionType.COVER, f"前部位置 + 关键词={kw}"

        # 5h: Normal 样式但内容是章节标题格式 → fallback
        if _is_chapter_title(clean_text) and len(clean_text) <= 30:
            return SectionType.MAIN_TITLE, f"章节标题格式={clean_text[:20]}"

        if _is_numbered_subtitle(clean_text) and len(clean_text) <= 80:
            return SectionType.SUB_TITLE, f"编号小标题格式={clean_text[:20]}"

        # 5i: 参考文献条目（Normal 样式，含 [J]/[D]/[C]/[M] 等文献类型标记）
        if para_idx > total_paras * 0.5 and re.search(r'\[[JDCM]\]', clean_text):
            return SectionType.REFERENCES, f"文献条目格式"

        # 5j: 致谢内容（含感谢词的长段落，在文档尾部）
        if para_idx > total_paras * 0.8 and len(clean_text) > 20:
            thank_words = ['感谢', '谢', '感恩', '致谢']
            for tw in thank_words:
                if tw in clean_text and len(clean_text) > 20:
                    # 可能已进入致谢区
                    pass  # 不能单独判断单段，靠前面锚点确定范围

    # ---- 优先级6: 位置 + 格式推断 ----
    # 前20段的居中大字 → 封面
    if para_idx < max(20, total_paras * 0.2):
        alignment = resolve_alignment(para)
        if alignment == "居中":
            return SectionType.COVER, f"前部居中段落"

    # ---- 默认: 正文 ----
    return SectionType.BODY, "默认分类"


# ============================================================
# Layer 3 — 段落信息提取
# ============================================================

def extract_paragraph_info(paragraph, para_idx):
    """提取单个段落的完整信息"""
    text = paragraph.text.strip() if paragraph.text else ""
    style_name = paragraph.style.name if paragraph.style else "None"

    # 提取对齐和行距
    alignment = resolve_alignment(paragraph)
    line_spacing = resolve_line_spacing(paragraph)

    # 提取每个 run 的信息
    runs_info = []
    for run_idx, run in enumerate(paragraph.runs):
        run_text = run.text.strip()
        if not run_text:
            continue
        runs_info.append({
            "run_index": run_idx,
            "text": run_text,
            "font_name": resolve_font_name(run, paragraph),
            "font_size_pt": resolve_font_size(run, paragraph),
            "bold": resolve_bold(run, paragraph),
            "italic": resolve_italic(run, paragraph),
        })

    # 段落级汇总
    font_names = set(r["font_name"] for r in runs_info) if runs_info else set()
    font_sizes = [r["font_size_pt"] for r in runs_info if r["font_size_pt"] is not None]
    has_bold = any(r["bold"] for r in runs_info) if runs_info else False
    has_italic = any(r["italic"] for r in runs_info) if runs_info else False

    return {
        "index": para_idx,
        "text": text[:200] if text else "",
        "text_full": text,
        "char_count": len(text),
        "style_name": style_name,
        "alignment": alignment,
        "line_spacing": line_spacing,
        "runs": runs_info,
        "run_count": len(runs_info),
        "font_names": sorted(font_names) if font_names else [],
        "avg_font_size_pt": round(sum(font_sizes) / len(font_sizes), 1) if font_sizes else None,
        "has_bold": has_bold,
        "has_italic": has_italic,
    }


def get_page_numbers(doc):
    """
    计算每个段落所在的页码。

    策略：
    1. 分节符（sectPr in pPr）→ 新页开始
    2. 显式分页符（w:br type="page"）→ 新页开始
    3. lastRenderedPageBreak → Word 自动分页记录（如果存在）

    Returns:
        dict: para_idx → page_number (从1开始)
    """
    ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    page = 1
    page_map = {}  # para_idx → page

    for idx, para in enumerate(doc.paragraphs):
        page_map[idx] = page
        text = para.text.strip() if para.text else ""

        # 检查段落属性中的分节符（section break = 新页）
        pPr = para._element.find(f'{{{ns}}}pPr')
        if pPr is not None:
            sectPr = pPr.find(f'{{{ns}}}sectPr')
            if sectPr is not None:
                page += 1
                continue  # 下一个段落是新页

        # 检查 run 中的显式分页符
        for run in para.runs:
            for br in run._element.iter(f'{{{ns}}}br'):
                br_type = br.get(f'{{{ns}}}type')
                if br_type == 'page':
                    page += 1
                    break

        # 检查 lastRenderedPageBreak（Word 上次保存时的自动分页记录）
        for run in para.runs:
            if 'lastRenderedPageBreak' in run._element.xml:
                page += 1
                break

    return page_map


def get_font_info(doc_path):
    """
    主入口：提取 Word 文档的所有排版信息并分类。

    注意：python-docx 的 doc.paragraphs 仅遍历文档正文（<w:body>）中的段落，
    不会包含页眉（header）和页脚（footer）的内容。

    Returns:
        dict with keys: file_path, paragraphs, section_summary, issues
    """
    doc = Document(doc_path)
    all_paras = []
    issues = []

    # 计算页码
    page_map = get_page_numbers(doc)

    # 统计所有非空段落
    non_empty_indices = []
    for para_idx, para in enumerate(doc.paragraphs):
        if para.text and para.text.strip():
            non_empty_indices.append(para_idx)
    total_non_empty = len(non_empty_indices)

    # 先分类所有非空段落（需要知道文档全局信息）
    para_texts = {}
    para_runs = {}
    for para_idx, para in enumerate(doc.paragraphs):
        text = para.text.strip() if para.text else ""
        if text:
            para_texts[para_idx] = text
            para_runs[para_idx] = para.runs if para.runs else []

    # 第一遍：确定各段落的分类和 section 边界
    section_map = {}  # para_idx → (section_type, reason)
    for para_idx, para in enumerate(doc.paragraphs):
        text = para.text.strip() if para.text else ""
        if not text:
            continue
        runs = para.runs if para.runs else []
        section_type, reason = classify_paragraph(
            para, para_idx, total_non_empty, text, runs
        )
        section_map[para_idx] = (section_type, reason)

    # 第二遍：section 连续性传播
    # 将紧跟 section 锚点（封面/声明/摘要/目录/结论/参考文献/致谢）
    # 的 Normal 正文段落也归入该 section，直到下一个锚点出现
    SECTION_ANCHORS = (
        SectionType.COVER, SectionType.DECLARATION,
        SectionType.CN_ABSTRACT, SectionType.EN_ABSTRACT,
        SectionType.TOC, SectionType.CONCLUSION,
        SectionType.REFERENCES, SectionType.ACKNOWLEDGEMENTS,
    )
    current_section = None
    last_anchor_idx = -1

    for para_idx in sorted(section_map.keys()):
        stype, reason = section_map[para_idx]

        if stype in SECTION_ANCHORS:
            current_section = stype
            last_anchor_idx = para_idx
        elif stype == SectionType.BODY and current_section is not None:
            # 正文段落紧跟锚点，传播 section
            # 但如果遇到大标题(新章节)，中断传播
            section_map[para_idx] = (current_section, f"传播自{last_anchor_idx}")
        elif stype == SectionType.MAIN_TITLE:
            # 新章节开始，中断之前的锚点传播
            current_section = None

        # SUB_TITLE 不影响传播，保持当前 section

    # 第三遍：正式提取段落信息
    for para_idx, para in enumerate(doc.paragraphs):
        text = para.text.strip() if para.text else ""
        if not text:
            continue

        info = extract_paragraph_info(para, para_idx)

        # 设置分类
        if para_idx in section_map:
            stype, sreason = section_map[para_idx]
        else:
            stype, sreason = SectionType.BODY, "漏网之鱼"
        info["page"] = page_map.get(para_idx, "?")
        info["section_type"] = stype
        info["section_reason"] = sreason

        all_paras.append(info)

    # ---- 表格处理 ----
    table_paras = []
    for table_idx, table in enumerate(doc.tables):
        seen_cells = set()
        for row_idx, row in enumerate(table.rows):
            for cell_idx, cell in enumerate(row.cells):
                tc_id = id(cell._tc)
                if tc_id in seen_cells:
                    continue
                seen_cells.add(tc_id)
                for para_idx, para in enumerate(cell.paragraphs):
                    text = para.text.strip() if para.text else ""
                    if not text:
                        continue
                    info = extract_paragraph_info(para, para_idx)
                    info["section_type"] = "表格内容"
                    info["section_reason"] = f"表格{table_idx}行{row_idx}列{cell_idx}"
                    info["table_location"] = f"表格{table_idx}行{row_idx}列{cell_idx}"
                    table_paras.append(info)

    # ---- 统计 ----
    section_counts = {}
    for p in all_paras:
        t = p["section_type"]
        section_counts[t] = section_counts.get(t, 0) + 1

    # ---- 收集问题 ----
    if not all_paras:
        issues.append("文档为空或没有可提取的段落")
    for p in all_paras:
        if not p["font_names"] or p["font_names"] == ["未设置"]:
            issues.append(f"段落{p['index']}字体未设置（'{p['text'][:30]}...'）")
            break

    return {
        "file_path": doc_path,
        "total_paragraphs": len(all_paras),
        "paragraphs": all_paras,
        "tables": table_paras,
        "section_summary": section_counts,
        "issues": issues,
    }


# ============================================================
# 美化输出
# ============================================================

def print_results(result):
    """按 section 分组美化打印"""
    paragraphs = result["paragraphs"]

    print("=" * 80)
    print(f"文件: {result['file_path']}")
    print(f"共 {result['total_paragraphs']} 个非空段落")
    print()
    print("【结构概览】")
    for stype, count in sorted(result["section_summary"].items()):
        bar = "█" * min(count, 50)
        print(f"  {stype:　<12s} {count:>4d} 段  {bar}")
    print()

    if result["issues"]:
        print("【警告】")
        for issue in result["issues"]:
            print(f"  ⚠ {issue}")
        print()

    print("=" * 80)
    print("【详细段落】")
    print("=" * 80)

    current_section = None
    for p in paragraphs:
        stype = p["section_type"]

        # 新 section 打印标题
        if stype != current_section:
            print()
            print(f"{'─' * 60}")
            print(f"  [{stype}]")
            print(f"{'─' * 60}")
            current_section = stype

        # 段落头部信息
        align = p["alignment"]
        ls_desc = p["line_spacing"]["description"]
        style = p["style_name"]

        # 字体摘要
        if p["runs"]:
            r0 = p["runs"][0]
            fn = r0["font_name"]
            cs = pt_to_chinese(r0['font_size_pt'])
            fs = f"{r0['font_size_pt']}pt" if r0['font_size_pt'] else "?"
            fb = " 加粗" if r0["bold"] else ""
            font_summary = f"{fn} {fs}({cs}){fb}"
        else:
            font_summary = "无run"

        print(f"  [{p['index']:>4d}] 第{p['page']}页 "
              f"样式={style:<15s} "
              f"对齐={align:<8s} "
              f"行距={ls_desc:<12s} "
              f"字体=({font_summary})")

        print(f"        原因: {p['section_reason']}")
        print(f'        文字: "{p["text"]}"')

        # 如果有多 run，显示全部
        if len(p["runs"]) > 1:
            print(f"        Runs({len(p['runs'])}):")
            for r in p["runs"]:
                cs = pt_to_chinese(r['font_size_pt'])
                fs = f"{r['font_size_pt']}pt({cs})" if r['font_size_pt'] else "?"
                fb = "B" if r["bold"] else ""
                fi = "I" if r["italic"] else ""
                flags = f"{fb}{fi}".ljust(3)
                print(f"          Run{r['run_index']}: {r['font_name']} {fs} {flags} \"{r['text']}\"")
        print()

    # 表格
    if result["tables"]:
        print()
        print(f"{'─' * 60}")
        print(f"  [表格内容] ({len(result['tables'])} 个段落)")
        print(f"{'─' * 60}")
        for p in result["tables"][:20]:
            if p["runs"]:
                r0 = p["runs"][0]
                fn = r0["font_name"]
                cs = pt_to_chinese(r0['font_size_pt'])
                fs = f"{r0['font_size_pt']}pt({cs})" if r0['font_size_pt'] else "?"
                print(f'  [{p["table_location"]}] {fn} {fs} "{p["text"][:60]}"')
        if len(result["tables"]) > 20:
            print(f"  ... 共 {len(result['tables'])} 个表格段落")

    print()
    print("=" * 80)
    print("输出完成")


# ============================================================
# 主入口
# ============================================================

if __name__ == "__main__":
    doc_file = r"D:\Code\word\10.论文终稿.docx"

    import os
    if not os.path.exists(doc_file):
        print(f"错误: 找不到文件 {doc_file}")
        print("请将论文文件放在 D:\\Code\\word\\ 目录下")
        exit(1)

    result = get_font_info(doc_file)
    print_results(result)
