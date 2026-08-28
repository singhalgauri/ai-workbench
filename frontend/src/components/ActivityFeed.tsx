const timeline = [
  { time: '22:17', text: 'DOCX exported', icon: '✓', state: 'complete' },
  { time: '22:16', text: 'Approval note generated', icon: '✓', state: 'complete' },
  { time: '22:16', text: 'Model selected: Qwen3', icon: '◉', state: 'active' },
  { time: '22:15', text: 'SOP search', icon: '⌕', state: 'complete' },
  { time: '22:14', text: 'OCR complete', icon: '▧', state: 'complete' },
  { time: '22:14', text: 'Reading PDF', icon: '□', state: 'complete' },
]

export function ActivityFeed() {
  return (
    <aside className="activity-feed" aria-label="Agent execution timeline">
      <div className="feed-heading">
        <div>
          <p className="eyebrow">Runtime</p>
          <h2>Execution timeline</h2>
        </div>
        <span className="live-indicator">
          <span className="status-dot" aria-hidden="true" />
          Live
        </span>
      </div>

      <div className="agent-context">
        <span className="agent-glyph">Q3</span>
        <div>
          <strong>Approval note workflow</strong>
          <span>Qwen3 · local inference</span>
        </div>
      </div>

      <ol className="timeline">
        {timeline.map((event) => (
          <li className={`timeline-item ${event.state}`} key={`${event.time}-${event.text}`}>
            <time>{event.time}</time>
            <span className="timeline-line" aria-hidden="true">
              <span className="timeline-marker">{event.icon}</span>
            </span>
            <p>{event.text}</p>
          </li>
        ))}
      </ol>

      <div className="feed-footer">
        <span>Agent execution</span>
        <strong>06 events</strong>
      </div>
    </aside>
  )
}
