"""
致谢排版检查器。

要求（摘自字体要求声明）：
  1. "致谢"标题：三号宋体加粗，左右居中
  2. 正文：五号宋体，行距固定值20磅
  3. 指导教师姓名准确性（⚠️ 无法程序检测）
  注：上下空行暂不检查。
"""
from __future__ import annotations
from typing import List

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class AcknowledgementsChecker(BaseChecker):
    SECTION = SectionType.ACKNOWLEDGEMENTS

    HEADING_KEYWORDS = ["致谢", "致  谢", "致 谢", "鸣谢"]

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            results.append(self._section_missing_result())
            return results

        # 分离标题和正文
        heading, _, body_paras = self._split_heading_and_body(paras, self.HEADING_KEYWORDS)

        # 检查标题
        if heading:
            results.extend(self._check_heading(heading))
        else:
            results.append(self._result(
                Severity.WARNING, paras[0], "标题",
                "标题识别", "未能在致谢中识别标题", "", "",
            ))

        # 检查正文：五号(10.5pt)宋体，行距固定值20磅
        for p in body_paras:
            if p.char_count < 5:
                continue
            results.extend(self.assert_font_name(p, "宋体", "致谢正文"))
            results.extend(self.assert_font_size(p, 10.5, "致谢正文"))
            results.extend(self.assert_bold(p, False, "致谢正文"))
            results.extend(self.assert_line_spacing(p, "固定值", 20.0, "致谢正文"))

        # 提示姓名准确性需人工检查
        results.append(CheckResult(
            section=self._section_name,
            severity=Severity.INFO,
            para_index=paras[0].index,
            page=paras[0].page,
            location="整节",
            rule="姓名准确性",
            message="致谢中指导教师姓名必须准确无误，此项需人工核查",
            expected="指导教师姓名正确",
            actual="程序无法自动检测",
            snippet="",
        ))

        return results

    def _check_heading(self, para: ParagraphInfo) -> List[CheckResult]:
        """标题：三号(16pt)宋体加粗居中。"""
        return self.check_heading_format(para, "致谢标题", "宋体", 16.0, "居中")
