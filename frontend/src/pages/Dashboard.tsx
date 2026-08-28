import { useState } from 'react'
import type { ChangeEvent, DragEvent } from 'react'

const suggestedPrompts = [
  'Analyze inspection report and create approval note',
  'Review scanned engineering drawing',
  'Generate board presentation',
]

const recentTasks = [
  { title: 'Approval note · Unit 4 inspection', meta: 'Completed 22:17 · DOCX' },
  { title: 'Maintenance deviation analysis', meta: 'Completed 20:42 · Brief' },
  { title: 'Vendor qualification review', meta: 'Awaiting review · 6 sources' },
]

export function Dashboard() {
  const [prompt, setPrompt] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [fileName, setFileName] = useState('')

  function addFile(file: File | undefined) {
    if (file) setFileName(file.name)
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setIsDragging(false)
    addFile(event.dataTransfer.files[0])
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    addFile(event.target.files?.[0])
  }

  return (
    <>
      <section className="workbench-intro">
        <div>
          <p className="eyebrow">Workbench / New task</p>
          <h1>Describe your objective</h1>
          <p className="intro-copy">
            Secure local intelligence workflows.
          </p>
        </div>
        <div className="model-selector">
          <span className="model-dot" />
          <span>Qwen3</span>
          <small>local</small>
          <span aria-hidden="true">⌄</span>
        </div>
      </section>

      <section className={`prompt-composer ${isDragging ? 'dragging' : ''}`}>
        <textarea
          aria-label="Task prompt"
          onChange={(event) => setPrompt(event.target.value)}
          placeholder="Describe a task for your workbench..."
          value={prompt}
        />
        <div className="composer-toolbar">
          <label
            className="dropzone"
            onDragEnter={() => setIsDragging(true)}
            onDragLeave={() => setIsDragging(false)}
            onDragOver={(event) => event.preventDefault()}
            onDrop={handleDrop}
          >
            <span aria-hidden="true">⌕</span>
            {fileName || 'Drop files or browse'}
            <input type="file" onChange={handleFileChange} />
          </label>
          <div className="composer-actions">
            <span className="composer-hint">⌘ ↵ to run</span>
            <button className="run-button" type="button" disabled={!prompt.trim()}>
              Run task <span aria-hidden="true">→</span>
            </button>
          </div>
        </div>
      </section>

      <section className="task-section">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Suggested prompts</p>
            <h2>Start from a workflow</h2>
          </div>
        </div>
        <div className="suggestion-list">
          {suggestedPrompts.map((suggestion) => (
            <button key={suggestion} onClick={() => setPrompt(suggestion)} type="button">
              <span aria-hidden="true">↳</span>
              {suggestion}
            </button>
          ))}
        </div>
      </section>

      <section className="task-section recent-section">
        <div className="section-heading">
          <div>
            <p className="eyebrow">History</p>
            <h2>Recent tasks</h2>
          </div>
          <button className="text-button" type="button">View all →</button>
        </div>
        <div className="recent-task-list">
          {recentTasks.map((task) => (
            <button className="recent-task" key={task.title} type="button">
              <span className="task-state complete">✓</span>
              <span>
                <strong>{task.title}</strong>
                <small>{task.meta}</small>
              </span>
              <span className="recent-arrow" aria-hidden="true">↗</span>
            </button>
          ))}
        </div>
      </section>

      <section className="outputs-strip">
        <div>
          <p className="eyebrow">Generated outputs</p>
          <strong>3 artifacts ready for review</strong>
        </div>
        <button className="text-button" type="button">Open artifacts →</button>
      </section>
    </>
  )
}
