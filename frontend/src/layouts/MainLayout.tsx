import { useEffect, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { ActivityFeed } from '../components/ActivityFeed'
import { CommandPalette } from '../components/CommandPalette'
import { Sidebar } from '../components/Sidebar'

export function MainLayout() {
  const location = useLocation()
  const navigate = useNavigate()
  const [isPaletteOpen, setIsPaletteOpen] = useState(false)
  const pageName =
    location.pathname === '/'
      ? 'Workbench'
      : location.pathname.slice(1).replace(/^\w/, (letter) => letter.toUpperCase())

  useEffect(() => {
    function handleShortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setIsPaletteOpen((isOpen) => !isOpen)
      }
      if (event.key === 'Escape') setIsPaletteOpen(false)
      if (!isPaletteOpen && event.key.toLowerCase() === 'n' && !isTypingTarget(event.target)) {
        navigate('/assistant')
      }
    }

    window.addEventListener('keydown', handleShortcut)
    return () => window.removeEventListener('keydown', handleShortcut)
  }, [isPaletteOpen, navigate])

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
            <span className="header-status"><span className="status-dot" /> Offline</span>
          </div>
        </header>
        <div className="system-status-bar" aria-label="System status">
          <span>AIR-GAP: <strong>SECURE</strong></span>
          <span>MODELS: <strong>4</strong></span>
          <span>TASKS: <strong>3</strong></span>
          <span>GPU: <strong>67%</strong></span>
          <span>KB DOCS: <strong>1247</strong></span>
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
