"""
原创性声明 & 授权书排版检查器。

要求（摘自字体要求声明）：
  1. 签名要求：须手写齐全（⚠️ 无法程序检测）
  2. 日期逻辑：签名日期须符合时间顺序（⚠️ 需增强）
  3. 联系方式：作者电话和邮箱需填写（⚠️ 需增强）

当前能力：仅检查声明段落的存在性和基本非空。
"""
from __future__ import annotations
from typing import List

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class DeclarationChecker(BaseChecker):
    SECTION = SectionType.DECLARATION

    # 可能包含日期/联系方式的文本模式
    DATE_PATTERNS = ["年", "月", "日"]
    CONTACT_PATTERNS = ["电话", "手机", "邮箱", "E-mail", "电子邮箱", "联系电话"]

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            results.append(self._section_missing_result())
            return results

        # 声明章节大部分要求无法程序检测，提供信息提示
        results.append(CheckResult(
            section=self._section_name,
            severity=Severity.INFO,
            para_index=paras[0].index if paras else -1,
            page=paras[0].page if paras else -1,
            location="整节",
            rule="手动检查",
            message="声明章节包含手写签名、日期逻辑、联系方式等要求，需人工核查",
            expected="签名手写齐全、日期逻辑正确、联系方式填写",
            actual="程序无法自动检测",
            snippet="",
        ))

        # 基本检查：关键字段非空
        for p in paras:
            text = p.text_full

            # 检查日期是否存在
            has_date = any(dp in text for dp in self.DATE_PATTERNS)
            if has_date and len(text) < 50:
                results.extend(self.assert_non_empty(p, "日期字段", "声明日期"))

            # 检查联系方式
            for cp in self.CONTACT_PATTERNS:
                if cp in text:
                    results.extend(self.assert_non_empty(p, cp, "联系方式"))
                    break

        return results
