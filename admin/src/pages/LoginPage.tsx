import { useState, type FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Button, ErrorBox, Field, Input } from '../components/ui'
import { api, errorMessage } from '../lib/api'
import { isAdmin, useAuth } from '../lib/auth'
import type { User } from '../types'

export default function LoginPage() {
  const { user, setSession } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [phone, setPhone] = useState('+998')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  if (user) return <Navigate to={isAdmin(user) ? '/' : '/support'} replace />

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const res = await api.post<{ access: string; refresh: string; user: User }>('/auth/staff/login/', { phone, password })
      setSession(res.access, res.refresh, res.user)
      const from = (location.state as { from?: string } | null)?.from
      navigate(from ?? (isAdmin(res.user) ? '/' : '/support'), { replace: true })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center bg-slate-100 p-6">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-lg border bg-white p-6 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-sky-700">Volidam</h1>
          <p className="text-sm text-slate-500">Administrator va operatorlar uchun kirish</p>
        </div>
        {error && <ErrorBox error={new Error(error)} />}
        <Field label="Telefon raqam">
          <Input value={phone} onChange={(e) => setPhone(e.target.value)} autoComplete="username" required />
        </Field>
        <Field label="Parol">
          <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </Field>
        <Button type="submit" loading={loading} className="w-full">
          Kirish
        </Button>
      </form>
    </div>
  )
}
