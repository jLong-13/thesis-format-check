"""
结论排版检查器。

要求（摘自字体要求声明）：
  1. "结论"标题：三号宋体加粗，左右居中
  2. 正文：小四号宋体，行距固定值20磅，段首缩进
  注：上下空行暂不检查。
"""
from __future__ import annotations
from typing import List, Optional

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class ConclusionChecker(BaseChecker):
    SECTION = SectionType.CONCLUSION

    HEADING_KEYWORDS = ["结论", "结  论", "结 论", "总结", "总  结", "结束语"]

    def __init__(self):
        super().__init__()
        # 报告中归属「正文」（结论与各章同级，不单独成节）
        self._section_name = "正文"

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            return results  # 结论是正文的一部分，无结论不报缺失

        # 分离标题和正文
        heading, _, body_paras = self._split_heading_and_body(paras, self.HEADING_KEYWORDS)

        # 检查标题
        if heading:
            results.extend(self._check_heading(heading))
        else:
            results.append(self._result(
                Severity.WARNING, paras[0], "标题",
                "标题识别", "未能在结论中识别标题", "", "",
            ))

        # 检查正文
        for p in body_paras:
            if p.char_count < 10:
                continue
            results.extend(self._check_body(p))

        return results

    def _check_heading(self, para: ParagraphInfo) -> List[CheckResult]:
        """标题：三号(16pt)宋体加粗居中。"""
        return self.check_heading_format(para, "结论标题", "宋体", 16.0, "居中")

    def _check_body(self, para: ParagraphInfo) -> List[CheckResult]:
        """正文：小四(12pt)宋体，行距固定值20磅，段首缩进。"""
        return self.check_body_format(para, "结论正文", "宋体", 12.0)
