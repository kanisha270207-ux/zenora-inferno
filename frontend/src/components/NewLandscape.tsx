import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { useGet } from '../hooks'
import { api, message } from '../services/api'
import type { Dataset, LandscapeSummary } from '../types'
import { Button, Modal, Note, SelectField, TextField, useToast } from './ui'

export function NewLandscape({ onMade }: { onMade: (id: string) => void }) {
  const [open, setOpen] = useState(false),
    [f, setF] = useState({
      name: '',
      latitude: '11.41',
      longitude: '76.70',
      source: 'synthetic',
      seed: '7',
      dataset_id: '',
    })
  const qc = useQueryClient(),
    toast = useToast(),
    rasters = useGet<Dataset[]>('/datasets').data?.filter((d) => d.kind === 'raster' && d.status === 'ready') ?? []
  const make = useMutation({
    mutationFn: () =>
      api<LandscapeSummary>('/landscapes', {
        json: {
          name: f.name,
          latitude: +f.latitude,
          longitude: +f.longitude,
          source: f.source,
          seed: +f.seed,
          dataset_id: f.source === 'raster' ? f.dataset_id : null,
        },
      }),
    onSuccess: (l) => {
      qc.invalidateQueries({ queryKey: ['/landscapes'] })
      toast('Landscape created')
      setOpen(false)
      onMade(l.id)
    },
  })
  const on = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  return (
    <>
      <Button variant="quiet" size="sm" onClick={() => setOpen(true)}>
        <Plus className="size-4" />
        New landscape
      </Button>
      <Modal open={open} onClose={() => setOpen(false)} title="New landscape">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            make.mutate()
          }}
        >
          <TextField label="Name" value={f.name} onChange={on('name')} required maxLength={160} />
          <SelectField label="Terrain and vegetation" value={f.source} onChange={on('source')}>
            <option value="synthetic">Synthetic</option>
            <option value="open_data">Real, from open satellite data</option>
            <option value="raster" disabled={!rasters.length}>
              My elevation raster{rasters.length ? '' : ' (upload one first)'}
            </option>
          </SelectField>
          {f.source === 'raster' && (
            <SelectField label="Raster" value={f.dataset_id} onChange={on('dataset_id')} required>
              <option value="">Choose</option>
              {rasters.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </SelectField>
          )}
          <div className="grid grid-cols-3 gap-3">
            <TextField
              label="Latitude"
              type="number"
              step="any"
              min={-80}
              max={80}
              value={f.latitude}
              onChange={on('latitude')}
              required
            />
            <TextField
              label="Longitude"
              type="number"
              step="any"
              min={-180}
              max={180}
              value={f.longitude}
              onChange={on('longitude')}
              required
            />
            <TextField label="Seed" type="number" min={0} value={f.seed} onChange={on('seed')} required />
          </div>

          {make.error && <Note tone="error">{message(make.error)}</Note>}
          <div className="flex justify-end">
            <Button type="submit" busy={make.isPending}>
              Create landscape
            </Button>
          </div>
        </form>
      </Modal>
    </>
  )
}
