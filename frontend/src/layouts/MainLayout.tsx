import { useEffect, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { ActivityFeed } from '../components/ActivityFeed'
import { CommandPalette } from '../components/CommandPalette'
import { Sidebar } from '../components/Sidebar'
import { fetchSystemStatus, type SystemStatus } from '../lib/api'

export function MainLayout() {
  const location = useLocation()
  const navigate = useNavigate()
  const [isPaletteOpen, setIsPaletteOpen] = useState(false)
  const [sysStatus, setSysStatus] = useState<SystemStatus | null>(null)

  const pageName =
    location.pathname === '/'
      ? 'Workbench'
      : location.pathname.slice(1).replace(/^[a-z]/, (l) => l.toUpperCase())

  // Keyboard shortcuts
  useEffect(() => {
    function handleShortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setIsPaletteOpen((isOpen) => !isOpen)
      }
      if (event.key === 'Escape') setIsPaletteOpen(false)
      if (!isPaletteOpen && event.key.toLowerCase() === 'n' && !isTypingTarget(event.target)) {
        navigate('/')
      }
    }
    window.addEventListener('keydown', handleShortcut)
    return () => window.removeEventListener('keydown', handleShortcut)
  }, [isPaletteOpen, navigate])

  // Live system status — poll every 30s
  useEffect(() => {
    let alive = true

    const load = () => {
      fetchSystemStatus()
        .then((s) => { if (alive) setSysStatus(s) })
        .catch(() => { /* backend offline */ })
    }

    load()
    const interval = setInterval(load, 30_000)
    return () => { alive = false; clearInterval(interval) }
  }, [])

  return (
    <div className="app-shell">
      <Sidebar />
      <main className="workspace">
        <header className="workspace-header">
          <p className="breadcrumb">
            <span>LOCAL / </span><strong>{pageName}</strong>
          </p>
          <div className="header-actions">
            <button className="command-trigger" type="button" onClick={() => setIsPaletteOpen(true)}>
              <span>Search commands</span>
              <kbd>⌘ K</kbd>
            </button>
            <span className="header-status">
              <span className={`status-dot ${sysStatus ? '' : 'inactive'}`} />
              {sysStatus ? 'Online' : 'Offline'}
            </span>
          </div>
        </header>

        <div className="system-status-bar" aria-label="System status">
          <span>
            AIR-GAP: <strong>{sysStatus ? 'SECURE' : '—'}</strong>
          </span>
          <span>
            MODELS: <strong>{sysStatus?.models ?? '—'}</strong>
          </span>
          <span>
            TASKS: <strong>{sysStatus?.tasks ?? '—'}</strong>
          </span>
          <span>
            GPU: <strong>{sysStatus?.gpu_pct != null ? `${sysStatus.gpu_pct}%` : '—'}</strong>
          </span>
          <span>
            KB DOCS: <strong>{sysStatus?.kb_docs ?? '—'}</strong>
          </span>
        </div>

        <div className="workspace-content">
          <Outlet />
        </div>
      </main>
      <ActivityFeed />
      {isPaletteOpen && <CommandPalette onClose={() => setIsPaletteOpen(false)} />}
    </div>
  )
}

function isTypingTarget(target: EventTarget | null) {
  return target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement
}
