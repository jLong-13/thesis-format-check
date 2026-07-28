"""
pytest 共享夹具和工具函数。
"""
from __future__ import annotations

import sys
import os
from typing import Optional, List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from core.models import (
    ParagraphInfo, RunInfo, CheckResult, SectionType, Severity,
    pt_to_chinese, font_matches,
)


# ═══════════════════════════════════════════════
# RunInfo 工厂
# ═══════════════════════════════════════════════

def make_run(
    text: str = "测试文本",
    font_name: str = "宋体",
    font_size_pt: float = 12.0,
    bold: bool = False,
    italic: bool = False,
    index: int = 0,
) -> RunInfo:
    return RunInfo(
        index=index,
        text=text,
        font_name=font_name,
        font_size_pt=font_size_pt,
        bold=bold,
        italic=italic,
    )


# ═══════════════════════════════════════════════
# ParagraphInfo 工厂
# ═══════════════════════════════════════════════

def make_para(
    text: str = "正文段落内容",
    style_name: str = "Normal",
    alignment: str = "两端对齐",
    runs: Optional[List[RunInfo]] = None,
    index: int = 0,
    font_size_pt: float = 12.0,
    bold: bool = False,
    font_name: str = "宋体",
    line_spacing_rule: str = "固定值",
    line_spacing_value: float = 20.0,
    first_line_indent_mm: Optional[float] = 5.0,
    char_count: Optional[int] = None,
) -> ParagraphInfo:
    if runs is None:
        runs = [make_run(text=text, font_name=font_name, font_size_pt=font_size_pt, bold=bold)]

    if char_count is None:
        char_count = len(text.replace(' ', '').replace('\n', ''))

    return ParagraphInfo(
        index=index,
        text=text[:200],
        text_full=text,
        char_count=char_count,
        style_name=style_name,
        alignment=alignment,
        line_spacing_rule=line_spacing_rule,
        line_spacing_value=line_spacing_value,
        line_spacing_desc=f"{line_spacing_rule}{line_spacing_value}pt",
        runs=runs,
        font_names=[r.font_name for r in runs],
        avg_font_size_pt=font_size_pt,
        has_bold=bold,
        has_italic=any(r.italic for r in runs),
        first_line_indent_mm=first_line_indent_mm,
        page=1,
    )


# ═══════════════════════════════════════════════
# 快捷工厂
# ═══════════════════════════════════════════════

def cover_para(text: str = "论文题目", index: int = 0) -> ParagraphInfo:
    return make_para(text=text, style_name="Normal", alignment="居中", font_size_pt=22, bold=True, font_name="黑体", index=index, first_line_indent_mm=None)


def cn_abstract_title_para(index: int = 0) -> ParagraphInfo:
    return make_para(text="摘要", style_name="Normal", alignment="居中", font_size_pt=16, bold=True, font_name="黑体", index=index, first_line_indent_mm=None)


def en_abstract_title_para(index: int = 0) -> ParagraphInfo:
    return make_para(text="Abstract", style_name="Normal", alignment="居中", font_size_pt=16, bold=True, font_name="Times New Roman", index=index, first_line_indent_mm=None)


def body_para(text: str = "正文内容", index: int = 0) -> ParagraphInfo:
    return make_para(text=text, style_name="Normal", alignment="两端对齐", font_size_pt=12, bold=False, font_name="宋体", index=index)


def heading1_para(text: str = "第一章 绪论", index: int = 0) -> ParagraphInfo:
    return make_para(text=text, style_name="Heading 1", alignment="居中", font_size_pt=16, bold=True, font_name="宋体", index=index, first_line_indent_mm=None)


def caption_para(text: str = "表3-1 数据表", index: int = 0) -> ParagraphInfo:
    return make_para(text=text, style_name="Normal", alignment="居中", font_size_pt=10.5, bold=False, font_name="宋体", index=index, first_line_indent_mm=None)


# ═══════════════════════════════════════════════
# Mock docx Paragraph (用于对齐检查)
# ═══════════════════════════════════════════════

class MockDocxParagraph:
    """模拟 python-docx Paragraph 对象，用于 _resolve_alignment。"""
    def __init__(self, alignment: int = 1):
        self.alignment = alignment

    def __len__(self):
        return 1
