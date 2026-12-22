import { Briefcase, House, MapPin } from 'lucide-react'

import type { Address } from '../api/types'
import { addressLine, addressTitle } from '../lib/orders'

const ICONS = { HOME: House, WORK: Briefcase, OTHER: MapPin }

export function AddressText({ address }: { address: Omit<Address, 'id' | 'is_default'> }) {
  const Icon = ICONS[address.title]
  return (
    <span className="flex min-w-0 flex-1 gap-3 text-left">
      <Icon className="mt-0.5 size-5 shrink-0 text-water" aria-hidden />
      <span className="min-w-0">
        <b className="block font-semibold">{addressTitle(address)}</b>
        <span className="block text-[15px] text-muted">{addressLine(address)}</span>
        {address.instructions && <span className="block text-[15px] text-muted">{address.instructions}</span>}
      </span>
    </span>
  )
}
