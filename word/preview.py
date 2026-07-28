"""
HTML 预览生成模块。

使用 mammoth 将 .docx 转换为 HTML，并为每个段落注入 data-para-index 属性，
以便前端实现错误定位。
"""
from __future__ import annotations

import os
import re
import tempfile
from html.parser import HTMLParser
from typing import Tuple, List

import mammoth


def _normalize_text(text: str) -> str:
    """规范化文本用于比较：去空白、去换行。"""
    return re.sub(r'\s+', '', text)


def _build_para_index_lookup(
    all_paragraphs: List[dict],
) -> dict:
    """
    构建从规范化文本 → doc.paragraphs index 的查找表。

    对于多个相同文本的段落，使用列表存储多个匹配项（按索引顺序）。
    """
    lookup: dict = {}
    for entry in all_paragraphs:
        norm = _normalize_text(entry.get("text", ""))
        if not norm:
            continue
        if norm not in lookup:
            lookup[norm] = []
        lookup[norm].append(entry["index"])
    return lookup


def _match_para_index(
    mammoth_text: str,
    lookup: dict,
    fallback_index: int,
) -> int:
    """
    将 mammoth 段落文本匹配到 doc.paragraphs 的索引。

    匹配策略：
      1. 精确规范化匹配（去空白后完全一致）
      2. 前缀匹配（mammoth 文本的前 N 字符在查找表中）
      3. 兜底：保持 mammoth 自身的顺序索引

    Returns:
        doc.paragraphs 中对应段落的 index
    """
    norm = _normalize_text(mammoth_text)
    if not norm:
        return fallback_index

    # 精确匹配
    if norm in lookup:
        candidates = lookup[norm]
        if len(candidates) == 1:
            return candidates[0]
        # 多个相同文本：返回第一个未使用的（简单轮转）
        # 用 fallback_index 作为计数器偏移
        used_idx = fallback_index % len(candidates)
        return candidates[used_idx]

    # 前缀匹配：mammoth 可能截断文本
    for key, candidates in lookup.items():
        if key.startswith(norm[:20]) or norm.startswith(key[:20]):
            return candidates[0]

    return fallback_index


def generate_preview_html(
    docx_data: bytes,
    all_paragraphs: List[dict] | None = None,
) -> Tuple[str, List[dict]]:
    """
    使用 mammoth 将 .docx 转换为 HTML 预览。

    为每个段落添加 data-para-index 属性，以便前端实现错误定位。

    Args:
        docx_data: .docx 文件的二进制数据
        all_paragraphs: 来自 doc.paragraphs 的完整段落列表（含 index+text），
                        用于将 mammoth 段落索引对齐到 python-docx 的段落索引。
                        不传时使用 mammoth 自身的顺序索引。

    Returns:
        (html_string, paragraph_annotations)
          - html_string: 标注后的 HTML，data-para-index 与 CheckResult.para_index 对齐
          - paragraph_annotations: 段落索引与文本对照表
    """
    # 用 mammoth 转换
    with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as tmp:
        tmp.write(docx_data)
        tmp_path = tmp.name

    try:
        with open(tmp_path, 'rb') as f:
            result = mammoth.convert_to_html(f)
        html = result.value
        messages = result.messages  # noqa: F841 — mammoth 转换警告（可选日志）
    finally:
        os.unlink(tmp_path)

    # 解析 HTML，为每个 <p> 标签添加 data-para-index
    # 同时构建段落文本列表
    # ── 构建 doc.paragraphs 索引查找表 ──
    para_lookup = _build_para_index_lookup(all_paragraphs) if all_paragraphs else {}
    para_idx = 0

    class ParaAnnotator(HTMLParser):
        def __init__(self, lookup: dict):
            super().__init__()
            self.output = []
            self.current_text = []
            self.in_p = False
            self.p_attrs = ""
            self.para_list = []
            self.lookup = lookup

        def handle_starttag(self, tag, attrs):
            attr_str = ""
            for k, v in attrs:
                attr_str += f' {k}="{v}"'

            if tag in ('p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li'):
                self.in_p = True
                self.current_text = []
                self.p_attrs = attr_str
            elif self.in_p:
                self.current_text.append(f'<{tag}{attr_str}>')
            else:
                self.output.append(f'<{tag}{attr_str}>')

        def handle_endtag(self, tag):
            if tag in ('p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li'):
                if self.in_p:
                    text = ''.join(self.current_text).strip()
                    nonlocal para_idx
                    # ── 对齐到 doc.paragraphs 索引 ──
                    aligned_idx = _match_para_index(text, self.lookup, para_idx)
                    # 输出带 data-para-index 的标签
                    data_attr = f' data-para-index="{aligned_idx}"'
                    self.output.append(
                        f'<{tag}{data_attr}{self.p_attrs}>'
                        f'{"".join(self.current_text)}'
                        f'</{tag}>'
                    )
                    if text:
                        self.para_list.append({
                            "index": aligned_idx,
                            "text": text[:200],
                            "text_full": text,
                        })
                    para_idx += 1
                    self.in_p = False
                    self.current_text = []
            elif self.in_p:
                self.current_text.append(f'</{tag}>')
            else:
                self.output.append(f'</{tag}>')

        def handle_data(self, data):
            if self.in_p:
                self.current_text.append(data)
            else:
                self.output.append(data)

        def handle_self_closing_tag(self, tag, attrs):
            # 处理自闭合标签如 <br/>, <img/>
            attr_str = ""
            for k, v in attrs:
                attr_str += f' {k}="{v}"'
            if self.in_p:
                self.current_text.append(f'<{tag}{attr_str}/>')
            else:
                self.output.append(f'<{tag}{attr_str}/>')

        # Python 3.8+ 用 handle_startendtag
        def handle_startendtag(self, tag, attrs):
            self.handle_self_closing_tag(tag, attrs)

    annotator = ParaAnnotator(para_lookup)
    # 修复 mammoth 输出中的自闭合标签
    html_fixed = re.sub(r'<br>', '<br/>', html)
    html_fixed = re.sub(r'<hr>', '<hr/>', html_fixed)
    html_fixed = re.sub(r'<img([^>]*)>', r'<img\1/>', html_fixed)
    annotator.feed(html_fixed)
    annotated_html = ''.join(annotator.output)

    return annotated_html, annotator.para_list
