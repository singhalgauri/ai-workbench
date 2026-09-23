import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'

type CommandPaletteProps = {
  onClose: () => void
}

const commands = [
  { label: 'Start a new task', shortcut: 'N', path: '/assistant' },
  { label: 'Open knowledge base', shortcut: 'K', path: '/documents' },
  { label: 'View generated artifacts', shortcut: 'A', path: '/artifacts' },
  { label: 'Open Brain & Agent Studio', shortcut: 'B', path: '/brain' },
  { label: 'Open system settings', shortcut: 'S', path: '/settings' },
]

export function CommandPalette({ onClose }: CommandPaletteProps) {
  const [query, setQuery] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const filteredCommands = commands.filter((command) =>
    command.label.toLowerCase().includes(query.toLowerCase()),
  )

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  function execute(path: string) {
    navigate(path)
    onClose()
  }

  return (
    <div className="palette-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        aria-label="Command palette"
        className="command-palette"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="palette-search">
          <span aria-hidden="true">⌕</span>
          <input
            ref={inputRef}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search commands..."
            value={query}
          />
          <kbd>ESC</kbd>
        </div>
        <div className="palette-list">
          {filteredCommands.map((command) => (
            <button
              className="palette-command"
              key={command.path}
              onClick={() => execute(command.path)}
              type="button"
            >
              <span>{command.label}</span>
              <kbd>{command.shortcut}</kbd>
            </button>
          ))}
          {filteredCommands.length === 0 && (
            <p className="palette-empty">No commands found.</p>
          )}
        </div>
        <div className="palette-footer">
          <span><kbd>↑↓</kbd> Navigate</span>
          <span><kbd>↵</kbd> Select</span>
        </div>
      </section>
    </div>
  )
}
