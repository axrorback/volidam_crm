import L from 'leaflet'
import { Circle, MapContainer, Marker, Polyline, Popup, TileLayer } from 'react-leaflet'
import type { DeliveryProof } from '../types'

const pin = (color: string) =>
  L.divIcon({ className: '', html: `<span style="display:block;width:14px;height:14px;border-radius:9999px;background:${color};border:2px solid white;box-shadow:0 0 0 1px rgba(0,0,0,.35)"></span>`, iconSize: [14, 14] })

export function ProofMap({ proof }: { proof: DeliveryProof }) {
  if (proof.captured_latitude === null || proof.captured_longitude === null) return <div className="text-sm text-slate-500">Joylashuv tekshirilmagan</div>
  const destination: [number, number] = [proof.destination_latitude, proof.destination_longitude]
  const actual: [number, number] = [proof.captured_latitude, proof.captured_longitude]
  const accuracy = proof.gps_accuracy
  const bounds = L.latLngBounds([destination, actual]).pad(0.4)
  return (
    <div className="h-72 overflow-hidden rounded border">
      <MapContainer bounds={bounds} scrollWheelZoom={false}>
        <TileLayer attribution="&copy; OpenStreetMap" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <Marker position={destination} icon={pin('#0284c7')}><Popup>Buyurtma manzili</Popup></Marker>
        <Marker position={actual} icon={pin('#dc2626')}><Popup>Haqiqiy yetkazish nuqtasi</Popup></Marker>
        {accuracy ? <Circle center={actual} radius={accuracy} pathOptions={{ color: '#dc2626', weight: 1, fillOpacity: 0.1 }} /> : null}
        <Polyline positions={[destination, actual]} pathOptions={{ color: '#64748b', dashArray: '4 6' }} />
      </MapContainer>
    </div>
  )
}
