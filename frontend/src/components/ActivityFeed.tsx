import { useTaskStore } from '../store/taskStore'
import { useTaskStream } from '../hooks/useTaskStream'
import type { SSEEvent } from '../lib/api'

const nodeIcons: Record<string, string> = {
  watchman: '◈',
  orchestrator: '⚡',
  doc_read: '▧',
  ocr_tool: '▧',
  vision_tool: '◉',
  rag_tool: '⌕',
  coding_agent: '{}',
  code_test_agent: '✓',
  code_review_agent: '⚑',
  doc_write: '✎',
  output_validator: '✓',
  guardrails_check: '⛨',
  artifact_generator: '◇',
  human_approval: '⊡',
  server: '◈',
}

function formatTime(ts: number | undefined): string {
  if (!ts) return '--:--'
  return new Date(ts * 1000).toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function eventLabel(e: SSEEvent): string {
  const node = e.node ?? '?'
  const status = e.status ? `: ${e.status}` : ''
  return `${node}${status}`
}

function eventState(e: SSEEvent): string {
  if (e.status === 'failed' || e.error) return 'error'
  if (e.status === 'completed' || e.status === 'started') return 'complete'
  return 'active'
}

export function ActivityFeed() {
  const currentTaskId = useTaskStore((s) => s.currentTaskId)
  const { events, status } = useTaskStream(currentTaskId)

  const isLive = status === 'connecting' || status === 'streaming' || status === 'awaiting_approval'

  // Only show meaningful node events
  const timeline = events.filter(
    (e): e is SSEEvent & { node: string } => Boolean(e.node) && e.node !== 'ping'
  )

  return (
    <aside className="activity-feed" aria-label="Agent execution timeline">
      <div className="feed-heading">
        <div>
          <p className="eyebrow">Runtime</p>
          <h2>Execution timeline</h2>
        </div>
        <span className="live-indicator">
          <span className={`status-dot ${isLive ? '' : 'inactive'}`} aria-hidden="true" />
          {isLive ? 'Live' : status === 'completed' ? 'Done' : 'Idle'}
        </span>
      </div>

      {currentTaskId ? (
        <>
          <div className="agent-context">
            <span className="agent-glyph">
              {status === 'awaiting_approval' ? '⊡' : isLive ? '⚡' : '◈'}
            </span>
            <div>
              <strong>
                {timeline.find((e) => e.task)?.task as string ?? 'Active task'}
              </strong>
              <span>
                {status === 'awaiting_approval'
                  ? 'Awaiting your approval'
                  : status === 'completed'
                  ? 'Pipeline completed'
                  : status === 'failed'
                  ? 'Pipeline failed'
                  : 'Running pipeline…'}
              </span>
            </div>
          </div>

          <ol className="timeline">
            {timeline.length === 0 ? (
              <li className="timeline-item active">
                <time>--:--</time>
                <span className="timeline-line" aria-hidden="true">
                  <span className="timeline-marker">◉</span>
                </span>
                <p>Waiting for pipeline to start…</p>
              </li>
            ) : (
              [...timeline].reverse().map((e, i) => (
                <li className={`timeline-item ${eventState(e)}`} key={i}>
                  <time>{formatTime(e.timestamp)}</time>
                  <span className="timeline-line" aria-hidden="true">
                    <span className="timeline-marker">{nodeIcons[e.node] ?? '◉'}</span>
                  </span>
                  <p>{eventLabel(e)}</p>
                </li>
              ))
            )}
          </ol>

          <div className="feed-footer">
            <span>Agent execution</span>
            <strong>{timeline.length} events</strong>
          </div>
        </>
      ) : (
        <div className="agent-context" style={{ opacity: 0.5 }}>
          <span className="agent-glyph">◈</span>
          <div>
            <strong>No active task</strong>
            <span>Run a task from the Dashboard to see live execution here.</span>
          </div>
        </div>
      )}
    </aside>
  )
}
