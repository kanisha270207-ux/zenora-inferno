import { QueryClient } from '@tanstack/react-query'

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message)
  }
}

const BASE = '/api/v1'

export async function api<T>(
  path: string,
  options: { method?: string; json?: unknown; form?: FormData } = {},
): Promise<T> {
  let res: Response
  try {
    res = await fetch(BASE + path, {
      method: options.method ?? (options.json !== undefined || options.form ? 'POST' : 'GET'),
      credentials: 'include',
      headers: {
        'X-Zenora-Client': 'web',
        ...(options.json !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: options.form ?? (options.json !== undefined ? JSON.stringify(options.json) : undefined),
    })
  } catch {
    throw new ApiError(0, 'offline', 'The server could not be reached. Check your connection and try again.')
  }
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const e = body?.error ?? { code: 'http_error', message: `The server answered with an error (${res.status}).` }
    if (res.status === 401 && e.code === 'not_signed_in' && path !== '/auth/me') queryClient.setQueryData(['me'], null)
    throw new ApiError(res.status, e.code, e.message)
  }
  return body as T
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 20_000,
      refetchOnWindowFocus: false,
      retry: (n, e) => n < 2 && (!(e instanceof ApiError) || e.status === 0 || e.status >= 500),
    },
  },
})

export const downloadUrl = (path: string) => BASE + path
export const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong. Try again.')
