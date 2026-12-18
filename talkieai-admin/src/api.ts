const tokenKey = 'goalguardian_admin_token'
const base = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')

export const session = {
  get token() { return sessionStorage.getItem(tokenKey) || '' },
  set token(value: string) { sessionStorage.setItem(tokenKey, value) },
  clear() { sessionStorage.removeItem(tokenKey) },
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  if (session.token) headers.set('X-Token', session.token)
  let response: Response
  try {
    response = await fetch(`${base}/api/v1/admin${path}`, { ...options, headers })
  } catch {
    throw new Error('Network unavailable / 网络不可用')
  }
  if (response.status === 401 || response.status === 403) {
    if (path !== '/login') session.clear()
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : `HTTP ${response.status}`)
  }
  return response.json() as Promise<T>
}

export type Admin = { id: string; username: string; status: string; disabled_at: string | null; created_at: string }
export type Feedback = { id: number; content: string; contact: string; status: string; admin_note: string | null; handled_by: string | null; handled_at: string | null; create_time: string }
export type Audit = { id: number; actor_id: string; action: string; resource_type: string; resource_id: string; outcome: string; change_summary: string | null; create_time: string }
export type Page<T> = { total: number; items: T[] }
