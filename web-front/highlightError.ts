// highlightError.ts
import { DocError, positionMap, previewRoot } from "./docxParser";

// 清除所有旧高亮
export function clearAllHighlight() {
  const oldHighlights = previewRoot.querySelectorAll(".doc-error-highlight");
  oldHighlights.forEach(el => el.remove());
}

/**
 * 根据质检错误生成页面高亮
 * @param errorList 你的论文质检工具输出的错误数组
 */
export function renderErrorHighlight(errorList: DocError[]) {
  clearAllHighlight();
  const containerRect = previewRoot.getBoundingClientRect();

  errorList.forEach(error => {
    // 匹配对应段落位置
    const targetPos = positionMap.find(p => p.paragraphId === error.paragraphId);
    if (!targetPos || !targetPos.domEl || !targetPos.rect) return;

    // 计算文字片段的相对坐标（简化版；精准单字符高亮需要range.getClientRects）
    const baseRect = targetPos.rect;
    // 创建高亮浮层
    const highlight = document.createElement("div");
    highlight.className = "doc-error-highlight";
    highlight.dataset.errorId = error.id;
    // 样式定位
    Object.assign(highlight.style, {
      position: "absolute",
      left: `${baseRect.left - containerRect.left + previewRoot.scrollLeft}px`,
      top: `${baseRect.top - containerRect.top + previewRoot.scrollTop}px`,
      width: `${baseRect.width}px`,
      height: `${baseRect.height}px`,
      backgroundColor: error.level === "error" ? "rgba(255,80,80,0.25)" : "rgba(255,200,0,0.25)",
      border: error.level === "error" ? "1px solid #f5222d" : "1px solid #faad14",
      pointerEvents: "auto",
      zIndex: 100,
      borderRadius: "2px"
    })

    // hover弹窗提示错误信息
    const tip = document.createElement("div");
    tip.className = "error-tip";
    tip.style.cssText = `
      position:absolute;top:-40px;left:0;background:#1f2937;color:#fff;
      padding:6px 10px;border-radius:4px;font-size:12px;white-space:nowrap;
      display:none;z-index:999;
    `
    tip.innerText = `[${error.errorType}] ${error.message}`;
    highlight.appendChild(tip);

    highlight.addEventListener("mouseenter", () => tip.style.display = "block");
    highlight.addEventListener("mouseleave", () => tip.style.display = "none");

    // 点击高亮，侧边栏定位对应错误（双向溯源）
    highlight.addEventListener("click", () => {
      // 自定义事件，通知外层页面选中侧边栏对应错误
      window.dispatchEvent(new CustomEvent("jump-error", { detail: error.id }))
    })

    previewRoot.appendChild(highlight);
  })
}

/**
 * 外部触发：跳转到指定错误（侧边栏点击调用）
 * @param errorId 错误唯一id
 */
export function scrollToError(errorId: string) {
  const highlight = previewRoot.querySelector(`[data-error-id="${errorId}"]`) as HTMLElement;
  if (highlight) {
    highlight.scrollIntoView({ behavior: "smooth", block: "center" });
    // 闪烁提示
    highlight.style.animation = "flash 0.8s ease-in-out 2";
  }
}