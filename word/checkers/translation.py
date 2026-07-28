"""
中英文摘要翻译准确性检查器。

通过 DeepSeek 大模型判断英文摘要是否准确翻译了中文摘要。
从语义准确性、内容完整性、关键词对应、术语规范性四个维度评估。

用法:
    from checkers.translation import check_translation_accuracy

    results = check_translation_accuracy(
        cn_text="中文摘要正文...",
        en_text="English abstract text...",
        cn_keywords="关键词1；关键词2；关键词3",
        en_keywords="keyword1；keyword2；keyword3",
        api_key="sk-xxx",
    )
"""

from __future__ import annotations
from typing import List, Optional

from core.models import CheckResult, Severity
from core.llm_client import (
    TranslationEvaluator,
    TranslationEvalResult,
    DimensionResult,
    DeepSeekError,
    get_api_key,
    DEFAULT_MODEL,
)


# ═══════════════════════════════════════════════════════
# 评估维度 → 中文标签
# ═══════════════════════════════════════════════════════

DIMENSION_LABELS = {
    "语义准确性": "翻译-语义准确性",
    "内容完整性": "翻译-内容完整性",
    "关键词对应": "翻译-关键词对应",
    "术语规范性": "翻译-术语规范性",
}


# ═══════════════════════════════════════════════════════
# 核心函数
# ═══════════════════════════════════════════════════════

def check_translation_accuracy(
    cn_text: str,
    en_text: str,
    cn_keywords: str = "",
    en_keywords: str = "",
    api_key: Optional[str] = None,
    model: str = DEFAULT_MODEL,
) -> List[CheckResult]:
    """
    检查中英文摘要翻译准确性。

    将 LLM 的多维度评估结果转换为标准的 CheckResult 列表，
    可直接汇入现有的排版检查报告流程。

    Args:
        cn_text: 中文摘要正文（纯文本，不含标题）
        en_text: 英文摘要正文（纯文本，不含标题）
        cn_keywords: 中文关键词文本（含"关键词"标签和冒号）
        en_keywords: 英文关键词文本（含"Key words"标签和冒号）
        api_key: DeepSeek API key（可选，默认从环境变量 DEEPSEEK_API_KEY 读取）
        model: 模型名称（默认 deepseek-chat）

    Returns:
        List[CheckResult]: 检查结果列表，可直接合并到总结果中
    """
    # ── 前置检查：API Key ──
    key = get_api_key(api_key)
    if not key:
        return [_make_info(
            "翻译准确性",
            "未配置 DeepSeek API Key，跳过翻译准确性自动检测。"
            "请设置环境变量 DEEPSEEK_API_KEY 或使用 --deepseek-api-key 参数。"
            "此项仍需人工核查。",
        )]

    # ── 前置检查：内容非空 ──
    if not cn_text.strip() and not en_text.strip():
        return [_make_warning(
            "翻译准确性",
            "中英文摘要正文均为空，无法进行翻译准确性检查。",
        )]

    if not cn_text.strip():
        return [_make_warning(
            "翻译准确性",
            "中文摘要正文为空，无法进行翻译准确性对比。请检查中文摘要是否正确提取。",
        )]

    if not en_text.strip():
        return [_make_error(
            "翻译准确性",
            "英文摘要正文为空，但中文摘要存在内容。英文摘要可能缺失或不完整。",
        )]

    # ── 调用 LLM 评估 ──
    evaluator = TranslationEvaluator(api_key=key, model=model)

    try:
        eval_result = evaluator.evaluate(cn_text, en_text, cn_keywords, en_keywords)
    except DeepSeekError as e:
        return [_make_error(
            "翻译准确性",
            f"调用 DeepSeek API 失败: {e}。翻译准确性需人工核查。",
        )]

    # ── 转换结果 ──
    return _convert_to_check_results(eval_result)


# ═══════════════════════════════════════════════════════
# 结果转换
# ═══════════════════════════════════════════════════════

def _convert_to_check_results(eval_result: TranslationEvalResult) -> List[CheckResult]:
    """将 LLM 评估结果转换为 CheckResult 列表。"""
    results: List[CheckResult] = []

    # 如果有错误
    if eval_result.error:
        results.append(_make_error(
            "翻译准确性",
            f"翻译评估出错: {eval_result.error}。请人工核查。",
        ))
        return results

    # ── 整体评估结果 ──
    overall_severity = Severity.INFO if eval_result.overall_pass else Severity.WARNING
    score_label = _score_to_label(eval_result.overall_score)

    results.append(CheckResult(
        section="翻译准确性",
        severity=overall_severity,
        para_index=-1,
        page=-1,
        location="整体评估",
        rule="翻译准确性",
        message=(
            f"翻译整体评估: {score_label}（{eval_result.overall_score}/5分）\n"
            f"{eval_result.overall_comment}"
        ),
        expected="英文摘要应准确翻译中文摘要内容（4分及以上为通过）",
        actual=f"LLM评分 {eval_result.overall_score}/5分",
        snippet="",
    ))

    # ── 各维度结果 ──
    for dim in eval_result.dimensions:
        results.extend(_convert_dimension(dim))

    return results


def _convert_dimension(dim: DimensionResult) -> List[CheckResult]:
    """将单个维度评估结果转换为 CheckResult。"""
    results: List[CheckResult] = []

    rule_label = DIMENSION_LABELS.get(dim.name, f"翻译-{dim.name}")
    severity = Severity.INFO if dim.pass_ else Severity.WARNING
    score_label = _score_to_label(dim.score)

    # 主维度结果
    message_parts = [f"{dim.name}: {score_label}（{dim.score}/5分）"]
    if dim.comment:
        message_parts.append(dim.comment)

    results.append(CheckResult(
        section="翻译准确性",
        severity=severity,
        para_index=-1,
        page=-1,
        location=dim.name,
        rule=rule_label,
        message="\n".join(message_parts),
        expected="通过（4分及以上）" if dim.pass_ else "需改进",
        actual=f"{dim.score}/5分",
        snippet="",
    ))

    # 具体问题明细
    for issue in dim.issues:
        results.append(CheckResult(
            section="翻译准确性",
            severity=severity,
            para_index=-1,
            page=-1,
            location=dim.name,
            rule=rule_label,
            message=f"[问题] {issue}",
            expected="无此问题",
            actual=issue,
            snippet="",
        ))

    return results


# ═══════════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════════

def _score_to_label(score: int) -> str:
    """将 1-5 评分转换为中文标签。"""
    labels = {
        5: "优秀",
        4: "良好",
        3: "一般",
        2: "较差",
        1: "很差",
    }
    return labels.get(score, f"{score}分")


def _make_info(rule: str, message: str) -> CheckResult:
    """创建一个 INFO 级别的 CheckResult。"""
    return CheckResult(
        section="翻译准确性",
        severity=Severity.INFO,
        para_index=-1,
        page=-1,
        location="整体评估",
        rule=rule,
        message=message,
        expected="",
        actual="",
        snippet="",
    )


def _make_warning(rule: str, message: str) -> CheckResult:
    """创建一个 WARNING 级别的 CheckResult。"""
    return CheckResult(
        section="翻译准确性",
        severity=Severity.WARNING,
        para_index=-1,
        page=-1,
        location="整体评估",
        rule=rule,
        message=message,
        expected="",
        actual="",
        snippet="",
    )


def _make_error(rule: str, message: str) -> CheckResult:
    """创建一个 ERROR 级别的 CheckResult。"""
    return CheckResult(
        section="翻译准确性",
        severity=Severity.ERROR,
        para_index=-1,
        page=-1,
        location="整体评估",
        rule=rule,
        message=message,
        expected="",
        actual="",
        snippet="",
    )
