import L from 'leaflet'
import { useEffect, useRef } from 'react'
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from 'react-leaflet'

export type Point = { latitude: number; longitude: number }

const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const ATTRIBUTION = '&copy; OpenStreetMap'
const PIN = '<svg viewBox="0 0 40 52" width="40" height="52"><path d="M20 51C8 35 2 27 2 19a18 18 0 0 1 36 0c0 8-6 16-18 32z" fill="#0067c8" stroke="#fff" stroke-width="2.5"/><circle cx="20" cy="19" r="6.5" fill="#fff"/></svg>'
const TRUCK = '<svg viewBox="0 0 40 40" width="40" height="40"><circle cx="20" cy="20" r="18" fill="#0c2233" stroke="#fff" stroke-width="2.5"/><path d="M9 14h13v11H9zM23 18h5l3 4v3h-8z" fill="#fff"/><circle cx="14" cy="26.5" r="2.6" fill="#fff" stroke="#0c2233" stroke-width="1.4"/><circle cx="26" cy="26.5" r="2.6" fill="#fff" stroke="#0c2233" stroke-width="1.4"/></svg>'

const pinIcon = L.divIcon({ html: PIN, className: '', iconSize: [40, 52], iconAnchor: [20, 51] })
const truckIcon = L.divIcon({ html: TRUCK, className: '', iconSize: [40, 40], iconAnchor: [20, 20] })

const latLng = (p: Point): [number, number] => [p.latitude, p.longitude]

function CenterWatcher({ point, onMove }: { point: Point; onMove: (point: Point) => void }) {
  const map = useMap()
  const shown = useRef(point)
  useMapEvents({
    moveend: () => {
      const { lat, lng } = map.getCenter()
      const moved = { latitude: Number(lat.toFixed(6)), longitude: Number(lng.toFixed(6)) }
      if (Math.abs(moved.latitude - shown.current.latitude) < 2e-6 && Math.abs(moved.longitude - shown.current.longitude) < 2e-6) return
      shown.current = moved
      onMove(moved)
    },
  })
  useEffect(() => {
    if (shown.current.latitude === point.latitude && shown.current.longitude === point.longitude) return
    shown.current = point
    map.setView(latLng(point), 17)
  }, [map, point])
  return null
}

/** The pin stays still and the map moves under it: easier with a thumb than dragging a small marker. */
export function PointPicker({ point, zoom, onMove }: { point: Point; zoom: number; onMove: (point: Point) => void }) {
  return (
    <div className="relative isolate h-64">
      <MapContainer center={latLng(point)} zoom={zoom} zoomControl={false}>
        <TileLayer url={TILES} attribution={ATTRIBUTION} />
        <CenterWatcher point={point} onMove={onMove} />
      </MapContainer>
      <span aria-hidden className="pointer-events-none absolute top-1/2 left-1/2 z-500 -translate-x-1/2 -translate-y-full" dangerouslySetInnerHTML={{ __html: PIN }} />
    </div>
  )
}

function Fit({ points }: { points: Point[] }) {
  const map = useMap()
  const fitted = useRef(false)
  useEffect(() => {
    if (fitted.current || points.length < 2) return
    fitted.current = true // later the customer may zoom without the map jumping back
    map.fitBounds(L.latLngBounds(points.map(latLng)), { padding: [40, 50], maxZoom: 16 })
  }, [map, points])
  return null
}

export default function TrackingMap({ destination, courier }: { destination: Point; courier: Point }) {
  return (
    <div className="isolate h-56 overflow-hidden rounded-xl">
      <MapContainer center={latLng(courier)} zoom={14} zoomControl={false} scrollWheelZoom={false}>
        <TileLayer url={TILES} attribution={ATTRIBUTION} />
        <Marker position={latLng(destination)} icon={pinIcon} title="Manzil" />
        <Marker position={latLng(courier)} icon={truckIcon} title="Kuryer" />
        <Fit points={[destination, courier]} />
      </MapContainer>
    </div>
  )
}
