"""
中文摘要排版检查器。

要求（摘自字体要求声明）：
  1. "摘要"标题：三号黑体加粗，左右居中
  2. 正文：小四号宋体，行距固定值20磅，段首缩进2字符
  3. 字数：400-600字
  4. 关键词：3-5个，小四号宋体，分号隔开，末尾无标点
  5. "关键词"三字：小四号黑体加粗
  注：上下空行、单独占页暂不检查。
"""
from __future__ import annotations
from typing import List, Optional

from core.models import ParagraphInfo, RunInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class CNAbstractChecker(BaseChecker):
    SECTION = SectionType.CN_ABSTRACT

    HEADING_KEYWORDS = ["摘要", "摘  要"]
    KEYWORD_LABEL = "关键词"
    KEYWORD_SEPARATOR = "；"

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            results.append(self._section_missing_result())
            return results

        # 1. 识别结构：标题段落、正文段落、关键词段落
        heading, body_paras, kw_para = self._parse_structure(paras)

        # 2. 检查标题
        if heading:
            results.extend(self._check_heading(heading))
        else:
            results.append(self._result(
                Severity.WARNING, paras[0], "标题",
                "标题识别", "未能在中文摘要中识别「摘要」标题", "", "",
            ))

        # 3. 检查正文
        for p in body_paras:
            results.extend(self._check_body(p))

        # 4. 检查字数（400-600字，对正文段落累计）
        body_text = ''.join(p.text_full for p in body_paras)
        total_chars = len(body_text)
        if total_chars < 400:
            results.append(self._result(
                Severity.ERROR, body_paras[0] if body_paras else paras[0],
                "中文摘要正文", "字数",
                f"中文摘要字数不足（{total_chars}字 < 400字）",
                "400-600字", f"{total_chars}字",
            ))
        elif total_chars > 600:
            results.append(self._result(
                Severity.ERROR, body_paras[0] if body_paras else paras[0],
                "中文摘要正文", "字数",
                f"中文摘要字数超标（{total_chars}字 > 600字）",
                "400-600字", f"{total_chars}字",
            ))

        # 5. 检查关键词
        if kw_para:
            results.extend(self._check_keywords(kw_para))
        else:
            results.append(self._result(
                Severity.WARNING, paras[-1], "关键词",
                "关键词识别", "未能在中文摘要中识别关键词行", "", "",
            ))

        return results

    # ── 结构解析 ──

    def _parse_structure(self, paras: List[ParagraphInfo]):
        """
        将中文摘要段落拆分为：标题、正文、关键词。
        """
        heading: Optional[ParagraphInfo] = None
        kw_para: Optional[ParagraphInfo] = None
        body_paras: List[ParagraphInfo] = []

        heading_found = False
        for p in paras:
            text_nospace = p.text.replace(' ', '').replace('　', '')

            # 识别标题
            if not heading_found:
                for kw in self.HEADING_KEYWORDS:
                    if kw.replace(' ', '') in text_nospace and p.char_count <= 15:
                        heading = p
                        heading_found = True
                        break
                if heading_found:
                    continue

            # 识别关键词行（使用完整文本和字符数判断）
            if self.KEYWORD_LABEL in p.text_full and p.char_count <= 200:
                kw_para = p
                break  # 关键词之后不再有正文

            # 其余为正文
            body_paras.append(p)

        return heading, body_paras, kw_para

    # ── 格式检查 ──

    def _check_heading(self, para: ParagraphInfo) -> List[CheckResult]:
        """标题：三号(16pt)黑体加粗居中。"""
        return self.check_heading_format(para, "中文摘要标题", "黑体", 16.0, "居中")

    def _check_body(self, para: ParagraphInfo) -> List[CheckResult]:
        """正文：小四(12pt)宋体，行距固定值20磅，段首缩进。"""
        return self.check_body_format(
            para, "中文摘要正文", "宋体", 12.0,
            line_spacing_rule="固定值", line_spacing_value_pt=20.0,
            check_indent=True,
        )

    def _check_keywords(self, para: ParagraphInfo) -> List[CheckResult]:
        """关键词行：标签黑体加粗，内容宋体，3-5个。"""
        results: List[CheckResult] = []

        # 分离"关键词"标签和关键词内容
        full_text = para.text_full
        kw_pos = full_text.find(self.KEYWORD_LABEL)

        if kw_pos >= 0:
            label_part = full_text[kw_pos:kw_pos + 3]  # "关键词"
            content_part = full_text[kw_pos + 3:]       # "：kw1；kw2；kw3"

            # 去掉冒号/空格前缀
            content_part = content_part.lstrip('：: ')

            # 检查标签字体——找包含"关键词"的 run
            label_run: Optional[RunInfo] = None
            content_runs: List[RunInfo] = []
            for run in para.runs:
                if self.KEYWORD_LABEL in run.text:
                    label_run = run
                elif content_part and run.text.strip():
                    content_runs.append(run)

            # 检查"关键词"标签：小四(12pt)黑体加粗
            if label_run:
                results.extend(self.assert_font_name_for_run(
                    para, label_run, "黑体", "关键词标签",
                ))
                results.extend(self.assert_font_size_for_run(
                    para, label_run, 12.0, "关键词标签",
                ))
                results.extend(self.assert_bold_for_run(
                    para, label_run, True, "关键词标签",
                ))

            # 检查关键词内容：小四(12pt)宋体
            for run in content_runs:
                results.extend(self.assert_font_name_for_run(
                    para, run, "宋体", "关键词内容",
                ))
                results.extend(self.assert_font_size_for_run(
                    para, run, 12.0, "关键词内容",
                ))
                results.extend(self.assert_bold_for_run(
                    para, run, False, "关键词内容",
                ))

            # 检查关键词数量
            results.extend(self.assert_keyword_count(
                para, content_part, "中文摘要", 3, 5, self.KEYWORD_SEPARATOR,
            ))
        else:
            # 未找到"关键词"标签，整段检查
            results.extend(self.assert_font_name(para, "宋体", "关键词"))
            results.extend(self.assert_font_size(para, 12.0, "关键词"))

        return results
