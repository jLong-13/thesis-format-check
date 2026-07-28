"""
封面排版检查器。

要求（摘自字体要求声明）：
  1. 题目：二号黑体加粗，左右居中
  2. 学院、专业班级、学生姓名、学号、指导教师、提交日期：
     小三号宋体加粗且不为空
  注：颜色要求无法通过程序检测。
"""
from __future__ import annotations
from typing import List

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class CoverChecker(BaseChecker):
    SECTION = SectionType.COVER

    # ── 封面关键词 ──
    # 注意：「本科毕业设计（论文）」是固定标签，不是论文题目，需排除。
    FIXED_LABELS = ["本科毕业设计（论文）", "本科毕业论文（设计）"]

    TITLE_LIKE = ["题目", "论文题目"]

    INFO_KEYWORDS = [
        "学院", "专业", "学号", "学生姓名", "指导教师",
        "指导老师", "提交日期", "答辩日期", "班级", "专业班级",
        "学    院", "作者",
    ]

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            results.append(self._section_missing_result())
            return results

        # 1. 找标题段落：封面中字号最大、居中、加粗的段落
        title_para = self._find_title_paragraph(paras)
        info_paras = self._find_info_paragraphs(paras, title_para)

        # 2. 检查标题格式
        if title_para:
            results.extend(self._check_title(title_para))
        else:
            results.append(self._result(
                Severity.WARNING, paras[0], "标题段落",
                "标题识别", "未能在封面中识别出题目段落", "", "",
            ))

        # 3. 检查信息行格式
        for p in info_paras:
            results.extend(self._check_info_line(p))

        return results

    # ── 段落识别 ──

    def _find_title_paragraph(self, paras: List[ParagraphInfo]) -> ParagraphInfo | None:
        """
        识别封面中的题目段落。

        封面题目 = 论文的标题，位于「本科毕业设计（论文）」下方、
        个人信息上方的居中加粗大字。

        识别策略（按优先级）：
          1. 排除固定标签后，找字号最大、居中且加粗的段落
          2. 排除固定标签后，取第一个居中段落
          3. 兜底：取第一个段落（不应走到这里）
        """
        # 先过滤掉固定标签段落（如「本科毕业设计（论文）」）
        non_fixed = [
            p for p in paras
            if not any(label in p.text for label in self.FIXED_LABELS)
        ]

        if not non_fixed:
            return paras[0] if paras else None

        # 方法1: 找字号最大、居中且加粗的段落（最可靠）
        centered_bold = [p for p in non_fixed if p.alignment == "居中" and p.has_bold]
        if centered_bold:
            return max(centered_bold, key=lambda p: p.avg_font_size_pt or 0)

        # 方法2: 找任意居中段落
        for p in non_fixed:
            if p.alignment == "居中":
                return p

        # 方法3: 兜底
        return non_fixed[0] if non_fixed else None

    def _find_info_paragraphs(
        self, paras: List[ParagraphInfo], title_para: ParagraphInfo | None
    ) -> List[ParagraphInfo]:
        """识别封面中的信息行（学院、姓名等）。"""
        info = []
        for p in paras:
            if p is title_para:
                continue
            for kw in self.INFO_KEYWORDS:
                if kw.replace(' ', '') in p.text.replace(' ', '').replace('　', ''):
                    info.append(p)
                    break
        return info

    # ── 格式检查 ──

    def _check_title(self, para: ParagraphInfo) -> List[CheckResult]:
        """检查题目：二号(22pt)黑体加粗居中。"""
        return self.check_heading_format(para, "封面题目", "黑体", 22.0, "居中")

    def _check_info_line(self, para: ParagraphInfo) -> List[CheckResult]:
        """检查信息行：小三(15pt)宋体加粗非空。"""
        results: List[CheckResult] = []
        results.extend(self.assert_font_name(para, "宋体", "封面信息行"))
        results.extend(self.assert_font_size(para, 15.0, "封面信息行"))
        results.extend(self.assert_bold(para, True, "封面信息行"))
        results.extend(self.assert_non_empty(para, "封面信息行", "封面信息行"))
        return results
