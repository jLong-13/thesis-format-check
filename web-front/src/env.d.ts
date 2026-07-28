/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<{}, {}, any>
  export default component
}

declare module 'docx-preview' {
  export function renderAsync(
    data: ArrayBuffer | Blob,
    container: HTMLElement,
    docxContainer?: HTMLElement | null,
    options?: {
      className?: string
      inWrapper?: boolean
      ignoreWidth?: boolean
      ignoreHeight?: boolean
      ignoreFonts?: boolean
      breakPages?: boolean
      ignoreLastRenderedPageBreak?: boolean
      experimental?: boolean
    }
  ): Promise<void>
}

declare module 'mammoth' {
  export function extractRawText(options: {
    arrayBuffer: ArrayBuffer
  }): Promise<{ value: string; messages: any[] }>

  export function convertToHtml(options: {
    arrayBuffer: ArrayBuffer
  }): Promise<{ value: string; messages: any[] }>
}
