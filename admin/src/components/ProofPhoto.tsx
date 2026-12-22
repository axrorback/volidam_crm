import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { Spinner } from './ui'

/** Delivery proof photos are private: fetched with the bearer token as a blob. */
export function ProofPhoto({ url, className }: { url: string | null; className?: string }) {
  const [src, setSrc] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (!url) return
    let revoked = false
    let objectUrl: string | null = null
    api
      .blob(url.replace(/^\/api\/v1/, ''))
      .then((b) => {
        if (revoked) return
        objectUrl = URL.createObjectURL(b)
        setSrc(objectUrl)
      })
      .catch(() => setFailed(true))
    return () => {
      revoked = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [url])
  if (!url) return <div className="text-sm text-slate-500">Rasm olinmagan</div>
  if (failed) return <div className="text-sm text-red-600">Rasmni yuklab bo'lmadi</div>
  if (!src) return <Spinner />
  return <img src={src} alt="Yetkazish isboti" className={className ?? 'max-h-80 rounded border'} />
}
