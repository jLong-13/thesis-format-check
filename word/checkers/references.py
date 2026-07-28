"""
参考文献排版检查器。

要求（摘自字体要求声明）：
  1. "参考文献"标题：三号宋体加粗，左右居中
  2. 正文：五号宋体，行距固定值20磅
  注：上下空行暂不检查。
"""
from __future__ import annotations
from typing import List

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class ReferencesChecker(BaseChecker):
    SECTION = SectionType.REFERENCES

    HEADING_KEYWORDS = ["参考文献", "参考 文献", "参考资料"]

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            results.append(self._section_missing_result())
            return results

        # 分离标题和条目
        heading, _, body_paras = self._split_heading_and_body(paras, self.HEADING_KEYWORDS)

        # 检查标题
        if heading:
            results.extend(self._check_heading(heading))
        else:
            results.append(self._result(
                Severity.WARNING, paras[0], "标题",
                "标题识别", "未能在参考文献中识别标题", "", "",
            ))

        # 检查条目：五号(10.5pt)宋体，行距固定值20磅，不加粗
        for p in body_paras:
            if p.char_count < 5:
                continue
            results.extend(self.assert_font_name(p, "宋体", "参考文献条目"))
            results.extend(self.assert_font_size(p, 10.5, "参考文献条目"))
            results.extend(self.assert_bold(p, False, "参考文献条目"))
            results.extend(self.assert_line_spacing(p, "固定值", 20.0, "参考文献条目"))

        return results

    def _check_heading(self, para: ParagraphInfo) -> List[CheckResult]:
        """标题：三号(16pt)宋体加粗居中。"""
        return self.check_heading_format(para, "参考文献标题", "宋体", 16.0, "居中")
