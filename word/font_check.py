#!/usr/bin/env python3
"""
论文排版合规检查工具

根据「字体要求声明.txt」中的排版规范，对 Word 论文文档进行自动化检查。

用法:
    python font_check.py <论文文件.docx>         # 检查指定文件
    python font_check.py                         # 检查默认文件 (10.论文终稿.docx)
    python font_check.py -o report.json <文件>   # 导出 JSON 报告
    python font_check.py --no-color <文件>       # 禁用彩色输出

架构:
    core/models.py              — 数据模型 & 常量
    core/doc_reader.py          — 文档读取 & 格式提取
    core/section_classifier.py  — 段落结构分类
    core/checker_base.py        — 检查器基类 (可复用断言方法)
    checkers/*.py               — 各章节检查器 (封面/声明/摘要/目录/标题/正文/结论/参考文献/致谢)
    reporter.py                 — 结果格式化输出
"""
from __future__ import annotations
import sys
import os
from typing import List, Dict

from core.models import ParagraphInfo, CheckResult, SectionType, Severity
from core.doc_reader import read_document, extract_table_paragraphs
from core.section_classifier import classify_all, group_by_section
from checkers import get_checker
from checkers.cn_abstract import CNAbstractChecker
from checkers.en_abstract import ENAbstractChecker
from checkers.translation import check_translation_accuracy
from core.llm_client import get_api_key
from reporter import TerminalReporter, export_to_json


# ═══════════════════════════════════════════════════════
# 核心编排
# ═══════════════════════════════════════════════════════

def check_document(
    doc_path: str,
    deepseek_api_key: str | None = None,
    skip_translation: bool = False,
) -> List[CheckResult]:
    """
    执行完整的排版合规检查。

    流程:
      1. 读取文档 → 提取每个段落的格式信息
      2. 段落分类 → 封面/声明/摘要/目录/标题/正文/结论/参考文献/致谢
      3. 分章检查 → 各章节检查器按规则验证
      4. 翻译检查 → LLM 判断中英文摘要翻译准确性
      5. 汇总结果 → 返回所有 CheckResult

    Args:
        doc_path: .docx 文件路径
        deepseek_api_key: DeepSeek API key（可选，默认从环境变量读取）
        skip_translation: 是否跳过翻译准确性检查

    Returns:
        List[CheckResult]: 所有检查结果
    """
    # ── Step 1: 读取文档 ──
    doc, paragraphs, page_map = read_document(doc_path)

    if not paragraphs:
        print("错误: 文档为空或未检测到任何段落内容。")
        return []

    # ── Step 2: 段落分类 ──
    paragraphs = classify_all(doc, paragraphs, page_map)

    # 提取表格内容（独立处理）
    table_paras = extract_table_paragraphs(doc)

    # ── Step 3: 按章节分组 ──
    sections = group_by_section(paragraphs)
    # 将 SUB_SUB_TITLE 合并到 HeadingChecker 处理
    if SectionType.SUB_SUB_TITLE in sections:
        if SectionType.SUB_TITLE in sections:
            sections[SectionType.SUB_TITLE].extend(sections[SectionType.SUB_SUB_TITLE])
        else:
            sections[SectionType.SUB_TITLE] = sections[SectionType.SUB_SUB_TITLE]

    # ── Step 4: 分章检查 ──
    all_results: List[CheckResult] = []

    # 按特定顺序检查（更符合论文结构阅读习惯）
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
    translation_results = _check_translation(sections, deepseek_api_key, skip_translation)
    all_results.extend(translation_results)

    # ── Step 6: 返回结果 ──
    return all_results


# ═══════════════════════════════════════════════════════
# 翻译检查辅助
# ═══════════════════════════════════════════════════════

def _extract_abstract_texts(
    sections: dict,
) -> tuple:
    """
    从已分类的段落中提取中英文摘要的正文和关键词文本。

    采用两层策略：
      1. 优先复用现有检查器的结构解析（精确但有限制）
      2. 若解析不到关键词，回退到宽松匹配（覆盖长关键词行的场景）

    Args:
        sections: group_by_section 返回的 {SectionType: [ParagraphInfo]}

    Returns:
        (cn_body, cn_keywords, en_body, en_keywords) 四个字符串
    """
    cn_paras = sections.get(SectionType.CN_ABSTRACT, [])
    en_paras = sections.get(SectionType.EN_ABSTRACT, [])

    # 复用现有检查器的结构解析逻辑
    cn_checker = CNAbstractChecker()
    en_checker = ENAbstractChecker()

    # 解析中文摘要
    cn_heading, cn_body_paras, cn_kw_para = cn_checker._parse_structure(cn_paras)
    cn_body = "".join(p.text_full for p in cn_body_paras).strip()
    cn_keywords = cn_kw_para.text_full.strip() if cn_kw_para else ""

    # 回退：如果标准解析未找到中文关键词，尝试宽松匹配
    if not cn_keywords:
        for p in cn_paras:
            if "关键词" in p.text and len(p.text_full) <= 200:
                cn_keywords = p.text_full.strip()
                break

    # 解析英文摘要
    en_heading, en_body_paras, en_kw_para = en_checker._parse_structure(en_paras)
    en_body = "".join(p.text_full for p in en_body_paras).strip()
    en_keywords = en_kw_para.text_full.strip() if en_kw_para else ""

    # 回退：如果标准解析未找到英文关键词，尝试宽松匹配（覆盖长关键词行）
    if not en_keywords:
        for p in en_paras:
            text = p.text.strip()
            for label in ["Key words", "Key Words", "KEY WORDS", "Keywords", "KEYWORDS"]:
                if label.lower() in text.lower() and len(p.text_full) <= 300:
                    en_keywords = p.text_full.strip()
                    break
            if en_keywords:
                break

    return cn_body, cn_keywords, en_body, en_keywords


def _check_translation(
    sections: dict,
    api_key: str | None = None,
    skip: bool = False,
) -> list:
    """
    执行翻译准确性检查（如果条件满足）。

    Args:
        sections: group_by_section 返回的分组段落
        api_key: DeepSeek API key
        skip: 是否跳过翻译检查

    Returns:
        List[CheckResult]
    """
    if skip:
        return []

    cn_body, cn_keywords, en_body, en_keywords = _extract_abstract_texts(sections)

    # 如果中英文摘要都不存在，跳过
    if not cn_body and not en_body:
        return []

    return check_translation_accuracy(
        cn_text=cn_body,
        en_text=en_body,
        cn_keywords=cn_keywords,
        en_keywords=en_keywords,
        api_key=api_key,
    )


# ═══════════════════════════════════════════════════════
# 命令行接口
# ═══════════════════════════════════════════════════════

def main():
    """命令行入口。"""
    import argparse

    parser = argparse.ArgumentParser(
        description="论文排版合规检查工具 — 根据字体要求声明自动检测 Word 论文格式",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python font_check.py                          # 检查默认文件
  python font_check.py 论文.docx                # 检查指定文件
  python font_check.py -o report.json 论文.docx # 导出 JSON 报告
  python font_check.py --no-color               # 禁用彩色输出
        """,
    )
    parser.add_argument(
        "doc_file", nargs="?", default=None,
        help="要检查的 .docx 文件路径（默认: 10.论文终稿.docx）"
    )
    parser.add_argument(
        "-o", "--output", metavar="JSON_FILE",
        help="将检查结果导出为 JSON 文件"
    )
    parser.add_argument(
        "--no-color", action="store_true",
        help="禁用 ANSI 彩色输出（适用于不支持颜色的终端）"
    )
    parser.add_argument(
        "--json", action="store_true",
        help="以 JSON 格式输出到标准输出"
    )
    parser.add_argument(
        "--deepseek-api-key", metavar="KEY",
        help="DeepSeek API Key，用于翻译准确性检查（也可通过环境变量 DEEPSEEK_API_KEY 设置）"
    )
    parser.add_argument(
        "--skip-translation-check", action="store_true",
        help="跳过中英文摘要翻译准确性检查"
    )

    args = parser.parse_args()

    # 确定目标文件
    doc_file = args.doc_file
    if doc_file is None:
        # 默认文件
        default_file = os.path.join(os.path.dirname(__file__), "10.论文终稿.docx")
        if os.path.exists(default_file):
            doc_file = default_file
        else:
            print("错误: 未指定文件，且未找到默认文件「10.论文终稿.docx」")
            print("用法: python font_check.py <论文文件.docx>")
            sys.exit(1)

    if not os.path.exists(doc_file):
        print(f"错误: 找不到文件「{doc_file}」")
        sys.exit(1)

    # 执行检查
    print(f"正在检查: {doc_file}")
    if not args.skip_translation_check:
        api_key = get_api_key(args.deepseek_api_key)
        if api_key:
            print("已启用翻译准确性检查（DeepSeek API）")
        else:
            print("提示: 未配置 DeepSeek API Key，将跳过翻译准确性检查")
            print("       设置环境变量 DEEPSEEK_API_KEY 或使用 --deepseek-api-key 参数")
    else:
        print("已跳过翻译准确性检查")
    print(f"请稍候...")
    results = check_document(
        doc_file,
        deepseek_api_key=args.deepseek_api_key,
        skip_translation=args.skip_translation_check,
    )

    # ── 输出 ──
    if args.json:
        # JSON 模式输出到 stdout
        import json
        data = {
            "file": doc_file,
            "total": len(results),
            "errors": sum(1 for r in results if r.severity == Severity.ERROR),
            "warnings": sum(1 for r in results if r.severity == Severity.WARNING),
            "info": sum(1 for r in results if r.severity == Severity.INFO),
            "results": [
                {
                    "section": r.section,
                    "severity": r.severity,
                    "para_index": r.para_index,
                    "page": r.page,
                    "location": r.location,
                    "rule": r.rule,
                    "message": r.message,
                    "expected": r.expected,
                    "actual": r.actual,
                    "snippet": r.snippet,
                }
                for r in results
            ],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        # 终端美化输出
        reporter = TerminalReporter(use_color=not args.no_color)

        # 统计段落和章节
        # (需要重新读取来获取计数——这里简化处理)
        reporter.print_header(doc_file, len(results), 0)
        reporter.print_summary(results)
        reporter.print_results_by_section(results)
        reporter.print_footer()

    # 导出 JSON（如果指定）
    if args.output:
        export_to_json(results, args.output)

    # 返回退出码：有错误则非0
    error_count = sum(1 for r in results if r.severity == Severity.ERROR)
    if error_count > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
