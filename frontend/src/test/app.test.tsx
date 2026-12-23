import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '../App'
import { ToastProvider } from '../components/ui'
import GridMap from '../maps/GridMap'
import { stateAt } from '../maps/palette'
import { safeNext } from '../pages/Auth'
import { queryClient } from '../services/api'
import { authMessage, passwordRules } from '../services/firebase'
import { compass, clock } from '../services/format'
import type { Landscape } from '../types'

const user = (over = {}) => ({
  id: 'u',
  full_name: 'Asha Menon',
  email: 'a@example.com',
  photo_url: null,
  job_title: '',
  institution: '',
  location: '',
  bio: '',
  auth_provider: 'google',
  account_type: 'individual',
  onboarded: true,
  disabled: false,
  created_at: '2026-01-01T00:00:00Z',
  last_login_at: '2026-01-01T00:00:00Z',
  organisation: null,
  capabilities: ['simulate'],
  invitations: [],
  ...over,
})
const calls: [string, RequestInit | undefined][] = []
function server(routes: Record<string, unknown>) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push([url, init])
      const hit = routes[url.replace('/api/v1', '')]
      return hit === undefined
        ? new Response(JSON.stringify({ error: { code: 'not_signed_in', message: 'Sign in to continue.' } }), {
            status: 401,
          })
        : new Response(JSON.stringify(hit), { status: 200 })
    }),
  )
}
const open = (path: string) =>
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
const cfg = {
  mode: 'open',
  configured: false,
  api_key: '',
  auth_domain: '',
  project_id: '',
  app_id: '',
  emulator_host: '',
}
beforeEach(() => {
  queryClient.clear()
  calls.length = 0
})

describe('sign-in', () => {
  it('sends signed-out visitors to the login page', async () => {
    server({ '/auth/config': cfg })
    open('/engine')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
  it('signs in with anything, and shows no test-mode notice', async () => {
    server({
      '/auth/config': { ...cfg, configured: true, emulator_host: '127.0.0.1:9099' },
      '/auth/login': { created: true },
    })
    open('/login')
    const go = await screen.findByRole('button', { name: 'Sign in' })
    await waitFor(() => expect(go).toBeEnabled())
    expect(screen.queryByText(/test mode|emulator/i)).not.toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Email'), 'me')
    await userEvent.type(screen.getByLabelText('Password'), 'x')
    await userEvent.click(screen.getByRole('radio', { name: 'Student' }))
    await userEvent.click(go)
    await waitFor(() =>
      expect(calls.some(([u, i]) => u.endsWith('/auth/login') && String(i?.body).includes('"role":"student"'))).toBe(
        true,
      ),
    )
  })
  it('keeps the Google button but says it is not available', async () => {
    server({ '/auth/config': cfg })
    open('/login')
    await userEvent.click(await screen.findByRole('button', { name: 'Continue with Google' }))
    expect(await screen.findByText(/coming soon/)).toBeInTheDocument()
  })
  it('checks the registration form before contacting Firebase', async () => {
    server({ '/auth/config': { ...cfg, mode: 'accounts' } })
    open('/register')
    await userEvent.type(await screen.findByLabelText('Password'), 'short')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(screen.getByText('Enter your name.')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password')
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'text')
  })
  it('sends new users to set up their workspace', async () => {
    server({ '/auth/me': user({ onboarded: false }) })
    open('/')
    expect(await screen.findByRole('heading', { name: 'Your profile' })).toBeInTheDocument()
  })
  it('only follows redirects inside the app', () => {
    expect(['/lab?open=1', '//evil.example', 'https://evil.example', '/\\evil.example', null].map(safeNext)).toEqual([
      '/lab?open=1',
      '/',
      '/',
      '/',
      '/',
    ])
  })
  it('explains errors without technical codes', () => {
    expect(authMessage({ code: 'auth/popup-closed-by-user' })).toMatch(/closed before it finished/)
    expect(authMessage({ code: 'auth/wrong-password' })).toBe(authMessage({ code: 'auth/user-not-found' })) // does not reveal which accounts exist
    expect(passwordRules('forest-trail-42').every((r) => r.ok)).toBe(true)
    expect(passwordRules('short1').every((r) => r.ok)).toBe(false)
  })
})

describe('navigation and access', () => {
  it('explains locked pages', async () => {
    server({ '/auth/me': user() })
    open('/lab')
    expect(await screen.findByText('This page is for researchers')).toBeInTheDocument()
  })
  it('shows administration only to administrators', async () => {
    server({ '/auth/me': user() })
    open('/nowhere')
    expect(await screen.findByText('There is no page here')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Administration' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /INFERNO ENGINE/ })[0]).toHaveAttribute('href', '/engine')
  })
  it('shows server errors with a way to retry', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (u: string) =>
        u.endsWith('/auth/me')
          ? new Response(JSON.stringify(user()))
          : new Response(JSON.stringify({ error: { code: 'x', message: 'Database is resting.' } }), { status: 422 }),
      ),
    )
    open('/')
    expect(await screen.findByText('Database is resting.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
  it('sends the anti-forgery header with changes', async () => {
    server({ '/auth/config': cfg, '/auth/me': user({ onboarded: false }) })
    open('/welcome')
    const go = await screen.findByRole('button', { name: 'Save and continue' })
    await waitFor(() => expect(go).toBeEnabled())
    await userEvent.click(go)
    await waitFor(() => expect(calls.some(([, i]) => i?.method === 'PATCH')).toBe(true))
    expect(
      (calls.find(([, i]) => i?.method === 'PATCH')![1]!.headers as Record<string, string>)['X-Zenora-Client'],
    ).toBe('web')
  })
})

describe('grid', () => {
  const g = (v: number) => Array.from({ length: 64 }, () => Array(64).fill(v))
  const land = {
    id: 'l',
    name: 'L',
    elevation: g(100),
    slope: g(0),
    vegetation: g(3),
    vegetation_density: g(1),
    assets: g(0),
    vegetation_names: { 3: 'Dry forest' },
  } as unknown as Landscape
  it('can be used from the keyboard', async () => {
    const pick = vi.fn()
    render(<GridMap land={land} ignitions={[[10, 10]]} onCell={pick} label="Grid" />)
    screen.getByRole('application').focus()
    await userEvent.keyboard('{ArrowDown}{ArrowRight}{ArrowRight}{Enter}')
    expect(pick).toHaveBeenCalledWith(11, 12)
  })
  it('rebuilds the fire state for any step', () => {
    const a = { ignited: g(-1), ended: g(-1), extinguished: g(0), fireline: g(-1) }
    a.ignited[0][0] = 2
    a.ended[0][0] = 5
    a.ignited[0][1] = 2
    a.ended[0][1] = 5
    a.extinguished[0][1] = 1
    a.fireline[0][2] = 4
    expect([1, 2, 4, 5].map((t) => stateAt(a, 0, 0, t))).toEqual([0, 1, 1, 2])
    expect(stateAt(a, 0, 1, 5)).toBe(3)
    expect([3, 4].map((t) => stateAt(a, 0, 2, t))).toEqual([0, 4])
  })
  it('formats time and wind', () => {
    expect([clock(50), clock(60), clock(100)]).toEqual(['50 min', '1 h', '1 h 40 min'])
    expect([compass(0), compass(315), compass(360)]).toEqual(['north', 'north-west', 'north'])
  })
})
