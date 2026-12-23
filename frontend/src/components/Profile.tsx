import { Camera, FlaskConical, GraduationCap, ShieldCheck } from 'lucide-react'
import { useRef, useState } from 'react'
import type { User } from '../types'
import { Avatar, Field, TextField, useToast } from './ui'

export const ROLES = [
  { id: 'student', name: 'Student', icon: GraduationCap },
  { id: 'researcher', name: 'Researcher', icon: FlaskConical },
  { id: 'administrator', name: 'Administrator', icon: ShieldCheck },
] as const
export type RoleId = (typeof ROLES)[number]['id']
/** Remembers the last role chosen on this browser, so signing in again does not change it by accident. */
export const lastRole = (): RoleId => {
  try {
    const r = localStorage.getItem('zenora-role')
    if (ROLES.some((x) => x.id === r)) return r as RoleId
  } catch {
    /* storage is blocked */
  }
  return 'researcher'
}
export const keepRole = (r: RoleId) => {
  try {
    localStorage.setItem('zenora-role', r)
  } catch {
    /* storage is blocked */
  }
}

export function RolePicker({
  value,
  onChange,
  bare,
}: {
  value: string
  onChange: (r: RoleId) => void
  bare?: boolean
}) {
  return (
    <fieldset>
      <legend className={bare ? 'sr-only' : 'mb-1.5 font-semibold'}>Role</legend>
      <div className="grid grid-cols-3 gap-2">
        {ROLES.map(({ id, name, icon: I }) => (
          <label
            key={id}
            className={`grid cursor-pointer justify-items-center gap-1.5 rounded-[10px] border px-1 py-3 text-[0.93rem] font-semibold transition-colors has-focus-visible:outline-2 has-focus-visible:outline-violet ${value === id ? 'border-forest bg-forest text-cream' : 'border-line-strong bg-surface text-ink hover:border-sage hover:bg-sage-tint'}`}
          >
            <input type="radio" name="role" className="sr-only" checked={value === id} onChange={() => onChange(id)} />
            <I className={`size-5 ${value === id ? 'text-peach' : 'text-forest'}`} aria-hidden />
            {name}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

/** Crops to a square and shrinks to 320 px, so a phone photo becomes a few kilobytes. */
async function shrink(file: File): Promise<string> {
  const url = URL.createObjectURL(file)
  try {
    const img = new Image()
    img.src = url
    await img.decode()
    const s = Math.min(img.naturalWidth, img.naturalHeight),
      c = document.createElement('canvas')
    c.width = c.height = 320
    const ctx = c.getContext('2d')!
    ctx.fillStyle = '#fffdf9'
    ctx.fillRect(0, 0, 320, 320)
    ctx.drawImage(img, (img.naturalWidth - s) / 2, (img.naturalHeight - s) / 2, s, s, 0, 0, 320, 320)
    return c.toDataURL('image/jpeg', 0.86)
  } finally {
    URL.revokeObjectURL(url)
  }
}

export interface ProfileDraft {
  full_name: string
  photo: string | null
  job_title: string
  institution: string
  location: string
  bio: string
}
export const draftOf = (u: User): ProfileDraft => ({
  full_name: u.full_name,
  photo: u.photo_url,
  job_title: u.job_title,
  institution: u.institution,
  location: u.location,
  bio: u.bio,
})
/** Only what changed is sent. A linked Google picture is left alone. */
export const changes = (u: User, d: ProfileDraft) => {
  const o = draftOf(u)
  return Object.fromEntries(
    (Object.keys(d) as (keyof ProfileDraft)[]).filter((k) => d[k] !== o[k]).map((k) => [k, d[k] ?? '']),
  )
}

export function ProfileFields({ value: v, onChange }: { value: ProfileDraft; onChange: (d: ProfileDraft) => void }) {
  const file = useRef<HTMLInputElement>(null),
    toast = useToast(),
    [busy, setBusy] = useState(false)
  const text = (k: keyof ProfileDraft) => ({
    value: v[k] ?? '',
    onChange: (e: { target: { value: string } }) => onChange({ ...v, [k]: e.target.value }),
  })
  const choose = async (f?: File) => {
    if (!f) return
    setBusy(true)
    try {
      onChange({ ...v, photo: await shrink(f) })
    } catch {
      toast('That file is not a picture. Choose a JPEG or PNG.', 'error')
    } finally {
      setBusy(false)
      if (file.current) file.current.value = ''
    }
  }
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-5">
        <button
          type="button"
          onClick={() => file.current?.click()}
          aria-label={v.photo ? 'Change photo' : 'Add photo'}
          className="group relative rounded-full"
        >
          <Avatar key={v.photo} user={{ full_name: v.full_name || '?', photo_url: v.photo }} size={92} />
          <span className="absolute right-0 bottom-0 grid size-8 place-items-center rounded-full border-2 border-surface bg-forest text-cream transition-colors group-hover:bg-pine">
            <Camera className="size-4" aria-hidden />
          </span>
        </button>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={busy}
            onClick={() => file.current?.click()}
          >
            {v.photo ? 'Change photo' : 'Add photo'}
          </button>
          {v.photo && (
            <button type="button" className="btn btn-quiet btn-sm" onClick={() => onChange({ ...v, photo: null })}>
              Remove
            </button>
          )}
        </div>
        <input
          ref={file}
          type="file"
          accept="image/*"
          className="hidden"
          aria-label="Photo file"
          onChange={(e) => choose(e.target.files?.[0])}
        />
      </div>
      <TextField label="Name" required maxLength={160} {...text('full_name')} />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Title" maxLength={120} placeholder="Fire ecologist" {...text('job_title')} />
        <TextField label="Institution" maxLength={160} {...text('institution')} />
      </div>
      <TextField label="Location" maxLength={120} {...text('location')} />
      <Field label="About">{(a) => <textarea className="input" maxLength={500} {...a} {...text('bio')} />}</Field>
    </div>
  )
}
