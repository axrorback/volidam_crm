import { create } from 'zustand'

import type { Position } from '../lib/telegram'

type LocationProblem = 'denied' | 'accuracy' | null

type Live = {
  /** The socket was lost and is being reconnected. */
  offline: boolean
  /** Server time minus this phone's time. Offers expire by server time. */
  clockOffset: number
  position: Position | null
  locationProblem: LocationProblem
  /** Raised by the "allow location" button to ask the phone again. */
  locationAttempt: number
}

const initial: Live = { offline: false, clockOffset: 0, position: null, locationProblem: null, locationAttempt: 0 }

/** What the socket and the GPS tell us right now. Everything else lives in the query cache. */
export const useLive = create<Live>(() => initial)

export const resetLive = () => useLive.setState(initial)
export const serverNow = () => Date.now() + useLive.getState().clockOffset
export const retryLocation = () => useLive.setState((s) => ({ locationAttempt: s.locationAttempt + 1, locationProblem: null }))
