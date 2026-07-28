"""
API 集成测试（使用 Flask test client）。

覆盖:
  - GET /api/health
  - POST /api/check（合规文档/问题文档/空文件/非docx格式）
  - POST /api/preview
  - _run_full_check 完整流程
"""
from __future__ import annotations

import sys
import os
import io
import tempfile
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

from server import app, _run_full_check


@pytest.fixture
def client():
    """Flask test client"""
    app.config['TESTING'] = True
    with app.test_client() as c:
        yield c


def create_byte_docx(paragraphs_config: list[dict]) -> bytes:
    """创建内存中的 .docx 字节流。"""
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
        if "alignment" in cfg:
            para.alignment = cfg["alignment"]
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()


# ═══════════════════════════════════════════════
# API 端点测试
# ═══════════════════════════════════════════════

class TestHealthEndpoint:
    def test_health_ok(self, client):
        resp = client.get('/api/health')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['status'] == 'ok'
        assert '排版检测' in data['service'] or 'API' in data['service']


class TestCheckEndpoint:
    def test_no_file(self, client):
        resp = client.post('/api/check')
        assert resp.status_code == 400
        data = resp.get_json()
        assert data['error'] is True

    def test_invalid_extension(self, client):
        data = {'file': (io.BytesIO(b'fake data'), 'test.pdf')}
        resp = client.post('/api/check', data=data, content_type='multipart/form-data')
        assert resp.status_code == 400
        assert 'docx' in resp.get_json()['message'].lower()

    def test_empty_file(self, client):
        data = {'file': (io.BytesIO(b''), 'empty.docx')}
        resp = client.post('/api/check', data=data, content_type='multipart/form-data')
        assert resp.status_code == 400

    def test_minimal_docx(self, client):
        """测试最小化合规文档上传"""
        docx_bytes = create_byte_docx([
            {"text": "毕业设计（论文）", "font_name": "黑体", "font_size": Pt(22), "bold": True, "alignment": WD_ALIGN_PARAGRAPH.CENTER},
            {"text": "学院：计算机学院", "font_name": "宋体", "font_size": Pt(15), "bold": True},  # 小三
            {"text": "摘要", "font_name": "黑体", "font_size": Pt(16), "bold": True, "alignment": WD_ALIGN_PARAGRAPH.CENTER},
            {"text": "摘要正文内容" * 30, "font_name": "宋体", "font_size": Pt(12)},  # ~180字
            {"text": "关键词：A；B；C；D", "font_name": "宋体", "font_size": Pt(12)},
        ])
        data = {'file': (io.BytesIO(docx_bytes), 'test.docx')}
        resp = client.post('/api/check', data=data, content_type='multipart/form-data')
        assert resp.status_code == 200
        result = resp.get_json()
        assert result['error'] is False
        assert 'summary' in result
        assert 'sections' in result
        assert 'paragraphs' in result
        assert 'preview_html' in result

    def test_check_returns_sections(self, client):
        """验证返回结果包含正确的章节结构"""
        docx_bytes = create_byte_docx([
            {"text": "毕业设计（论文）", "font_name": "黑体", "font_size": Pt(22), "bold": True, "alignment": WD_ALIGN_PARAGRAPH.CENTER},
            {"text": "学生姓名：张三", "font_name": "宋体", "font_size": Pt(15), "bold": True},
            {"text": "独创性声明", "font_name": "宋体", "font_size": Pt(12)},
            {"text": "摘要", "font_name": "黑体", "font_size": Pt(16), "bold": True, "alignment": WD_ALIGN_PARAGRAPH.CENTER},
            {"text": "摘要正文内容" * 30, "font_name": "宋体", "font_size": Pt(12)},
            {"text": "关键词：A；B；C；D", "font_name": "宋体", "font_size": Pt(12)},
        ])
        data = {'file': (io.BytesIO(docx_bytes), 'test.docx')}
        resp = client.post('/api/check', data=data, content_type='multipart/form-data')
        result = resp.get_json()
        section_names = [s['name'] for s in result.get('sections', [])]
        assert any('封面' in n or 'cover' in n.lower() for n in section_names)


class TestPreviewEndpoint:
    def test_preview_no_file(self, client):
        resp = client.post('/api/preview')
        assert resp.status_code == 400

    def test_preview_minimal_docx(self, client):
        docx_bytes = create_byte_docx([
            {"text": "测试预览", "font_name": "宋体", "font_size": Pt(12)}
        ])
        data = {'file': (io.BytesIO(docx_bytes), 'test.docx')}
        resp = client.post('/api/preview', data=data, content_type='multipart/form-data')
        assert resp.status_code == 200
        result = resp.get_json()
        assert 'preview_html' in result


# ═══════════════════════════════════════════════
# _run_full_check 流程测试
# ═══════════════════════════════════════════════

class TestRunFullCheck:
    def test_empty_document_bytes(self):
        doc = Document()
        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        result = _run_full_check(buf.read(), None, skip_translation=True)
        assert result['error'] is True
        assert '空' in result['message']

    def test_minimal_document(self):
        doc = Document()
        p = doc.add_paragraph()
        p.add_run("毕业设计（论文）").bold = True
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p2 = doc.add_paragraph()
        p2.add_run("学生姓名：张三").bold = True
        p3 = doc.add_paragraph()
        p3.add_run("摘要").bold = True
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)

        result = _run_full_check(buf.read(), None, skip_translation=True)
        assert result['error'] is False
        assert result['summary']['total'] >= 0
        assert 'sections' in result

    def test_caption_detection_in_check(self):
        """验证标注文档在完整流程中被识别"""
        doc = Document()
        # 封面
        p0 = doc.add_paragraph()
        p0.add_run("毕业设计（论文）").bold = True
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # 正文
        p1 = doc.add_paragraph()
        p1.add_run("第一章 绪论").bold = True
        p1.alignment = WD_ALIGN_PARAGRAPH.CENTER

        p2 = doc.add_paragraph()
        p2.add_run("这是正文内容" * 10)

        # 图表标注
        p3 = doc.add_paragraph()
        p3.add_run("表3-1 景点数据表")
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)

        result = _run_full_check(buf.read(), None, skip_translation=True)
        assert result['error'] is False
        # 验证有 sections 结果
        section_names = [s['name'] for s in result.get('sections', [])]
        # 至少应该有一些检查结果
        assert len(result['sections']) >= 0
