"""
目录排版检查器。

要求（摘自字体要求声明）：
  1. "目录"标题：小三号宋体加粗，左右居中
  2. 各章题序及标题（如"第一章 绪论"）：小四号宋体加粗，居左
  3. 其余（如1.1、1.1.1等）：小四号宋体（不加粗）
  4. 页码：摘要/目录用罗马数字，正文用阿拉伯数字（⚠️ 域代码层面，无法检测）
  5. 标题编号连续：目录中章节编号必须连续不跳号
  注：上下空行暂不检查。
"""
from __future__ import annotations
import re
from typing import List, Optional, Tuple

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.checker_base import BaseChecker


class TOCChecker(BaseChecker):
    SECTION = SectionType.TOC

    HEADING_KEYWORDS = ["目录", "目  录", "目    录"]

    # 匹配编号：1, 1.1, 1.1.1, 第一章
    NUMBER_RE = re.compile(
        r'^(\d+(?:\.\d+)*)[\s、．.\t]+'
    )
    CHAPTER_RE = re.compile(
        r'^第([一二三四五六七八九十百千\d]+)章'
    )

    def check(self, paras: List[ParagraphInfo]) -> List[CheckResult]:
        results: List[CheckResult] = []

        if not paras:
            results.append(self._section_missing_result())
            return results

        # 1. 分离标题和条目
        heading, _, entry_paras = self._split_heading_and_body(paras, self.HEADING_KEYWORDS)

        # 2. 检查标题
        if heading:
            results.extend(self._check_heading(heading))
        else:
            results.append(self._result(
                Severity.WARNING, paras[0], "标题",
                "标题识别", "未能在目录中识别「目录」标题", "", "",
            ))

        # 3. 检查目录条目
        chapter_entries, sub_entries = self._classify_entries(entry_paras)

        for p in chapter_entries:
            results.extend(self._check_chapter_entry(p))

        for p in sub_entries:
            results.extend(self._check_sub_entry(p))

        # 4. 检查编号连续性
        results.extend(self._check_numbering_continuity(entry_paras))

        return results

    # ── 标题检查 ──

    def _check_heading(self, para: ParagraphInfo) -> List[CheckResult]:
        """标题：小三(15pt)宋体加粗居中。"""
        return self.check_heading_format(para, "目录标题", "宋体", 15.0, "居中")

    # ── 条目分类 ──

    def _classify_entries(
        self, paras: List[ParagraphInfo]
    ) -> Tuple[List[ParagraphInfo], List[ParagraphInfo]]:
        """
        将目录条目分为：章题序（第一章/1/2等）和子条目（1.1/1.1.1等）。
        章题序需加粗，子条目不加粗。
        """
        chapter_entries = []
        sub_entries = []

        for p in paras:
            text = p.text.strip()
            # 第一章/第1章（顶级编号）
            if self.CHAPTER_RE.match(text):
                chapter_entries.append(p)
            # 单独的顶级数字（如 "1  绪论"）
            elif re.match(r'^\d+[\s、．.\t]+', text):
                num_part = re.match(r'^(\d+)', text).group(1)
                # 检查是否是独立的顶级编号（如 "1 xxx" 而非 "1.1 xxx"）
                rest = text[len(num_part):].strip()
                if rest and not rest.startswith('.'):
                    chapter_entries.append(p)
                else:
                    sub_entries.append(p)
            else:
                sub_entries.append(p)

        return chapter_entries, sub_entries

    # ── 格式检查 ──

    def _check_chapter_entry(self, para: ParagraphInfo) -> List[CheckResult]:
        """章题序：小四(12pt)宋体加粗居左。"""
        results: List[CheckResult] = []
        results.extend(self.assert_font_name(para, "宋体", "目录章标题"))
        results.extend(self.assert_font_size(para, 12.0, "目录章标题"))
        results.extend(self.assert_bold(para, True, "目录章标题"))
        results.extend(self.assert_alignment(para, "靠左", "目录章标题"))
        return results

    def _check_sub_entry(self, para: ParagraphInfo) -> List[CheckResult]:
        """子条目：小四(12pt)宋体不加粗。"""
        results: List[CheckResult] = []
        results.extend(self.assert_font_name(para, "宋体", "目录子条目"))
        results.extend(self.assert_font_size(para, 12.0, "目录子条目"))
        results.extend(self.assert_bold(para, False, "目录子条目"))
        return results

    # ── 编号连续性检查 ──

    def _check_numbering_continuity(
        self, paras: List[ParagraphInfo]
    ) -> List[CheckResult]:
        """
        检查目录中的章节编号是否连续。
        提取所有编号，检查跳号情况。
        """
        results: List[CheckResult] = []
        numbers = []

        for p in paras:
            text = p.text.strip()

            # 提取编号
            m = self.NUMBER_RE.match(text)
            if m:
                parts = tuple(int(x) for x in m.group(1).split('.'))
                numbers.append((parts, p))
                continue

            m = self.CHAPTER_RE.match(text)
            if m:
                # 将中文数字转为阿拉伯数字
                cn_num = m.group(1)
                try:
                    num = self._cn_to_int(cn_num)
                except ValueError:
                    continue
                numbers.append(((num,), p))

        if not numbers:
            return results

        # 按编号排序
        numbers.sort(key=lambda x: x[0])

        # 检查顶级编号（章）是否连续
        seen_chapters = set()
        for parts, p in numbers:
            chapter = parts[0]
            seen_chapters.add(chapter)

        if seen_chapters:
            max_chapter = max(seen_chapters)
            for c in range(1, max_chapter + 1):
                if c not in seen_chapters:
                    results.append(self._result(
                        Severity.WARNING, paras[0], "目录",
                        "编号连续性",
                        f"目录中缺少第{c}章",
                        f"第1-{max_chapter}章", f"缺少第{c}章",
                    ))

        return results

    # ── 中文数字转整数 ──

    CN_NUM_MAP = {
        '一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
        '六': 6, '七': 7, '八': 8, '九': 9, '十': 10,
        '百': 100, '千': 1000,
    }

    def _cn_to_int(self, s: str) -> int:
        """中文数字 → 整数（简化版，仅支持到九九）。"""
        s = s.strip()
        if s.isdigit():
            return int(s)
        # 简单映射
        if s in self.CN_NUM_MAP:
            return self.CN_NUM_MAP[s]
        # 十X（如 十一、十二...十九）
        if s.startswith('十') and len(s) == 2:
            return 10 + self.CN_NUM_MAP.get(s[1], 0)
        # X十（如 二十、三十）
        if s.endswith('十') and len(s) == 2:
            return self.CN_NUM_MAP.get(s[0], 0) * 10
        raise ValueError(f"无法解析中文数字: {s}")
