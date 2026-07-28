"""
数据模型与常量定义。

包含：段落信息、检查结果、章节类型、字号映射、字体别名等。
所有模块共享的基础数据结构。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Set, Tuple


# ═══════════════════════════════════════════════════════
# 枚举定义
# ═══════════════════════════════════════════════════════

class Severity:
    """检查结果严重程度（标签不含 emoji，图标由 reporter 层负责）"""
    ERROR = "错误"
    WARNING = "警告"
    INFO = "提示"
    PASS = "通过"


class SectionType(Enum):
    """章节类型枚举"""
    COVER = "封面"
    DECLARATION = "声明"
    CN_ABSTRACT = "中文摘要"
    EN_ABSTRACT = "英文摘要"
    TOC = "目录"
    MAIN_TITLE = "一级标题"
    SUB_TITLE = "二级标题"
    SUB_SUB_TITLE = "三级标题"
    BODY = "正文"
    CONCLUSION = "结论"
    REFERENCES = "参考文献"
    ACKNOWLEDGEMENTS = "致谢"
    CAPTION = "图表标注"
    UNKNOWN = "未知"
    TABLE = "表格内容"


# ═══════════════════════════════════════════════════════
# 字号映射
# ═══════════════════════════════════════════════════════

# pt → 中文字号
PT_TO_CHINESE: Dict[float, str] = {
    42: "初号", 36: "小初", 26: "一号", 24: "小一",
    22: "二号", 18: "小二", 16: "三号", 15: "小三",
    14: "四号", 12: "小四", 10.5: "五号", 9: "小五",
    7.5: "六号", 6.5: "小六", 5.5: "七号", 5: "八号",
}

# 中文字号 → pt
CHINESE_TO_PT: Dict[str, float] = {v: k for k, v in PT_TO_CHINESE.items()}


def pt_to_chinese(pt_value: Optional[float]) -> str:
    """将 pt 值转换为最接近的中文字号名称。"""
    if pt_value is None:
        return "?"
    for p in sorted(PT_TO_CHINESE.keys(), reverse=True):
        if pt_value >= p - 0.5:
            return PT_TO_CHINESE[p]
    return f"{pt_value:.1f}pt"


def chinese_to_pt(name: str) -> Optional[float]:
    """将中文字号名称转换为 pt 值。"""
    return CHINESE_TO_PT.get(name)


# ═══════════════════════════════════════════════════════
# 字体别名（用于跨平台/跨版本字体名匹配）
# ═══════════════════════════════════════════════════════

FONT_ALIASES: Dict[str, Set[str]] = {
    "宋体": {
        "宋体", "SimSun", "simsun", "SIMSUN",
        "宋体-方正超大字符集", "Songti SC",
    },
    "黑体": {
        "黑体", "SimHei", "simhei", "SIMHEI",
        "Heiti SC", "黑体-简",
    },
    "Times New Roman": {
        "Times New Roman", "times new roman", "TIMES NEW ROMAN",
        "TimesNewRoman", "TimesNewRomanPSMT", "Times",
    },
}


def normalize_font_name(name: Optional[str]) -> str:
    """将字体名标准化为规范名称（用于比较）。"""
    if not name:
        return ""
    name_clean = name.strip()
    for standard, aliases in FONT_ALIASES.items():
        if name_clean in aliases:
            return standard
    return name_clean


def font_matches(actual: Optional[str], expected: str) -> bool:
    """检查实际字体名是否匹配期望字体（考虑别名）。"""
    if not actual:
        return False
    normalized = normalize_font_name(actual)
    aliases = FONT_ALIASES.get(expected, {expected})
    return normalized in aliases or actual.strip() in aliases


# ═══════════════════════════════════════════════════════
# 行距常量
# ═══════════════════════════════════════════════════════

LINE_SPACING_RULE_NAMES: Dict[int, str] = {
    0: "单倍行距",
    1: "1.5倍行距",
    2: "2倍行距",
    3: "最小值",
    4: "固定值",
    5: "多倍行距",
}

# 对齐方式枚举值 → 中文名
ALIGNMENT_NAMES: Dict[int, str] = {
    0: "靠左",
    1: "居中",
    2: "靠右",
    3: "两端对齐",
    4: "分散对齐",
}


# ═══════════════════════════════════════════════════════
# 数据类
# ═══════════════════════════════════════════════════════

@dataclass
class RunInfo:
    """段落内单个文本运行的格式信息。"""
    index: int
    text: str
    font_name: str
    font_size_pt: Optional[float]
    bold: bool
    italic: bool


@dataclass
class ParagraphInfo:
    """段落的完整格式信息。"""
    index: int                                     # 段落序号
    text: str                                      # 前200字符（用于显示）
    text_full: str                                 # 完整文本
    char_count: int                                # 字符数
    style_name: str                                # Word 样式名
    alignment: str                                 # 对齐方式中文描述
    line_spacing_rule: str                         # 行距规则中文描述
    line_spacing_value: Optional[float] = None     # 行距值(pt 或倍数)
    line_spacing_desc: str = ""                    # 行距完整描述
    runs: List[RunInfo] = field(default_factory=list)
    font_names: List[str] = field(default_factory=list)
    avg_font_size_pt: Optional[float] = None
    has_bold: bool = False
    has_italic: bool = False
    page: int = 0
    section_type: SectionType = SectionType.UNKNOWN
    section_reason: str = ""
    chapter: str = ""                              # 所属章节路径，如 "第一章 绪论 → 1.1 研究背景"
    first_line_indent_mm: Optional[float] = None   # 段首缩进(mm)

    @property
    def dominant_font_name(self) -> str:
        """获取段落中占比最大的字体名。"""
        if not self.font_names:
            return "未设置"
        return self.font_names[0]

    @property
    def dominant_font_size_pt(self) -> Optional[float]:
        """获取段落中占比最大的字号(pt)。"""
        return self.avg_font_size_pt


@dataclass
class CheckResult:
    """单条排版检查结果。"""
    section: str                     # 章节名
    severity: str                    # 严重程度
    para_index: int                  # 段落序号(-1 表示整节缺失)
    page: int                        # 页码(-1 表示未知)
    location: str                    # 具体位置(如"标题"、"正文"、"关键词标签")
    rule: str                        # 检查项(如"字体名称"、"字号"、"行距")
    message: str                     # 人类可读消息
    expected: str                    # 期望值
    actual: str                      # 实际值
    chapter: str = ""                # 所属章节路径，如 "第一章 绪论"
    snippet: str = ""                # 段落文本片段(前80字符)


@dataclass
class SectionCheckResult:
    """单个章节的全部检查结果汇总。"""
    section_type: SectionType
    paragraph_count: int
    results: List[CheckResult]

    @property
    def error_count(self) -> int:
        return sum(1 for r in self.results if r.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for r in self.results if r.severity == Severity.WARNING)

    @property
    def info_count(self) -> int:
        return sum(1 for r in self.results if r.severity == Severity.INFO)

    @property
    def is_clean(self) -> bool:
        return len(self.results) == 0
