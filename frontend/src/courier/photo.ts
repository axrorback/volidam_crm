import { serverNow, useLive } from './live'

const MAX_SIDE = 1600

/** Phone photos are several megabytes. A smaller JPEG uploads quickly on a weak mobile network. */
export async function shrink(file: File): Promise<Blob> {
  try {
    const image = await createImageBitmap(file)
    const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(image.width * scale)
    canvas.height = Math.round(image.height * scale)
    canvas.getContext('2d')!.drawImage(image, 0, 0, canvas.width, canvas.height)
    image.close()
    return await new Promise((resolve) => canvas.toBlob((blob) => resolve(blob ?? file), 'image/jpeg', 0.85))
  } catch {
    return file // an old webview: the server accepts the original too
  }
}

/** A photo picked from the gallery keeps its old time, and the server refuses stale proof. */
export function takenAt(file: File | null): string {
  const now = serverNow()
  const taken = file?.lastModified ? file.lastModified + useLive.getState().clockOffset : now
  return new Date(Math.min(now, taken)).toISOString()
}
