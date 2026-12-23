import { Tv } from 'lucide-react'

export function Poster({ url, size = 'sm' }: { url: string | null; size?: 'sm' | 'lg' }) {
  const box = size === 'sm' ? 'h-16 w-11' : 'h-24 w-16 sm:h-48 sm:w-32'
  if (!url) {
    return (
      <div
        className={`${box} flex shrink-0 items-center justify-center rounded-card border border-line text-muted`}
      >
        <Tv size={size === 'sm' ? 16 : 32} aria-hidden="true" />
      </div>
    )
  }
  // Finalarr's own image route has a larger copy for the series page.
  const src = size === 'lg' && url.startsWith('/api/') ? `${url}?size=lg` : url
  return (
    <img
      src={src}
      alt=""
      loading="lazy"
      referrerPolicy="no-referrer"
      className={`${box} shrink-0 rounded-card border border-line object-cover`}
    />
  )
}
