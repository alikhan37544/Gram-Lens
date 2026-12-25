// Must match the server's MAX_UPLOAD_MB (10 MB). The browser normally
// re-encodes below this, but a HEIC/unsupported source may pass through.
export const MAX_PHOTO_BYTES = 10 * 1024 * 1024;
export const MAX_PHOTO_MB = MAX_PHOTO_BYTES / (1024 * 1024);

// Must match apps/api/app/config.py and Stage 1 `photos.maxItems` (8).
export const MAX_PHOTOS_PER_MEAL = 8;

/** One cap in every mode; kept as a function so call sites stay explicit. */
export function maxPhotosForScaleMode(): number {
  return MAX_PHOTOS_PER_MEAL;
}

export interface PreparedImage {
  blob: Blob;
  filename: string;
}

function canvasToBlob(
  canvas: HTMLCanvasElement,
  type: string,
  quality: number,
): Promise<Blob | null> {
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), type, quality);
  });
}

/**
 * Downscales and re-encodes a photo before upload:
 * - long edge <= maxEdge (1024 default; 1280 for scale/label close-ups)
 * - WebP ~0.82 (JPEG fallback)
 * - canvas re-encode drops EXIF/GPS
 *
 * If the browser cannot decode/encode the file, the original is returned so
 * the API can still validate and re-encode it server-side.
 */
export async function prepareImage(
  file: File,
  maxEdge = 1024,
): Promise<PreparedImage> {
  if (!file.type.startsWith("image/")) {
    throw new Error("Choose an image file from the camera or gallery.");
  }
  if (file.size > MAX_PHOTO_BYTES) {
    throw new Error(`That photo is over ${MAX_PHOTO_MB} MB. Try a smaller photo or lower camera resolution.`);
  }

  const objectUrl = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = objectUrl;
    await image.decode();

    const width = image.naturalWidth || image.width;
    const height = image.naturalHeight || image.height;
    if (!width || !height) return { blob: file, filename: file.name };

    const scale = Math.min(1, maxEdge / Math.max(width, height));
    const targetWidth = Math.max(1, Math.round(width * scale));
    const targetHeight = Math.max(1, Math.round(height * scale));

    const canvas = document.createElement("canvas");
    canvas.width = targetWidth;
    canvas.height = targetHeight;
    const context = canvas.getContext("2d");
    if (!context) return { blob: file, filename: file.name };
    context.drawImage(image, 0, 0, targetWidth, targetHeight);

    let blob = await canvasToBlob(canvas, "image/webp", 0.82);
    if (!blob) blob = await canvasToBlob(canvas, "image/jpeg", 0.84);
    if (!blob) return { blob: file, filename: file.name };

    const extension = blob.type === "image/png" ? "png" : blob.type === "image/jpeg" ? "jpg" : "webp";
    return {
      blob,
      filename: `gramlens-${Date.now()}.${extension}`,
    };
  } catch {
    // Some Android gallery formats (e.g. HEIC) may not decode in Chrome.
    // Return the original and let the API reject it with a clear error.
    return { blob: file, filename: file.name };
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}
