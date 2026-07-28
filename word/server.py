#!/usr/bin/env python3
"""
论文排版检测 Web API 服务器

提供 REST API 接口，接收 .docx 文件上传，执行排版检查，返回：
  - 预览 HTML（由 mammoth 生成，含段落索引标注）
  - 检查结果（按章节分组，包含错误/警告/提示）
  - 段落文本映射（供前端 DOM 交叉索引）

用法:
    python server.py                  # 默认 http://localhost:5000
    python server.py --port 8080      # 指定端口
    python server.py --host 0.0.0.0   # 允许外部访问
"""

from __future__ import annotations

import sys
import os
import io
import json
import tempfile
import argparse
from typing import List, Dict, Optional, Tuple

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS

# 确保可以导入项目模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.models import (
    ParagraphInfo, CheckResult, SectionType, Severity,
    RunInfo, pt_to_chinese,
)
from core.doc_reader import read_document, extract_table_paragraphs
from core.section_classifier import classify_all, group_by_section
from checkers import get_checker
from checkers.cn_abstract import CNAbstractChecker
from checkers.en_abstract import ENAbstractChecker
from checkers.translation import check_translation_accuracy
from core.llm_client import get_api_key
from reporter import export_to_json
from preview import generate_preview_html

# ── Flask 应用 ──
app = Flask(__name__)
CORS(app)  # 允许前端跨域请求

app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB


# ═══════════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════════

# 章节排序（论文结构顺序）
SECTION_ORDER = [
    "封面", "声明", "中文摘要", "英文摘要", "翻译准确性", "目录",
    "正文",
    "参考文献", "致谢",
]

SECTION_ORDER_MAP = {name: i for i, name in enumerate(SECTION_ORDER)}


def _section_sort_key(section_name: str) -> int:
    """按论文结构顺序排序的 key 函数。"""
    return SECTION_ORDER_MAP.get(section_name, 99)


# 中文数字 → 阿拉伯数字
_CN_NUM_MAP = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}


def _chapter_sort_key(name: str) -> tuple:
    """
    从章节名中提取排序键，支持中文数字和阿拉伯数字。
    例如 "正文 · 第三章 系统设计 → 3.2 功能模块" → (0, 3, 0, 3, 2)
    不匹配时返回大数值，排在最后。
    """
    import re

    # 尝试匹配 "正文 · 第X章 ... → N.M ..." 或类似结构
    # 提取所有数字（中文和阿拉伯）
    parts: list = []

    # 1. 找 "第X章" 中的 X
    ch_match = re.search(r'第([一二三四五六七八九十\d]+)章', name)
    if ch_match:
        num_str = ch_match.group(1)
        if num_str.isdigit():
            parts.append(int(num_str))
        else:
            parts.append(_CN_NUM_MAP.get(num_str, 99))

    # 2. 找 "N.M" 或 "N.M.K" 编号
    num_match = re.search(r'(\d+(?:\.\d+)*)', name)
    if num_match:
        for n in num_match.group(1).split('.'):
            parts.append(int(n))

    # 3. 如果什么都没提取到，用字符串保证稳定排序
    if not parts:
        return (99, name)

    return (0, *parts)


def _build_all_paragraphs_list(doc) -> List[dict]:
    """
    构建完整的段落索引映射（包含空段落）。
    遍历 doc.paragraphs 的全部原始下标，供前端 docx-preview 渲染后按序绑定 data-docx-index。

    注意：python-docx 的 doc.paragraphs 仅包含文档正文段落，
    不含页眉（header）和页脚（footer），因此页眉页脚的文本不会被提取。

    Returns:
        [{ "index": 0, "text": "..." }, { "index": 1, "text": "" }, ...]
    """
    result = []
    for idx, para in enumerate(doc.paragraphs):
        text = para.text.strip() if para.text else ""
        result.append({
            "index": idx,
            "text": text[:200],
        })
    return result


def _build_paragraph_map(paragraphs: List[ParagraphInfo]) -> List[dict]:
    """
    构建段落信息列表，供前端 DOM 交叉索引。

    返回格式：
    [
        {
            "index": 0,
            "text": "段落文本(前200字)",
            "text_full": "完整文本",
            "section_type": "封面",
            "page": 1,
            "alignment": "居中",
            "font_name": "黑体",
            "font_size_pt": 22.0,
            "font_size_cn": "二号",
            "bold": true,
            "line_spacing_desc": "固定值20pt",
            "first_line_indent_mm": null
        },
        ...
    ]
    """
    result = []
    for p in paragraphs:
        entry = {
            "index": p.index,
            "text": p.text,
            "text_full": p.text_full,
            "section_type": p.section_type.value if isinstance(p.section_type, SectionType) else str(p.section_type),
            "chapter": p.chapter,
            "page": p.page,
            "alignment": p.alignment,
            "line_spacing_rule": p.line_spacing_rule,
            "line_spacing_value": p.line_spacing_value,
            "line_spacing_desc": p.line_spacing_desc,
            "first_line_indent_mm": p.first_line_indent_mm,
            "char_count": p.char_count,
        }

        # 主要字体信息（取第一个 run 或段落级汇总）
        if p.runs:
            r0 = p.runs[0]
            entry["font_name"] = r0.font_name
            entry["font_size_pt"] = r0.font_size_pt
            entry["font_size_cn"] = pt_to_chinese(r0.font_size_pt)
            entry["bold"] = r0.bold
            entry["italic"] = r0.italic
        else:
            entry["font_name"] = p.dominant_font_name
            entry["font_size_pt"] = p.avg_font_size_pt
            entry["font_size_cn"] = pt_to_chinese(p.avg_font_size_pt)
            entry["bold"] = p.has_bold
            entry["italic"] = p.has_italic

        # 包含所有 run 的信息（用于精细检查）
        runs_detail = []
        for r in p.runs:
            runs_detail.append({
                "index": r.index,
                "text": r.text,
                "font_name": r.font_name,
                "font_size_pt": r.font_size_pt,
                "font_size_cn": pt_to_chinese(r.font_size_pt),
                "bold": r.bold,
                "italic": r.italic,
            })
        entry["runs"] = runs_detail

        result.append(entry)

    return result


def _build_error_list(results: List[CheckResult]) -> List[dict]:
    """
    将检查结果转换为前端友好的格式，按章节分组排序。
    """
    errors = []
    for r in results:
        errors.append({
            "section": r.section,
            "chapter": r.chapter,
            "severity": r.severity,
            "severity_en": (
                "error" if r.severity == Severity.ERROR else
                "warning" if r.severity == Severity.WARNING else
                "info"
            ),
            "para_index": r.para_index,
            "page": r.page,
            "location": r.location,
            "rule": r.rule,
            "message": r.message,
            "expected": r.expected,
            "actual": r.actual,
            "snippet": r.snippet,
        })

    # 按章节顺序排序，同章节内按章节编号 → 严重程度排序
    severity_order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
    errors.sort(key=lambda e: (
        _section_sort_key(e["section"]),
        _chapter_sort_key(e.get("chapter", "")),
        severity_order.get(e["severity"], 3),
        e["para_index"],
    ))

    return errors


def _run_full_check(docx_data: bytes, deepseek_api_key: str | None = None,
                    skip_translation: bool = False) -> dict:
    """
    执行完整的排版检查流程。

    Args:
        docx_data: .docx 文件的二进制数据
        deepseek_api_key: DeepSeek API key
        skip_translation: 是否跳过翻译检查

    Returns:
        完整的检查结果字典
    """
    # 写入临时文件
    with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as tmp:
        tmp.write(docx_data)
        tmp_path = tmp.name

    try:
        # ── Step 1: 读取文档 ──
        doc, paragraphs, page_map = read_document(tmp_path)

        if not paragraphs:
            return {
                "error": True,
                "message": "文档为空或未检测到任何段落内容。",
            }

        # ── Step 2: 段落分类 ──
        paragraphs = classify_all(doc, paragraphs, page_map)

        # 提取表格段落（如果需要）
        table_paras = extract_table_paragraphs(doc)

        # ── Step 3: 按章节分组 ──
        sections = group_by_section(paragraphs)
        if SectionType.SUB_SUB_TITLE in sections:
            if SectionType.SUB_TITLE in sections:
                sections[SectionType.SUB_TITLE].extend(sections[SectionType.SUB_SUB_TITLE])
            else:
                sections[SectionType.SUB_TITLE] = sections[SectionType.SUB_SUB_TITLE]

        # ── Step 4: 分章检查 ──
        all_results: List[CheckResult] = []
        check_order = [
            SectionType.COVER,
            SectionType.DECLARATION,
            SectionType.CN_ABSTRACT,
            SectionType.EN_ABSTRACT,
            SectionType.TOC,
            SectionType.MAIN_TITLE,
            SectionType.SUB_TITLE,
            SectionType.CAPTION,
            SectionType.BODY,
            SectionType.CONCLUSION,
            SectionType.REFERENCES,
            SectionType.ACKNOWLEDGEMENTS,
        ]

        for stype in check_order:
            checker = get_checker(stype)
            if checker is None:
                continue
            section_paras = sections.get(stype, [])
            section_results = checker.check(section_paras)
            all_results.extend(section_results)

        # ── Step 5: 翻译准确性检查 ──
        if not skip_translation:
            # 提取中英文摘要文本
            cn_paras = sections.get(SectionType.CN_ABSTRACT, [])
            en_paras = sections.get(SectionType.EN_ABSTRACT, [])

            cn_checker = CNAbstractChecker()
            en_checker = ENAbstractChecker()

            cn_heading, cn_body_paras, cn_kw_para = cn_checker._parse_structure(cn_paras)
            cn_body = "".join(p.text_full for p in cn_body_paras).strip()
            cn_keywords = cn_kw_para.text_full.strip() if cn_kw_para else ""

            if not cn_keywords:
                for p in cn_paras:
                    if "关键词" in p.text and len(p.text_full) <= 200:
                        cn_keywords = p.text_full.strip()
                        break

            en_heading, en_body_paras, en_kw_para = en_checker._parse_structure(en_paras)
            en_body = "".join(p.text_full for p in en_body_paras).strip()
            en_keywords = en_kw_para.text_full.strip() if en_kw_para else ""

            # Fallback: 如果结构解析没找到正文，尝试从所有 EN_ABSTRACT 段落中提取
            if not en_body and en_paras:
                fallback_body_parts = []
                in_body = False
                for p in en_paras:
                    text_lower = p.text.strip().lower().rstrip('：:')
                    # 跳过标题行（Abstract 开头）
                    if not in_body:
                        if text_lower == "abstract" or text_lower.startswith("abstract:") or text_lower.startswith("abstract："):
                            in_body = True
                            continue
                    if in_body:
                        # 遇到关键词行则停止
                        is_kw = any(
                            kw.lower() in p.text_full.lower()
                            for kw in ["key words", "keywords"]
                        )
                        if is_kw and p.char_count <= 300:
                            break
                        fallback_body_parts.append(p.text_full)
                en_body = "".join(fallback_body_parts).strip()

            if not en_keywords:
                for p in en_paras:
                    text = p.text.strip()
                    for label in ["Key words", "Key Words", "KEY WORDS", "Keywords", "KEYWORDS", "key words", "key Words"]:
                        if label.lower() in text.lower() and len(p.text_full) <= 300:
                            en_keywords = p.text_full.strip()
                            break
                    if en_keywords:
                        break

            if cn_body or en_body:
                translation_results = check_translation_accuracy(
                    cn_text=cn_body,
                    en_text=en_body,
                    cn_keywords=cn_keywords,
                    en_keywords=en_keywords,
                    api_key=deepseek_api_key,
                )
                all_results.extend(translation_results)

        # ── Step 6: 构建输出 ──
        error_list = _build_error_list(all_results)
        paragraph_map = _build_paragraph_map(paragraphs)

        # 完整段落索引映射（含空段落），供前端 docx-preview DOM 注入 data-docx-index
        all_paragraphs = _build_all_paragraphs_list(doc)

        # 按章节分组错误 —— 以 section 为主键，正文内部按 chapter 排序
        errors_by_section: Dict[str, list] = {}
        for e in error_list:
            group_key = e["section"]
            if group_key not in errors_by_section:
                errors_by_section[group_key] = []
            errors_by_section[group_key].append(e)

        # 排序：SECTION_ORDER 内的按顺序排，章节按编号排在目录和结论之间
        def _group_sort_key(name: str) -> tuple:
            order = _section_sort_key(name)
            if order < 99:
                return (order, _chapter_sort_key(name))
            # 不在 SECTION_ORDER 中的（章节名），放在目录(5)和结论(6)之间
            return (5.5, _chapter_sort_key(name))

        ordered_sections = []
        seen_names: set = set()

        # 从 errors_by_section 构建已有章节，同时确保 SECTION_ORDER 中的章节都出现（即使是空的）
        all_section_names = set(errors_by_section.keys()) | set(SECTION_ORDER)
        for sec_name in sorted(all_section_names, key=_group_sort_key):
            items = errors_by_section.get(sec_name, [])
            ordered_sections.append({
                "name": sec_name,
                "error_count": sum(1 for e in items if e["severity_en"] == "error"),
                "warning_count": sum(1 for e in items if e["severity_en"] == "warning"),
                "info_count": sum(1 for e in items if e["severity_en"] == "info"),
                "items": items,
            })

        # 统计
        total_errors = sum(1 for r in all_results if r.severity == Severity.ERROR)
        total_warnings = sum(1 for r in all_results if r.severity == Severity.WARNING)
        total_info = sum(1 for r in all_results if r.severity == Severity.INFO)

        return {
            "error": False,
            "file_name": os.path.basename(tmp_path),
            "summary": {
                "total": len(all_results),
                "errors": total_errors,
                "warnings": total_warnings,
                "info": total_info,
            },
            "sections": ordered_sections,
            "errors": error_list,  # 扁平化列表（兼容旧接口）
            "paragraphs": paragraph_map,
            "paragraph_count": len(paragraphs),
            "all_paragraphs": all_paragraphs,
            "translation_checked": not skip_translation and bool(deepseek_api_key),
        }

    finally:
        os.unlink(tmp_path)


# ═══════════════════════════════════════════════════════════════
# API 路由
# ═══════════════════════════════════════════════════════════════


@app.route('/api/health', methods=['GET'])
def health_check():
    """健康检查端点。"""
    return jsonify({"status": "ok", "service": "论文排版检测API"})


@app.route('/api/check', methods=['POST'])
def check_document_api():
    """
    上传 .docx 文件并执行排版检查。

    Request:
        multipart/form-data
        - file: .docx 文件（必填）
        - skip_translation: "true" 跳过翻译检查（可选）

    Response (JSON):
        {
            "error": false,
            "file_name": "论文.docx",
            "preview_html": "<html>...",
            "summary": { "total": 25, "errors": 10, "warnings": 12, "info": 3 },
            "sections": [
                {
                    "name": "封面",
                    "error_count": 2, "warning_count": 0, "info_count": 0,
                    "items": [ {...}, {...} ]
                },
                ...
            ],
            "errors": [ ... ],          // 扁平化（兼容）
            "paragraphs": [ ... ],       // 段落信息映射
            "paragraph_count": 120,
            "translation_checked": true
        }
    """
    if 'file' not in request.files:
        return jsonify({"error": True, "message": "未找到上传文件，请使用 'file' 字段上传 .docx 文件。"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": True, "message": "文件名为空。"}), 400

    if not file.filename.lower().endswith('.docx'):
        return jsonify({"error": True, "message": "仅支持 .docx 格式文件。"}), 400

    # 读取文件数据
    docx_data = file.read()
    if len(docx_data) == 0:
        return jsonify({"error": True, "message": "上传的文件为空。"}), 400

    # 是否跳过翻译检查
    skip_translation = request.form.get('skip_translation', 'false').lower() == 'true'

    # 获取 API Key
    api_key = get_api_key(None)

    # 执行检查
    try:
        result = _run_full_check(docx_data, api_key, skip_translation)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            "error": True,
            "message": f"检查过程出错: {str(e)}",
        }), 500

    # 生成预览 HTML（传入 all_paragraphs 用于索引对齐）
    try:
        all_paragraphs = result.get("all_paragraphs", [])
        preview_html, html_paragraphs = generate_preview_html(docx_data, all_paragraphs)
        result["preview_html"] = preview_html
        result["html_paragraphs"] = html_paragraphs  # mammoth 解析出的段落文本
    except Exception as e:
        import traceback
        traceback.print_exc()
        result["preview_html"] = ""
        result["html_paragraphs"] = []
        result["preview_error"] = str(e)

    return jsonify(result)


@app.route('/api/preview', methods=['POST'])
def preview_document_api():
    """
    仅生成 .docx 的 HTML 预览（不执行检查）。

    Request:
        multipart/form-data
        - file: .docx 文件

    Response (JSON):
        {
            "preview_html": "<html>...",
            "paragraphs": [ { "index": 0, "text": "..." }, ... ]
        }
    """
    if 'file' not in request.files:
        return jsonify({"error": True, "message": "未找到上传文件。"}), 400

    file = request.files['file']
    if not file.filename.lower().endswith('.docx'):
        return jsonify({"error": True, "message": "仅支持 .docx 格式文件。"}), 400

    docx_data = file.read()
    try:
        preview_html, html_paragraphs = generate_preview_html(docx_data)
        return jsonify({
            "error": False,
            "preview_html": preview_html,
            "paragraphs": html_paragraphs,
        })
    except Exception as e:
        return jsonify({"error": True, "message": str(e)}), 500


# ═══════════════════════════════════════════════════════════════
# 静态文件服务（用于部署前端构建产物）
# ═══════════════════════════════════════════════════════════════

@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_frontend(path):
    """
    服务前端静态文件（生产模式）。
    开发模式下前端通过 Vite 开发服务器独立运行。
    """
    # 尝试从 web-front/dist 目录提供服务
    frontend_dir = os.path.join(os.path.dirname(__file__), '..', 'web-front', 'dist')
    if os.path.exists(frontend_dir):
        if path and os.path.exists(os.path.join(frontend_dir, path)):
            return send_file(os.path.join(frontend_dir, path))
        return send_file(os.path.join(frontend_dir, 'index.html'))
    return jsonify({
        "message": "论文排版检测 API 服务正在运行",
        "endpoints": {
            "/api/health": "健康检查",
            "/api/check": "上传 .docx 并执行排版检查",
            "/api/preview": "上传 .docx 并生成 HTML 预览",
        },
        "note": "前端开发模式请使用 npm run dev（在 web-front 目录下）",
    }), 200


# ═══════════════════════════════════════════════════════════════
# 启动入口
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="论文排版检测 Web API 服务器")
    parser.add_argument("--port", type=int, default=5000, help="服务端口（默认 5000）")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="绑定地址（默认 127.0.0.1）")
    parser.add_argument("--debug", action="store_true", help="开启调试模式")
    args = parser.parse_args()

    print("=" * 60)
    print("  论文排版检测 Web API 服务器")
    print("=" * 60)
    print(f"  地址: http://{args.host}:{args.port}")
    print(f"  API:  http://{args.host}:{args.port}/api/check")
    print(f"  健康: http://{args.host}:{args.port}/api/health")
    print("=" * 60)
    print()

    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
