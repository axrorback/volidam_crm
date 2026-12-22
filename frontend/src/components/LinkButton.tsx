import { Link, type LinkProps } from 'react-router-dom'

export function LinkButton({ variant = 'primary', className = '', ...rest }: LinkProps & { variant?: 'primary' | 'soft' }) {
  const colours = variant === 'primary' ? 'bg-water text-on-water' : 'bg-tint text-ink'
  return (
    <Link className={`flex min-h-12 w-full items-center justify-center gap-2 rounded-2xl px-5 font-semibold ${colours} ${className}`} {...rest} />
  )
}
