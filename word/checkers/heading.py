"""
正文标题排版检查器（一级/二级/三级标题）。

要求（摘自字体要求声明）：
  一级标题（"第一章""第二章"等）：
    三号宋体加粗，左右居中
    注：上下空行、换章换页暂不检查

  二级标题（"1.1""2.1"等）：
    小三号宋体加粗，靠左对齐
    注：上下空行暂不检查

  三级标题（"1.1.1""2.1.1"等）：
    四号宋体加粗，靠左对齐，不空行
"""
from __future__ import annotations
from typing import List

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class HeadingChecker(BaseChecker):
    """
    标题检查器。

    同时处理一级(MAIN_TITLE)、二级(SUB_TITLE)、三级(SUB_SUB_TITLE)标题。
    自动根据 SectionType 选择对应的检查规则。
    """

    SECTION = SectionType.MAIN_TITLE  # 占位，实际按段落各自的 section_type 处理

    # 各级标题的字号要求
    LEVEL_RULES = {
        SectionType.MAIN_TITLE: {
            "name": "一级标题",
            "font_name": "宋体",
            "font_size_pt": 16.0,    # 三号
            "alignment": "居中",
        },
        SectionType.SUB_TITLE: {
            "name": "二级标题",
            "font_name": "宋体",
            "font_size_pt": 15.0,    # 小三
            "alignment": "靠左",
        },
        SectionType.SUB_SUB_TITLE: {
            "name": "三级标题",
            "font_name": "宋体",
            "font_size_pt": 14.0,    # 四号
            "alignment": "靠左",
        },
    }

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            return results  # 标题不是强制章节，不报缺失

        for p in paras:
            stype = p.section_type
            rules = self.LEVEL_RULES.get(stype)
            if rules is None:
                continue

            location = rules["name"]
            # 标题格式错误归入「正文」章节
            section_name = "正文"

            para_results: List[CheckResult] = []
            para_results.extend(self.assert_font_name(p, rules["font_name"], location))
            para_results.extend(self.assert_font_size(p, rules["font_size_pt"], location))
            para_results.extend(self.assert_bold(p, True, location))
            para_results.extend(self.assert_alignment(p, rules["alignment"], location))

            # 覆写 section 为章节名（HeadingChecker 默认用 self._section_name）
            for r in para_results:
                r.section = section_name

            results.extend(para_results)

        return results
