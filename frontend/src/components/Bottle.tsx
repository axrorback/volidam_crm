import { useId } from 'react'

import { litres } from '../lib/format'

const CAN_FROM_LITRES = 10

/** Drawn product picture for products without a photo: a cooler can or a hand bottle, by volume. */
export function Bottle({ volume, className = '' }: { volume: string | number; className?: string }) {
  const id = useId()
  const big = Number(volume) >= CAN_FROM_LITRES
  const body = big
    ? 'M46 12h28v14c0 5 24 9 24 25v81c0 7-5 12-12 12H34c-7 0-12-5-12-12V51c0-16 24-20 24-25z'
    : 'M51 18h18v12c0 9 15 13 15 32v70c0 7-4 12-11 12H47c-7 0-11-5-11-12V62c0-19 15-23 15-32z'
  return (
    <svg viewBox="0 0 120 152" className={className} role="img" aria-label={`${litres(volume)} suv idishi`}>
      <defs>
        <linearGradient id={`${id}w`} x1="0" x2="1">
          <stop offset="0" stopColor="#8fd0f7" />
          <stop offset="1" stopColor="#3796dd" />
        </linearGradient>
        <clipPath id={`${id}c`}><path d={body} /></clipPath>
      </defs>
      <ellipse cx="60" cy="146" rx={big ? 44 : 30} ry="4" fill="#0c2233" opacity=".14" />
      <path d={body} fill="#cdeafc" />
      <g clipPath={`url(#${id}c)`}>
        <path d="M0 50q15-6 30 0t30 0 30 0 30 0v102H0z" fill={`url(#${id}w)`} />
        <path d="M84 20h40v130H84z" fill="#0b5ea8" opacity=".18" />
        {big && [70, 112].map((y) => <path key={y} d={`M18 ${y}h84`} stroke="#0b5ea8" strokeWidth="3" opacity=".22" />)}
        <rect x="18" y="80" width="84" height="24" fill="#fff" opacity=".94" />
        <path d={big ? 'M32 58v76' : 'M44 62v72'} stroke="#fff" strokeWidth="5" strokeLinecap="round" opacity=".55" />
      </g>
      <rect x={big ? 43 : 48} y={big ? 4 : 9} width={big ? 34 : 24} height="12" rx="3" fill="#0058ad" />
      <text x="60" y="97" textAnchor="middle" fontSize="14" fontWeight="700" fill="#0c3a63">{litres(volume)}</text>
    </svg>
  )
}

export function ProductPicture({ image, volume, name, className = '' }: {
  image: string | null; volume: string; name: string; className?: string
}) {
  return image
    ? <img src={image} alt={name} loading="lazy" className={`object-contain ${className}`} />
    : <Bottle volume={volume} className={className} />
}
