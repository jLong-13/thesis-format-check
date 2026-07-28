"""
图表标注排版检查器。

要求（通用学术规范）：
  1. 字体：五号宋体（10.5pt），不加粗
  2. 对齐：左右居中
  3. 缩进：无首行缩进
  4. 编号格式：表X-Y 或 图X-Y（X为章号，Y为序号），编号应连续无跳号
  5. 标注不应为空

注：学校具体规范有差异时，调整 FORMAT_CONFIG 即可。
"""
from __future__ import annotations
import re
from typing import List, Dict, Optional, Tuple

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class CaptionChecker(BaseChecker):
    SECTION = SectionType.CAPTION

    # 格式配置（可调整）
    FONT_NAME = "宋体"
    FONT_SIZE_PT = 10.5  # 五号
    ALIGNMENT = "居中"
    BOLD = False

    def __init__(self):
        super().__init__()
        # 报告中归属「正文」（图表标注是正文的一部分，不单独成节）
        self._section_name = "正文"

    # 编号正则
    CAPTION_PATTERN = re.compile(r'^([表图])(\d+)[-.\uFF0E](\d+)\s*(.*)')

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            return results  # 图表标注是正文的一部分，无标注不报缺失

        # 收集所有标注编号用于连续性检查
        seen_numbers: List[Tuple[str, int, int, int]] = []  # (type, chapter, seq, para_index)

        for p in paras:
            results.extend(self._check_single_caption(p, seen_numbers))

        # 编号连续性检查
        results.extend(self._check_numbering_continuity(seen_numbers))

        return results

    def _check_single_caption(
        self, para: ParagraphInfo,
        seen_numbers: List[Tuple[str, int, int, int]],
    ) -> List[CheckResult]:
        results: List[CheckResult] = []

        text = para.text.strip()
        if not text:
            return results

        # 1. 字体
        results.extend(self.assert_font_name(para, self.FONT_NAME, "图表标注"))
        results.extend(self.assert_font_size(para, self.FONT_SIZE_PT, "图表标注"))
        results.extend(self.assert_bold(para, self.BOLD, "图表标注"))

        # 2. 对齐
        results.extend(self.assert_alignment(para, self.ALIGNMENT, "图表标注"))

        # 3. 缩进（不应有首行缩进）
        if para.first_line_indent_mm is not None and para.first_line_indent_mm > 1:
            results.append(self._result(
                Severity.WARNING, para, "图表标注", "段首缩进",
                "图表标注不应有段首缩进",
                "无缩进", f"{para.first_line_indent_mm:.0f}mm",
            ))

        # 4. 编号解析
        m = self.CAPTION_PATTERN.match(text)
        if m:
            cap_type = m.group(1)   # 表 / 图
            chapter = int(m.group(2))
            seq = int(m.group(3))
            name = m.group(4).strip()
            seen_numbers.append((cap_type, chapter, seq, para.index))

            # 编号后应有标注名称
            if not name:
                results.append(self._result(
                    Severity.WARNING, para, "图表标注", "标注内容",
                    f"「{cap_type}{chapter}-{seq}」后缺少标注名称",
                    "标注名称", "空",
                ))
        else:
            # 编号格式不符合规范
            if text.startswith('表') or text.startswith('图'):
                results.append(self._result(
                    Severity.WARNING, para, "图表标注", "编号格式",
                    f"图表标注编号格式应为「{text[0]}X-Y」，如「{text[0]}3-1 描述」",
                    f"「{text[0]}X-Y 描述」", text[:30],
                ))

        return results

    def _check_numbering_continuity(
        self, seen: List[Tuple[str, int, int, int]],
    ) -> List[CheckResult]:
        """检查同一章节内图表编号是否连续。"""
        results: List[CheckResult] = []

        # 按类型分组
        by_type: Dict[str, List[Tuple[int, int, int]]] = {}
        for cap_type, chapter, seq, pidx in seen:
            key = f"{cap_type}{chapter}"
            if key not in by_type:
                by_type[key] = []
            by_type[key].append((chapter, seq, pidx))

        for key, items in by_type.items():
            items.sort(key=lambda x: x[1])  # 按序号排序
            expected = items[0][1]
            for chapter, seq, pidx in items:
                if seq != expected:
                    results.append(CheckResult(
                        section=self._section_name,
                        severity=Severity.WARNING,
                        para_index=pidx,
                        page=-1,
                        location="图表标注",
                        rule="编号连续性",
                        message=f"「{key}」编号不连续：期望 {expected}，实际 {seq}",
                        expected=f"连续编号",
                        actual=f"跳号: {expected} → {seq}",
                        snippet=f"{key}-{seq}",
                    ))
                    break
                expected += 1

        return results
