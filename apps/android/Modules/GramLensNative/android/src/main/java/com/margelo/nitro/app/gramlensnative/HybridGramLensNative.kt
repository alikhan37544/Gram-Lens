package com.margelo.nitro.app.gramlensnative

import com.margelo.nitro.core.Promise

class HybridGramLensNative : HybridGramLensNativeSpec() {
  override fun pickPhoto(): Promise<String> = GramLensNativeActivity.pickPhoto()

  override fun deletePhoto(path: String): Promise<Boolean> =
    GramLensNativeActivity.deletePhoto(path)

  override fun promptPassword(title: String, message: String): Promise<String> =
    GramLensNativeActivity.promptPassword(title, message)

  override fun confirm(title: String, message: String, confirmLabel: String): Promise<Boolean> =
    GramLensNativeActivity.confirm(title, message, confirmLabel)

  override fun saveToDownloads(
    fileName: String,
    mimeType: String,
    content: String,
  ): Promise<String> = GramLensNativeActivity.saveToDownloads(fileName, mimeType, content)

  companion object : HybridGramLensNativeSpec.Companion {
    override fun constructor() = HybridGramLensNative()
  }
}
