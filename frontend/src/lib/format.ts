const MONTHS = ['yan', 'fev', 'mar', 'apr', 'may', 'iyn', 'iyl', 'avg', 'sen', 'okt', 'noy', 'dek']
const TASHKENT_OFFSET_MS = 5 * 60 * 60 * 1000

export const groupDigits = (digits: string) => digits.replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0')

export const money = (value: string | number) => `${groupDigits(String(Math.round(Number(value))))}\u00a0so'm`

export const litres = (value: string | number) => `${Number(value)}\u00a0L`

/** "22-dek, 14:05" in Uzbekistan time, whatever the phone's own time zone is. */
export function dateTime(iso: string): string {
  const d = new Date(new Date(iso).getTime() + TASHKENT_OFFSET_MS)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getUTCDate()}-${MONTHS[d.getUTCMonth()]}, ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`
}
