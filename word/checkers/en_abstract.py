"""
英文摘要排版检查器。

要求（摘自字体要求声明）：
  1. "Abstract"标题：三号Times New Roman加粗，左右居中
  2. 正文：小四号Times New Roman，行距固定值20磅
  3. 关键词："Key words" 小四号黑体加粗，内容小四号Times New Roman，3-5个，分号隔开
  4. 内容要求：必须是中文摘要的准确翻译（⚠️ 无法程序检测）
  注：上下空行、单独占页暂不检查。
"""
from __future__ import annotations
from typing import List, Optional

from core.models import ParagraphInfo, RunInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class ENAbstractChecker(BaseChecker):
    SECTION = SectionType.EN_ABSTRACT

    HEADING_KEYWORDS = ["abstract"]  # 小写基准，匹配时统一 lower
    KEYWORD_LABELS = ["Key words", "Key Words", "KEY WORDS", "Keywords", "KEYWORDS", "key words", "key Words"]
    KEYWORD_SEPARATOR = "；"
    TNR = "Times New Roman"

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            results.append(self._section_missing_result())
            return results

        # 1. 识别结构
        heading, body_paras, kw_para = self._parse_structure(paras)

        # 2. 检查标题
        if heading:
            results.extend(self._check_heading(heading))
        else:
            results.append(self._result(
                Severity.WARNING, paras[0], "标题",
                "标题识别", "未能在英文摘要中识别「Abstract」标题", "", "",
            ))

        # 3. 检查正文
        for p in body_paras:
            results.extend(self._check_body(p))

        # 4. 检查关键词
        if kw_para:
            results.extend(self._check_keywords(kw_para))
        else:
            results.append(self._result(
                Severity.WARNING, paras[-1] if paras else None or (
                    body_paras[-1] if body_paras else None
                ),
                "关键词", "关键词识别",
                "未能在英文摘要中识别关键词行", "", "",
            ))

        # 5. 翻译准确性（已接入 DeepSeek LLM 自动检测）
        #    此检查在 font_check.py 主流程中统一执行，
        #    如需启用，请配置 DEEPSEEK_API_KEY 环境变量。

        return results

    # ── 结构解析 ──

    def _parse_structure(self, paras: List[ParagraphInfo]):
        """拆分为：标题、正文、关键词。"""
        heading: Optional[ParagraphInfo] = None
        kw_para: Optional[ParagraphInfo] = None
        body_paras: List[ParagraphInfo] = []

        heading_found = False
        for p in paras:
            text = p.text.strip()

            # 标题 —— 以 Abstract 开头（宽松匹配，支持 "Abstract", "Abstract:", "Abstract：" 等变体）
            if not heading_found:
                text_lower = text.lower().rstrip('：:')
                for kw in self.HEADING_KEYWORDS:
                    if text_lower == kw or text_lower.startswith(kw + ':') or text_lower.startswith(kw + '：'):
                        heading = p
                        heading_found = True
                        break
                # 额外: 短文本包含 "abstract"
                if not heading_found and "abstract" in text_lower and p.char_count <= 30:
                    heading = p
                    heading_found = True
                if heading_found:
                    continue

            # 关键词行（放宽长度限制到300字符，因为英文学术关键词常为多词短语）
            is_kw = False
            for kw in self.KEYWORD_LABELS:
                if kw.lower() in p.text_full.lower() and p.char_count <= 300:
                    kw_para = p
                    is_kw = True
                    break
            if is_kw:
                break

            body_paras.append(p)

        return heading, body_paras, kw_para

    # ── 格式检查 ──

    def _check_heading(self, para: ParagraphInfo) -> List[CheckResult]:
        """标题：三号(16pt) TNR 加粗居中。"""
        return self.check_heading_format(
            para, "英文摘要标题", self.TNR, 16.0, "居中",
        )

    def _check_body(self, para: ParagraphInfo) -> List[CheckResult]:
        """正文：小四(12pt) TNR，行距固定值20磅。"""
        return self.check_body_format(
            para, "英文摘要正文", self.TNR, 12.0,
            line_spacing_rule="固定值", line_spacing_value_pt=20.0,
            check_indent=False,  # 英文摘要通常不缩进
        )

    def _check_keywords(self, para: ParagraphInfo) -> List[CheckResult]:
        """关键词行：标签黑体加粗，内容 TNR，3-5个。"""
        results: List[CheckResult] = []

        full_text = para.text_full

        # 找到关键词标签的位置
        label_text = ""
        for kw in self.KEYWORD_LABELS:
            pos = full_text.lower().find(kw.lower())
            if pos >= 0:
                label_text = full_text[pos:pos + len(kw)]
                content_part = full_text[pos + len(kw):].lstrip('：: ')
                break
        else:
            content_part = full_text

        # 检查标签 run
        label_run: Optional[RunInfo] = None
        content_runs: List[RunInfo] = []
        for run in para.runs:
            if label_text and label_text.lower() in run.text.lower():
                label_run = run
            elif content_part and run.text.strip():
                content_runs.append(run)

        # 标签：小四(12pt)黑体加粗
        if label_run:
            results.extend(self.assert_font_name_for_run(
                para, label_run, "黑体", "Key words标签",
            ))
            results.extend(self.assert_font_size_for_run(
                para, label_run, 12.0, "Key words标签",
            ))
            results.extend(self.assert_bold_for_run(
                para, label_run, True, "Key words标签",
            ))

        # 内容：小四(12pt) TNR
        for run in content_runs:
            results.extend(self.assert_font_name_for_run(
                para, run, self.TNR, "英文关键词内容",
            ))
            results.extend(self.assert_font_size_for_run(
                para, run, 12.0, "英文关键词内容",
            ))

        # 关键词数量 —— 归一化分隔符（英文/中文分号/逗号 → 中文分号）
        normalized = (content_part
            .replace('; ', '；').replace(';', '；')
            .replace(', ', '；').replace(',', '；')
            .replace('，', '；'))
        results.extend(self.assert_keyword_count(
            para, normalized, "英文摘要", 3, 5, self.KEYWORD_SEPARATOR,
        ))

        return results
