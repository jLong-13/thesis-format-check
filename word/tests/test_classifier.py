"""
段落结构分类器测试。

覆盖:
  - 各 SectionType 的关键词/样式识别
  - 样式名映射（Heading/Caption/toc/中文样式名）
  - 连续性传播逻辑
  - 边界情况（空段落、混合语言、位置推断）
  - Regression: Heading 1 的 Abstract → EN_ABSTRACT
"""
from __future__ import annotations

import pytest
from core.models import SectionType
from core.section_classifier import (
    classify_paragraph, classify_all, group_by_section,
    propagate_sections, _check_special_section_keywords,
    _is_caption, _has_toc_page_number, _toc_entry_has_page_num,
)
from tests.conftest import (
    make_para, MockDocxParagraph,
    cover_para, cn_abstract_title_para, en_abstract_title_para,
    body_para, heading1_para, caption_para,
)


# ═══════════════════════════════════════════════
# _is_caption 辅助函数
# ═══════════════════════════════════════════════

class TestIsCaption:
    def test_table_caption(self):
        assert _is_caption("表3-1 景点数据表")

    def test_figure_caption(self):
        assert _is_caption("图2-1 系统架构图")

    def test_dot_separator(self):
        assert _is_caption("表1.1 测试数据")

    def test_fullwidth_separator(self):
        assert _is_caption("表3\uff0e1 数据")   # U+FF0E fullwidth full stop

    def test_not_caption_plain_text(self):
        assert not _is_caption("这是一段正文")

    def test_not_caption_table_content(self):
        assert not _is_caption("表格内容行")

    def test_not_caption_figure_content(self):
        assert not _is_caption("图表展示")

    def test_not_caption_no_separator(self):
        assert not _is_caption("表31 数据")  # 无连字符

    def test_not_caption_no_number(self):
        assert not _is_caption("表 数据")  # 无编号


# ═══════════════════════════════════════════════
# _has_toc_page_number 辅助函数
# ═══════════════════════════════════════════════

class TestTOCTextPattern:
    """目录页码检测测试"""

    def test_dots_with_number(self):
        assert _has_toc_page_number("第一章 绪论………………1")

    def test_ellipsis_with_number(self):
        assert _has_toc_page_number("1.1 研究背景……5")

    def test_spaces_with_number(self):
        assert _has_toc_page_number("第二章 文献综述    10")

    def test_mixed_dots_and_spaces(self):
        assert _has_toc_page_number("1.2.3 具体方法...  15")

    def test_middle_dot_with_number(self):
        assert _has_toc_page_number("第三章 系统设计········25")

    def test_no_page_number(self):
        assert not _has_toc_page_number("第一章 绪论")

    def test_number_without_separator(self):
        """单独的数字不是页码模式（分隔符至少2个字符）"""
        assert not _has_toc_page_number("第一章 绪论1")

    def test_body_text(self):
        assert not _has_toc_page_number("这是一段正文内容，包含很多文字")

    def test_body_with_number(self):
        """正文中出现的数字不应被误判"""
        assert not _has_toc_page_number("本研究涉及100个样本")


# ═══════════════════════════════════════════════
# _check_special_section_keywords
# ═══════════════════════════════════════════════

class TestSpecialSectionKeywords:
    def test_abstract_en(self):
        assert _check_special_section_keywords("Abstract", "Abstract") == SectionType.EN_ABSTRACT

    def test_abstract_en_lowercase(self):
        assert _check_special_section_keywords("abstract", "abstract") == SectionType.EN_ABSTRACT

    def test_abstract_en_uppercase(self):
        assert _check_special_section_keywords("ABSTRACT", "ABSTRACT") == SectionType.EN_ABSTRACT

    def test_abstract_cn(self):
        assert _check_special_section_keywords("摘要", "摘要") == SectionType.CN_ABSTRACT

    def test_abstract_cn_spaced(self):
        assert _check_special_section_keywords("摘 要", "摘要") == SectionType.CN_ABSTRACT

    def test_declaration(self):
        assert _check_special_section_keywords("独创性声明", "独创性声明") == SectionType.DECLARATION

    def test_toc(self):
        assert _check_special_section_keywords("目录", "目录") == SectionType.TOC

    def test_conclusion(self):
        assert _check_special_section_keywords("结论", "结论") == SectionType.CONCLUSION

    def test_acknowledgements(self):
        assert _check_special_section_keywords("致谢", "致谢") == SectionType.ACKNOWLEDGEMENTS

    def test_references(self):
        assert _check_special_section_keywords("参考文献", "参考文献") == SectionType.REFERENCES

    def test_too_long(self):
        assert _check_special_section_keywords("这是一个很长很长的摘要文本超过了15个字符", "") is None

    def test_not_special(self):
        assert _check_special_section_keywords("普通正文", "普通正文") is None


# ═══════════════════════════════════════════════
# classify_paragraph — 各章节类型
# ═══════════════════════════════════════════════

class TestClassifyAbstract:
    """摘要分类测试"""

    def test_cn_abstract_normal(self):
        p = make_para(text="摘要", style_name="Normal")
        st, _ = classify_paragraph(p, 0, 50, MockDocxParagraph())
        assert st == SectionType.CN_ABSTRACT

    def test_cn_abstract_spaced(self):
        p = make_para(text="摘  要", style_name="Normal")
        st, _ = classify_paragraph(p, 0, 50, MockDocxParagraph())
        assert st == SectionType.CN_ABSTRACT

    def test_en_abstract_normal(self):
        p = make_para(text="Abstract", style_name="Normal")
        st, _ = classify_paragraph(p, 30, 50, MockDocxParagraph())
        assert st == SectionType.EN_ABSTRACT

    def test_en_abstract_normal_lowercase(self):
        p = make_para(text="abstract", style_name="Normal")
        st, _ = classify_paragraph(p, 30, 50, MockDocxParagraph())
        assert st == SectionType.EN_ABSTRACT  # 修复后应支持大小写不敏感

    def test_en_abstract_summary_style(self):
        p = make_para(text="Abstract", style_name="摘要")
        st, _ = classify_paragraph(p, 30, 50, MockDocxParagraph())
        assert st == SectionType.EN_ABSTRACT


class TestClassifyHeading:
    """标题分类测试 — 回归: Abstract + Heading 1 不应为 MAIN_TITLE"""

    def test_heading1_abstract_is_en_abstract(self):
        p = make_para(text="Abstract", style_name="Heading 1", bold=True, font_size_pt=16, font_name="Times New Roman")
        st, _ = classify_paragraph(p, 30, 100, MockDocxParagraph())
        assert st == SectionType.EN_ABSTRACT

    def test_heading1_cn_abstract_is_cn_abstract(self):
        p = make_para(text="摘要", style_name="Heading 1", bold=True, font_size_pt=16, font_name="黑体")
        st, _ = classify_paragraph(p, 20, 100, MockDocxParagraph())
        assert st == SectionType.CN_ABSTRACT

    def test_heading1_normal_chapter_is_main_title(self):
        p = make_para(text="第一章 绪论", style_name="Heading 1", bold=True, font_size_pt=16, font_name="宋体")
        st, _ = classify_paragraph(p, 40, 100, MockDocxParagraph())
        assert st == SectionType.MAIN_TITLE

    def test_heading1_declaration(self):
        p = make_para(text="独创性声明", style_name="Heading 1", bold=True)
        st, _ = classify_paragraph(p, 5, 100, MockDocxParagraph())
        assert st == SectionType.DECLARATION

    def test_heading1_references(self):
        p = make_para(text="参考文献", style_name="Heading 1", bold=True)
        st, _ = classify_paragraph(p, 80, 100, MockDocxParagraph())
        assert st == SectionType.REFERENCES

    def test_heading2_subtitle(self):
        p = make_para(text="1.1 研究背景", style_name="Heading 2", bold=True, font_size_pt=15)
        st, _ = classify_paragraph(p, 50, 100, MockDocxParagraph())
        assert st == SectionType.SUB_TITLE

    def test_heading3_sub_subtitle(self):
        p = make_para(text="1.1.1 具体问题", style_name="Heading 3", bold=True)
        st, _ = classify_paragraph(p, 60, 100, MockDocxParagraph())
        assert st == SectionType.SUB_SUB_TITLE

    def test_biaoti_style_abstract_keyword(self):
        p = make_para(text="摘要", style_name="标题", bold=True)
        st, _ = classify_paragraph(p, 20, 100, MockDocxParagraph())
        assert st == SectionType.CN_ABSTRACT

    def test_biaoti_style_en_abstract_keyword(self):
        p = make_para(text="Abstract", style_name="标题", bold=True)
        st, _ = classify_paragraph(p, 30, 100, MockDocxParagraph())
        assert st == SectionType.EN_ABSTRACT


class TestClassifyCaption:
    """图表标注分类"""

    def test_caption_style(self):
        p = make_para(text="表3-1 景点数据表", style_name="Caption")
        st, _ = classify_paragraph(p, 50, 100, MockDocxParagraph())
        assert st == SectionType.CAPTION

    def test_biaoti_style_table_caption(self):
        p = make_para(text="表3-1 数据表", style_name="标题")
        st, _ = classify_paragraph(p, 50, 100, MockDocxParagraph())
        assert st == SectionType.CAPTION

    def test_biaoti_style_figure_caption(self):
        p = make_para(text="图2.1 架构图", style_name="标题")
        st, _ = classify_paragraph(p, 55, 100, MockDocxParagraph())
        assert st == SectionType.CAPTION

    def test_normal_style_table_caption(self):
        p = make_para(text="表3-1 数据表", style_name="Normal")
        st, _ = classify_paragraph(p, 50, 100, MockDocxParagraph())
        assert st == SectionType.CAPTION

    def test_normal_style_figure_caption(self):
        p = make_para(text="图2.1 架构图", style_name="Normal")
        st, _ = classify_paragraph(p, 55, 100, MockDocxParagraph())
        assert st == SectionType.CAPTION

    def test_not_caption_plain(self):
        p = make_para(text="这是一段普通正文", style_name="Normal")
        st, _ = classify_paragraph(p, 50, 100, MockDocxParagraph())
        assert st == SectionType.BODY  # 无特殊内容 → BODY

    def test_not_caption_library(self):
        p = make_para(text="图书馆介绍", style_name="Normal")
        st, _ = classify_paragraph(p, 50, 100, MockDocxParagraph())
        assert st == SectionType.BODY  # "图"开头但不是标题


class TestClassifyCover:
    """封面分类"""

    def test_cover_keyword(self):
        p = make_para(text="毕业设计（论文）", style_name="Normal", font_size_pt=22, bold=True, font_name="黑体")
        st, _ = classify_paragraph(p, 0, 50, MockDocxParagraph())
        assert st == SectionType.COVER

    def test_cover_front_centered(self):
        p = make_para(text="学校名称", style_name="Normal", alignment="居中", font_size_pt=22, font_name="黑体")
        st, _ = classify_paragraph(p, 3, 100, MockDocxParagraph(alignment=1))
        assert st == SectionType.COVER


class TestClassifyDeclaration:
    """声明分类"""

    def test_declaration_keyword(self):
        p = make_para(text="独创性声明", style_name="Normal")
        st, _ = classify_paragraph(p, 10, 100, MockDocxParagraph())
        assert st == SectionType.DECLARATION


class TestClassifyTOC:
    """目录分类"""

    def test_toc_keyword(self):
        p = make_para(text="目录", style_name="Normal")
        st, _ = classify_paragraph(p, 30, 100, MockDocxParagraph())
        assert st == SectionType.TOC

    def test_toc_style(self):
        p = make_para(text="第一章 绪论", style_name="TOC 1")
        st, _ = classify_paragraph(p, 30, 100, MockDocxParagraph())
        assert st == SectionType.TOC

    def test_toc_style_cn(self):
        p = make_para(text="第一章 绪论", style_name="目录 1")
        st, _ = classify_paragraph(p, 30, 100, MockDocxParagraph())
        assert st == SectionType.TOC


class TestClassifyReferencesAndConclusion:
    """参考文献和结论分类"""

    def test_references_late_position(self):
        p = make_para(text="参考文献", style_name="Normal")
        st, _ = classify_paragraph(p, 80, 100, MockDocxParagraph())
        assert st == SectionType.REFERENCES

    def test_conclusion_late_position(self):
        p = make_para(text="结论", style_name="Normal")
        st, _ = classify_paragraph(p, 80, 100, MockDocxParagraph())
        assert st == SectionType.CONCLUSION

    def test_acknowledgements_late_position(self):
        p = make_para(text="致谢", style_name="Normal")
        st, _ = classify_paragraph(p, 80, 100, MockDocxParagraph())
        assert st == SectionType.ACKNOWLEDGEMENTS


# ═══════════════════════════════════════════════
# 连续性传播
# ═══════════════════════════════════════════════

class TestPropagation:
    """连续性传播逻辑测试"""

    def test_body_after_abstract_propagated(self):
        section_map = {
            0: (SectionType.COVER, "关键词"),
            5: (SectionType.CN_ABSTRACT, "关键词"),
            6: (SectionType.BODY, "默认"),
            7: (SectionType.BODY, "默认"),
            10: (SectionType.EN_ABSTRACT, "关键词"),
            11: (SectionType.BODY, "默认"),
            12: (SectionType.BODY, "默认"),
            15: (SectionType.MAIN_TITLE, "格式"),
            16: (SectionType.BODY, "默认"),
        }
        result = propagate_sections(section_map)
        assert result[6][0] == SectionType.CN_ABSTRACT
        assert result[7][0] == SectionType.CN_ABSTRACT
        assert result[11][0] == SectionType.EN_ABSTRACT
        assert result[12][0] == SectionType.EN_ABSTRACT
        # MAIN_TITLE breaks propagation
        assert result[15][0] == SectionType.MAIN_TITLE
        assert result[16][0] == SectionType.BODY  # 不传播

    def test_main_title_breaks_propagation(self):
        section_map = {
            10: (SectionType.CN_ABSTRACT, "关键词"),
            11: (SectionType.BODY, "默认"),
            12: (SectionType.MAIN_TITLE, "格式"),
            13: (SectionType.BODY, "默认"),
        }
        result = propagate_sections(section_map)
        assert result[11][0] == SectionType.CN_ABSTRACT
        assert result[13][0] == SectionType.BODY  # 不传播到 MAIN_TITLE 后面

    def test_caption_not_propagated_as_body(self):
        """CAPTION 不应该被传播覆盖"""
        section_map = {
            50: (SectionType.CAPTION, "标注"),
            51: (SectionType.BODY, "默认"),
        }
        result = propagate_sections(section_map)
        assert result[50][0] == SectionType.CAPTION  # CAPTION 保持原样
        assert result[51][0] == SectionType.BODY  # BODY 没有 anchor 不传播


# ═══════════════════════════════════════════════
# TOC 区域传播（目录与正文标题区分）
# ═══════════════════════════════════════════════

class TestTOCRegionPropagation:
    """目录区域传播：目录条目带页码 → 保持 TOC；无页码标题 → 正文边界"""

    def _para_list(self, entries):
        """从 (index, text, ...) 构建 ParagraphInfo 列表。"""
        result = []
        for entry in entries:
            idx = entry[0]
            text = entry[1]
            char_count = entry[2] if len(entry) > 2 else len(text.replace(' ', ''))
            result.append(make_para(text=text, index=idx, char_count=char_count))
        return result

    def test_toc_entry_with_page_number_stays_toc(self):
        """带页码的 MAIN_TITLE → 传播为 TOC"""
        section_map = {
            10: (SectionType.TOC, "目录关键词"),
            11: (SectionType.MAIN_TITLE, "章节标题格式=第一章 绪论………………1"),
            12: (SectionType.SUB_TITLE, "编号小标题格式=1.1 背景……2"),
            13: (SectionType.SUB_SUB_TITLE, "三级编号格式=1.1.1 细节……3"),
        }
        paras = self._para_list([
            (10, "目录", 2),
            (11, "第一章 绪论………………1", 12),
            (12, "1.1 背景……2", 10),
            (13, "1.1.1 细节……3", 12),
        ])
        result = propagate_sections(section_map, paras)
        # 目录条目保持为 TOC
        assert result[11][0] == SectionType.TOC, f"Expected TOC, got {result[11][0]}"
        assert result[12][0] == SectionType.TOC
        assert result[13][0] == SectionType.TOC

    def test_heading_without_page_number_ends_toc(self):
        """无页码的 MAIN_TITLE → 结束 TOC 传播，正文开始"""
        section_map = {
            10: (SectionType.TOC, "目录关键词"),
            11: (SectionType.MAIN_TITLE, "章节标题格式=第一章 绪论"),
            12: (SectionType.BODY, "默认"),
        }
        paras = self._para_list([
            (10, "目录", 2),
            (11, "第一章 绪论", 6),       # 无页码
            (12, "正文段落内容" * 5, 30),  # 正文
        ])
        result = propagate_sections(section_map, paras)
        # 无页码标题 → 正文区域，不传播为 TOC
        assert result[11][0] == SectionType.MAIN_TITLE
        assert result[12][0] == SectionType.BODY

    def test_subtitle_without_page_number_ends_toc(self):
        """无页码的 SUB_TITLE → 结束 TOC 传播"""
        section_map = {
            10: (SectionType.TOC, "目录关键词"),
            11: (SectionType.SUB_TITLE, "编号小标题格式=1.1 背景"),
            12: (SectionType.BODY, "默认"),
        }
        paras = self._para_list([
            (10, "目录", 2),
            (11, "1.1 背景", 6),          # 无页码
            (12, "正文段落内容" * 5, 30),
        ])
        result = propagate_sections(section_map, paras)
        assert result[11][0] == SectionType.SUB_TITLE
        assert result[12][0] == SectionType.BODY

    def test_long_body_ends_toc(self):
        """长正文段落（>100字符）→ 结束 TOC 传播（安全网）"""
        section_map = {
            10: (SectionType.TOC, "目录关键词"),
            11: (SectionType.BODY, "默认"),
            12: (SectionType.MAIN_TITLE, "章节标题格式=第一章 绪论"),
        }
        # body 段落超过 100 字符
        long_body = "正文内容" * 30  # ~120 chars
        paras = self._para_list([
            (10, "目录", 2),
            (11, long_body, len(long_body.replace(' ', ''))),
            (12, "第一章 绪论", 6),
        ])
        result = propagate_sections(section_map, paras)
        # 长 body 结束 TOC 传播 → 后续 MAIN_TITLE 保持原样
        assert result[11][0] == SectionType.BODY  # 未被传播（长文本跳出 TOC）
        assert result[12][0] == SectionType.MAIN_TITLE

    def test_short_body_in_toc_stays_toc(self):
        """短正文段落（≤100字符）在 TOC 区域内 → 传播为 TOC"""
        section_map = {
            10: (SectionType.TOC, "目录关键词"),
            11: (SectionType.BODY, "默认"),  # 目录中的空行/短注释
            12: (SectionType.MAIN_TITLE, "章节标题格式=第一章 绪论……1"),
        }
        paras = self._para_list([
            (10, "目录", 2),
            (11, "", 0),
            (12, "第一章 绪论……1", 12),
        ])
        result = propagate_sections(section_map, paras)
        assert result[11][0] == SectionType.TOC
        assert result[12][0] == SectionType.TOC

    def test_normal_propagation_unchanged(self):
        """非 TOC 上下文：传播逻辑完全不变"""
        section_map = {
            0: (SectionType.CN_ABSTRACT, "关键词"),
            1: (SectionType.BODY, "默认"),
            2: (SectionType.MAIN_TITLE, "格式"),
            3: (SectionType.BODY, "默认"),
        }
        result = propagate_sections(section_map)
        # CN_ABSTRACT 传播到 BODY
        assert result[1][0] == SectionType.CN_ABSTRACT
        # MAIN_TITLE 中断传播
        assert result[2][0] == SectionType.MAIN_TITLE
        assert result[3][0] == SectionType.BODY


# ═══════════════════════════════════════════════
# classify_all 集成
# ═══════════════════════════════════════════════

class TestClassifyAll:
    """classify_all 完整流程（模拟场景）"""

    def test_empty_document(self):
        """空文档测试"""
        class MockDoc:
            paragraphs = []
        result = classify_all(MockDoc(), [], {})
        assert result == []

    def test_minimal_abstract_document(self):
        """最小化摘要文档分类"""
        class MockDoc:
            paragraphs = [MockDocxParagraph(3)] * 100  # 两端对齐，避免居中误判

        paras = [
            cn_abstract_title_para(index=25),
            body_para(text="这是中文摘要正文内容，包含足够多的字符以通过验证。", index=26),
            en_abstract_title_para(index=29),
            body_para(text="This is the English abstract body text with sufficient content.", index=30),
        ]

        result = classify_all(MockDoc(), paras, {})
        types = {p.index: p.section_type for p in result}
        assert types[25] == SectionType.CN_ABSTRACT
        assert types[26] == SectionType.CN_ABSTRACT  # 传播
        assert types[29] == SectionType.EN_ABSTRACT
        assert types[30] == SectionType.EN_ABSTRACT  # 传播

    def test_section_grouping(self):
        """group_by_section 功能"""
        class MockDoc:
            paragraphs = [MockDocxParagraph(3)] * 100  # 两端对齐，避免误判居中

        paras = [
            cn_abstract_title_para(index=25),
            body_para(text="中文摘要正文", index=26),
            en_abstract_title_para(index=29),
        ]
        result = classify_all(MockDoc(), paras, {})
        groups = group_by_section(result)
        assert SectionType.CN_ABSTRACT in groups
        assert SectionType.EN_ABSTRACT in groups
        assert len(groups[SectionType.CN_ABSTRACT]) >= 1
