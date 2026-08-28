import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { fetchTasks, approveTask, fetchTaskResult, type Task, type TaskResult } from '../lib/api'
import { useTaskStream } from '../hooks/useTaskStream'

// ── Status helpers ─────────────────────────────────────────────────────────────

type TaskStatus = 'Running' | 'Queued' | 'Completed'

const statusClassNames: Record<TaskStatus, string> = {
  Running: 'task-status-running',
  Queued: 'task-status-queued',
  Completed: 'task-status-completed',
}

// ── Task list ──────────────────────────────────────────────────────────────────

export function Tasks() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const navigate = useNavigate()

  useEffect(() => {
    const controller = new AbortController()
    let alive = true

    const load = async () => {
      try {
        const data = await fetchTasks()
        if (alive) {
          setTasks(data)
          setError(null)
        }
      } catch (err) {
        if (alive) setError(err instanceof Error ? err.message : 'Failed to load tasks')
      } finally {
        if (alive) setIsLoading(false)
      }
    }

    void load()

    // Poll every 5 s to pick up new tasks / status changes
    const interval = setInterval(() => void load(), 5000)

    return () => {
      alive = false
      controller.abort()
      clearInterval(interval)
    }
  }, [])

  if (isLoading) return <p>Loading tasks…</p>

  const runningTasks = tasks.filter((t) => t.status === 'Running')
  const otherTasks = tasks.filter((t) => t.status !== 'Running')

  return (
    <>
      <div className="tasks-heading">
        <div>
          <p className="page-kicker">Execution</p>
          <h1 className="page-title">Tasks</h1>
          <p className="page-description">Monitor AI work as it runs across your workspace.</p>
        </div>
        <span className="running-summary">
          <span className="pulse-dot" aria-hidden="true" />
          {runningTasks.length} running
        </span>
      </div>

      {error && (
        <div className="mock-data-banner" role="status">
          Backend unreachable — {error}
        </div>
      )}

      <section className="tasks-section" aria-labelledby="running-tasks-title">
        <div className="section-heading">
          <div>
            <h2 id="running-tasks-title">Running tasks</h2>
            <p>Work currently being processed by your workspace agents.</p>
          </div>
          <span className="section-count">{runningTasks.length}</span>
        </div>
        <div className="task-grid">
          {runningTasks.length === 0
            ? <p style={{ color: 'var(--color-text-muted)', fontSize: '0.875rem' }}>No tasks running.</p>
            : runningTasks.map((task) => (
                <TaskCard key={task.id} task={task} onClick={() => navigate(`/tasks/${task.id}`)} />
              ))}
        </div>
      </section>

      <section className="tasks-section" aria-labelledby="task-history-title">
        <div className="section-heading">
          <div>
            <h2 id="task-history-title">Task history</h2>
            <p>Recent queued and completed work.</p>
          </div>
        </div>
        <div className="task-grid">
          {otherTasks.length === 0
            ? <p style={{ color: 'var(--color-text-muted)', fontSize: '0.875rem' }}>No completed tasks yet.</p>
            : otherTasks.map((task) => (
                <TaskCard key={task.id} task={task} onClick={() => navigate(`/tasks/${task.id}`)} />
              ))}
        </div>
      </section>
    </>
  )
}

// ── Task card ──────────────────────────────────────────────────────────────────

function TaskCard({ task, onClick }: { task: Task; onClick: () => void }) {
  return (
    <article className="task-card" style={{ cursor: 'pointer' }} onClick={onClick}>
      <div className="task-card-header">
        <div>
          <h3>{task.name}</h3>
          <p>{task.description}</p>
        </div>
        <span className={`task-status ${statusClassNames[task.status as TaskStatus] ?? ''}`}>
          {task.status}
        </span>
      </div>
      <div className="task-progress-meta">
        <span>Progress</span>
        <strong>{task.progress}%</strong>
      </div>
      <div
        className="progress-track"
        role="progressbar"
        aria-label={`${task.name} progress`}
        aria-valuemax={100}
        aria-valuemin={0}
        aria-valuenow={task.progress}
      >
        <span
          className={`progress-fill ${task.status === 'Completed' ? 'progress-fill-complete' : ''}`}
          style={{ width: `${task.progress}%` }}
        />
      </div>
      <div className="task-card-footer">
        <span>{task.started}</span>
        <details onClick={(e) => e.stopPropagation()}>
          <summary>View logs</summary>
          <div className="task-logs">
            {task.logs.map((log, i) => (
              <code key={i}>{log}</code>
            ))}
          </div>
        </details>
      </div>
    </article>
  )
}

// ── Task detail (live SSE view) ────────────────────────────────────────────────

export function TaskDetail() {
  const { taskId } = useParams<{ taskId: string }>()
  const navigate = useNavigate()
  const { events, status, approvalPayload } = useTaskStream(taskId ?? null)
  const [approving, setApproving] = useState(false)
  const [result, setResult] = useState<TaskResult | null>(null)

  const taskName = events.find((e) => e.task)?.task ?? taskId ?? 'Task'

  // Fetch final result once done
  useEffect(() => {
    if ((status === 'completed' || status === 'failed') && taskId) {
      fetchTaskResult(taskId)
        .then(setResult)
        .catch(() => { /* silent */ })
    }
  }, [status, taskId])

  async function handleApprove(decision: 'yes' | 'no') {
    if (!taskId || approving) return
    setApproving(true)
    try {
      await approveTask(taskId, decision)
    } catch {
      /* the SSE stream will update status */
    } finally {
      setApproving(false)
    }
  }

  const nodeIcons: Record<string, string> = {
    watchman: '◈',
    orchestrator: '⚡',
    doc_read: '▧',
    ocr_tool: '▧',
    vision_tool: '◉',
    rag_tool: '⌕',
    coding_agent: '{ }',
    code_test_agent: '✓',
    code_review_agent: '🔍',
    doc_write: '✎',
    output_validator: '✓',
    guardrails_check: '🛡',
    artifact_generator: '◇',
    human_approval: '👤',
    server: '◈',
  }

  return (
    <>
      <div className="tasks-heading">
        <div>
          <p className="page-kicker">
            <button
              type="button"
              className="text-button"
              style={{ fontSize: '0.75rem' }}
              onClick={() => navigate('/tasks')}
            >
              ← Tasks
            </button>
          </p>
          <h1 className="page-title" style={{ fontSize: '1.25rem', marginTop: '0.25rem' }}>
            {typeof taskName === 'string' ? taskName : taskId}
          </h1>
        </div>
        <span className={`task-status ${status === 'streaming' || status === 'connecting' ? 'task-status-running' : status === 'completed' ? 'task-status-completed' : 'task-status-queued'}`}>
          {status === 'awaiting_approval' ? 'Needs Approval' : status.charAt(0).toUpperCase() + status.slice(1)}
        </span>
      </div>

      {/* Approval dialog */}
      {approvalPayload && status === 'awaiting_approval' && (
        <div className="task-card" style={{ marginBottom: '1rem', border: '1px solid var(--color-warning, #f59e0b)' }}>
          <div className="task-card-header">
            <div>
              <h3>Human approval required</h3>
              <p>Review the generated artifact before it is finalized.</p>
            </div>
          </div>
          {approvalPayload.artifact && (
            <p style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)', padding: '0.5rem 0' }}>
              Artifact: {String(approvalPayload.artifact)}
            </p>
          )}
          <div className="composer-actions" style={{ marginTop: '0.75rem', gap: '0.5rem', display: 'flex' }}>
            <button
              className="run-button"
              type="button"
              disabled={approving}
              onClick={() => void handleApprove('yes')}
            >
              Approve →
            </button>
            <button
              className="text-button"
              type="button"
              disabled={approving}
              onClick={() => void handleApprove('no')}
              style={{ color: 'var(--color-error, #f87171)' }}
            >
              Reject
            </button>
          </div>
        </div>
      )}

      {/* Live event timeline */}
      <section className="tasks-section">
        <div className="section-heading">
          <div>
            <h2>Execution timeline</h2>
            <p>{events.length} events</p>
          </div>
          {(status === 'streaming' || status === 'connecting') && (
            <span className="live-indicator">
              <span className="status-dot" aria-hidden="true" />
              Live
            </span>
          )}
        </div>

        <ol className="timeline">
          {events
            .filter((e) => e.node && e.node !== 'ping')
            .map((e, i) => (
              <li key={i} className={`timeline-item ${e.status === 'completed' || e.status === 'started' ? 'complete' : 'active'}`}>
                <time>{e.timestamp ? new Date(e.timestamp * 1000).toLocaleTimeString() : '--:--:--'}</time>
                <span className="timeline-line" aria-hidden="true">
                  <span className="timeline-marker">{nodeIcons[e.node ?? ''] ?? '◉'}</span>
                </span>
                <p>
                  <strong>{e.node}</strong>
                  {e.status ? `: ${e.status}` : ''}
                  {e.error ? <span style={{ color: 'var(--color-error, #f87171)' }}> — {String(e.error)}</span> : null}
                </p>
              </li>
            ))}
          {events.length === 0 && (
            <li className="timeline-item">
              <time>--</time>
              <span className="timeline-line" aria-hidden="true">
                <span className="timeline-marker">◉</span>
              </span>
              <p>Waiting for pipeline to start…</p>
            </li>
          )}
        </ol>
      </section>

      {/* Result summary */}
      {result?.result && (status === 'completed' || status === 'failed') && (
        <section className="tasks-section">
          <div className="section-heading">
            <div>
              <h2>Result</h2>
            </div>
          </div>
          <div className="task-card">
            {result.result.error_message && (
              <p style={{ color: 'var(--color-error, #f87171)', marginBottom: '0.5rem' }}>
                Error: {result.result.error_message}
              </p>
            )}
            {result.result.artifact_path && (
              <p><strong>Artifact:</strong> {result.result.artifact_path}</p>
            )}
            {result.result.doc_title && (
              <p><strong>Document:</strong> {result.result.doc_title} ({result.result.doc_format?.toUpperCase()})</p>
            )}
            {result.result.validation_status && (
              <p><strong>Validation:</strong> {result.result.validation_status}</p>
            )}
            {result.result.human_approved !== undefined && (
              <p><strong>Approved:</strong> {result.result.human_approved ? '✓ Yes' : '✗ No'}</p>
            )}
          </div>
        </section>
      )}
    </>
  )
}