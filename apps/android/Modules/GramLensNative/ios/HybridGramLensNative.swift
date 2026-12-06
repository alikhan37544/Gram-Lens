import Foundation
internal import NitroModules

final class HybridGramLensNative: HybridGramLensNativeSpec {
  func pickPhoto() throws -> Promise<String> {
    Promise.rejected(withError: NSError(
      domain: "GramLensNative",
      code: 1,
      userInfo: [NSLocalizedDescriptionKey: "The photo picker is implemented for Android in this build."]
    ))
  }

  func promptPassword(title: String, message: String) throws -> Promise<String> {
    Promise.rejected(withError: NSError(
      domain: "GramLensNative",
      code: 2,
      userInfo: [NSLocalizedDescriptionKey: "The password dialog is implemented for Android in this build."]
    ))
  }

  func confirm(title: String, message: String, confirmLabel: String) throws -> Promise<Bool> {
    Promise.rejected(withError: NSError(
      domain: "GramLensNative",
      code: 3,
      userInfo: [NSLocalizedDescriptionKey: "The confirmation dialog is implemented for Android in this build."]
    ))
  }

  func deletePhoto(path: String) throws -> Promise<Bool> {
    Promise.rejected(withError: NSError(
      domain: "GramLensNative",
      code: 5,
      userInfo: [NSLocalizedDescriptionKey: "Photo cache cleanup is implemented for Android in this build."]
    ))
  }

  func saveToDownloads(fileName: String, mimeType: String, content: String) throws -> Promise<String> {
    Promise.rejected(withError: NSError(
      domain: "GramLensNative",
      code: 4,
      userInfo: [NSLocalizedDescriptionKey: "Saving exports is implemented for Android in this build."]
    ))
  }
}
