/**
 * 预览高亮工具 — 基于内容匹配的精准定位。
 *
 * 流程：
 *   1. 后端下发 all_paragraphs（含空段落），用于索引注入（辅助快速定位）
 *   2. docx-preview 渲染后，注入 data-docx-index 作为一级查找路径
 *   3. 索引查找失败时，用错误的 snippet 文本在全部 DOM 段落中搜索最佳匹配
 *   4. 点击 / 悬停时高亮匹配到的 DOM 段落并滚动定位
 */
import type { ErrorItem, AllParagraphInfo } from './types'

// ── 荧光绿主题色 ──
const FLUOR_GREEN = '#ccff00'
const FLUOR_GREEN_GLOW = '0 0 10px rgba(204, 255, 0, 0.7)'

/** 当前点击高亮的 DOM 元素 */
let activeMarks: HTMLElement[] = []

/** 悬停高亮元素 */
let hoverTargets: { el: HTMLElement; prevBg: string }[] = []

/** 内容匹配相似度阈值 */
const SNIPPET_MATCH_THRESHOLD = 0.4

// ══════════════════════════════════════════════════════
// 文本归一化 & 相似度
// ══════════════════════════════════════════════════════

/** 归一化文本用于匹配对比 */
function normalizeText(raw: string): string {
  return raw
    .replace(/[\s 　]+/g, ' ')
    .replace(/[：:]/g, ':')
    .replace(/[；;]/g, ';')
    .replace(/[，,]/g, ',')
    .trim()
}

/** Bigram Jaccard 相似度 (0-1)，对中英文均适用 */
function textSimilarity(a: string, b: string): number {
  if (!a || !b) return 0
  if (a === b) return 1

  const bigramsA = new Set<string>()
  for (let i = 0; i < a.length - 1; i++) {
    bigramsA.add(a.slice(i, i + 2))
  }
  const bigramsB = new Set<string>()
  for (let i = 0; i < b.length - 1; i++) {
    bigramsB.add(b.slice(i, i + 2))
  }

  let intersection = 0
  for (const bg of bigramsA) {
    if (bigramsB.has(bg)) intersection++
  }
  const union = bigramsA.size + bigramsB.size - intersection
  return union > 0 ? intersection / union : 0
}

// ══════════════════════════════════════════════════════
// 收集有效 DOM 段落（排除表格、页眉、页脚）
// ══════════════════════════════════════════════════════

function collectDomParagraphs(container: HTMLElement): HTMLElement[] {
  const result: HTMLElement[] = []
  const allPElements = container.querySelectorAll('p')
  for (const el of allPElements) {
    const htmlEl = el as HTMLElement
    if (
      !htmlEl.closest('table') &&
      !htmlEl.closest('header') &&
      !htmlEl.closest('footer')
    ) {
      result.push(htmlEl)
    }
  }
  return result
}

// ══════════════════════════════════════════════════════
// DOM 段落索引注入（顺序匹配，用于快速 para_index 查找）
// ══════════════════════════════════════════════════════

export function injectParagraphIndices(
  container: HTMLElement,
  allParagraphs: AllParagraphInfo[],
): void {
  const domParagraphs = collectDomParagraphs(container)
  const domTexts = domParagraphs.map(el => normalizeText(el.textContent || ''))

  const backendTexts = allParagraphs.map(ap => ({
    index: ap.index,
    norm: normalizeText(ap.text),
  }))

  let bi = 0
  let matched = 0
  const LOOKAHEAD_WINDOW = 8
  const SIMILARITY_THRESHOLD = 0.55

  for (let di = 0; di < domParagraphs.length && bi < backendTexts.length; di++) {
    const domNorm = domTexts[di]
    const isDomEmpty = !domNorm || domNorm.length < 1

    let bestIdx = -1
    let bestScore = 0

    for (let offset = 0; offset < LOOKAHEAD_WINDOW && bi + offset < backendTexts.length; offset++) {
      const bt = backendTexts[bi + offset]
      const isBtEmpty = !bt.norm || bt.norm.length < 1

      if (isDomEmpty && isBtEmpty) {
        bestIdx = bi + offset
        bestScore = 1
        break
      }
      if (isDomEmpty !== isBtEmpty) continue

      const score = textSimilarity(domNorm, bt.norm)
      if (score > bestScore) {
        bestScore = score
        bestIdx = bi + offset
      }
    }

    if (bestIdx >= 0) {
      domParagraphs[di].setAttribute('data-docx-index', String(backendTexts[bestIdx].index))
      bi = bestIdx + 1
      matched++
    } else {
      domParagraphs[di].setAttribute('data-docx-index', String(backendTexts[bi].index))
      bi++
      matched++
    }
  }

  // 仅在不匹配比例过高时输出日志
  const mismatchRatio = Math.abs(domParagraphs.length - allParagraphs.length) / Math.max(domParagraphs.length, allParagraphs.length)
  if (mismatchRatio > 0.2) {
    console.warn(`[highlight] DOM/后端段落数差异较大: DOM=${domParagraphs.length}, 后端=${allParagraphs.length}`)
  }
}

// ══════════════════════════════════════════════════════
// 通过 data-docx-index 查找（一级路径，快）
// ══════════════════════════════════════════════════════

function findParagraphByIndex(
  container: HTMLElement,
  paraIndex: number,
): HTMLElement | null {
  return container.querySelector(
    `[data-docx-index="${paraIndex}"]`,
  ) as HTMLElement | null
}

// ══════════════════════════════════════════════════════
// 通过 snippet 内容搜索最佳匹配（二级路径，精准）
// ══════════════════════════════════════════════════════

function findParagraphBySnippet(
  container: HTMLElement,
  snippet: string,
  excludeEl?: HTMLElement | null,
): HTMLElement | null {
  const normSnippet = normalizeText(snippet)
  if (!normSnippet || normSnippet.length < 2) return null

  const domParagraphs = collectDomParagraphs(container)

  let bestEl: HTMLElement | null = null
  let bestScore = 0

  for (const el of domParagraphs) {
    // 允许排除已匹配的元素（避免重复匹配到同一段）
    if (excludeEl && el === excludeEl) continue

    const domNorm = normalizeText(el.textContent || '')
    if (!domNorm) continue

    // 用 snippet 在 DOM 文本中做包含匹配加权
    const score = textSimilarity(normSnippet, domNorm)

    // snippet 是段落前80字符，更可能是前缀匹配
    const prefixLen = Math.min(normSnippet.length, domNorm.length)
    const domPrefix = domNorm.slice(0, prefixLen)
    const prefixScore = textSimilarity(normSnippet, domPrefix)

    // 取两者中较高分
    const combinedScore = Math.max(score, prefixScore)

    if (combinedScore > bestScore) {
      bestScore = combinedScore
      bestEl = el
    }

    if (combinedScore > 0.95) break // 足够好
  }

  if (bestScore < SNIPPET_MATCH_THRESHOLD) {
    console.warn(
      `[highlight] snippet 匹配分数过低 (${bestScore.toFixed(2)}): "${snippet.slice(0, 50)}"`,
    )
    return null
  }

  return bestEl
}

// ══════════════════════════════════════════════════════
// 点击高亮：索引查找 → 失败则 snippet 搜索
// ══════════════════════════════════════════════════════

export function highlightText(error: ErrorItem, container: HTMLElement): void {
  clearHighlight()
  clearHover()

  if (error.para_index < 0 && !error.snippet) return

  // 一级路径：data-docx-index 查找
  let el: HTMLElement | null = null
  if (error.para_index >= 0) {
    el = findParagraphByIndex(container, error.para_index)
  }

  // 二级路径：snippet 内容搜索
  if (!el && error.snippet) {
    el = findParagraphBySnippet(container, error.snippet)
  }

  if (!el) {
    console.warn(
      `[highlight] 未找到匹配段落: para_index=${error.para_index}, snippet="${error.snippet?.slice(0, 40)}"`,
    )
    return
  }

  el.setAttribute('data-error-highlight', 'click')
  el.style.background = FLUOR_GREEN
  el.style.boxShadow = FLUOR_GREEN_GLOW
  el.style.borderRadius = '4px'
  activeMarks.push(el)

  el.scrollIntoView({ behavior: 'smooth', block: 'center' })

  setTimeout(() => {
    if (el && el.isConnected) {
      el.style.boxShadow = '0 0 3px rgba(204, 255, 0, 0.25)'
    }
  }, 1500)
}

// ══════════════════════════════════════════════════════
// 悬停高亮：索引查找 → 失败则 snippet 搜索
// ══════════════════════════════════════════════════════

export function hoverHighlight(error: ErrorItem, container: HTMLElement): void {
  clearHover()

  if (error.para_index < 0 && !error.snippet) return

  // 一级路径：data-docx-index 查找
  let el: HTMLElement | null = null
  if (error.para_index >= 0) {
    el = findParagraphByIndex(container, error.para_index)
  }

  // 二级路径：snippet 内容搜索
  if (!el && error.snippet) {
    el = findParagraphBySnippet(container, error.snippet)
  }

  if (!el) return
  if (el.getAttribute('data-error-highlight') === 'click') return

  const prevBg = el.style.background || ''
  hoverTargets.push({ el, prevBg })

  el.style.background = FLUOR_GREEN
  el.style.boxShadow = '0 0 4px rgba(204, 255, 0, 0.4)'
  el.style.borderRadius = '2px'
  el.style.transition = 'background 0.08s ease'
}

// ══════════════════════════════════════════════════════
// 清除
// ══════════════════════════════════════════════════════

export function clearHover(): void {
  for (const { el, prevBg } of hoverTargets) {
    if (!el.isConnected) continue
    if (el.getAttribute('data-error-highlight') === 'click') continue
    el.style.background = prevBg
    el.style.boxShadow = ''
    el.style.borderRadius = ''
    el.style.transition = ''
  }
  hoverTargets = []
}

export function clearHighlight(): void {
  clearHover()

  for (const el of activeMarks) {
    if (!el.isConnected) continue
    el.style.background = ''
    el.style.boxShadow = ''
    el.style.borderRadius = ''
    el.removeAttribute('data-error-highlight')
  }
  activeMarks = []

  const orphans = document.querySelectorAll('[data-error-highlight="click"]')
  orphans.forEach((el) => {
    const htmlEl = el as HTMLElement
    htmlEl.style.background = ''
    htmlEl.style.boxShadow = ''
    htmlEl.style.borderRadius = ''
    htmlEl.removeAttribute('data-error-highlight')
  })
}

// ══════════════════════════════════════════════════════
// 索引重建（兼容 docx-preview 异步渲染）
// ══════════════════════════════════════════════════════

export function rebuildIndex(
  container: HTMLElement,
  allParagraphs: AllParagraphInfo[],
  delayMs: number = 500,
): void {
  setTimeout(() => {
    injectParagraphIndices(container, allParagraphs)
  }, delayMs)
  setTimeout(() => {
    injectParagraphIndices(container, allParagraphs)
  }, delayMs + 2000)
}
