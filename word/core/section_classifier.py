"""
段落结构分类器。

根据内容、样式名、位置，将每个段落归类到对应的章节类型。
分类后执行连续性传播，确保章节边界内的正文段落不被遗漏。
"""
from __future__ import annotations
import re
from typing import List, Dict, Tuple, Optional

from .models import ParagraphInfo, SectionType
from .doc_reader import _resolve_alignment


# ═══════════════════════════════════════════════════════
# 关键词集
# ═══════════════════════════════════════════════════════

COVER_KEYWORDS = [
    "毕业设计", "毕业论文", "学位论文", "硕士学位论文", "博士学位论文", "学士学位论文",
    "论文题目", "指导教师", "学院", "专业", "学号", "班级",
    "提交日期", "答辩日期", "学校", "大学", "作者",
    "学生姓名", "学    院", "专业班级", "指导老师",
]

DECLARATION_KEYWORDS = [
    "独创性声明", "原创性声明", "声明", "版权使用授权",
    "学位论文版权", "授权书", "知识产权声明",
    "使用授权", "学位论文使用授权", "关于学位论文",
]

CN_ABSTRACT_KEYWORDS = ["摘要", "摘  要", "摘    要", "内容摘要", "中文摘要"]

EN_ABSTRACT_KEYWORDS = ["Abstract", "ABSTRACT", "abstract"]

TOC_KEYWORDS = ["目录", "目  录", "目    录", "目 录"]

CONCLUSION_KEYWORDS = ["结论", "结  论", "结 论", "总结", "总  结", "结束语"]

REFERENCE_KEYWORDS = ["参考文献", "参考 文献", "参考资料"]

ACKNOWLEDGEMENT_KEYWORDS = ["致谢", "致  谢", "致 谢", "鸣谢"]


# ═══════════════════════════════════════════════════════
# 标题格式正则
# ═══════════════════════════════════════════════════════

SUBTITLE_PATTERNS = [
    re.compile(r'^第[一二三四五六七八九十百千\d]+章'),       # 第一章 / 第1章
    re.compile(r'^\d+(\.\d+)*[\s、．.\t]+'),                # 1.1 / 1.1.1
    re.compile(r'^[一二三四五六七八九十]+[、．.]'),           # 一、二、
    re.compile(r'^（[一二三四五六七八九十\d]+）'),             # （一）
    re.compile(r'^\([一二三四五六七八九十\d]+\)'),            # (一)
]

# 用于判断三级标题（如 1.1.1）
# 注意：编号和标题文本可能在不同 run 中，paragraph.text 拼接时无分隔符
SUB_SUBTITLE_RE = re.compile(r'^\d+\.\d+\.\d+')

# 图表标注正则（表3-1 / 图2.1 / 表1．1 / 图3-1 景点数据表）
CAPTION_RE = re.compile(r'^[表图]\d+[-.．]\d+\s')

# 目录页码正则：文本末尾的点线/空格 + 数字（如 "第一章 绪论……1"、"1.1 背景...5"）
# 用于区分目录条目（有页码）和正文标题（无页码）
_TOC_PAGE_NUM_RE = re.compile(r'[.…·\s]{2,}\d{1,4}$')


def _has_toc_page_number(text: str) -> bool:
    """
    检测文本是否以目录页码模式结尾。
    目录条目典型格式：第一章 绪论………………1、1.1 背景...5
    正文标题则不会有末尾的页码编号。
    """
    return bool(_TOC_PAGE_NUM_RE.search(text.strip()))


# ═══════════════════════════════════════════════════════
# 样式 → 分类映射
# ═══════════════════════════════════════════════════════

STYLE_TO_SECTION: Dict[str, Optional[str]] = {
    # 直接映射
    "Heading 1": "MAIN_TITLE",
    "Heading 2": "SUB_TITLE",
    "Heading 3": "SUB_TITLE",
    "1 Heading 1": "MAIN_TITLE",
    "2 Heading 2": "SUB_TITLE",
    "3 Heading 3": "SUB_TITLE",
    "toc 1": "TOC",
    "toc 2": "TOC",
    "toc 3": "TOC",
    "TOC 1": "TOC",
    "TOC 2": "TOC",
    "TOC 3": "TOC",
    "TOC Heading": "TOC",
    # 需结合内容判断
    "摘要": None,
    "结论": None,
    "标题": None,
    "目录": "TOC",
}

# 中文样式名匹配
CN_STYLE_MAP = {
    "标题1": "MAIN_TITLE",
    "标题2": "SUB_TITLE",
    "标题3": "SUB_TITLE",
    "目录": "TOC",
    "摘要": None,
    "结论": None,
    "标题": None,
}


# ═══════════════════════════════════════════════════════
# 辅助判断函数
# ═══════════════════════════════════════════════════════

def _has_chinese(text: str) -> bool:
    """检查是否包含中文字符。"""
    return bool(re.search(r'[一-鿿]', text))


def _has_english(text: str) -> bool:
    """检查是否包含英文字母。"""
    return bool(re.search(r'[a-zA-Z]', text))


def _is_chapter_title(text: str) -> bool:
    """是否为 '第X章' 格式。"""
    return bool(re.match(r'^第[一二三四五六七八九十百千\d]+章', text))


def _is_numbered_subtitle(text: str) -> bool:
    """是否为编号小标题格式。"""
    for pat in SUBTITLE_PATTERNS:
        if pat.match(text):
            return True
    return False


def _is_sub_subtitle(text: str) -> bool:
    """是否为三级标题格式（如 1.1.1、2.3.4）。"""
    return bool(SUB_SUBTITLE_RE.match(text))


def _is_caption(text: str) -> bool:
    """是否为图表标注格式（如表3-1 景点数据表）。"""
    return bool(CAPTION_RE.match(text))


def _get_abstract_lang(text: str) -> SectionType:
    """根据内容推断摘要语言。"""
    if _has_chinese(text) and not _has_english(text):
        return SectionType.CN_ABSTRACT
    if _has_english(text) and not _has_chinese(text):
        return SectionType.EN_ABSTRACT
    eng_chars = sum(1 for c in text if c.isascii() and c.isalpha())
    cn_chars = sum(1 for c in text if '一' <= c <= '鿿')
    return SectionType.EN_ABSTRACT if eng_chars > cn_chars else SectionType.CN_ABSTRACT


def _check_special_section_keywords(text: str, nospace: str) -> Optional[SectionType]:
    """
    检查文本是否匹配特殊章节标题关键词。
    用于在样式名直接映射之前，先识别出摘要/声明/目录/结论/致谢/参考文献等章节。
    """
    clean = text.strip()
    clean_lower = clean.lower().rstrip('：:')  # 去掉末尾冒号（中英文）

    # 英文摘要 —— 放宽匹配：以 Abstract 开头或文本就是 Abstract
    for kw in EN_ABSTRACT_KEYWORDS:
        if clean_lower == kw.lower() or clean_lower.startswith(kw.lower() + ':') or clean_lower.startswith(kw.lower() + '：'):
            return SectionType.EN_ABSTRACT
    # 额外：clean 包含 "abstract" 且是短文本（处理 "Abstract (英文摘要)" 等变体）
    if "abstract" in clean_lower and len(clean) <= 30:
        return SectionType.EN_ABSTRACT

    if len(clean) > 15:
        return None

    # 中文摘要
    for kw in CN_ABSTRACT_KEYWORDS:
        if kw.replace(' ', '') == nospace:
            return SectionType.CN_ABSTRACT

    # 声明
    for kw in DECLARATION_KEYWORDS:
        if kw.replace(' ', '') in nospace:
            return SectionType.DECLARATION

    # 目录
    for kw in TOC_KEYWORDS:
        if kw.replace(' ', '') in nospace:
            return SectionType.TOC

    # 结论
    for kw in CONCLUSION_KEYWORDS:
        if kw.replace(' ', '') == nospace:
            return SectionType.CONCLUSION

    # 致谢
    for kw in ACKNOWLEDGEMENT_KEYWORDS:
        if kw.replace(' ', '') == nospace:
            return SectionType.ACKNOWLEDGEMENTS

    # 参考文献
    for kw in REFERENCE_KEYWORDS:
        if kw.replace(' ', '') == nospace:
            return SectionType.REFERENCES

    return None


def _classify_abstract_section(text: str) -> SectionType:
    """
    判断"摘要"段落的语言类型。
    中文摘要区域特征："摘 要"、"摘要"
    英文摘要区域特征："Abstract"（含变体如 Abstract、ABSTRACT、Abstract:、Abstract：）
    """
    clean = text.strip().replace(' ', '')
    clean_lower = text.strip().lower().rstrip('：:')

    # 英文摘要 —— 以 Abstract 开头的文本
    for kw in ("abstract",):
        if clean_lower == kw or clean_lower.startswith(kw + ':') or clean_lower.startswith(kw + '：'):
            return SectionType.EN_ABSTRACT
    if "abstract" in clean_lower and len(text.strip()) <= 30:
        return SectionType.EN_ABSTRACT

    # 中文摘要
    for kw in CN_ABSTRACT_KEYWORDS:
        if kw.replace(' ', '') == clean or kw in text.strip():
            return SectionType.CN_ABSTRACT

    return _get_abstract_lang(text)


# ═══════════════════════════════════════════════════════
# 核心分类函数
# ═══════════════════════════════════════════════════════

def classify_paragraph(
    para_info: ParagraphInfo,
    para_idx: int,
    total_non_empty: int,
    original_paragraph,  # docx Paragraph 对象（用于对齐检查）
) -> Tuple[SectionType, str]:
    """
    对单个段落进行结构分类。

    分类优先级（从高到低）：
      1. 样式名直接映射（标题1→一级标题，标题2/3→二级/三级标题，toc→目录）
      2. "摘要"样式 → 根据内容区分中英文
      3. "结论"样式 → 根据内容区分结论/参考文献/致谢
      4. "目录"样式 → 目录
      5. "标题"样式 → 图表标题或章节标题
      6. Normal 段落关键词匹配（声明、目录、摘要、封面等）
      7. Normal 段落格式匹配（章节标题格式、编号格式）
      8. 位置推断（前部居中→封面）

    Returns:
        (SectionType, 分类理由)
    """
    style_name = para_info.style_name
    clean_text = para_info.text.strip()
    clean_nospace = clean_text.replace(' ', '').replace('　', '')

    # ── 辅助: 检查是否为特殊章节标题（摘要/声明/目录/结论/致谢/参考文献） ──
    _special_section = _check_special_section_keywords(clean_text, clean_nospace)
    if _special_section:
        return _special_section, f"样式名={style_name} + 关键词={clean_text[:15]}"

    # ── 优先级1: 样式名直接映射 ──

    # 中文样式名匹配
    for cn_name, section in CN_STYLE_MAP.items():
        if cn_name in style_name:
            if section is None:
                break  # 去优先级2/3/4 处理
            if section == "MAIN_TITLE":
                return SectionType.MAIN_TITLE, f"样式名={style_name}"
            if section == "SUB_TITLE":
                if _is_sub_subtitle(clean_nospace):
                    return SectionType.SUB_SUB_TITLE, f"样式名={style_name} + 三级编号"
                return SectionType.SUB_TITLE, f"样式名={style_name}"
            if section == "TOC":
                return SectionType.TOC, f"样式名={style_name}"

    # TOC 样式
    if style_name.lower().startswith('toc') or 'toc' in style_name.lower():
        return SectionType.TOC, f"样式名={style_name}"

    # Caption 样式（Word 内置题注样式）
    if 'caption' in style_name.lower():
        return SectionType.CAPTION, f"样式名={style_name}"

    # Heading 样式（先检查是否为特殊章节标题）
    if 'Heading 1' in style_name:
        _special = _check_special_section_keywords(clean_text, clean_nospace)
        if _special:
            return _special, f"样式名={style_name} + 关键词={clean_text[:15]}"
        return SectionType.MAIN_TITLE, f"样式名={style_name}"
    if any(h in style_name for h in ('Heading 2',)):
        if _is_sub_subtitle(clean_nospace):
            return SectionType.SUB_SUB_TITLE, f"样式名={style_name} + 三级编号"
        return SectionType.SUB_TITLE, f"样式名={style_name}"
    if any(h in style_name for h in ('Heading 3',)):
        return SectionType.SUB_SUB_TITLE, f"样式名={style_name}"

    # ── 优先级2: "摘要"样式 → 中/英文摘要 ──
    if "摘要" in style_name:
        section = _classify_abstract_section(clean_text)
        return section, f"样式名={style_name} + 内容推断"

    # ── 优先级3: "结论"样式 → 结论/参考文献/致谢 ──
    if "结论" in style_name:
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

    # ── 优先级4: "目录"样式 ──
    if "目录" in style_name:
        return SectionType.TOC, f"样式名={style_name}"

    # ── 优先级5: "标题"样式 ──
    if "标题" in style_name:
        if _is_chapter_title(clean_nospace):
            return SectionType.MAIN_TITLE, f"样式名={style_name} + 章节格式"
        if _is_caption(clean_text):
            return SectionType.CAPTION, f"样式名={style_name} + 图表标注"

        # 检查摘要/致谢/结论/参考文献关键词 → 这些章节标题往往使用"标题"样式
        if len(clean_text) <= 15:
            # 中文摘要关键词
            for kw in CN_ABSTRACT_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.CN_ABSTRACT, f"样式名={style_name} + 关键词={kw}"
            # 英文摘要关键词
            for kw in EN_ABSTRACT_KEYWORDS:
                if clean_text.strip() == kw or clean_text.strip().lower() == kw.lower():
                    return SectionType.EN_ABSTRACT, f"样式名={style_name} + 关键词={kw}"
            # 目录关键词
            for kw in TOC_KEYWORDS:
                if kw.replace(' ', '') in clean_nospace:
                    return SectionType.TOC, f"样式名={style_name} + 关键词={kw}"
            # 致谢关键词
            for kw in ACKNOWLEDGEMENT_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.ACKNOWLEDGEMENTS, f"样式名={style_name} + 关键词={kw}"
            # 参考文献关键词
            for kw in REFERENCE_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.REFERENCES, f"样式名={style_name} + 关键词={kw}"
            # 结论关键词
            for kw in CONCLUSION_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.CONCLUSION, f"样式名={style_name} + 关键词={kw}"

        if len(clean_text) <= 30:
            return SectionType.SUB_TITLE, f"样式名={style_name} + 短文本"
        return SectionType.BODY, f"样式名={style_name} + 默认body"

    # ── 优先级6: Normal 段落关键词匹配 ──
    if style_name in ("Normal", "Normal (Web)", "") or style_name is None:

        # 6a: 致谢关键词（后50%位置，短文本）
        if para_idx > total_non_empty * 0.5 and len(clean_text) <= 10:
            for kw in ACKNOWLEDGEMENT_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.ACKNOWLEDGEMENTS, f"Normal + 关键词={kw}"

        # 6b: 参考文献关键词（后50%位置，短文本）
        if para_idx > total_non_empty * 0.5 and len(clean_text) <= 10:
            for kw in REFERENCE_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.REFERENCES, f"Normal + 关键词={kw}"

        # 6c: 结论关键词（后60%位置，短文本）
        if para_idx > total_non_empty * 0.6 and len(clean_text) <= 10:
            for kw in CONCLUSION_KEYWORDS:
                if kw.replace(' ', '') == clean_nospace:
                    return SectionType.CONCLUSION, f"Normal + 关键词={kw}"

        # 6d: 声明类关键词
        for kw in DECLARATION_KEYWORDS:
            if kw in clean_text and len(clean_text) <= 30:
                return SectionType.DECLARATION, f"关键词={kw}"

        # 6e: 目录关键词
        for kw in TOC_KEYWORDS:
            if kw.replace(' ', '') in clean_nospace and len(clean_text) <= 20:
                return SectionType.TOC, f"关键词={kw}"

        # 6f: 摘要关键词（短文本）
        for kw in CN_ABSTRACT_KEYWORDS:
            if kw.replace(' ', '') == clean_nospace and len(clean_text) <= 15:
                return SectionType.CN_ABSTRACT, f"关键词={kw}"
        for kw in EN_ABSTRACT_KEYWORDS:
            if clean_text.strip() == kw or clean_text.strip().lower() == kw.lower():
                return SectionType.EN_ABSTRACT, f"关键词={kw}"

        # 6g: 封面关键词（前 20% 位置，短文本）
        if para_idx < max(20, total_non_empty * 0.2):
            for kw in COVER_KEYWORDS:
                if kw.replace(' ', '') in clean_nospace and len(clean_text) <= 40:
                    return SectionType.COVER, f"前部位置 + 关键词={kw}"

        # 6h: 图表标注（如表3-1 景点数据表）
        if _is_caption(clean_text):
            return SectionType.CAPTION, f"图表标注格式={clean_text[:20]}"

        # 6i: Normal 样式 + 标题格式 → fallback
        # 原则：仅将高置信度的文本模式识别为标题，避免将列表项误判为标题
        # "第X章" 模式 —— 唯一性高，直接识别
        if _is_chapter_title(clean_text) and len(clean_text) <= 30:
            return SectionType.MAIN_TITLE, f"章节标题格式={clean_text[:20]}"

        # X.Y / X.Y.Z 编号模式 —— 需段落同时具有加粗或大字号特征
        if _is_numbered_subtitle(clean_text):
            looks_like_heading = (
                para_info.has_bold or
                (para_info.avg_font_size_pt is not None and para_info.avg_font_size_pt > 13)
            )
            if looks_like_heading and len(clean_text) <= 80:
                if _is_sub_subtitle(clean_text):
                    return SectionType.SUB_SUB_TITLE, f"三级编号格式={clean_text[:20]}"
                return SectionType.SUB_TITLE, f"编号小标题格式={clean_text[:20]}"

        # 6i: 参考文献条目（含 [J]/[D]/[C]/[M] 等文献类型标记）
        if para_idx > total_non_empty * 0.5 and re.search(r'\[[JDCM]\]', clean_text):
            return SectionType.REFERENCES, "文献条目格式"

    # ── 优先级7: 位置 + 格式推断 ──
    # 前20段，居中大字 → 封面
    if para_idx < max(20, total_non_empty * 0.2):
        alignment = _resolve_alignment(original_paragraph)
        if alignment == "居中":
            return SectionType.COVER, "前部居中段落"

    # ── 默认: 正文 ──
    return SectionType.BODY, "默认分类"


# ═══════════════════════════════════════════════════════
# 连续性传播
# ═══════════════════════════════════════════════════════

# 可传播的锚点类型（这些章节的后续正文段落归入该章节）
SECTION_ANCHORS = frozenset({
    SectionType.COVER,
    SectionType.DECLARATION,
    SectionType.CN_ABSTRACT,
    SectionType.EN_ABSTRACT,
    SectionType.TOC,
    SectionType.CONCLUSION,
    SectionType.REFERENCES,
    SectionType.ACKNOWLEDGEMENTS,
})

# 强锚点：一旦出现，COVER 段落不应覆盖当前章节上下文
# 防止声明/摘要正文中的封面关键词（如"学院""专业"）误中断传播
STRONG_ANCHORS = frozenset({
    SectionType.DECLARATION,
    SectionType.CN_ABSTRACT,
    SectionType.EN_ABSTRACT,
    SectionType.TOC,
})


def propagate_sections(
    section_map: Dict[int, Tuple[SectionType, str]],
    paragraphs: Optional[List[ParagraphInfo]] = None,
) -> Dict[int, Tuple[SectionType, str]]:
    """
    连续性传播：将紧跟章节锚点后面的正文段落也归入该章节。

    规则：
      - 遇到锚点章节（封面/声明/摘要/目录/结论/参考文献/致谢）→ 设为当前章节
      - 后续的 BODY/SUB_TITLE/SUB_SUB_TITLE 段落 → 传播当前章节
      - 遇到 MAIN_TITLE（新章节）→ 中断传播（TOC 区域除外）
      - 下一个锚点 → 更新当前章节

    TOC 区域特殊处理（目录条目和正文标题内容相同但格式要求不同）：
      - 目录条目末尾带页码（如……1），正文标题不带
      - TOC 模式下，带页码的标题 → 传播为 TOC 条目
      - TOC 模式下，无页码的标题 → 目录区域结束，正文开始

    Args:
        section_map: 原始分类 {para_idx: (SectionType, reason)}
        paragraphs: 段落列表（可选，用于 TOC 区域边界检测）

    Returns:
        传播后的分类映射
    """
    propagated = dict(section_map)
    current_section: Optional[SectionType] = None
    last_anchor_idx: int = -1

    for para_idx in sorted(section_map.keys()):
        stype, reason = section_map[para_idx]

        if stype in SECTION_ANCHORS:
            # 强锚点保护：声明/摘要/目录区域内不因封面关键词误判而中断传播
            if stype == SectionType.COVER and current_section in STRONG_ANCHORS:
                propagated[para_idx] = (current_section, f"封面误判修正(传播自{last_anchor_idx})")
            else:
                current_section = stype
                last_anchor_idx = para_idx

        elif current_section == SectionType.TOC:
            # ── TOC 区域特殊逻辑 ──
            # 目录条目与正文标题内容相同（如"第一章 绪论"），但格式要求不同。
            # 目录条目末尾带页码（……1），正文标题不带 → 用页码特征划分区域。
            if stype == SectionType.MAIN_TITLE:
                if _toc_entry_has_page_num(para_idx, paragraphs):
                    propagated[para_idx] = (SectionType.TOC, f"TOC条目(传播自{last_anchor_idx})")
                else:
                    current_section = None  # 无页码标题 → 正文区域开始
            elif stype in (SectionType.SUB_TITLE, SectionType.SUB_SUB_TITLE):
                if _toc_entry_has_page_num(para_idx, paragraphs):
                    propagated[para_idx] = (SectionType.TOC, f"TOC条目(传播自{last_anchor_idx})")
                else:
                    current_section = None  # 无页码标题 → 正文区域开始
            elif stype == SectionType.BODY:
                # 安全网：长正文段落不可能出现在目录中
                para = _get_para(para_idx, paragraphs)
                if para is not None and para.char_count > 100:
                    current_section = None  # 正文区域已开始
                else:
                    propagated[para_idx] = (SectionType.TOC, f"传播自{last_anchor_idx}")

        elif stype == SectionType.MAIN_TITLE:
            current_section = None  # 新章开始，中断传播（非 TOC 模式）
        elif stype in (SectionType.BODY, SectionType.SUB_TITLE, SectionType.SUB_SUB_TITLE):
            if current_section is not None:
                propagated[para_idx] = (current_section, f"传播自{last_anchor_idx}")

    return propagated


def _get_para(
    para_idx: int,
    paragraphs: Optional[List[ParagraphInfo]],
) -> Optional[ParagraphInfo]:
    """从段落列表中按 index 查找段落。"""
    if paragraphs is None:
        return None
    for p in paragraphs:
        if p.index == para_idx:
            return p
    return None


def _toc_entry_has_page_num(
    para_idx: int,
    paragraphs: Optional[List[ParagraphInfo]],
) -> bool:
    """检查段落是否具有目录页码特征（末尾带点线+数字）。"""
    para = _get_para(para_idx, paragraphs)
    if para is None:
        return False
    return _has_toc_page_number(para.text)


# ═══════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════

def classify_all(
    doc,
    paragraphs: List[ParagraphInfo],
    page_map: Dict[int, int],
) -> List[ParagraphInfo]:
    """
    对文档所有段落进行分类，并设置 page 和 section 信息。

    Args:
        doc: python-docx Document 对象
        paragraphs: read_document() 返回的段落列表
        page_map: calculate_page_numbers() 返回的页码映射

    Returns:
        已分类的 ParagraphInfo 列表（原地修改并返回）
    """
    if not paragraphs:
        return paragraphs

    total_non_empty = len(paragraphs)

    # 第一遍：逐段分类
    section_map: Dict[int, Tuple[SectionType, str]] = {}
    for p in paragraphs:
        # 找到对应的原始 docx 段落对象
        original_para = doc.paragraphs[p.index] if p.index < len(doc.paragraphs) else None
        if original_para is None:
            p.section_type = SectionType.BODY
            p.section_reason = "原始段落缺失"
            continue

        stype, reason = classify_paragraph(p, p.index, total_non_empty, original_para)
        section_map[p.index] = (stype, reason)

    # 第二遍：连续性传播
    section_map = propagate_sections(section_map, paragraphs)

    # 第三遍：应用到段落对象
    for p in paragraphs:
        if p.index in section_map:
            p.section_type, p.section_reason = section_map[p.index]
        else:
            p.section_type = SectionType.BODY
            p.section_reason = "漏网之鱼"

    # 第四遍：章节上下文追踪 —— 记录每个段落所属的一级/二级标题
    # 遇到独立章节（结论/参考文献/致谢）时重置上下文，避免错误继承上一章的标题
    CHAPTER_BOUNDARY = frozenset({
        SectionType.CONCLUSION, SectionType.REFERENCES, SectionType.ACKNOWLEDGEMENTS,
    })
    current_main: str = ""
    current_sub: str = ""

    for p in sorted(paragraphs, key=lambda p: p.index):
        if p.section_type == SectionType.MAIN_TITLE:
            current_main = p.text[:60]
            current_sub = ""
        elif p.section_type == SectionType.SUB_TITLE:
            current_sub = p.text[:60]
        elif p.section_type in CHAPTER_BOUNDARY:
            current_main = ""
            current_sub = ""

        parts: List[str] = []
        if current_main:
            parts.append(current_main)
        if current_sub:
            parts.append(current_sub)
        p.chapter = " → ".join(parts)

    # 第五遍：章节顺序修正 —— 论文结构 封面→声明→摘要→目录→正文→结论→参考文献→致谢
    # 不会交叉出现。修正因关键词重叠导致的错分（如声明文本含"学院"被错判为封面）。
    _enforce_section_order(paragraphs)

    return paragraphs


def _enforce_section_order(paragraphs: List[ParagraphInfo]) -> None:
    """
    确保论文前置章节不交叉。
    论文结构严格顺序：封面 → 声明 → 摘要 → 目录 → 正文。

    问题场景：声明正文含"学院""专业"等封面关键词，被错判为封面；
    封面关键词在声明/摘要区域误匹配。
    """
    # 找到第一个非封面段落的位置（声明/摘要/目录的起始）
    first_non_cover = len(paragraphs) + 1
    for p in paragraphs:
        if p.section_type in (SectionType.DECLARATION, SectionType.CN_ABSTRACT,
                               SectionType.EN_ABSTRACT, SectionType.TOC):
            first_non_cover = min(first_non_cover, p.index)

    if first_non_cover > len(paragraphs):
        return  # 没有找到声明/摘要，无需修正

    # 找到声明/摘要/目录区域中最后一个锚点段落的 index，之后才是正文
    # 这样可以保护声明正文区域的段落不被错误改判
    last_prebody_anchor = first_non_cover
    for p in paragraphs:
        if p.section_type in (SectionType.DECLARATION, SectionType.CN_ABSTRACT,
                               SectionType.EN_ABSTRACT, SectionType.TOC):
            last_prebody_anchor = max(last_prebody_anchor, p.index)

    # 修正封面错分：只有在声明/摘要区域之前（< first_non_cover）的 COVER 段落才保留
    # 声明区域内部的 COVER 改为对应章节类型（传播已处理），而非统一改为 BODY
    for p in paragraphs:
        if p.section_type == SectionType.COVER and p.index >= first_non_cover:
            # 声明/摘要区域内的 COVER 误判 → 改为 BODY，由传播处理
            p.section_type = SectionType.BODY
            p.section_reason = f"顺序修正: 封面不应出现在 index={first_non_cover} 之后"


def group_by_section(paragraphs: List[ParagraphInfo]) -> Dict[SectionType, List[ParagraphInfo]]:
    """
    将分类后的段落按章节类型分组。

    Returns:
        {SectionType: [ParagraphInfo, ...]}
    """
    groups: Dict[SectionType, List[ParagraphInfo]] = {}
    for p in paragraphs:
        stype = p.section_type
        if stype not in groups:
            groups[stype] = []
        groups[stype].append(p)
    return groups
