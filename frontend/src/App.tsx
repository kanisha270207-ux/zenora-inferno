import { QueryClientProvider } from '@tanstack/react-query'
import { Component, Suspense, lazy, type ReactNode } from 'react'
import { BrowserRouter, Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { Empty, ErrorState, Gate, Skeleton, ToastProvider } from './components/ui'
import { useMe, useTitle } from './hooks'
import AppLayout from './layouts/AppLayout'
import { queryClient } from './services/api'

const AuthPage = lazy(() => import('./pages/Auth')),
  Welcome = lazy(() => import('./pages/Welcome')),
  Legal = lazy(() => import('./pages/Legal'))
const Overview = lazy(() => import('./pages/Overview')),
  FireMap = lazy(() => import('./pages/FireMap')),
  Predictions = lazy(() => import('./pages/Predictions'))
const Blazewatch = lazy(() => import('./pages/Blazewatch'))
const EnginePage = lazy(() => import('./pages/Engine')),
  Lab = lazy(() => import('./pages/Lab')),
  Containment = lazy(() => import('./pages/Containment')),
  Strategies = lazy(() => import('./pages/Strategies'))
const Datasets = lazy(() => import('./pages/Datasets')),
  Models = lazy(() => import('./pages/Models')),
  Research = lazy(() => import('./pages/Research')),
  HistoryPage = lazy(() => import('./pages/History'))
const Copilot = lazy(() => import('./pages/Copilot')),
  SettingsPage = lazy(() => import('./pages/Settings')),
  Team = lazy(() => import('./pages/Team')),
  Admin = lazy(() => import('./pages/Admin'))

export function RequireUser() {
  const me = useMe(),
    loc = useLocation()
  if (me.isPending)
    return (
      <div className="mx-auto max-w-5xl space-y-4 p-10">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-72" />
      </div>
    )
  if (me.error)
    return (
      <div className="mx-auto max-w-lg p-10">
        <ErrorState error={me.error} retry={() => me.refetch()} />
      </div>
    )
  const next = encodeURIComponent(loc.pathname + loc.search)
  if (!me.data) return <Navigate to={loc.pathname === '/' ? '/login' : `/login?next=${next}`} replace />
  if (!me.data.onboarded && loc.pathname !== '/welcome') return <Navigate to={`/welcome?next=${next}`} replace />
  return <Outlet />
}
function NotFound() {
  useTitle('Page not found')
  return (
    <Empty
      title="There is no page here"
      action={
        <Link className="btn btn-primary" to="/">
          Go to the overview
        </Link>
      }
    >
      The address may have changed.
    </Empty>
  )
}
class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? (
      <div className="mx-auto max-w-lg p-10">
        <Empty
          title="This page stopped working"
          action={
            <button className="btn btn-primary" onClick={() => location.reload()}>
              Reload the page
            </button>
          }
        >
          Your saved work is safe on the server.
        </Empty>
      </div>
    ) : (
      this.props.children
    )
  }
}
const Loading = () => (
  <div className="space-y-4 p-6">
    <Skeleton className="h-10 w-64" />
    <Skeleton className="h-80" />
  </div>
)

export function AppRoutes() {
  return (
    <Boundary>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/login" element={<AuthPage mode="login" />} />
          <Route path="/register" element={<AuthPage mode="register" />} />
          <Route path="/forgot" element={<AuthPage mode="forgot" />} />
          <Route path="/verify" element={<AuthPage mode="verify" />} />
          <Route path="/terms" element={<Legal page="terms" />} />
          <Route path="/privacy" element={<Legal page="privacy" />} />
          <Route element={<RequireUser />}>
            <Route path="/welcome" element={<Welcome />} />
            <Route element={<AppLayout />}>
              <Route index element={<Overview />} />
              <Route path="/map" element={<FireMap />} />
              <Route path="/predictions" element={<Predictions />} />
              <Route path="/blazewatch" element={<Blazewatch />} />
              <Route path="/engine" element={<EnginePage />} />
              <Route
                path="/lab"
                element={
                  <Gate need="experiment" title="INFERNO LAB">
                    <Lab />
                  </Gate>
                }
              />
              <Route path="/containment" element={<Containment />} />
              <Route path="/strategies" element={<Strategies />} />
              <Route path="/datasets" element={<Datasets />} />
              <Route path="/models" element={<Models />} />
              <Route
                path="/research"
                element={
                  <Gate need="analytics" title="Research Centre">
                    <Research />
                  </Gate>
                }
              />
              <Route path="/history" element={<HistoryPage />} />
              <Route path="/copilot" element={<Copilot />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route
                path="/team"
                element={
                  <Gate need="team" title="Team">
                    <Team />
                  </Gate>
                }
              />
              <Route
                path="/admin"
                element={
                  <Gate need="admin" title="Administration">
                    <Admin />
                  </Gate>
                }
              />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Route>
        </Routes>
      </Suspense>
    </Boundary>
  )
}
export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </ToastProvider>
    </QueryClientProvider>
  )
}
