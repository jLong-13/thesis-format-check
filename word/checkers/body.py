"""
正文排版检查器。

要求（摘自字体要求声明）：
  1. 正文全部使用小四号宋体，行距固定值20磅
  2. 段首行缩进2个字符
  注：孤行控制无法程序检测。
"""
from __future__ import annotations
from typing import List

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class BodyChecker(BaseChecker):
    SECTION = SectionType.BODY

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            return results  # 正文可能存在于其他 section 中（传播），不报缺失

        for p in paras:
            results.extend(self._check_body_paragraph(p))

        return results

    def _check_body_paragraph(self, para: ParagraphInfo) -> List[CheckResult]:
        """
        正文段落：小四(12pt)宋体，不加粗，行距固定值20磅，段首缩进。

        注意：有些正文段落可能只有一两行（如图表标题等），放宽检查。
        """
        results: List[CheckResult] = []

        # 跳过太短的段落（可能是图表标题等，不按正文格式要求）
        if para.char_count < 10:
            return results

        results.extend(self.assert_font_name(para, "宋体", "正文"))
        results.extend(self.assert_font_size(para, 12.0, "正文"))
        results.extend(self.assert_bold(para, False, "正文"))
        results.extend(self.assert_line_spacing(para, "固定值", 20.0, "正文"))
        results.extend(self.assert_first_line_indent(para, "正文"))

        return results
