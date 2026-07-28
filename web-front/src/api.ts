/**
 * 后端 API 客户端
 *
 * 开发模式下通过 Vite proxy 转发到 Flask (127.0.0.1:5000)。
 */

import type { CheckResponse } from './types'

const API_BASE = '/api'

/**
 * 上传 .docx 文件并执行排版检查。
 *
 * @param file - 用户选择的 .docx 文件
 * @param skipTranslation - 是否跳过翻译准确性检查
 * @returns 检查结果（含预览 HTML + 错误报告）
 */
export async function checkDocument(
  file: File,
  skipTranslation: boolean = false
): Promise<CheckResponse> {
  const formData = new FormData()
  formData.append('file', file)
  if (skipTranslation) {
    formData.append('skip_translation', 'true')
  }

  const res = await fetch(`${API_BASE}/check`, {
    method: 'POST',
    body: formData,
  })

  if (!res.ok) {
    const err = await res.json().catch(() => ({ message: `HTTP ${res.status}` }))
    throw new Error(err.message || `请求失败 (${res.status})`)
  }

  const data: CheckResponse = await res.json()
  if (data.error) {
    throw new Error(data.message || '检查过程出错')
  }

  return data
}

/**
 * 仅生成 .docx 的 HTML 预览（不执行检查）。
 */
export async function previewDocument(file: File): Promise<{
  preview_html: string
  paragraphs: { index: number; text: string; text_full: string }[]
}> {
  const formData = new FormData()
  formData.append('file', file)

  const res = await fetch(`${API_BASE}/preview`, {
    method: 'POST',
    body: formData,
  })

  if (!res.ok) {
    throw new Error(`请求失败 (${res.status})`)
  }

  const data = await res.json()
  if (data.error) {
    throw new Error(data.message)
  }

  return data
}

/**
 * 健康检查。
 */
export async function healthCheck(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/health`)
    return res.ok
  } catch {
    return false
  }
}
