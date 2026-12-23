import { expect, test } from 'vitest'

import { makeOrder } from '../test/server'
import { dateTime, litres, money } from './format'
import { addressLine, steps } from './orders'

test('formats money, volume and time for Uzbekistan', () => {
  expect(money('1250000.00')).toBe("1\u00a0250\u00a0000\u00a0so'm")
  expect(litres('0.50')).toBe('0.5\u00a0L')
  expect(dateTime('2026-12-31T19:30:00Z')).toBe('1-yan, 00:30')
})

test('address line leaves out empty parts', () => {
  expect(addressLine({ full_address: 'Chilonzor 9', entrance: '2', floor: '', apartment: '14' })).toBe('Chilonzor 9, 2-kirish, 14-xonadon')
})

test('internal statuses are grouped into customer steps', () => {
  const states = (status: Parameters<typeof makeOrder>[0]) => steps(makeOrder(status)).map((s) => s.state)
  expect(states({ status: 'READY_FOR_DISPATCH' })).toEqual(['done', 'current', 'next', 'next', 'next'])
  expect(states({ status: 'DELIVERED' })).toEqual(['done', 'done', 'done', 'done', 'done'])
})
