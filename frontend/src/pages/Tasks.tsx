import { useEffect, useState } from 'react'

type TaskStatus = 'Running' | 'Queued' | 'Completed'


type Task = {
  id: string
  name: string
  description: string
  status: TaskStatus
  progress: number
  started: string
  logs: string[]
}

const statusClassNames: Record<TaskStatus, string> = {
  Running: 'task-status-running',
  Queued: 'task-status-queued',
  Completed: 'task-status-completed',
}

export function Tasks() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()

    const fetchTasks = async () => {
      try {
        const response = await fetch('http://localhost:3001/tasks', {
          signal: controller.signal,
        })

        if (!response.ok) {
          throw new Error(`Failed to fetch tasks (${response.status})`)
        }

        const data: Task[] = await response.json()
        setTasks(data)
      } catch (fetchError) {
        if (fetchError instanceof DOMException && fetchError.name === 'AbortError') {
          return
        }

        setError(fetchError instanceof Error ? fetchError.message : 'Failed to fetch tasks')
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false)
        }
      }
    }

    void fetchTasks()

    return () => controller.abort()
  }, [])

  if (isLoading) {
    return <p>Loading tasks...</p>
  }

  if (error) {
    return <p role="alert">{error}</p>
  }

  const runningTasks = tasks.filter((task) => task.status === 'Running')

  return (
    <>
      <div className="tasks-heading">
        <div>
          <p className="page-kicker">Execution</p>
          <h1 className="page-title">Tasks</h1>
          <p className="page-description">
            Monitor AI work as it runs across your enterprise workspace.
          </p>
        </div>
        <span className="running-summary">
          <span className="pulse-dot" aria-hidden="true" />
          {runningTasks.length} running
        </span>
      </div>

      <section className="tasks-section" aria-labelledby="running-tasks-title">
        <div className="section-heading">
          <div>
            <h2 id="running-tasks-title">Running tasks</h2>
            <p>Work currently being processed by your workspace agents.</p>
          </div>
          <span className="section-count">{runningTasks.length}</span>
        </div>
        <div className="task-grid">
          {runningTasks.map((task) => (
            <TaskCard key={task.id} task={task} />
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
          {tasks
            .filter((task) => task.status !== 'Running')
            .map((task) => (
              <TaskCard key={task.id} task={task} />
            ))}
        </div>
      </section>
    </>
  )
}

function TaskCard({ task }: { task: Task }) {
  return (
    <article className="task-card">
      <div className="task-card-header">
        <div>
          <h3>{task.name}</h3>
          <p>{task.description}</p>
        </div>
        <span className={`task-status ${statusClassNames[task.status]}`}>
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
        <details>
          <summary>View logs</summary>
          <div className="task-logs">
            {task.logs.map((log) => (
              <code key={log}>{log}</code>
            ))}
          </div>
        </details>
      </div>
    </article>
  )
}
