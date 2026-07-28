"""
排版检查结果格式化输出。

支持终端美化输出（ANSI 彩色）和 JSON 导出两种模式。
所有输出字符均为 ASCII/GBK 安全（不使用 emoji）。
"""
from __future__ import annotations
import json
from typing import List, Dict
from collections import defaultdict

from core.models import CheckResult, SectionType, Severity


# ═══════════════════════════════════════════════════════
# 终端美化输出
# ═══════════════════════════════════════════════════════

class TerminalReporter:
    """终端彩色输出排版检查结果（ASCII-safe，不含 emoji）。"""

    # ANSI 颜色（Windows 10+ 支持）
    RED = '\033[91m'
    YELLOW = '\033[93m'
    GREEN = '\033[92m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    MAGENTA = '\033[95m'
    GRAY = '\033[90m'
    BOLD = '\033[1m'
    RESET = '\033[0m'

    # 严重程度 -> 颜色
    SEVERITY_COLORS = {
        Severity.ERROR: RED,
        Severity.WARNING: YELLOW,
        Severity.INFO: CYAN,
        Severity.PASS: GREEN,
    }

    # 严重程度 -> ASCII 图标
    SEVERITY_ICONS = {
        Severity.ERROR: '[ERR]',
        Severity.WARNING: '[WARN]',
        Severity.INFO: '[INFO]',
        Severity.PASS: '[OK]',
    }

    def __init__(self, use_color: bool = True):
        self.use_color = use_color

    def _c(self, text: str, color: str) -> str:
        """Apply ANSI color if enabled."""
        if self.use_color:
            return f"{color}{text}{self.RESET}"
        return text

    def print_header(self, doc_path: str, total_paras: int, total_sections: int):
        """Print report header."""
        print()
        print(self._c("=" * 70, self.BOLD))
        print(self._c("  论文排版合规检查报告", self.BOLD))
        print(self._c("=" * 70, self.BOLD))
        print(f"  文件: {doc_path}")
        print(f"  段落: {total_paras} 个非空段落")
        print(f"  章节: {total_sections} 个已识别章节")
        print(self._c("=" * 70, self.BOLD))
        print()

    def print_summary(self, all_results: List[CheckResult]):
        """Print summary statistics."""
        error_count = sum(1 for r in all_results if r.severity == Severity.ERROR)
        warn_count = sum(1 for r in all_results if r.severity == Severity.WARNING)
        info_count = sum(1 for r in all_results if r.severity == Severity.INFO)

        print(self._c("[ 检查摘要 ]", self.BOLD))
        print(f"  总检查项: {len(all_results)}")
        print(f"  {self._c(f'错误: {error_count}', self.RED)}")
        print(f"  {self._c(f'警告: {warn_count}', self.YELLOW)}")
        print(f"  {self._c(f'提示: {info_count}', self.CYAN)}")

        if error_count == 0 and warn_count == 0:
            print()
            print(self._c("  [OK] 恭喜！所有可检测的排版要求均已满足。", self.GREEN))
        elif error_count == 0:
            print()
            print(self._c("  [WARN] 未检测到明确错误，但有警告项需关注。", self.YELLOW))
        else:
            print()
            print(self._c(f"  [ERR] 发现 {error_count} 项排版错误，请修正。", self.RED))
        print()

    def print_results_by_section(self, all_results: List[CheckResult]):
        """Print results grouped by section."""
        # Group by section
        groups: Dict[str, List[CheckResult]] = defaultdict(list)
        for r in all_results:
            groups[r.section].append(r)

        # Sort by severity
        def severity_order(r: CheckResult) -> int:
            order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
            return order.get(r.severity, 3)

        print(self._c("[ 逐章检查结果 ]", self.BOLD))
        print()

        for section_name in sorted(groups.keys()):
            results = groups[section_name]
            results.sort(key=severity_order)

            section_errors = sum(1 for r in results if r.severity == Severity.ERROR)
            section_warns = sum(1 for r in results if r.severity == Severity.WARNING)
            section_infos = sum(1 for r in results if r.severity == Severity.INFO)

            # Section title with status
            status_parts = []
            if section_errors > 0:
                status_parts.append(self._c(f"{section_errors} ERR", self.RED))
            if section_warns > 0:
                status_parts.append(self._c(f"{section_warns} WARN", self.YELLOW))
            if section_infos > 0:
                status_parts.append(self._c(f"{section_infos} INFO", self.CYAN))

            status = "  ".join(status_parts) if status_parts else self._c("OK", self.GREEN)
            print(self._c(f"  --- [{section_name}]  {status}", self.BOLD))

            for i, r in enumerate(results):
                icon = self.SEVERITY_ICONS.get(r.severity, '[?]')
                color = self.SEVERITY_COLORS.get(r.severity, '')

                # Build message line
                loc = f"[{r.location}]" if r.location else ""
                rule = f"[{r.rule}]" if r.rule else ""
                msg = f"  {icon} {loc} {rule} {r.message}"
                print(self._c(msg, color))

                # Expected vs actual
                if r.expected and r.actual:
                    detail = f"       期望: {r.expected}  -->  实际: {r.actual}"
                    print(self._c(detail, self.GRAY))

                # Paragraph snippet
                if r.snippet:
                    snippet_display = r.snippet[:60]
                    print(self._c(f"       段落: \"{snippet_display}\"", self.GRAY))

            print()

    def print_footer(self):
        """Print footer with legend."""
        print(self._c("-" * 70, self.GRAY))
        print(self._c("  图例:", self.GRAY))
        print(self._c("  [ERR]  错误: 明确违反排版要求，建议修正", self.RED))
        print(self._c("  [WARN] 警告: 疑似问题或无法确认，建议人工核查", self.YELLOW))
        print(self._c("  [INFO] 提示: 信息性提示，部分要求需人工判断", self.CYAN))
        print(self._c("  [OK]   通过: 对应检查项未发现问题", self.GREEN))
        print()
        print(self._c("  本工具仅检查可程序检测的排版项，完整要求详见「字体要求声明.txt」", self.GRAY))
        print(self._c("  翻译准确性: 支持 DeepSeek LLM 自动检测（需配置 DEEPSEEK_API_KEY）", self.GRAY))
        print(self._c("  无法检测: 颜色、手写签名、孤行控制、姓名准确性等", self.GRAY))
        print(self._c("-" * 70, self.GRAY))
        print()


# ═══════════════════════════════════════════════════════
# JSON 导出
# ═══════════════════════════════════════════════════════

def export_to_json(all_results: List[CheckResult], output_path: str):
    """Export check results to JSON file (UTF-8, no BOM)."""
    data = {
        "total": len(all_results),
        "errors": sum(1 for r in all_results if r.severity == Severity.ERROR),
        "warnings": sum(1 for r in all_results if r.severity == Severity.WARNING),
        "info": sum(1 for r in all_results if r.severity == Severity.INFO),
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
            for r in all_results
        ],
    }
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"检查结果已导出至: {output_path}")
