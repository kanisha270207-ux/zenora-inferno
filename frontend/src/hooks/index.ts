import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { ApiError, api } from '../services/api'
import type { Capability, Landscape, LandscapeSummary, User } from '../types'

export const useMe = () =>
  useQuery({
    queryKey: ['me'],
    staleTime: 60_000,
    queryFn: async () => {
      try {
        return await api<User>('/auth/me')
      } catch (e) {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) return null
        throw e
      }
    },
  })
export const useCan = (c: Capability) => !!useMe().data?.capabilities.includes(c)
export const useGet = <T>(path: string | null, key?: unknown[]) =>
  useQuery({ queryKey: key ?? [path], queryFn: () => api<T>(path!), enabled: !!path })
export const useLandscapes = () => useGet<LandscapeSummary[]>('/landscapes')
export const useLandscape = (id?: string | null) =>
  useQuery({
    queryKey: ['landscape', id],
    queryFn: () => api<Landscape>(`/landscapes/${id}`),
    enabled: !!id,
    staleTime: Infinity,
  })

export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} | ZENORA INFERNO`
  }, [title])
}
export function useReducedMotion() {
  const q = '(prefers-reduced-motion: reduce)'
  const [r, set] = useState(() => window.matchMedia?.(q).matches ?? false)
  useEffect(() => {
    const m = window.matchMedia?.(q)
    const f = () => set(m.matches)
    m?.addEventListener('change', f)
    return () => m?.removeEventListener('change', f)
  }, [])
  return r
}
