import { Pencil, Plus } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useAddresses } from '../api/queries'
import { AddressText } from '../components/AddressCard'
import { LinkButton } from '../components/LinkButton'
import { LoadError, Loading, Title } from '../components/ui'

export function Addresses() {
  const { data, error, refetch } = useAddresses()
  if (error && !data) return <LoadError error={error} onRetry={() => refetch()} />
  if (!data) return <Loading />
  return (
    <>
      <Title>Manzillarim</Title>
      {!data.length && <p className="mb-4 text-muted">Hali manzil yo'q. Birinchisini qo'shing, keyingi safar tayyor turadi.</p>}
      <ul className="mb-4 space-y-3">
        {data.map((address) => (
          <li key={address.id}>
            <Link to={`/addresses/${address.id}`} className="flex gap-3 rounded-2xl bg-card p-4">
              <AddressText address={address} />
              {address.is_default && <span className="self-start rounded-lg bg-tint px-2 py-0.5 text-sm">Asosiy</span>}
              <Pencil className="size-5 shrink-0 text-muted" aria-hidden />
              <span className="sr-only">tahrirlash</span>
            </Link>
          </li>
        ))}
      </ul>
      <LinkButton to="/addresses/new" variant="soft"><Plus className="size-5" aria-hidden /> Manzil qo'shish</LinkButton>
    </>
  )
}
