import { Android, iOS, type HybridObject } from 'nitro-core'

export * from '#nitro/GramLensNative'

/**
 * Small Android-specific services that NitroUI 0.4.0 does not expose.
 *
 * - `pickPhoto`: Android photo picker (ActivityResultContracts.PickVisualMedia),
 *   re-encoded to a bounded JPEG in the app cache.
 * - `saveToDownloads`: writes a text file to the public Downloads collection so
 *   the Settings export has somewhere to go without a file-system package.
 */
@iOS({ language: 'swift', implementation: { className: 'HybridGramLensNative' } })
@Android({ language: 'kotlin', implementation: { className: 'HybridGramLensNative' } })
export declare class GramLensNative extends HybridObject {
  public constructor()

  /** Opens the system photo picker. Resolves to an absolute JPEG cache path, or '' if cancelled. */
  pickPhoto(): Promise<string>

  /**
   * Deletes a picked-photo cache file. Paths outside the app's photo cache are
   * ignored, so this cannot remove user documents. Resolves to true if removed.
   */
  deletePhoto(path: string): Promise<boolean>

  /**
   * NitroUI 0.4.0 TextInput has no secure-entry prop, so the app password uses
   * a native, masked dialog. Resolves to '' when cancelled.
   */
  promptPassword(title: string, message: string): Promise<string>

  /** Native confirmation dialog for destructive actions. */
  confirm(title: string, message: string, confirmLabel: string): Promise<boolean>

  /** Writes UTF-8 text to Downloads. Resolves to the display name, or rejects with a readable error. */
  saveToDownloads(fileName: string, mimeType: string, content: string): Promise<string>
}
