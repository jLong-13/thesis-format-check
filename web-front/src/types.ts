/**
 * 共享类型定义 — 与 Python 后端 CheckResult / ParagraphInfo 对应
 */

/** 段落内单个文本运行 */
export interface RunInfo {
  index: number
  text: string
  font_name: string
  font_size_pt: number | null
  font_size_cn: string
  bold: boolean
  italic: boolean
}

/** 段落信息（用于 DOM 交叉索引） */
export interface ParagraphInfo {
  index: number
  text: string
  text_full: string
  section_type: string
  page: number
  alignment: string
  line_spacing_rule: string
  line_spacing_value: number | null
  line_spacing_desc: string
  first_line_indent_mm: number | null
  char_count: number
  font_name: string
  font_size_pt: number | null
  font_size_cn: string
  bold: boolean
  italic: boolean
  runs: RunInfo[]
}

/** mammoth 解析出的 HTML 段落 */
export interface HtmlParagraph {
  index: number
  text: string
  text_full: string
}

/** 完整段落映射条目（含空段落），供 DOM 索引注入 */
export interface AllParagraphInfo {
  index: number
  text: string
}

/** 单条检查结果 */
export interface ErrorItem {
  section: string
  chapter: string
  severity: string
  severity_en: 'error' | 'warning' | 'info'
  para_index: number
  page: number
  location: string
  rule: string
  message: string
  expected: string
  actual: string
  snippet: string
}

/** 按章节分组的错误 */
export interface SectionErrors {
  name: string
  error_count: number
  warning_count: number
  info_count: number
  items: ErrorItem[]
}

/** 检查汇总 */
export interface CheckSummary {
  total: number
  errors: number
  warnings: number
  info: number
}

/** /api/check 的完整响应 */
export interface CheckResponse {
  error: boolean
  message?: string
  file_name?: string
  preview_html?: string
  summary?: CheckSummary
  sections?: SectionErrors[]
  errors?: ErrorItem[]
  paragraphs?: ParagraphInfo[]
  all_paragraphs?: AllParagraphInfo[]
  html_paragraphs?: HtmlParagraph[]
  paragraph_count?: number
  translation_checked?: boolean
}

/** App 状态 */
export type AppState = 'idle' | 'uploading' | 'checking' | 'done' | 'error'
