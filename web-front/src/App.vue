<template>
  <div class="app">
    <!-- 顶部工具栏 -->
    <header class="toolbar">
      <div class="toolbar-left">
        <h1 class="app-title">论文排版检测系统</h1>
      </div>
      <div class="toolbar-center">
        <label class="upload-btn" :class="{ disabled: isProcessing }">
          <input
            type="file"
            accept=".docx"
            @change="handleFileSelect"
            :disabled="isProcessing"
            hidden
          />
          <span class="upload-icon">&#128194;</span>
          {{ isProcessing ? '处理中...' : '上传论文 .docx' }}
        </label>
        <span v-if="fileName" class="file-name">{{ fileName }}</span>
      </div>
      <div class="toolbar-right">
        <div v-if="summary" class="summary-badges">
          <span v-if="summary.errors > 0" class="badge badge-error">
            错误 {{ summary.errors }}
          </span>
          <span v-if="summary.warnings > 0" class="badge badge-warn">
            警告 {{ summary.warnings }}
          </span>
          <span v-if="summary.info > 0" class="badge badge-info">
            提示 {{ summary.info }}
          </span>
          <span
            v-if="summary.errors === 0 && summary.warnings === 0"
            class="badge badge-pass"
          >
            全部通过
          </span>
        </div>
      </div>
    </header>

    <!-- 主内容区 -->
    <main class="main-content">
      <!-- 空闲状态 -->
      <div v-if="appState === 'idle'" class="state-placeholder">
        <div class="placeholder-icon">&#128196;</div>
        <p class="placeholder-text">请上传 .docx 格式的论文文件开始检测</p>
        <p class="placeholder-hint">
          支持自动识别封面、声明、摘要、目录、正文、结论、参考文献、致谢等章节
        </p>
      </div>

      <!-- 处理中 -->
      <div
        v-if="appState === 'uploading' || appState === 'checking'"
        class="state-placeholder"
      >
        <div class="spinner"></div>
        <p class="placeholder-text">
          {{ appState === 'uploading' ? '正在上传文件...' : '正在执行排版检查与分析...' }}
        </p>
      </div>

      <!-- 错误 -->
      <div v-if="appState === 'error'" class="state-placeholder">
        <div class="placeholder-icon error-icon">&#9888;</div>
        <p class="placeholder-text error-text">{{ errorMessage }}</p>
        <button class="retry-btn" @click="resetApp">重新上传</button>
      </div>

      <!-- 结果展示（预览 + 错误报告） -->
      <template v-if="appState === 'done'">
        <!-- 左：文档预览（docx-preview 渲染） -->
        <section class="preview-panel" ref="previewPanelRef">
          <div class="panel-header">
            <h2>文档预览</h2>
            <span class="panel-meta" v-if="paragraphCount > 0">
              共 {{ paragraphCount }} 个段落
            </span>
            <span v-if="renderingPreview" class="panel-meta" style="margin-left:8px;">
              渲染中...
            </span>
          </div>
          <div
            class="preview-content"
            ref="previewContentRef"
          ></div>
        </section>

        <!-- 右：错误报告 -->
        <section class="report-panel" ref="reportPanelRef">
          <div class="panel-header">
            <h2>排版检查报告</h2>
            <span class="panel-meta" v-if="summary">
              共 {{ summary.total }} 项检查
            </span>
          </div>

          <div class="report-content" v-if="sections && sections.length > 0">
            <!-- 摘要卡片 -->
            <div class="report-summary-card">
              <div class="summary-row">
                <div class="summary-item">
                  <span class="summary-num error-num">{{
                    summary?.errors || 0
                  }}</span>
                  <span class="summary-label">错误</span>
                </div>
                <div class="summary-item">
                  <span class="summary-num warn-num">{{
                    summary?.warnings || 0
                  }}</span>
                  <span class="summary-label">警告</span>
                </div>
                <div class="summary-item">
                  <span class="summary-num info-num">{{
                    summary?.info || 0
                  }}</span>
                  <span class="summary-label">提示</span>
                </div>
              </div>
              <div v-if="translationChecked" class="translation-note">
                &#9989; 已执行中英文摘要翻译准确性检测
              </div>
            </div>

            <!-- 按章节罗列 -->
            <div
              v-for="section in sections"
              :key="section.name"
              class="section-group"
            >
              <div class="section-header" @click="toggleSection(section.name)">
                <span class="section-toggle">{{
                  expandedSections.has(section.name) ? '&#9660;' : '&#9654;'
                }}</span>
                <span class="section-name">{{ section.name }}</span>
                <span class="section-stats">
                  <span
                    v-if="section.error_count > 0"
                    class="stat stat-error"
                  >
                    {{ section.error_count }} 错误
                  </span>
                  <span
                    v-if="section.warning_count > 0"
                    class="stat stat-warn"
                  >
                    {{ section.warning_count }} 警告
                  </span>
                  <span
                    v-if="section.info_count > 0"
                    class="stat stat-info"
                  >
                    {{ section.info_count }} 提示
                  </span>
                  <span
                    v-if="section.error_count === 0 && section.warning_count === 0 && section.info_count === 0"
                    class="stat stat-pass"
                  >
                    通过
                  </span>
                </span>
              </div>

              <div
                v-if="expandedSections.has(section.name) && section.items.length > 0"
                class="section-items"
              >
                <div
                  v-for="(item, idx) in section.items"
                  :key="`${section.name}-${idx}`"
                  class="error-item"
                  :class="`error-item--${item.severity_en}`"
                  @mouseenter="onErrorHover(item)"
                  @mouseleave="onErrorLeave"
                  @click="onErrorClick(item)"
                >
                  <div class="error-item-header">
                    <span
                      class="severity-tag"
                      :class="`severity--${item.severity_en}`"
                    >
                      {{ severityLabel(item.severity) }}
                    </span>
                    <span class="error-location" v-if="item.location">
                      {{ item.location }}
                    </span>
                    <span class="error-chapter" v-if="item.chapter">
                      {{ item.chapter }}
                    </span>
                    <span class="error-page" v-if="item.page > 0">
                      第{{ item.page }}页
                    </span>
                  </div>

                  <div class="error-item-body">
                    <p class="error-rule" v-if="item.rule">{{ item.rule }}</p>
                    <p class="error-message">{{ item.message }}</p>
                  </div>

                  <div
                    class="error-item-detail"
                    v-if="item.expected && item.actual"
                  >
                    <span class="detail-label">期望:</span>
                    <span class="detail-value detail-expected">{{
                      item.expected
                    }}</span>
                    <span class="detail-sep">→</span>
                    <span class="detail-label">实际:</span>
                    <span class="detail-value detail-actual">{{
                      item.actual
                    }}</span>
                  </div>

                  <div class="error-item-snippet" v-if="item.snippet">
                    <span class="snippet-text">"{{ item.snippet }}"</span>
                  </div>
                </div>
              </div>

              <div
                v-if="expandedSections.has(section.name) && section.items.length === 0"
                class="section-empty-hint"
              >
                该章节未检测到格式问题
              </div>
            </div>
          </div>

          <div
            v-else-if="sections && sections.length === 0"
            class="report-content"
          >
            <div class="report-summary-card">
              <p class="no-error-text">
                &#127881; 未检测到排版问题，论文格式符合要求。
              </p>
            </div>
          </div>
        </section>
      </template>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, nextTick } from 'vue'
import { renderAsync } from 'docx-preview'
import type {
  AppState,
  CheckSummary,
  SectionErrors,
  ErrorItem,
  CheckResponse,
  AllParagraphInfo,
} from './types'
import { checkDocument } from './api'
import {
  injectParagraphIndices,
  highlightText,
  hoverHighlight,
  clearHighlight,
  clearHover,
  rebuildIndex,
} from './highlight'

// ── 响应式状态 ──

const appState = ref<AppState>('idle')
const isProcessing = ref(false)
const renderingPreview = ref(false)
const fileName = ref('')
const errorMessage = ref('')
const paragraphCount = ref(0)
const summary = ref<CheckSummary | null>(null)
const sections = ref<SectionErrors[]>([])
const translationChecked = ref(false)
const previewContentRef = ref<HTMLElement | null>(null)
const previewPanelRef = ref<HTMLElement | null>(null)
const reportPanelRef = ref<HTMLElement | null>(null)
const expandedSections = ref<Set<string>>(new Set())

/** 缓存当前文件的 ArrayBuffer，用于 docx-preview 渲染 */
let currentFileData: ArrayBuffer | null = null

/** 后端下发的完整段落索引映射，供 DOM 注入 data-docx-index */
let allParagraphs: AllParagraphInfo[] = []

// ── 工具 ──

function severityLabel(s: string): string {
  const map: Record<string, string> = {
    '错误': '错误',
    '警告': '警告',
    '提示': '提示',
  }
  return map[s] || s
}

// ══════════════════════════════════════════════════════
// 文件处理
// ══════════════════════════════════════════════════════

async function handleFileSelect(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  if (!file.name.toLowerCase().endsWith('.docx')) {
    errorMessage.value = '仅支持 .docx 格式的文件，请重新选择。'
    appState.value = 'error'
    return
  }

  fileName.value = file.name
  isProcessing.value = true
  appState.value = 'uploading'

  try {
    // 1. 读取文件数据（同时用于后端检查 + 前端渲染）
    currentFileData = await file.arrayBuffer()

    // 2. 发送到后端检查
    appState.value = 'checking'
    const result: CheckResponse = await checkDocument(file)

    // 3. 更新报告
    summary.value = result.summary || null
    sections.value = result.sections || []
    paragraphCount.value = result.paragraph_count || 0
    translationChecked.value = result.translation_checked || false
    allParagraphs = result.all_paragraphs || []

    // 4. 默认展开所有有问题的章节
    const expanded = new Set<string>()
    if (result.sections) {
      for (const sec of result.sections) {
        if (sec.items.length > 0) {
          expanded.add(sec.name)
        }
      }
    }
    expandedSections.value = expanded

    appState.value = 'done'

    // 5. 等待 DOM 更新后渲染 docx-preview
    await nextTick()
    await renderPreview()
  } catch (err: any) {
    errorMessage.value = err.message || '上传或检查失败，请重试。'
    appState.value = 'error'
  } finally {
    isProcessing.value = false
  }
}

/**
 * 使用 docx-preview 渲染文档预览（高保真，接近 PDF 效果）。
 */
async function renderPreview(): Promise<void> {
  const container = previewContentRef.value
  if (!container || !currentFileData) return

  renderingPreview.value = true

  try {
    // 清空容器
    container.innerHTML = ''

    // docx-preview 渲染（保留分页、字体、间距等 Word 原始格式）
    await renderAsync(currentFileData, container, undefined, {
      className: 'docx-preview',
      inWrapper: true,
      ignoreWidth: false,
      ignoreHeight: false,
      ignoreFonts: false,
      breakPages: true,
      ignoreLastRenderedPageBreak: false,
      experimental: false,
      ignoreHeaders: true,
      ignoreFooters: true,
    })

    // 渲染完成后注入 data-docx-index（docx-preview 内部有异步操作，延迟确保完整）
    rebuildIndex(container, allParagraphs, 800)

    // 再次延迟注入，确保 docx-preview 分页渲染完毕
    setTimeout(() => {
      injectParagraphIndices(container, allParagraphs)
      renderingPreview.value = false
    }, 1500)
  } catch (err) {
    console.error('docx-preview 渲染失败:', err)
    renderingPreview.value = false
  }
}

// ══════════════════════════════════════════════════════
// 交互 — 错误 ↔ 预览联动
// ══════════════════════════════════════════════════════

/** 鼠标悬停错误 → 荧光绿高亮预览文字 */
function onErrorHover(item: ErrorItem) {
  if (!previewContentRef.value) return
  hoverHighlight(item, previewContentRef.value)
}

/** 鼠标离开 → 仅清除悬停高亮（保留点击高亮） */
function onErrorLeave() {
  clearHover()
}

/** 点击错误 → 荧光绿高亮 + 滚动定位 */
function onErrorClick(item: ErrorItem) {
  if (!previewContentRef.value || !previewPanelRef.value) return
  highlightText(item, previewContentRef.value)
}

function toggleSection(name: string) {
  const next = new Set(expandedSections.value)
  if (next.has(name)) {
    next.delete(name)
  } else {
    next.add(name)
  }
  expandedSections.value = next
}

function resetApp() {
  appState.value = 'idle'
  fileName.value = ''
  errorMessage.value = ''
  currentFileData = null
  allParagraphs = []
  paragraphCount.value = 0
  summary.value = null
  sections.value = []
  expandedSections.value = new Set()
  renderingPreview.value = false

  // 清空预览
  if (previewContentRef.value) {
    previewContentRef.value.innerHTML = ''
  }
}
</script>

<style>
/* ══════════════════════════════════════════════════════
   全局重置
   ══════════════════════════════════════════════════════ */
*,
*::before,
*::after {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

:root {
  --color-bg: #f5f5f5;
  --color-surface: #ffffff;
  --color-border: #e0e0e0;
  --color-border-light: #eeeeee;
  --color-text: #1a1a1a;
  --color-text-secondary: #616161;
  --color-text-muted: #9e9e9e;

  --color-error: #d32f2f;
  --color-error-bg: #ffebee;
  --color-error-border: #ef9a9a;

  --color-warn: #e65100;
  --color-warn-bg: #fff3e0;
  --color-warn-border: #ffcc80;

  --color-info: #1565c0;
  --color-info-bg: #e3f2fd;
  --color-info-border: #90caf9;

  --color-pass: #2e7d32;
  --color-pass-bg: #e8f5e9;

  --color-accent: #424242;
  --color-accent-light: #616161;

  --radius: 6px;
  --radius-lg: 8px;
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.06);
  --shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
  --shadow-md: 0 2px 8px rgba(0, 0, 0, 0.1);
  --transition: 0.15s ease;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC',
    'Hiragino Sans GB', 'Microsoft YaHei', 'Helvetica Neue', Helvetica, Arial,
    sans-serif;
  background: var(--color-bg);
  color: var(--color-text);
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}

/* ══════════════════════════════════════════════════════
   App 布局
   ══════════════════════════════════════════════════════ */
.app {
  display: flex;
  flex-direction: column;
  height: 100vh;
  min-height: 100vh;
}

/* ── 工具栏 ── */
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  height: 52px;
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
  box-shadow: var(--shadow-sm);
  flex-shrink: 0;
  z-index: 10;
}

.toolbar-left {
  flex: 0 0 auto;
}

.app-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text);
  letter-spacing: 0.5px;
}

.toolbar-center {
  display: flex;
  align-items: center;
  gap: 12px;
}

.upload-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 16px;
  background: var(--color-accent);
  color: #fff;
  border-radius: 4px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background var(--transition);
  user-select: none;
}
.upload-btn:hover {
  background: var(--color-accent-light);
}
.upload-btn.disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.upload-icon {
  font-size: 15px;
}

.file-name {
  font-size: 12px;
  color: var(--color-text-secondary);
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.toolbar-right {
  flex: 0 0 auto;
}

.summary-badges {
  display: flex;
  gap: 8px;
}

.badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 10px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 600;
}

.badge-error {
  background: var(--color-error-bg);
  color: var(--color-error);
}
.badge-warn {
  background: var(--color-warn-bg);
  color: var(--color-warn);
}
.badge-info {
  background: var(--color-info-bg);
  color: var(--color-info);
}
.badge-pass {
  background: var(--color-pass-bg);
  color: var(--color-pass);
}

/* ── 主内容 ── */
.main-content {
  display: flex;
  flex: 1;
  overflow: hidden;
}

/* ── 占位状态 ── */
.state-placeholder {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  color: var(--color-text-secondary);
}

.placeholder-icon {
  font-size: 56px;
  line-height: 1;
  opacity: 0.5;
}
.error-icon {
  color: var(--color-error);
  opacity: 1;
}

.placeholder-text {
  font-size: 15px;
  color: var(--color-text-secondary);
}
.placeholder-hint {
  font-size: 12px;
  color: var(--color-text-muted);
  max-width: 360px;
  text-align: center;
}
.error-text {
  color: var(--color-error);
}

.retry-btn {
  margin-top: 6px;
  padding: 7px 18px;
  background: var(--color-accent);
  color: #fff;
  border: none;
  border-radius: 4px;
  font-size: 13px;
  cursor: pointer;
}
.retry-btn:hover {
  background: var(--color-accent-light);
}

/* 加载动画 */
.spinner {
  width: 36px;
  height: 36px;
  border: 3px solid var(--color-border);
  border-top-color: var(--color-accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

/* ══════════════════════════════════════════════════════
   预览面板（左）— docx-preview
   ══════════════════════════════════════════════════════ */
.preview-panel {
  flex: 1 1 0%;
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--color-border);
  background: #e8e8e8;
  min-width: 0;
}

.panel-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 16px;
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}
.panel-header h2 {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
}
.panel-meta {
  font-size: 11px;
  color: var(--color-text-muted);
}

.preview-content {
  flex: 1;
  overflow: auto;
  padding: 0;
  background: #ffffff;
}

/* docx-preview 渲染容器 */
.preview-content :deep(.docx-preview) {
  background: #fff;
  min-height: 100%;
}

/* docx-preview 分页效果：每页是独立的白色卡片 */
.preview-content :deep(.docx-preview section) {
  background: #fff;
  margin: 12px auto;
  box-shadow: var(--shadow-md);
  max-width: 810px;
}

.preview-content :deep(.docx-preview section:first-child) {
  margin-top: 8px;
}

/* ══════════════════════════════════════════════════════
   报告面板（右）
   ══════════════════════════════════════════════════════ */
.report-panel {
  flex: 0 0 380px;
  display: flex;
  flex-direction: column;
  background: var(--color-surface);
  width: 380px;
  min-width: 340px;
  overflow: hidden;
}

.report-content {
  flex: 1;
  overflow: auto;
  padding: 10px 14px 20px;
}

/* 摘要卡片 */
.report-summary-card {
  background: var(--color-bg);
  border-radius: var(--radius);
  padding: 14px;
  margin-bottom: 10px;
  border: 1px solid var(--color-border-light);
}

.summary-row {
  display: flex;
  gap: 24px;
  justify-content: center;
}

.summary-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
}

.summary-num {
  font-size: 22px;
  font-weight: 700;
  line-height: 1.2;
}
.error-num {
  color: var(--color-error);
}
.warn-num {
  color: var(--color-warn);
}
.info-num {
  color: var(--color-info);
}

.summary-label {
  font-size: 11px;
  color: var(--color-text-muted);
  font-weight: 500;
}

.translation-note {
  margin-top: 8px;
  font-size: 11px;
  color: var(--color-pass);
  text-align: center;
}

.no-error-text {
  font-size: 14px;
  text-align: center;
  color: var(--color-pass);
  font-weight: 500;
}

/* 章节分组 */
.section-group {
  margin-bottom: 6px;
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius);
  overflow: hidden;
}

.section-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  background: var(--color-bg);
  cursor: pointer;
  user-select: none;
  transition: background var(--transition);
}
.section-header:hover {
  background: #eef0f2;
}

.section-toggle {
  font-size: 9px;
  color: var(--color-text-muted);
  width: 12px;
  flex-shrink: 0;
}

.section-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text);
  flex: 1;
}

.section-stats {
  display: flex;
  gap: 4px;
}

.stat {
  font-size: 10px;
  font-weight: 500;
  padding: 1px 7px;
  border-radius: 10px;
}

.stat-error {
  background: var(--color-error-bg);
  color: var(--color-error);
}
.stat-warn {
  background: var(--color-warn-bg);
  color: var(--color-warn);
}
.stat-info {
  background: var(--color-info-bg);
  color: var(--color-info);
}
.stat-pass {
  background: var(--color-pass-bg);
  color: var(--color-pass);
}

.section-empty-hint {
  padding: 14px;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-muted);
}

/* 错误条目 */
.section-items {
  padding: 0;
}

.error-item {
  padding: 10px 12px;
  border-top: 1px solid var(--color-border-light);
  cursor: pointer;
  transition: background var(--transition);
}
.error-item:hover {
  background: #fafafa;
}

.error-item-header {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 3px;
}

.severity-tag {
  font-size: 10px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 3px;
  letter-spacing: 0.2px;
}

.severity--error {
  background: var(--color-error-bg);
  color: var(--color-error);
  border: 1px solid var(--color-error-border);
}
.severity--warning {
  background: var(--color-warn-bg);
  color: var(--color-warn);
  border: 1px solid var(--color-warn-border);
}
.severity--info {
  background: var(--color-info-bg);
  color: var(--color-info);
  border: 1px solid var(--color-info-border);
}

.error-location {
  font-size: 11px;
  color: var(--color-text-secondary);
}
.error-chapter {
  font-size: 10px;
  color: var(--color-text-muted);
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.error-page {
  font-size: 10px;
  color: var(--color-text-muted);
  white-space: nowrap;
}

.error-item-body {
  margin-bottom: 3px;
}

.error-rule {
  font-size: 10px;
  color: var(--color-text-muted);
  margin-bottom: 1px;
  text-transform: uppercase;
  letter-spacing: 0.4px;
}

.error-message {
  font-size: 12px;
  color: var(--color-text);
  line-height: 1.5;
}

.error-item-detail {
  display: flex;
  align-items: center;
  gap: 3px;
  font-size: 11px;
  color: var(--color-text-secondary);
  margin-top: 5px;
  flex-wrap: wrap;
}

.detail-label {
  font-weight: 500;
  color: var(--color-text-muted);
}
.detail-expected {
  color: var(--color-pass);
  font-weight: 500;
}
.detail-actual {
  color: var(--color-error);
  font-weight: 500;
}
.detail-sep {
  color: var(--color-text-muted);
  margin: 0 3px;
}

.error-item-snippet {
  margin-top: 4px;
}

.snippet-text {
  font-size: 11px;
  color: var(--color-text-muted);
  font-style: italic;
  background: var(--color-bg);
  padding: 2px 6px;
  border-radius: 3px;
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ══════════════════════════════════════════════════════
   响应式
   ══════════════════════════════════════════════════════ */
@media (max-width: 860px) {
  .main-content {
    flex-direction: column;
  }
  .preview-panel {
    flex: 1 1 50%;
    border-right: none;
    border-bottom: 1px solid var(--color-border);
  }
  .report-panel {
    flex: 1 1 50%;
    width: 100%;
    min-width: 0;
  }
}

/* 自定义滚动条 */
::-webkit-scrollbar {
  width: 5px;
  height: 5px;
}
::-webkit-scrollbar-track {
  background: transparent;
}
::-webkit-scrollbar-thumb {
  background: #ccc;
  border-radius: 3px;
}
::-webkit-scrollbar-thumb:hover {
  background: #aaa;
}
</style>
