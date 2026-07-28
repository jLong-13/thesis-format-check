"""
DeepSeek API 客户端。

通过 OpenAI 兼容接口调用 DeepSeek 大模型，用于翻译准确性判断等任务。
使用标准库 urllib，无需额外依赖。

用法:
    from core.llm_client import TranslationEvaluator, evaluate_translation

    evaluator = TranslationEvaluator(api_key="sk-xxx")
    result = evaluator.evaluate(cn_text, en_text, cn_keywords, en_keywords)
"""

from __future__ import annotations
import json
import os
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any


# ═══════════════════════════════════════════════════════
# 配置常量
# ═══════════════════════════════════════════════════════

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_CHAT_URL = f"{DEEPSEEK_BASE_URL}/v1/chat/completions"
DEFAULT_MODEL = "deepseek-v4-flash"
DEFAULT_TIMEOUT = 120  # 秒
DEFAULT_MAX_TOKENS = 4096
DEFAULT_TEMPERATURE = 0.1  # 低温度以获得更一致的判断结果


# ═══════════════════════════════════════════════════════
# 数据模型
# ═══════════════════════════════════════════════════════

@dataclass
class DimensionResult:
    """单个评估维度的结果。"""
    name: str                        # 维度名称（如"语义准确性"）
    pass_: bool                      # 是否通过
    score: int                       # 1-5 分
    comment: str                     # 评估说明
    issues: List[str] = field(default_factory=list)  # 发现的具体问题


@dataclass
class TranslationEvalResult:
    """翻译评估的完整结果。"""
    overall_pass: bool               # 整体是否通过
    overall_score: int               # 整体评分 1-5
    overall_comment: str             # 整体评价
    dimensions: List[DimensionResult] = field(default_factory=list)
    raw_response: str = ""           # API 原始响应（调试用）
    error: Optional[str] = None      # 如果调用失败，记录错误信息


# ═══════════════════════════════════════════════════════
# 评估 Prompt 模板
# ═══════════════════════════════════════════════════════

def build_evaluation_prompt(
    cn_text: str,
    en_text: str,
    cn_keywords: str,
    en_keywords: str,
) -> str:
    """构建发送给 LLM 的翻译评估 prompt（重点：关键词对照检查）。"""
    return f"""你是一位严格的学术论文翻译审校专家。请评估以下中英文摘要的翻译质量，**重点关注关键词的对照翻译是否准确**。

## 中文摘要正文
{cn_text if cn_text else "（未提取到中文摘要正文）"}

## 中文关键词
{cn_keywords if cn_keywords else "（未提取到中文关键词）"}

## 英文摘要正文
{en_text if en_text else "（未提取到英文摘要正文）"}

## 英文关键词
{en_keywords if en_keywords else "（未提取到英文关键词）"}

## 评估要求

请从以下四个维度严格评估，每个维度给出 1-5 分（5=优秀，1=严重问题，4分及以上=通过）：

### 1. 语义准确性
英文摘要是否准确传达了中文摘要的核心意思？有无曲解、偏差或歧义？

### 2. 内容完整性
英文摘要是否包含了中文摘要的所有关键信息（研究目的、方法、结果、结论）？有无遗漏或额外添加的内容？

### 3. 关键词对应（⚠️ 重点检查项）
请**逐个对比**中英文关键词的翻译准确性，检查：
- **数量是否一致**：中英文关键词数量是否相同？
- **逐一对照**：每个中文关键词是否有对应的英文关键词？按顺序逐一比对。
- **翻译准确性**：每个英文关键词是否准确翻译了对应中文关键词的含义？特别注意：
  - 专业术语是否使用学术界通用译法而非字面直译
  - 缩略语是否在中文关键词中标注了全称而英文遗漏
  - 近义词是否选择了最贴切的对应词
- **顺序一致性**：中英文关键词的排列顺序是否一致？
- **格式规范**：关键词之间是否使用统一的分隔符（中文分号；英文分号或逗号）？

请在 comment 中逐个列出关键词对照情况，格式如下：
"CN关键词1 → EN关键词1: 准确/不准确（原因）；CN关键词2 → EN关键词2: 准确/不准确（原因）；..."

### 4. 术语规范性
摘要正文中的专业术语翻译是否准确、规范？是否符合国际学术惯例？

## 输出格式
请严格按以下 JSON 格式输出（不要包含 markdown 代码块标记）：
{{
  "overall_pass": true/false,
  "overall_score": 1-5,
  "overall_comment": "整体评价（中文，2-3句话）",
  "dimensions": [
    {{
      "name": "语义准确性",
      "pass": true/false,
      "score": 1-5,
      "comment": "具体评价",
      "issues": ["问题1", "问题2"]
    }},
    {{
      "name": "内容完整性",
      "pass": true/false,
      "score": 1-5,
      "comment": "具体评价",
      "issues": ["问题1"]
    }},
    {{
      "name": "关键词对应",
      "pass": true/false,
      "score": 1-5,
      "comment": "逐对对照: CN词1→EN词1: 准确/不准确(原因); CN词2→EN词2: ...",
      "issues": ["问题1"]
    }},
    {{
      "name": "术语规范性",
      "pass": true/false,
      "score": 1-5,
      "comment": "具体评价",
      "issues": []
    }}
  ]
}}"""


# ═══════════════════════════════════════════════════════
# API 客户端
# ═══════════════════════════════════════════════════════

class DeepSeekClient:
    """DeepSeek API 客户端（OpenAI 兼容接口）。"""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        timeout: int = DEFAULT_TIMEOUT,
        base_url: str = DEEPSEEK_CHAT_URL,
    ):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.base_url = base_url

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> Dict[str, Any]:
        """
        发送聊天请求。

        Args:
            messages: 消息列表 [{"role": "system/user/assistant", "content": "..."}]
            temperature: 采样温度
            max_tokens: 最大输出 token 数

        Returns:
            API 响应的 JSON 对象

        Raises:
            DeepSeekAPIError: API 返回错误
            DeepSeekConnectionError: 网络连接失败
        """
        payload = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }, ensure_ascii=False).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }

        req = urllib.request.Request(
            self.base_url,
            data=payload,
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                response_data = response.read().decode("utf-8")
                return json.loads(response_data)
        except urllib.error.HTTPError as e:
            error_body = ""
            try:
                error_body = e.read().decode("utf-8")
            except Exception:
                pass
            raise DeepSeekAPIError(
                f"HTTP {e.code}: {e.reason}",
                status_code=e.code,
                response_body=error_body,
            )
        except urllib.error.URLError as e:
            raise DeepSeekConnectionError(
                f"无法连接到 DeepSeek API: {e.reason}"
            )
        except (TimeoutError, OSError) as e:
            raise DeepSeekConnectionError(
                f"请求超时或网络错误: {e}"
            )

    def get_response_content(self, response: Dict[str, Any]) -> str:
        """从 API 响应中提取助手消息内容。"""
        try:
            return response["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise DeepSeekAPIError(
                f"无法解析 API 响应结构: {e}",
                response_body=json.dumps(response, ensure_ascii=False),
            )


# ═══════════════════════════════════════════════════════
# 翻译评估器
# ═══════════════════════════════════════════════════════

class TranslationEvaluator:
    """基于 DeepSeek 大模型的中英文摘要翻译准确性评估器。"""

    SYSTEM_PROMPT = (
        "你是一位严谨的学术论文翻译审校专家。你的任务是对比中英文摘要，"
        "判断英文翻译是否准确。请严格按要求的 JSON 格式输出评估结果，"
        "不要添加任何额外的解释或 markdown 标记。"
    )

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        self.client = DeepSeekClient(
            api_key=api_key,
            model=model,
            timeout=timeout,
        )

    def evaluate(
        self,
        cn_text: str,
        en_text: str,
        cn_keywords: str = "",
        en_keywords: str = "",
    ) -> TranslationEvalResult:
        """
        评估中英文摘要的翻译准确性。

        Args:
            cn_text: 中文摘要正文（纯文本）
            en_text: 英文摘要正文（纯文本）
            cn_keywords: 中文关键词（如 "关键词1；关键词2；关键词3"）
            en_keywords: 英文关键词（如 "keyword1；keyword2；keyword3"）

        Returns:
            TranslationEvalResult: 包含多维度评估结果
        """
        # 构建评估 prompt
        user_prompt = build_evaluation_prompt(
            cn_text, en_text, cn_keywords, en_keywords,
        )

        messages = [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        # 调用 API
        try:
            response = self.client.chat(messages)
            content = self.client.get_response_content(response)
            return self._parse_response(content)
        except (DeepSeekAPIError, DeepSeekConnectionError) as e:
            return TranslationEvalResult(
                overall_pass=False,
                overall_score=0,
                overall_comment=f"API 调用失败: {e}",
                error=str(e),
            )

    def _parse_response(self, content: str) -> TranslationEvalResult:
        """解析 LLM 返回的 JSON 评估结果。"""
        # 清理可能的 markdown 代码块标记
        text = content.strip()
        if text.startswith("```"):
            # 去掉 ```json 和结尾的 ```
            lines = text.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines)

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # 尝试提取 JSON 对象
            import re
            match = re.search(r'\{.*\}', content, re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group())
                except json.JSONDecodeError:
                    return TranslationEvalResult(
                        overall_pass=False,
                        overall_score=0,
                        overall_comment="DeepSeek 返回了无法解析的格式，请人工核查翻译准确性",
                        raw_response=content,
                        error=f"JSON 解析失败: 响应包含无效 JSON (前200字: {match.group()[:200]})",
                    )
            else:
                return TranslationEvalResult(
                    overall_pass=False,
                    overall_score=0,
                    overall_comment="DeepSeek 返回了无法解析的格式，请人工核查翻译准确性",
                    raw_response=content,
                    error=f"JSON 解析失败: 响应中未找到 JSON 对象 (前200字: {content[:200]})",
                )

        # 构建结果对象
        dimensions = []
        for dim_data in data.get("dimensions", []):
            dimensions.append(DimensionResult(
                name=dim_data.get("name", "未知维度"),
                pass_=dim_data.get("pass", False),
                score=dim_data.get("score", 1),
                comment=dim_data.get("comment", ""),
                issues=dim_data.get("issues", []),
            ))

        return TranslationEvalResult(
            overall_pass=data.get("overall_pass", False),
            overall_score=data.get("overall_score", 1),
            overall_comment=data.get("overall_comment", ""),
            dimensions=dimensions,
            raw_response=content,
        )


# ═══════════════════════════════════════════════════════
# 异常定义
# ═══════════════════════════════════════════════════════

class DeepSeekError(Exception):
    """DeepSeek API 相关异常的基类。"""
    pass


class DeepSeekAPIError(DeepSeekError):
    """API 返回错误（如 4xx, 5xx）。"""

    def __init__(self, message: str, status_code: int = 0, response_body: str = ""):
        # 尝试从 response_body 中提取更友好的错误信息
        detail = message
        if response_body:
            try:
                body = json.loads(response_body)
                if isinstance(body, dict) and "error" in body:
                    err = body["error"]
                    if isinstance(err, dict) and "message" in err:
                        detail = f"{message} — {err['message']}"
                    elif isinstance(err, str):
                        detail = f"{message} — {err}"
            except (json.JSONDecodeError, TypeError):
                detail = f"{message} — {response_body[:200]}"
        super().__init__(detail)
        self.status_code = status_code
        self.response_body = response_body


class DeepSeekConnectionError(DeepSeekError):
    """网络连接错误。"""
    pass


# ═══════════════════════════════════════════════════════
# 便捷函数
# ═══════════════════════════════════════════════════════

def get_api_key(cli_arg: Optional[str] = None) -> Optional[str]:
    """
    获取 DeepSeek API Key。优先级：CLI 参数 > 环境变量 > 内置默认值。

    Args:
        cli_arg: 命令行传入的 API key

    Returns:
        API key 字符串，如果未找到则返回 None
    """
    if cli_arg:
        return cli_arg
    key = os.environ.get("DEEPSEEK_API_KEY")
    if key:
        return key
    return ""


def evaluate_translation(
    cn_text: str,
    en_text: str,
    cn_keywords: str = "",
    en_keywords: str = "",
    api_key: Optional[str] = None,
    model: str = DEFAULT_MODEL,
) -> TranslationEvalResult:
    """
    便捷函数：一键评估中英文摘要翻译准确性。

    Args:
        cn_text: 中文摘要正文
        en_text: 英文摘要正文
        cn_keywords: 中文关键词
        en_keywords: 英文关键词
        api_key: DeepSeek API key（可选，默认从环境变量读取）
        model: 模型名称

    Returns:
        TranslationEvalResult 评估结果
    """
    key = get_api_key(api_key)
    if not key:
        return TranslationEvalResult(
            overall_pass=False,
            overall_score=0,
            overall_comment="未配置 DeepSeek API Key，无法进行翻译准确性检查。"
                           "请设置环境变量 DEEPSEEK_API_KEY 或通过 --deepseek-api-key 参数提供。",
            error="API Key 缺失",
        )

    evaluator = TranslationEvaluator(api_key=key, model=model)
    return evaluator.evaluate(cn_text, en_text, cn_keywords, en_keywords)
