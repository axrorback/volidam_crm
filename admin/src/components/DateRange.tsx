import { Input, Select } from './ui'

export interface RangeValue { preset: string; date_from?: string; date_to?: string }

export function DateRangeFilter({ value, onChange }: { value: RangeValue; onChange: (v: RangeValue) => void }) {
  return (
    <div className="flex items-center gap-2">
      <Select value={value.preset} onChange={(e) => onChange({ ...value, preset: e.target.value })} className="w-40" aria-label="Davr">
        <option value="today">Bugun</option>
        <option value="yesterday">Kecha</option>
        <option value="7d">Oxirgi 7 kun</option>
        <option value="30d">Oxirgi 30 kun</option>
        <option value="custom">Tanlangan oraliq</option>
      </Select>
      {value.preset === 'custom' && (
        <>
          <Input type="date" value={value.date_from ?? ''} onChange={(e) => onChange({ ...value, date_from: e.target.value })} className="w-36" aria-label="Boshlanish" />
          <Input type="date" value={value.date_to ?? ''} onChange={(e) => onChange({ ...value, date_to: e.target.value })} className="w-36" aria-label="Tugash" />
        </>
      )}
    </div>
  )
}
