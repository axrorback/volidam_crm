import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Pagination, Select, Table, Tabs, Textarea } from '../components/ui'
import { api, errorMessage, toFormData } from '../lib/api'
import { formatMoney } from '../lib/format'
import type { Category, Paginated, Product } from '../types'

const slugify = (s: string) => s.toLowerCase().replace(/[ʻʼ'`]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

export default function ProductsPage() {
  const [tab, setTab] = useState<'products' | 'categories'>('products')
  return (
    <div>
      <PageHeader title="Mahsulotlar" />
      <div className="mb-3"><Tabs value={tab} onChange={setTab} tabs={[{ value: 'products', label: 'Mahsulotlar' }, { value: 'categories', label: 'Kategoriyalar' }]} /></div>
      {tab === 'products' ? <Products /> : <Categories />}
    </div>
  )
}

function useCategories() {
  return useQuery({ queryKey: ['admin-categories'], queryFn: () => api.get<Paginated<Category>>('/admin/categories/', { page_size: 200 }) })
}

function Products() {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [editing, setEditing] = useState<Product | 'new' | null>(null)
  const cats = useCategories()
  const q = useQuery({ queryKey: ['admin-products', page, search, category], queryFn: () => api.get<Paginated<Product>>('/admin/products/', { page, search: search || undefined, category: category || undefined }) })
  return (
    <Card actions={<Button onClick={() => setEditing('new')}><Plus className="h-4 w-4" /> Mahsulot</Button>}>
      <div className="mb-3 flex gap-2">
        <Input placeholder="Nomi yoki SKU" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} className="w-64" />
        <Select value={category} onChange={(e) => { setCategory(e.target.value); setPage(1) }} className="w-48" aria-label="Kategoriya">
          <option value="">Barcha kategoriyalar</option>
          {cats.data?.results.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
      </div>
      <ErrorBox error={q.error} />
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        onRowClick={setEditing}
        columns={[
          { key: 'i', header: '', render: (r) => (r.image ? <img src={r.image} alt="" className="h-10 w-10 rounded object-cover" /> : <div className="h-10 w-10 rounded bg-slate-100" />) },
          { key: 'n', header: 'Nomi', render: (r) => <div className="font-medium">{r.name}<div className="text-xs text-slate-500">{r.sku}</div></div> },
          { key: 'c', header: 'Kategoriya', render: (r) => r.category_name },
          { key: 'v', header: 'Hajm', render: (r) => `${Number(r.volume_liters)} L` },
          { key: 'p', header: 'Narx', render: (r) => (r.discount_price ? <span><s className="text-slate-400">{formatMoney(r.price)}</s> {formatMoney(r.discount_price)}</span> : formatMoney(r.price)), className: 'text-right' },
          { key: 'q', header: 'Mavjud', render: (r) => r.available_quantity, className: 'text-right' },
          { key: 's', header: 'Holat', render: (r) => <div className="flex gap-1">{r.is_active ? <Badge tone="green">Faol</Badge> : <Badge>Nofaol</Badge>}{r.is_featured && <Badge tone="blue">Tavsiya</Badge>}</div> },
        ]}
      />
      {q.data && <Pagination page={page} count={q.data.count} pageSize={q.data.page_size} onChange={setPage} />}
      {editing && <ProductModal product={editing === 'new' ? null : editing} categories={cats.data?.results ?? []} onClose={() => setEditing(null)} />}
    </Card>
  )
}

function ProductModal({ product, categories, onClose }: { product: Product | null; categories: Category[]; onClose: () => void }) {
  const qc = useQueryClient()
  const [form, setForm] = useState({
    name: product?.name ?? '', slug: product?.slug ?? '', sku: product?.sku ?? '', description: product?.description ?? '',
    category: product?.category ?? categories[0]?.id ?? '', volume_liters: product?.volume_liters ?? '', weight_kg: product?.weight_kg ?? '',
    price: product?.price ?? '', discount_price: product?.discount_price ?? '', sort_order: String(product?.sort_order ?? 0),
    is_active: product?.is_active ?? true, is_featured: product?.is_featured ?? false,
  })
  const [image, setImage] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [images, setImages] = useState(product?.images ?? [])
  const done = () => { qc.invalidateQueries({ queryKey: ['admin-products'] }); onClose() }
  const save = useMutation({
    mutationFn: () => {
      const body = toFormData({ ...form, slug: form.slug || slugify(form.name) || `product-${Date.now()}`, image: image ?? undefined })
      return product ? api.patch(`/admin/products/${product.id}/`, body) : api.post('/admin/products/', body)
    },
    onSuccess: done,
    onError: (e) => setError(errorMessage(e)),
  })
  const remove = useMutation({ mutationFn: () => api.delete(`/admin/products/${product!.id}/`), onSuccess: done })
  const addImage = async (file: File) => {
    try {
      const img = await api.post<{ id: string; image: string }>(`/admin/products/${product!.id}/images/`, toFormData({ image: file }))
      setImages((xs) => [...xs, img])
    } catch (e) {
      setError(errorMessage(e))
    }
  }
  const delImage = async (imageId: string) => {
    await api.delete(`/admin/products/${product!.id}/images/${imageId}/`)
    setImages((xs) => xs.filter((x) => x.id !== imageId))
  }
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })
  const submit = (e: FormEvent) => { e.preventDefault(); setError(null); save.mutate() }
  return (
    <Modal open title={product ? 'Mahsulotni tahrirlash' : 'Yangi mahsulot'} onClose={onClose} wide>
      <form onSubmit={submit} className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <Field label="Nomi"><Input required value={form.name} onChange={upd('name')} /></Field>
        <Field label="Slug" hint="Bo'sh qolsa nomdan yaratiladi"><Input value={form.slug} onChange={upd('slug')} /></Field>
        <Field label="SKU"><Input required value={form.sku} onChange={upd('sku')} /></Field>
        <Field label="Kategoriya">
          <Select required value={form.category} onChange={upd('category')}>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Field label="Hajm (litr)"><Input required type="number" step="0.01" min="0.01" value={form.volume_liters} onChange={upd('volume_liters')} /></Field>
        <Field label="Og'irlik (kg)"><Input type="number" step="0.01" value={form.weight_kg} onChange={upd('weight_kg')} /></Field>
        <Field label="Narx (so'm)"><Input required type="number" step="1" min="0" value={form.price} onChange={upd('price')} /></Field>
        <Field label="Chegirma narxi"><Input type="number" step="1" min="0" value={form.discount_price} onChange={upd('discount_price')} /></Field>
        <Field label="Tartib"><Input type="number" value={form.sort_order} onChange={upd('sort_order')} /></Field>
        <Field label="Asosiy rasm"><Input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setImage(e.target.files?.[0] ?? null)} /></Field>
        <div className="md:col-span-2"><Field label="Tavsif"><Textarea rows={3} value={form.description} onChange={upd('description')} /></Field></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Faol</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_featured} onChange={(e) => setForm({ ...form, is_featured: e.target.checked })} /> Tavsiya etiladi</label>
        {product && (
          <div className="md:col-span-2">
            <div className="mb-1 text-sm font-medium">Qo'shimcha rasmlar</div>
            <div className="flex flex-wrap gap-2">
              {images.map((im) => (
                <div key={im.id} className="relative">
                  <img src={im.image} alt="" className="h-20 w-20 rounded object-cover" />
                  <button type="button" onClick={() => delImage(im.id)} className="absolute right-0 top-0 rounded bg-white/90 p-0.5" aria-label="O'chirish"><Trash2 className="h-3 w-3 text-red-600" /></button>
                </div>
              ))}
              <label className="flex h-20 w-20 cursor-pointer items-center justify-center rounded border border-dashed text-xs text-slate-500">
                + Rasm
                <input type="file" className="hidden" accept="image/jpeg,image/png,image/webp" onChange={(e) => e.target.files?.[0] && addImage(e.target.files[0])} />
              </label>
            </div>
          </div>
        )}
        {error && <div className="text-sm text-red-600 md:col-span-2">{error}</div>}
        <div className="flex justify-between md:col-span-2">
          {product ? <Button type="button" variant="danger" onClick={() => confirm("Mahsulot nofaol qilinadi. Davom etasizmi?") && remove.mutate()}>Nofaol qilish</Button> : <span />}
          <div className="flex gap-2">
            <Button type="button" variant="secondary" onClick={onClose}>Bekor qilish</Button>
            <Button type="submit" loading={save.isPending}>Saqlash</Button>
          </div>
        </div>
      </form>
    </Modal>
  )
}

function Categories() {
  const qc = useQueryClient()
  const q = useCategories()
  const [editing, setEditing] = useState<Category | 'new' | null>(null)
  const [form, setForm] = useState({ name: '', description: '', sort_order: '0', is_active: true })
  const [image, setImage] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const open = (c: Category | 'new') => {
    setEditing(c)
    setError(null)
    setImage(null)
    setForm(c === 'new' ? { name: '', description: '', sort_order: '0', is_active: true } : { name: c.name, description: c.description, sort_order: String(c.sort_order), is_active: c.is_active })
  }
  const save = useMutation({
    mutationFn: () => {
      const body = toFormData({ ...form, slug: editing === 'new' ? slugify(form.name) || `category-${Date.now()}` : undefined, image: image ?? undefined })
      return editing && editing !== 'new' ? api.patch(`/admin/categories/${editing.id}/`, body) : api.post('/admin/categories/', body)
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-categories'] }); setEditing(null) },
    onError: (e) => setError(errorMessage(e)),
  })
  return (
    <Card actions={<Button onClick={() => open('new')}><Plus className="h-4 w-4" /> Kategoriya</Button>}>
      <Table
        loading={q.isLoading}
        rows={q.data?.results}
        rowKey={(r) => r.id}
        onRowClick={open}
        columns={[
          { key: 'n', header: 'Nomi', render: (r) => <span className="font-medium">{r.name}</span> },
          { key: 'p', header: 'Mahsulotlar', render: (r) => r.product_count ?? 0 },
          { key: 'o', header: 'Tartib', render: (r) => r.sort_order },
          { key: 's', header: 'Holat', render: (r) => (r.is_active ? <Badge tone="green">Faol</Badge> : <Badge>Nofaol</Badge>) },
        ]}
      />
      <Modal open={!!editing} title={editing === 'new' ? 'Yangi kategoriya' : 'Kategoriya'} onClose={() => setEditing(null)}>
        <form onSubmit={(e) => { e.preventDefault(); save.mutate() }} className="space-y-3">
          <Field label="Nomi"><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Tavsif"><Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
          <Field label="Tartib"><Input type="number" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: e.target.value })} /></Field>
          <Field label="Rasm"><Input type="file" accept="image/*" onChange={(e) => setImage(e.target.files?.[0] ?? null)} /></Field>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Faol</label>
          {error && <div className="text-sm text-red-600">{error}</div>}
          <div className="flex justify-end"><Button type="submit" loading={save.isPending}>Saqlash</Button></div>
        </form>
      </Modal>
    </Card>
  )
}
