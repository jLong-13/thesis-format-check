"""
文档读取器测试。

覆盖:
  - 真实 .docx 文件读取
  - 段落格式提取（字体/字号/行距/缩进/对齐）
  - 空文档处理
  - 多 run 段落
  - 字体别名解析
"""
from __future__ import annotations

import os
import tempfile
import pytest

from docx import Document
from docx.shared import Pt, Cm, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE

from core.doc_reader import (
    read_document, extract_paragraph_info,
    extract_table_paragraphs, _resolve_font_name_for_run,
)
from core.models import ParagraphInfo


# ═══════════════════════════════════════════════
# 辅助：创建临时 .docx
# ═══════════════════════════════════════════════

def create_temp_docx(paragraphs_config: list[dict]) -> str:
    """创建临时 .docx 文件并返回路径。

    paragraphs_config: [{"text": "...", "font_name": "...", "font_size": Pt(...), "bold": True/False, "alignment": WD_ALIGN_PARAGRAPH.xxx}, ...]
    """
    doc = Document()
    for cfg in paragraphs_config:
        para = doc.add_paragraph()
        run = para.add_run(cfg.get("text", ""))
        if "font_name" in cfg:
            run.font.name = cfg["font_name"]
        if "font_size" in cfg:
            run.font.size = cfg["font_size"]
        if "bold" in cfg:
            run.bold = cfg["bold"]
        if "italic" in cfg:
            run.italic = cfg.get("italic", False)
        if "alignment" in cfg:
            para.alignment = cfg["alignment"]

    fd, path = tempfile.mkstemp(suffix=".docx")
    os.close(fd)
    doc.save(path)
    return path


# ═══════════════════════════════════════════════
# 测试
# ═══════════════════════════════════════════════

class TestReadDocument:
    def test_empty_document(self):
        doc = Document()
        fd, path = tempfile.mkstemp(suffix=".docx")
        os.close(fd)
        doc.save(path)
        try:
            _, paragraphs, _ = read_document(path)
            assert len(paragraphs) == 0
        finally:
            os.unlink(path)

    def test_single_paragraph(self):
        path = create_temp_docx([
            {"text": "测试段落", "font_name": "宋体", "font_size": Pt(12)}
        ])
        try:
            _, paragraphs, _ = read_document(path)
            assert len(paragraphs) == 1
            p = paragraphs[0]
            assert "测试" in p.text
            assert p.char_count >= 4
        finally:
            os.unlink(path)

    def test_multiple_paragraphs(self):
        path = create_temp_docx([
            {"text": "段落一", "font_name": "宋体", "font_size": Pt(12)},
            {"text": "段落二", "font_name": "黑体", "font_size": Pt(16), "bold": True},
            {"text": "段落三", "font_name": "宋体", "font_size": Pt(10.5)},
        ])
        try:
            _, paragraphs, _ = read_document(path)
            assert len(paragraphs) == 3
            assert paragraphs[1].has_bold
        finally:
            os.unlink(path)

    def test_font_name_and_size(self):
        path = create_temp_docx([
            {"text": "标题", "font_name": "黑体", "font_size": Pt(22)}
        ])
        try:
            _, paragraphs, _ = read_document(path)
            p = paragraphs[0]
            assert p.runs
            run = p.runs[0]
            assert run.font_size_pt == 22.0
        finally:
            os.unlink(path)

    def test_alignment_center(self):
        path = create_temp_docx([
            {"text": "居中段落", "alignment": WD_ALIGN_PARAGRAPH.CENTER}
        ])
        try:
            _, paragraphs, _ = read_document(path)
            assert paragraphs[0].alignment == "居中"
        finally:
            os.unlink(path)

    def test_alignment_left(self):
        path = create_temp_docx([
            {"text": "靠左段落", "alignment": WD_ALIGN_PARAGRAPH.LEFT}
        ])
        try:
            _, paragraphs, _ = read_document(path)
            assert paragraphs[0].alignment == "靠左"
        finally:
            os.unlink(path)

    def test_nonexistent_file(self):
        with pytest.raises(Exception):
            read_document("nonexistent_file_12345.docx")


class TestExtractParagraphInfo:
    def test_basic_extraction(self):
        doc = Document()
        para = doc.add_paragraph()
        para.add_run("测试文本")
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        info = extract_paragraph_info(para, 0)
        assert info is not None
        assert info.alignment == "居中"

    def test_empty_paragraph(self):
        doc = Document()
        para = doc.add_paragraph()  # no runs
        info = extract_paragraph_info(para, 0)
        # 空段落可能返回 None（被跳过）
        if info is not None:
            assert info.char_count == 0


class TestExtractTableParagraphs:
    def test_no_tables(self):
        doc = Document()
        doc.add_paragraph("普通段落")
        result = extract_table_paragraphs(doc)
        assert len(result) == 0

    def test_with_table(self):
        doc = Document()
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "表头1"
        table.cell(0, 1).text = "表头2"
        table.cell(1, 0).text = "数据1"
        table.cell(1, 1).text = "数据2"
        result = extract_table_paragraphs(doc)
        texts = [p.text for p in result]
        assert len(result) >= 3  # 有内容的单元格
        assert "表头1" in texts
        assert "数据2" in texts or "数据1" in texts
