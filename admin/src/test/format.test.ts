import { describe, expect, it } from 'vitest'
import { formatDuration, formatMoney, statusTone } from '../lib/format'
import { isAdmin, isStaff } from '../lib/auth'
import type { User } from '../types'

const user = (role: User['role']): User => ({ id: '1', phone: '+998901234567', full_name: 'X', role, is_active: true, date_joined: '', last_login: null })

describe('format helpers', () => {
  it('formats money with currency', () => {
    expect(formatMoney('15000')).toContain("so'm")
    expect(formatMoney('15000').replace(/\D/g, '')).toBe('15000')
  })
  it('formats durations', () => {
    expect(formatDuration(null)).toBe('—')
    expect(formatDuration(65 * 60)).toMatch(/1/)
  })
  it('maps statuses to tones', () => {
    expect(statusTone('DELIVERED')).toBe('green')
    expect(statusTone('CANCELLED')).toBe('red')
  })
})

describe('roles', () => {
  it('operators are staff but not admins', () => {
    expect(isStaff(user('OPERATOR'))).toBe(true)
    expect(isAdmin(user('OPERATOR'))).toBe(false)
    expect(isAdmin(user('SUPERADMIN'))).toBe(true)
    expect(isStaff(user('CUSTOMER'))).toBe(false)
    expect(isStaff(user('COURIER'))).toBe(false)
  })
})
