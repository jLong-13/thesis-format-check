"""
检查器测试。

覆盖:
  - BaseChecker 原子断言方法
  - 各章节检查器核心逻辑
  - 边界条件（空段落、缺失章节、borderline字号）
  - 字体别名匹配
  - 章节缺失检测
"""
from __future__ import annotations

import pytest
from core.models import (
    ParagraphInfo, RunInfo, CheckResult, SectionType, Severity,
    pt_to_chinese, font_matches,
)
from core.checker_base import BaseChecker
from checkers.cover import CoverChecker
from checkers.cn_abstract import CNAbstractChecker
from checkers.en_abstract import ENAbstractChecker
from checkers.body import BodyChecker
from checkers.heading import HeadingChecker
from checkers.conclusion import ConclusionChecker
from checkers.references import ReferencesChecker
from checkers.acknowledgements import AcknowledgementsChecker
from checkers.toc import TOCChecker
from checkers.caption import CaptionChecker
from checkers import get_checker

from tests.conftest import (
    make_para, make_run,
    cover_para, cn_abstract_title_para, en_abstract_title_para,
    body_para, heading1_para, caption_para,
)


# ═══════════════════════════════════════════════
# BaseChecker 断言方法
# ═══════════════════════════════════════════════

class TestBaseChecker:
    """BaseChecker 原子断言"""

    def _new_checker(self):
        class DummyChecker(BaseChecker):
            SECTION = SectionType.BODY
        return DummyChecker()

    def test_font_name_pass(self):
        c = self._new_checker()
        p = make_para(font_name="宋体", text="正文")
        results = c.assert_font_name(p, "宋体", "正文")
        assert len(results) == 0

    def test_font_name_fail(self):
        c = self._new_checker()
        p = make_para(font_name="黑体", text="正文")
        results = c.assert_font_name(p, "宋体", "正文")
        assert len(results) > 0
        assert "宋体" in results[0].message

    def test_font_name_alias_pass(self):
        c = self._new_checker()
        p = make_para(font_name="SimSun", text="正文")
        results = c.assert_font_name(p, "宋体", "正文")
        assert len(results) == 0  # SimSun 是宋体别名

    def test_font_name_tnr_alias_pass(self):
        c = self._new_checker()
        p = make_para(font_name="Times New Roman", text="Abstract")
        results = c.assert_font_name(p, "Times New Roman", "英文摘要")
        assert len(results) == 0

    def test_font_name_none(self):
        c = self._new_checker()
        p = make_para(font_name="", text="正文")
        results = c.assert_font_name(p, "宋体", "正文")
        assert len(results) > 0

    def test_font_size_pass(self):
        c = self._new_checker()
        p = make_para(font_size_pt=12.0, text="正文")
        results = c.assert_font_size(p, 12.0, "正文")
        assert len(results) == 0

    def test_font_size_within_tolerance(self):
        c = self._new_checker()
        p = make_para(font_size_pt=12.3, text="正文")
        results = c.assert_font_size(p, 12.0, "正文", tolerance=0.5)
        assert len(results) == 0

    def test_font_size_exceeds_tolerance(self):
        c = self._new_checker()
        p = make_para(font_size_pt=13.0, text="正文")
        results = c.assert_font_size(p, 12.0, "正文", tolerance=0.5)
        assert len(results) > 0

    def test_font_size_none(self):
        c = self._new_checker()
        p = make_para(font_size_pt=None, text="正文")
        results = c.assert_font_size(p, 12.0, "正文")
        assert len(results) == 0  # None 跳过

    def test_bold_pass(self):
        c = self._new_checker()
        p = make_para(bold=False, text="正文")
        results = c.assert_bold(p, False, "正文")
        assert len(results) == 0

    def test_bold_fail(self):
        c = self._new_checker()
        p = make_para(bold=True, text="标题")
        results = c.assert_bold(p, False, "标题")
        assert len(results) > 0

    def test_alignment_pass(self):
        c = self._new_checker()
        p = make_para(alignment="居中", text="标题")
        results = c.assert_alignment(p, "居中", "标题")
        assert len(results) == 0

    def test_alignment_fail(self):
        c = self._new_checker()
        p = make_para(alignment="靠左", text="标题")
        results = c.assert_alignment(p, "居中", "标题")
        assert len(results) > 0

    def test_line_spacing_pass(self):
        c = self._new_checker()
        p = make_para(line_spacing_rule="固定值", line_spacing_value=20.0, text="正文")
        results = c.assert_line_spacing(p, "固定值", 20.0, "正文")
        assert len(results) == 0

    def test_line_spacing_rule_wrong(self):
        c = self._new_checker()
        p = make_para(line_spacing_rule="单倍行距", line_spacing_value=1.0, text="正文")
        results = c.assert_line_spacing(p, "固定值", 20.0, "正文")
        assert len(results) > 0

    def test_line_spacing_value_wrong(self):
        c = self._new_checker()
        p = make_para(line_spacing_rule="固定值", line_spacing_value=30.0, text="正文")
        results = c.assert_line_spacing(p, "固定值", 20.0, "正文")
        assert len(results) > 0

    def test_first_line_indent_pass(self):
        c = self._new_checker()
        p = make_para(first_line_indent_mm=7.0, text="正文")
        results = c.assert_first_line_indent(p, "正文")
        assert len(results) == 0

    def test_first_line_indent_none(self):
        c = self._new_checker()
        p = make_para(first_line_indent_mm=None, text="正文")
        results = c.assert_first_line_indent(p, "正文")
        assert len(results) > 0

    def test_first_line_indent_too_small(self):
        c = self._new_checker()
        p = make_para(first_line_indent_mm=3.0, text="正文")
        results = c.assert_first_line_indent(p, "正文")
        assert len(results) > 0

    def test_first_line_indent_too_large(self):
        c = self._new_checker()
        p = make_para(first_line_indent_mm=15.0, text="正文")
        results = c.assert_first_line_indent(p, "正文")
        assert len(results) > 0

    def test_non_empty_pass(self):
        c = self._new_checker()
        p = make_para(text="有内容")
        results = c.assert_non_empty(p, "标题", "标题")
        assert len(results) == 0

    def test_non_empty_fail(self):
        c = self._new_checker()
        p = make_para(text="")
        results = c.assert_non_empty(p, "内容", "内容")
        assert len(results) > 0

    def test_keyword_count_pass(self):
        c = self._new_checker()
        p = make_para(text="关键词：A；B；C；D")
        results = c.assert_keyword_count(p, "A；B；C；D", "摘要", 3, 5, "；")
        assert len(results) == 0

    def test_keyword_count_too_few(self):
        c = self._new_checker()
        p = make_para(text="关键词：A；B")
        results = c.assert_keyword_count(p, "A；B", "摘要", 3, 5, "；")
        assert len(results) > 0

    def test_keyword_count_too_many(self):
        c = self._new_checker()
        p = make_para(text="关键词：A；B；C；D；E；F")
        results = c.assert_keyword_count(p, "A；B；C；D；E；F", "摘要", 3, 5, "；")
        assert len(results) > 0

    def test_heading_format_combo(self):
        c = self._new_checker()
        p = make_para(text="标题", alignment="居中", font_size_pt=16, bold=True, font_name="宋体", first_line_indent_mm=None)
        results = c.check_heading_format(p, "测试标题", "宋体", 16.0, "居中")
        assert len(results) == 0  # 全部通过

    def test_body_format_combo(self):
        c = self._new_checker()
        p = make_para(text="正文内容", alignment="两端对齐", font_size_pt=12, bold=False, font_name="宋体",
                      first_line_indent_mm=7.0, line_spacing_rule="固定值", line_spacing_value=20.0)
        results = c.check_body_format(p, "测试正文", "宋体", 12.0)
        assert len(results) == 0

    def test_char_count_range_pass(self):
        c = self._new_checker()
        p = make_para(text="A" * 500)
        results = c.assert_char_count_range(p, 400, 600, "摘要")
        assert len(results) == 0

    def test_char_count_range_too_few(self):
        c = self._new_checker()
        p = make_para(text="A" * 200)
        results = c.assert_char_count_range(p, 400, 600, "摘要")
        assert len(results) > 0

    def test_char_count_range_too_many(self):
        c = self._new_checker()
        p = make_para(text="A" * 800)
        results = c.assert_char_count_range(p, 400, 600, "摘要")
        assert len(results) > 0


# ═══════════════════════════════════════════════
# 各章节检查器
# ═══════════════════════════════════════════════

class TestCoverChecker:
    def test_empty_paras_missing(self):
        checker = CoverChecker()
        results = checker.check([])
        assert len(results) == 1
        assert "未检测到" in results[0].message


class TestCNAbstractChecker:
    def test_empty_paras_missing(self):
        checker = CNAbstractChecker()
        results = checker.check([])
        assert len(results) == 1
        assert "未检测到" in results[0].message

    def test_structure_parsing(self):
        checker = CNAbstractChecker()
        paras = [
            make_para(text="摘要", index=0, alignment="居中", font_size_pt=16, bold=True, font_name="黑体", first_line_indent_mm=None),
            make_para(text="正文内容" * 20, index=1, font_size_pt=12, font_name="宋体"),
            make_para(text="关键词：A；B；C；D", index=2, font_size_pt=12, font_name="宋体"),
        ]
        heading, body, kw = checker._parse_structure(paras)
        assert heading is not None
        assert len(body) == 1
        assert kw is not None


class TestENAbstractChecker:
    def test_empty_paras_missing(self):
        checker = ENAbstractChecker()
        results = checker.check([])
        assert len(results) == 1
        assert "未检测到" in results[0].message

    def test_structure_parsing(self):
        checker = ENAbstractChecker()
        paras = [
            make_para(text="Abstract", index=0, alignment="居中", font_size_pt=16, bold=True, font_name="Times New Roman", first_line_indent_mm=None),
            make_para(text="This is the abstract body." * 10, index=1, font_size_pt=12, font_name="Times New Roman"),
            make_para(text="Key words: A; B; C; D", index=2, font_size_pt=12, font_name="Times New Roman"),
        ]
        heading, body, kw = checker._parse_structure(paras)
        assert heading is not None
        assert len(body) == 1
        assert kw is not None

    def test_heading_format_check(self):
        checker = ENAbstractChecker()
        heading = make_para(text="Abstract", font_name="Times New Roman", font_size_pt=16, bold=True, alignment="居中", first_line_indent_mm=None)
        results = checker._check_heading(heading)
        assert len(results) == 0  # 完全合规


class TestBodyChecker:
    def test_short_paragraph_skipped(self):
        checker = BodyChecker()
        short = make_para(text="短", char_count=3)
        results = checker.check([short])
        assert len(results) == 0  # <10 字符跳过

    def test_body_format_violations(self):
        checker = BodyChecker()
        p = make_para(text="正文内容" * 5, font_name="黑体", font_size_pt=14, bold=True,
                      line_spacing_rule="单倍行距", line_spacing_value=1.0, first_line_indent_mm=None)
        results = checker.check([p])
        assert len(results) > 0  # 多处违规


class TestCaptionChecker:
    def test_empty_paras_ok(self):
        """图表标注不是独立章节，无标注不报错"""
        checker = CaptionChecker()
        results = checker.check([])
        assert len(results) == 0

    def test_correct_caption(self):
        checker = CaptionChecker()
        p = make_para(text="表3-1 数据表", font_name="宋体", font_size_pt=10.5,
                      alignment="居中", bold=False, first_line_indent_mm=None)
        results = checker.check([p])
        assert len(results) == 0  # 完全合规

    def test_caption_wrong_font(self):
        checker = CaptionChecker()
        p = make_para(text="表3-1 数据表", font_name="黑体", font_size_pt=10.5,
                      alignment="居中", first_line_indent_mm=None)
        results = checker.check([p])
        assert len(results) > 0
        assert any("字体" in r.rule for r in results)

    def test_caption_wrong_alignment(self):
        checker = CaptionChecker()
        p = make_para(text="表3-1 数据表", font_name="宋体", font_size_pt=10.5,
                      alignment="靠左", first_line_indent_mm=None)
        results = checker.check([p])
        assert any("对齐" in r.rule for r in results)

    def test_caption_has_indent(self):
        checker = CaptionChecker()
        p = make_para(text="表3-1 数据表", font_name="宋体", font_size_pt=10.5,
                      alignment="居中", first_line_indent_mm=7.0)
        results = checker.check([p])
        assert any("缩进" in r.rule for r in results)

    def test_caption_bad_format(self):
        checker = CaptionChecker()
        p = make_para(text="表31 无连字符标注", font_name="宋体", font_size_pt=10.5,
                      alignment="居中", first_line_indent_mm=None)
        results = checker.check([p])
        assert any("编号格式" in r.rule for r in results)

    def test_caption_naming_continuity_ok(self):
        checker = CaptionChecker()
        captions = [
            make_para(text="表3-1 数据", index=50, font_name="宋体", font_size_pt=10.5, alignment="居中", first_line_indent_mm=None),
            make_para(text="表3-2 统计", index=55, font_name="宋体", font_size_pt=10.5, alignment="居中", first_line_indent_mm=None),
            make_para(text="表3-3 分析", index=60, font_name="宋体", font_size_pt=10.5, alignment="居中", first_line_indent_mm=None),
        ]
        results = checker.check(captions)
        # 格式合规 + 编号连续 = 全部通过
        assert len(results) == 0

    def test_caption_naming_skip(self):
        checker = CaptionChecker()
        captions = [
            make_para(text="表3-1 数据", index=50, font_name="宋体", font_size_pt=10.5, alignment="居中", first_line_indent_mm=None),
            make_para(text="表3-3 统计", index=55, font_name="宋体", font_size_pt=10.5, alignment="居中", first_line_indent_mm=None),
        ]
        results = checker.check(captions)
        has_continuity = any("连续" in r.rule for r in results) if results else False
        # 表3-1 → 表3-3 跳过了 3-2
        assert has_continuity, "Expected continuity check to flag skip from 3-1 to 3-3"


# ═══════════════════════════════════════════════
# get_checker 工厂
# ═══════════════════════════════════════════════

class TestCheckerRegistry:
    def test_get_checker_caption(self):
        assert get_checker(SectionType.CAPTION) is not None

    def test_get_checker_all_sections(self):
        """确保检查流程中所有 SectionType 都有 checker"""
        check_order = [
            SectionType.COVER, SectionType.DECLARATION,
            SectionType.CN_ABSTRACT, SectionType.EN_ABSTRACT,
            SectionType.TOC, SectionType.MAIN_TITLE,
            SectionType.SUB_TITLE, SectionType.CAPTION,
            SectionType.BODY, SectionType.CONCLUSION,
            SectionType.REFERENCES, SectionType.ACKNOWLEDGEMENTS,
        ]
        for st in check_order:
            c = get_checker(st)
            assert c is not None, f"No checker for {st}"

    def test_get_checker_unknown_returns_none(self):
        assert get_checker(SectionType.UNKNOWN) is None
