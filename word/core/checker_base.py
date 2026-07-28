"""
检查器基类。

提供所有章节检查器共享的原子级格式断言方法：
  - 字体名称、字号、加粗、斜体
  - 对齐方式、行距、段首缩进
  - 字数范围、关键词数量、非空检查

每个断言返回 List[CheckResult]：空列表 = 通过，非空 = 有问题。
"""
from __future__ import annotations
from typing import List, Optional, Union, Sequence

from .models import (
    ParagraphInfo, RunInfo, CheckResult, SectionType,
    Severity, pt_to_chinese, font_matches, FONT_ALIASES,
)


def _run_has_cjk(run: RunInfo) -> bool:
    """检查 run 的文本是否包含中文字符。"""
    return any('一' <= c <= '鿿' or '㐀' <= c <= '䶿' for c in run.text)


class BaseChecker:
    """
    章节检查器基类。

    子类需设置 SECTION 并实现 check() 方法。
    """

    SECTION: SectionType = SectionType.UNKNOWN
    _section_name: str = ""  # 缓存 SECTION.value

    def __init__(self):
        self._section_name = self.SECTION.value

    # ═══════════════════════════════════════════════════
    # Result 工厂
    # ═══════════════════════════════════════════════════

    def _result(
        self, severity: str, para: ParagraphInfo, location: str,
        rule: str, message: str, expected: str, actual: str,
    ) -> CheckResult:
        return CheckResult(
            section=self._section_name,
            chapter=para.chapter,
            severity=severity,
            para_index=para.index,
            page=para.page,
            location=location,
            rule=rule,
            message=message,
            expected=expected,
            actual=actual,
            snippet=para.text[:80],
        )

    def _section_missing_result(self) -> CheckResult:
        """整节缺失的结果。"""
        return CheckResult(
            section=self._section_name,
            severity=Severity.WARNING,
            para_index=-1,
            page=-1,
            location="整节",
            rule="章节存在性",
            message=f"未检测到「{self._section_name}」章节",
            expected=f"应包含{self._section_name}",
            actual="缺失",
            snippet="",
        )

    # ═══════════════════════════════════════════════════
    # 段落查找辅助
    # ═══════════════════════════════════════════════════

    @staticmethod
    def _find_by_keyword(
        paras: List[ParagraphInfo],
        keywords: Sequence[str],
        max_len: int = 30,
    ) -> Optional[ParagraphInfo]:
        """
        在段落列表中查找包含指定关键词的第一个短段落（通常是标题）。
        """
        for p in paras:
            text = p.text.replace(' ', '').replace('　', '')
            for kw in keywords:
                if kw.replace(' ', '') in text and len(p.text) <= max_len:
                    return p
        return None

    @staticmethod
    def _find_heading(
        paras: List[ParagraphInfo],
        keywords: Sequence[str],
    ) -> Optional[ParagraphInfo]:
        """查找章节标题段落。等同于 _find_by_keyword 但专门用于标题查找。"""
        return BaseChecker._find_by_keyword(paras, keywords, max_len=30)

    @staticmethod
    def _split_heading_and_body(
        paras: List[ParagraphInfo],
        heading_keywords: Sequence[str],
    ) -> Tuple[Optional[ParagraphInfo], List[ParagraphInfo], List[ParagraphInfo]]:
        """
        将段落列表拆分为：标题段落、标题之前的段落、正文段落。
        用于分离章节标题和正文内容。

        Returns:
            (heading, before_heading, body)
        """
        heading = None
        heading_idx = -1
        for i, p in enumerate(paras):
            text = p.text.replace(' ', '').replace('　', '')
            for kw in heading_keywords:
                if kw.replace(' ', '') in text and len(p.text) <= 30:
                    heading = p
                    heading_idx = i
                    break
            if heading:
                break

        if heading is None:
            return None, [], paras

        before = paras[:heading_idx]
        after = paras[heading_idx + 1:]
        return heading, before, after

    # ═══════════════════════════════════════════════════
    # 原子断言方法
    # ═══════════════════════════════════════════════════

    # ── 字体名称 ──

    def assert_font_name(
        self, para: ParagraphInfo, expected: str, location: str,
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """
        检查段落中所有 run 的字体名是否与期望一致（支持别名匹配）。

        特例：纯英文/数字 run 使用 Times New Roman 时，即使期望是宋体也不报错，
        因为中文学术论文正文中英文用 Times New Roman 是规范做法。
        """
        results = []
        for run in para.runs:
            if font_matches(run.font_name, expected):
                continue
            # 纯 ASCII/Latin 文本用 Times New Roman → 不报错
            if font_matches(run.font_name, "Times New Roman") and not _run_has_cjk(run):
                continue
            msg = f"{location}字体应为「{expected}」"
            results.append(self._result(
                severity, para, location, "字体名称",
                msg, expected, run.font_name,
            ))
            break  # 每段落只报一次
        return results

    def assert_font_name_for_run(
        self, para: ParagraphInfo, run: RunInfo, expected: str, location: str,
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """检查单个 run 的字体名。"""
        results = []
        if not font_matches(run.font_name, expected):
            snippet = run.text[:30]
            msg = f"{location}字体应为「{expected}」(文本: {snippet})"
            results.append(self._result(
                severity, para, location, "字体名称",
                msg, expected, run.font_name,
            ))
        return results

    # ── 字号 ──

    def assert_font_size(
        self, para: ParagraphInfo, expected_pt: float, location: str,
        tolerance: float = 0.5, severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """
        检查段落中所有 run 的字号是否与期望一致。
        """
        results = []
        expected_cn = pt_to_chinese(expected_pt)
        expected_label = f"{expected_cn}({expected_pt}pt)"

        for run in para.runs:
            if run.font_size_pt is None:
                continue
            if abs(run.font_size_pt - expected_pt) > tolerance:
                actual_cn = pt_to_chinese(run.font_size_pt)
                actual_label = f"{actual_cn}({run.font_size_pt}pt)"
                msg = f"{location}字号应为{expected_label}"
                results.append(self._result(
                    severity, para, location, "字号",
                    msg, expected_label, actual_label,
                ))
                break
        return results

    def assert_font_size_for_run(
        self, para: ParagraphInfo, run: RunInfo, expected_pt: float, location: str,
        tolerance: float = 0.5, severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """检查单个 run 的字号。"""
        results = []
        if run.font_size_pt is None:
            return results
        expected_cn = pt_to_chinese(expected_pt)
        expected_label = f"{expected_cn}({expected_pt}pt)"

        if abs(run.font_size_pt - expected_pt) > tolerance:
            actual_cn = pt_to_chinese(run.font_size_pt)
            actual_label = f"{actual_cn}({run.font_size_pt}pt)"
            msg = f"{location}字号应为{expected_label}"
            results.append(self._result(
                severity, para, location, "字号",
                msg, expected_label, actual_label,
            ))
        return results

    # ── 加粗 ──

    def assert_bold(
        self, para: ParagraphInfo, expected: bool, location: str,
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """检查段落中所有 run 的加粗状态。"""
        results = []
        for run in para.runs:
            if run.bold != expected:
                exp_label = "加粗" if expected else "不加粗"
                act_label = "加粗" if run.bold else "不加粗"
                msg = f"{location}应为{exp_label}"
                results.append(self._result(
                    severity, para, location, "加粗",
                    msg, exp_label, act_label,
                ))
                break
        return results

    def assert_bold_for_run(
        self, para: ParagraphInfo, run: RunInfo, expected: bool, location: str,
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """检查单个 run 的加粗状态。"""
        results = []
        if run.bold != expected:
            exp_label = "加粗" if expected else "不加粗"
            act_label = "加粗" if run.bold else "不加粗"
            msg = f"{location}应为{exp_label}"
            results.append(self._result(
                severity, para, location, "加粗",
                msg, exp_label, act_label,
            ))
        return results

    # ── 对齐 ──

    def assert_alignment(
        self, para: ParagraphInfo, expected: str, location: str,
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """检查段落对齐方式。expected: '居中', '靠左', '靠右', '两端对齐'。"""
        results = []
        if para.alignment != expected:
            msg = f"{location}对齐方式应为「{expected}」"
            results.append(self._result(
                severity, para, location, "对齐方式",
                msg, expected, para.alignment,
            ))
        return results

    # ── 行距 ──

    def assert_line_spacing(
        self, para: ParagraphInfo, expected_rule: str, expected_value_pt: Optional[float],
        location: str, tolerance: float = 1.0, severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """
        检查段落行距。

        Args:
            expected_rule: 期望的行距规则（如 '固定值'）
            expected_value_pt: 期望的行距值(pt)，None 表示不检查具体值
        """
        results = []
        actual_rule = para.line_spacing_rule
        actual_value = para.line_spacing_value

        # 检查规则
        if actual_rule != expected_rule:
            msg = f"{location}行距规则应为「{expected_rule}」"
            results.append(self._result(
                severity, para, location, "行距规则",
                msg, expected_rule, actual_rule,
            ))

        # 检查具体值
        if expected_value_pt is not None:
            if actual_value is None:
                msg = f"{location}行距应为{expected_rule}{expected_value_pt}pt，但未设置"
                results.append(self._result(
                    severity, para, location, "行距值",
                    msg, f"{expected_value_pt}pt", "未设置",
                ))
            elif abs(actual_value - expected_value_pt) > tolerance:
                msg = f"{location}行距应为{expected_rule}{expected_value_pt}pt"
                results.append(self._result(
                    severity, para, location, "行距值",
                    msg, f"{expected_value_pt}pt", f"{actual_value}pt",
                ))

        return results

    # ── 段首缩进 ──

    def assert_first_line_indent(
        self, para: ParagraphInfo, location: str,
        min_mm: float = 5.0, max_mm: float = 10.0,
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """
        检查段首缩进是否在合理范围内。
        默认 min_mm=5.0, max_mm=10.0 对应约2个中文字符的缩进。
        """
        results = []
        indent = para.first_line_indent_mm

        if indent is None:
            msg = f"{location}应设置段首缩进（约2字符）"
            results.append(self._result(
                severity, para, location, "段首缩进",
                msg, "约2字符(5-10mm)", "未设置",
            ))
        elif indent < min_mm or indent > max_mm:
            msg = f"{location}段首缩进应在{min_mm:.0f}-{max_mm:.0f}mm（约2字符）"
            results.append(self._result(
                severity, para, location, "段首缩进",
                msg, f"{min_mm:.0f}-{max_mm:.0f}mm", f"{indent:.0f}mm",
            ))

        return results

    # ── 字数 ──

    def assert_char_count_range(
        self, para: ParagraphInfo, min_count: int, max_count: int, location: str,
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """检查段落字符数是否在指定范围内。"""
        results = []
        count = para.char_count
        if count < min_count:
            msg = f"{location}字数不足（{count}字 < {min_count}字）"
            results.append(self._result(
                severity, para, location, "字数",
                msg, f"{min_count}-{max_count}字", f"{count}字",
            ))
        elif count > max_count:
            msg = f"{location}字数超标（{count}字 > {max_count}字）"
            results.append(self._result(
                severity, para, location, "字数",
                msg, f"{min_count}-{max_count}字", f"{count}字",
            ))
        return results

    # ── 非空 ──

    def assert_non_empty(
        self, para: ParagraphInfo, field_name: str, location: str,
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """检查段落不为空。"""
        results = []
        if not para.text_full or not para.text_full.strip():
            msg = f"{field_name}不能为空"
            results.append(self._result(
                severity, para, location, "非空检查",
                msg, "非空", "空白",
            ))
        return results

    # ── 关键词数量 ──

    def assert_keyword_count(
        self, para: ParagraphInfo, keyword_text: str, location: str,
        min_count: int, max_count: int, separator: str = "；",
        severity: str = Severity.ERROR,
    ) -> List[CheckResult]:
        """
        检查关键词数量是否在范围内。

        Args:
            keyword_text: 关键词部分的文本
            separator: 分隔符（中文分号）
        """
        results = []
        parts = [k.strip() for k in keyword_text.split(separator) if k.strip()]
        count = len(parts)

        if count < min_count:
            msg = f"{location}关键词数量不足（{count}个 < {min_count}个）"
            results.append(self._result(
                severity, para, location, "关键词数量",
                msg, f"{min_count}-{max_count}个", f"{count}个",
            ))
        elif count > max_count:
            msg = f"{location}关键词数量超标（{count}个 > {max_count}个）"
            results.append(self._result(
                severity, para, location, "关键词数量",
                msg, f"{min_count}-{max_count}个", f"{count}个",
            ))

        return results

    # ═══════════════════════════════════════════════════
    # 组合检查（高频模式）
    # ═══════════════════════════════════════════════════

    def check_heading_format(
        self, para: ParagraphInfo, location: str,
        font_name: str, font_size_pt: float, alignment: str,
    ) -> List[CheckResult]:
        """组合检查标题格式：字体 + 字号 + 加粗 + 对齐。"""
        results = []
        results.extend(self.assert_font_name(para, font_name, location))
        results.extend(self.assert_font_size(para, font_size_pt, location))
        results.extend(self.assert_bold(para, True, location))
        results.extend(self.assert_alignment(para, alignment, location))
        return results

    def check_body_format(
        self, para: ParagraphInfo, location: str,
        font_name: str, font_size_pt: float,
        line_spacing_rule: str = "固定值",
        line_spacing_value_pt: float = 20.0,
        check_indent: bool = True,
    ) -> List[CheckResult]:
        """组合检查正文格式：字体 + 字号 + 不加粗 + 行距 + 缩进。"""
        results = []
        results.extend(self.assert_font_name(para, font_name, location))
        results.extend(self.assert_font_size(para, font_size_pt, location))
        results.extend(self.assert_bold(para, False, location))
        results.extend(self.assert_line_spacing(
            para, line_spacing_rule, line_spacing_value_pt, location,
        ))
        if check_indent:
            results.extend(self.assert_first_line_indent(para, location))
        return results

    # ═══════════════════════════════════════════════════
    # 子类必须实现
    # ═══════════════════════════════════════════════════

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        """执行章节排版检查。子类必须覆盖此方法。"""
        raise NotImplementedError(
            f"{self.__class__.__name__} 必须实现 check() 方法"
        )
