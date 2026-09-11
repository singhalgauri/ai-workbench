import { useState } from 'react'

export interface ContradictionHunk {
  id: string
  title: string
  category: 'Latency SLA' | 'Model Architecture' | 'Submission Timeline' | 'Deliverables' | 'Campaign Policy'
  severity: 'critical' | 'high' | 'medium'
  riskDescription: string
  oldRange: string
  newRange: string
  lines: Array<{
    type: 'context' | 'old' | 'new'
    oldLineNo?: number
    newLineNo?: number
    content: string
  }>
}

export const TASK_2_CONTRADICTION_HUNKS: ContradictionHunk[] = [
  {
    id: 'c1-stt',
    title: 'Speech-to-Text Model Architecture Conflict',
    category: 'Model Architecture',
    severity: 'critical',
    riskDescription:
      'Inconsistent vendor stack. Vector answers might recommend OpenAI Whisper or Deepgram while existing systems expect Sarvam or ElevenLabs.',
    oldRange: '-11,5',
    newRange: '+11,5',
    lines: [
      { type: 'context', oldLineNo: 11, newLineNo: 11, content: ' Technical requirements' },
      { type: 'context', oldLineNo: 12, newLineNo: 12, content: ' 1. Speech-to-text' },
      {
        type: 'old',
        oldLineNo: 13,
        content: '-   Use either Sarvam or ElevenLabs for voice-to-text. Pick one.',
      },
      {
        type: 'new',
        newLineNo: 13,
        content: '+   Use OpenAI Whisper or Deepgram for voice-to-text. Pick one.',
      },
      { type: 'context', oldLineNo: 14, newLineNo: 14, content: ' 2. Chunking' },
      { type: 'context', oldLineNo: 15, newLineNo: 15, content: "    Chunking strategy should be vast — don't submit a single naive approach." },
    ],
  },
  {
    id: 'c2-latency',
    title: 'SLA Latency Constraint Contradiction (200ms vs 350ms)',
    category: 'Latency SLA',
    severity: 'critical',
    riskDescription:
      'Benchmark criteria mismatch. QA pipelines would evaluate latency compliance against 350ms instead of the strict 200ms target.',
    oldRange: '-26,6',
    newRange: '+26,6',
    lines: [
      { type: 'context', oldLineNo: 26, newLineNo: 26, content: ' 3. Latency target' },
      {
        type: 'old',
        oldLineNo: 27,
        content: '-   The full process — chunking + vector DB retrieval + everything through to final output — should complete in under 200ms.',
      },
      {
        type: 'new',
        newLineNo: 27,
        content: '+   The full process — chunking + vector DB retrieval + everything through to final output — should complete in under 350ms.',
      },
      { type: 'context', oldLineNo: 28, newLineNo: 28, content: ' 4. Latency analytics' },
      { type: 'context', oldLineNo: 29, newLineNo: 29, content: '    Submit P50 / P70 / P100 latency numbers for your pipeline.' },
    ],
  },
  {
    id: 'c3-video',
    title: 'Process Video Length Discrepancy',
    category: 'Deliverables',
    severity: 'high',
    riskDescription:
      'Deliverable duration mismatch. Teams following the revised document could produce 120s videos that breach the 90s cutoff limit.',
    oldRange: '-44,5',
    newRange: '+44,5',
    lines: [
      { type: 'context', oldLineNo: 44, newLineNo: 44, content: ' Video 1 — Team/process video' },
      {
        type: 'old',
        oldLineNo: 45,
        content: '-   ● 90 seconds',
      },
      {
        type: 'new',
        newLineNo: 45,
        content: '+   ● 120 seconds',
      },
      { type: 'context', oldLineNo: 46, newLineNo: 46, content: '    ● Shows how your team is working on this — process, not the product itself.' },
      { type: 'context', oldLineNo: 47, newLineNo: 47, content: ' Video 2 — Demo video' },
    ],
  },
  {
    id: 'c4-tag',
    title: 'Promotion Campaign Hashtag Mismatch',
    category: 'Campaign Policy',
    severity: 'medium',
    riskDescription:
      'Crawler compliance failure. Automated submission scrapers looking for #RAGInGoa would miss entries tagged with #HHGoa2026.',
    oldRange: '-54,4',
    newRange: '+54,4',
    lines: [
      { type: 'context', oldLineNo: 54, newLineNo: 54, content: ' Promotion requirement (mandatory)' },
      {
        type: 'old',
        oldLineNo: 55,
        content: '-   #RAGInGoa',
      },
      {
        type: 'new',
        newLineNo: 55,
        content: '+   #HHGoa2026',
      },
      { type: 'context', oldLineNo: 56, newLineNo: 56, content: ' Timeline' },
    ],
  },
  {
    id: 'c5-deadline',
    title: 'Task Submission Deadline Contradiction',
    category: 'Submission Timeline',
    severity: 'critical',
    riskDescription:
      'Critical schedule contradiction. Agents would return conflicting deadline responses (Aug 22 vs Aug 28), causing missed submissions.',
    oldRange: '-58,4',
    newRange: '+58,4',
    lines: [
      { type: 'context', oldLineNo: 58, newLineNo: 58, content: ' ● Task launch: August 13, 2026' },
      {
        type: 'old',
        oldLineNo: 59,
        content: '- ● Deadline: August 22, 2026, 11:59 PM',
      },
      {
        type: 'new',
        newLineNo: 59,
        content: '+ ● Deadline: August 28, 2026, 11:59 PM (Extended)',
      },
      { type: 'context', oldLineNo: 60, newLineNo: 60, content: ' No resubmissions will be allowed — submit only when your build is final.' },
    ],
  },
]

interface GitDiffViewerProps {
  fileName?: string
  hunks?: ContradictionHunk[]
  selectedTruth?: 'kb_baseline' | 'incoming_revision'
  onTruthSelect?: (truth: 'kb_baseline' | 'incoming_revision') => void
  hunkResolutions?: Record<string, 'kb_baseline' | 'incoming_revision'>
  onHunkResolutionChange?: (hunkId: string, choice: 'kb_baseline' | 'incoming_revision') => void
}

export function GitDiffViewer({
  fileName = 'task 2_ hhg.pdf',
  hunks = TASK_2_CONTRADICTION_HUNKS,
  selectedTruth,
  onTruthSelect,
  hunkResolutions,
  onHunkResolutionChange,
}: GitDiffViewerProps) {
  const [viewMode, setViewMode] = useState<'unified' | 'split'>('unified')
  const [expandedHunks, setExpandedHunks] = useState<Record<string, boolean>>(() =>
    hunks.reduce((acc, h) => ({ ...acc, [h.id]: true }), {})
  )

  const toggleHunk = (id: string) => {
    setExpandedHunks((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const totalAdditions = hunks.reduce(
    (sum, h) => sum + h.lines.filter((l) => l.type === 'new').length,
    0
  )
  const totalDeletions = hunks.reduce(
    (sum, h) => sum + h.lines.filter((l) => l.type === 'old').length,
    0
  )

  return (
    <div className="git-diff-container">
      {/* Git Diff Header Bar */}
      <div className="git-diff-header">
        <div className="git-diff-file-info">
          <span className="git-diff-icon">⌥</span>
          <span className="git-diff-command">
            diff --git a/knowledge_base/{fileName} b/incoming/{fileName}
          </span>
          <span className="git-diff-hash">index e7c89f2..9d41b06 100644</span>
        </div>

        <div className="git-diff-controls">
          <div className="git-diff-stats">
            <span className="diff-stat-conflict">{hunks.length} contradictions</span>
            <span className="diff-stat-add">+{totalAdditions}</span>
            <span className="diff-stat-del">-{totalDeletions}</span>
          </div>

          <div className="git-diff-view-toggle">
            <button
              type="button"
              className={`toggle-btn ${viewMode === 'unified' ? 'active' : ''}`}
              onClick={() => setViewMode('unified')}
            >
              Unified
            </button>
            <button
              type="button"
              className={`toggle-btn ${viewMode === 'split' ? 'active' : ''}`}
              onClick={() => setViewMode('split')}
            >
              Split View
            </button>
          </div>
        </div>
      </div>

      {/* Legend & Truth Quick Toggle */}
      <div className="git-diff-legend-bar">
        <div className="git-diff-legend">
          <span className="legend-item legend-old">
            <span className="legend-swatch old-swatch">-</span>
            <strong>Knowledge Base (Truth Baseline v1.0)</strong>
          </span>
          <span className="legend-item legend-new">
            <span className="legend-swatch new-swatch">+</span>
            <strong>Incoming File (Candidate Revision v2.0)</strong>
          </span>
        </div>

        {onTruthSelect && (
          <div className="git-diff-quick-truth">
            <span className="quick-truth-label">Mark all as:</span>
            <button
              type="button"
              className={`truth-pill ${selectedTruth === 'kb_baseline' ? 'active-truth-kb' : ''}`}
              onClick={() => onTruthSelect('kb_baseline')}
            >
              KB Baseline Truth
            </button>
            <button
              type="button"
              className={`truth-pill ${selectedTruth === 'incoming_revision' ? 'active-truth-incoming' : ''}`}
              onClick={() => onTruthSelect('incoming_revision')}
            >
              Incoming Revision Truth
            </button>
          </div>
        )}
      </div>

      {/* Hunks List */}
      <div className="git-diff-hunks">
        {hunks.map((hunk) => {
          const isExpanded = expandedHunks[hunk.id] !== false
          const resolution = hunkResolutions?.[hunk.id] ?? selectedTruth

          return (
            <div key={hunk.id} className={`diff-hunk-card ${hunk.severity}`}>
              {/* Hunk Header with Conflict Callout */}
              <div className="diff-hunk-header">
                <div className="diff-hunk-title-row" onClick={() => toggleHunk(hunk.id)}>
                  <span className="diff-expand-arrow">{isExpanded ? '▼' : '▶'}</span>
                  <span className={`diff-hunk-badge badge-${hunk.severity}`}>
                    {hunk.severity.toUpperCase()}
                  </span>
                  <span className="diff-hunk-category">{hunk.category}</span>
                  <strong className="diff-hunk-title">{hunk.title}</strong>
                  <span className="diff-hunk-hunkcode">
                    @@ {hunk.oldRange} {hunk.newRange} @@
                  </span>
                </div>

                {onHunkResolutionChange && (
                  <div className="diff-hunk-actions">
                    <span className="hunk-action-label">Consider as truth:</span>
                    <button
                      type="button"
                      className={`hunk-res-btn ${resolution === 'kb_baseline' ? 'selected-kb' : ''}`}
                      onClick={() => onHunkResolutionChange(hunk.id, 'kb_baseline')}
                      title="Keep existing Knowledge Base specification as single source of truth"
                    >
                      KB (v1.0)
                    </button>
                    <button
                      type="button"
                      className={`hunk-res-btn ${resolution === 'incoming_revision' ? 'selected-new' : ''}`}
                      onClick={() => onHunkResolutionChange(hunk.id, 'incoming_revision')}
                      title="Update Knowledge Base with the newly uploaded specification"
                    >
                      New (v2.0)
                    </button>
                  </div>
                )}
              </div>

              {/* Conflict Risk Callout */}
              <div className="diff-hunk-risk">
                <span className="risk-icon">⚠️</span>
                <div className="risk-content">
                  <span className="risk-tag">Answer Inconsistency Risk:</span> {hunk.riskDescription}
                </div>
              </div>

              {/* Diff Content View */}
              {isExpanded && (
                <div className="diff-hunk-body">
                  {viewMode === 'unified' ? (
                    <div className="diff-table unified">
                      {hunk.lines.map((line, lIdx) => (
                        <div key={lIdx} className={`diff-line line-${line.type}`}>
                          <span className="line-num old-num">{line.oldLineNo ?? ''}</span>
                          <span className="line-num new-num">{line.newLineNo ?? ''}</span>
                          <span className="line-marker">
                            {line.type === 'old' ? '-' : line.type === 'new' ? '+' : ' '}
                          </span>
                          <span className="line-code">{line.content}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="diff-table split">
                      <div className="split-side split-left">
                        <div className="split-column-title">
                          Existing Knowledge Base (task 2_ hhg.pdf)
                        </div>
                        {hunk.lines
                          .filter((l) => l.type !== 'new')
                          .map((line, lIdx) => (
                            <div key={lIdx} className={`diff-line line-${line.type}`}>
                              <span className="line-num">{line.oldLineNo ?? ''}</span>
                              <span className="line-marker">
                                {line.type === 'old' ? '-' : ' '}
                              </span>
                              <span className="line-code">{line.content}</span>
                            </div>
                          ))}
                      </div>

                      <div className="split-side split-right">
                        <div className="split-column-title">
                          Newly Ingested Revision (Candidate Truth)
                        </div>
                        {hunk.lines
                          .filter((l) => l.type !== 'old')
                          .map((line, lIdx) => (
                            <div key={lIdx} className={`diff-line line-${line.type}`}>
                              <span className="line-num">{line.newLineNo ?? ''}</span>
                              <span className="line-marker">
                                {line.type === 'new' ? '+' : ' '}
                              </span>
                              <span className="line-code">{line.content}</span>
                            </div>
                          ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
