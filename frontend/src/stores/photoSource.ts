import { defineStore } from 'pinia'

interface PhotoSourceState {
  /** analyze 识别成功后保存的拍照原图 asset id；null 表示当前没有可用参考。 */
  sourceAssetId: number | null
  /** 本地预览 dataURL（读文件失败时为空串，仅作展示）。 */
  previewUrl: string
}

/**
 * 拍照原图参考（M22）：PhotoFill 识别成功写入，ImageStudio 生图无手动参考时携带。
 * 内存态，覆盖写幂等。
 */
export const usePhotoSourceStore = defineStore('photoSource', {
  state: (): PhotoSourceState => ({ sourceAssetId: null, previewUrl: '' }),
  getters: {
    active: (state): boolean => state.sourceAssetId !== null,
  },
  actions: {
    set(sourceAssetId: number, previewUrl: string): void {
      this.sourceAssetId = sourceAssetId
      this.previewUrl = previewUrl
    },
    clear(): void {
      this.sourceAssetId = null
      this.previewUrl = ''
    },
  },
})