<template>
  <div class="container" style="display:flex;gap:20px;">
    <!-- 左侧docx预览区域 -->
    <div 
      ref="previewRef" 
      class="preview-wrap"
      style="width:70%;height:80vh;overflow:auto;position:relative;border:1px solid #eee;padding:20px;"
    ></div>

    <!-- 右侧质检错误列表（点击跳转溯源） -->
    <div style="width:28%;height:80vh;overflow:auto;">
      <h4>检测错误列表（点击定位预览）</h4>
      <el-list :data="errorList">
        <template #default="item">
          <el-list-item @click="scrollToError(item.id)">
            <span :style="{color: item.level==='error'?'red':'orange'}">
              {{item.errorType}}
            </span>
            <p>{{item.message}}</p>
          </el-list-item>
        </template>
      </el-list>
    </div>
  </div>
  <input type="file" accept=".docx" @change="uploadDocx" />
</template>

<script setup lang="ts">
import { ref } from "vue";
import { parseDocx, DocError } from "./docxParser";
import { renderErrorHighlight, scrollToError } from "./highlightError";

const previewRef = ref<HTMLElement>();
const errorList = ref<DocError[]>([]);

// 上传并解析文档
async function uploadDocx(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file || !previewRef.value) return;
  await parseDocx(file, previewRef.value);
  
  // ========== 这里对接你的论文排版质检工具 ==========
  // 1. 将positionMap全文文本传入你的质检函数
  // 2. 质检工具输出标准格式errorList（包含paragraphId、start、end）
  errorList.value = await yourPaperQualityCheck(positionMap); 
  // ================================================

  // 渲染所有错误高亮
  renderErrorHighlight(errorList.value);
}

// 监听预览跳转事件（高亮点击同步选中右侧列表）
window.addEventListener("jump-error", (e: any) => {
  const targetId = e.detail;
  // 逻辑：右侧列表自动滚动到对应条目
})
</script>

<style scoped>
@keyframes flash {
  0%,100% { opacity: 1; }
  50% { opacity: 0.3; }
}
</style>