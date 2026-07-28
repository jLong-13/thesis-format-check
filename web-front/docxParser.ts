// docxParser.ts
import mammoth from "mammoth";
import { renderAsync } from "docx-preview";

// 单个文本块位置映射结构
export interface TextPosition {
  paragraphId: string; // 段落唯一标识
  fullText: string; // 段落完整文本
  domEl: HTMLElement | null; // 渲染后的dom节点
  charStart: number; // 本段内起始字符下标
  charEnd: number; // 本段内结束字符下标
  rect: DOMRect | null; // 文字在页面的坐标宽高（用于高亮定位）
}

// 质检错误标准格式（你的质检工具输出统一用这个）
export interface DocError {
  id: string;
  paragraphId: string;
  start: number;
  end: number;
  errorType: "格式错误" | "参考文献错误" | "标题层级错误";
  message: string;
  level: "warn" | "error";
}

// 全局存储映射关系
export let positionMap: TextPosition[] = [];
// 存储渲染根容器
let previewRoot: HTMLElement;

/**
 * 解析docx并渲染预览，生成位置映射
 * @param file 上传的docx文件
 * @param container 预览容器DOM
 */
export async function parseDocx(file: File, container: HTMLElement) {
  previewRoot = container;
  positionMap = [];
  container.innerHTML = "";

  // 1. mammoth解析结构化文本，生成段落+字符索引
  const arrayBuffer = await file.arrayBuffer();
  const mammothResult = await mammoth.extractRawText({ arrayBuffer });
  const paragraphs = mammothResult.value.split("\n").filter(p => p.trim());

  // 给每个段落分配唯一ID，初始化位置映射
  paragraphs.forEach((text, idx) => {
    positionMap.push({
      paragraphId: `p-${idx}`,
      fullText: text,
      domEl: null,
      charStart: 0,
      charEnd: text.length,
      rect: null
    })
  })

  // 2. docx-preview渲染可视化预览到页面
  await renderAsync(arrayBuffer, container, null, {
    className: "docx-preview-wrap",
    inWrapper: true,
    ignoreWidth: false,
    ignoreHeight: false,
    ignoreFonts: false,
    breakPages: true, // 分页还原Word
    ignoreLastRenderedPageBreak: true,
    experimental: true
  });

  // 3. 绑定渲染DOM和段落映射（关键：建立文本与DOM关联）
  const renderParagraphs = container.querySelectorAll("p, h1, h2, h3, td");
  renderParagraphs.forEach((dom, idx) => {
    const text = dom.textContent || "";
    const mapItem = positionMap.find(item => item.fullText.trim() === text.trim());
    if (mapItem) {
      mapItem.domEl = dom as HTMLElement;
      // 监听dom渲染完成后获取坐标
      setTimeout(() => {
        mapItem.rect = (dom as HTMLElement).getBoundingClientRect();
      }, 100)
    }
  })
}