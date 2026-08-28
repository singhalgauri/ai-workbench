import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, KeyboardEvent } from 'react'
import { runTask, approveTask, fetchTaskResult, uploadDocument, artifactDownloadUrl } from '../lib/api'
import { useTaskStream } from '../hooks/useTaskStream'
import { useTaskStore } from '../store/taskStore'

// ── Types ──────────────────────────────────────────────────────────────────────

interface Artifact {
  path: string
  name: string
  format: string
}

interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  taskId?: string
  artifact?: Artifact | null
  isLoading?: boolean
  isApproval?: boolean
  approvalArtifact?: string
}

// ── Markdown renderer ──────────────────────────────────────────────────────────

function renderInline(text: string): React.ReactNode[] {
  const segments = text.split(/(\*\*.*?\*\*|`[^`]+`)/g)
  return segments.map((seg, i) => {
    if (seg.startsWith('**') && seg.endsWith('**'))
      return <strong key={i}>{seg.slice(2, -2)}</strong>
    if (seg.startsWith('`') && seg.endsWith('`'))
      return <code key={i} className="chat-inline-code">{seg.slice(1, -1)}</code>
    return seg
  })
}

function MarkdownBubble({ text }: { text: string }) {
  const [copied, setCopied] = useState<number | null>(null)

  const copy = (code: string, idx: number) => {
    navigator.clipboard.writeText(code).then(() => {
      setCopied(idx)
      setTimeout(() => setCopied(null), 1500)
    })
  }

  // Split on fenced code blocks
  const parts = text.split(/(```[\w]*\n[\s\S]*?```)/g)

  return (
    <>
      {parts.map((part, i) => {
        if (part.startsWith('```')) {
          const lines = part.split('\n')
          const lang = lines[0].replace('```', '').trim() || 'code'
          const code = lines.slice(1).join('\n').replace(/```$/, '')
          return (
            <div key={i} className="chat-code-block">
              <div className="chat-code-header">
                <span className="chat-code-lang">{lang}</span>
                <button className="chat-code-copy" onClick={() => copy(code, i)}>
                  {copied === i ? '✓ copied' : 'copy'}
                </button>
              </div>
              <pre className="chat-code-pre">{code}</pre>
            </div>
          )
        }

        const lines = part.split('\n')
        return (
          <div key={i}>
            {lines.map((line, j) => {
              if (!line.trim()) return null
              if (line.startsWith('### ')) return <h3 key={j}>{renderInline(line.slice(4))}</h3>
              if (line.startsWith('## ')) return <h3 key={j}>{renderInline(line.slice(3))}</h3>
              if (line.startsWith('# ')) return <h3 key={j}>{renderInline(line.slice(2))}</h3>
              if (line.match(/^[-*] /)) return <ul key={j}><li>{renderInline(line.slice(2))}</li></ul>
              if (line.match(/^\d+\. /)) return <ol key={j}><li>{renderInline(line.replace(/^\d+\. /, ''))}</li></ol>
              return <p key={j}>{renderInline(line)}</p>
            })}
          </div>
        )
      })}
    </>
  )
}

// ── Approval card ──────────────────────────────────────────────────────────────

function ApprovalCard({ taskId, artifactPath, onDecision }: {
  taskId: string
  artifactPath: string
  onDecision: () => void
}) {
  const [busy, setBusy] = useState(false)

  async function decide(d: 'yes' | 'no') {
    setBusy(true)
    try { await approveTask(taskId, d) } finally { setBusy(false); onDecision() }
  }

  const fileName = artifactPath.split(/[/\\]/).pop() ?? 'artifact'

  return (
    <div className="chat-approval-card">
      <div className="chat-approval-title">⊡ Approval required</div>
      <div className="chat-approval-desc">
        Review the generated document before finalizing.
      </div>
      <div className="chat-approval-path">{fileName}</div>
      <div className="chat-approval-actions">
        <button className="chat-approve-btn" disabled={busy} onClick={() => void decide('yes')}>
          Approve
        </button>
        <button className="chat-reject-btn" disabled={busy} onClick={() => void decide('no')}>
          Reject
        </button>
      </div>
    </div>
  )
}

// ── Artifact card ──────────────────────────────────────────────────────────────

function ArtifactCard({ artifact }: { artifact: Artifact }) {
  return (
    <a
      className="chat-artifact-card"
      href={artifactDownloadUrl(artifact.name)}
      download={artifact.name}
    >
      <div className="chat-artifact-icon">
        {artifact.format.toUpperCase().slice(0, 4)}
      </div>
      <div className="chat-artifact-info">
        <strong>{artifact.name}</strong>
        <small>Click to download</small>
      </div>
    </a>
  )
}

// ── Main Dashboard ─────────────────────────────────────────────────────────────

const WELCOME_MSG: ChatMessage = {
  id: 'welcome',
  role: 'system',
  content: 'Describe your task below. I can write code, analyze documents, or answer any question directly in this window.',
}

let msgCounter = 0
function uid() { return `msg-${++msgCounter}` }

export function Dashboard() {
  const setCurrentTaskId = useTaskStore((s) => s.setCurrentTaskId)

  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MSG])
  const [input, setInput] = useState('')
  const [uploadedFile, setUploadedFile] = useState<File | null>(null)
  const [uploadedPath, setUploadedPath] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null)
  const [activeAssistantId, setActiveAssistantId] = useState<string | null>(null)

  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // SSE hook — always subscribed, null when idle
  const { status, responseText, approvalPayload } = useTaskStream(activeTaskId)

  // Auto-scroll when messages change
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`
  }, [input])

  // ── React to SSE events ──────────────────────────────────────────────────────

  // 1. Chat response arrived inline
  useEffect(() => {
    if (!activeAssistantId || !responseText) return
    setMessages((prev) =>
      prev.map((m) =>
        m.id === activeAssistantId
          ? { ...m, content: responseText, isLoading: false }
          : m,
      ),
    )
  }, [responseText, activeAssistantId])

  // 2. Human approval required
  useEffect(() => {
    if (!activeAssistantId || !approvalPayload || !activeTaskId) return
    const tid = activeTaskId
    setMessages((prev) =>
      prev.map((m) =>
        m.id === activeAssistantId
          ? { ...m, isLoading: false, isApproval: true, taskId: tid, approvalArtifact: String(approvalPayload.artifact ?? '') }
          : m,
      ),
    )
  }, [approvalPayload, activeAssistantId, activeTaskId])

  // 3. Stream done → fetch final result
  useEffect(() => {
    if (status !== 'completed' && status !== 'failed') return
    if (!activeTaskId || !activeAssistantId) return

    const tid = activeTaskId
    const aid = activeAssistantId

    setActiveTaskId(null)
    setActiveAssistantId(null)
    setIsSubmitting(false)

    if (status === 'failed') {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === aid ? { ...m, content: 'Something went wrong. Check the execution timeline.', isLoading: false } : m,
        ),
      )
      return
    }

    // Already got content from responseText event? Only fetch result for artifact info
    fetchTaskResult(tid)
      .then((res) => {
        const r = res.result
        if (!r) return

        setMessages((prev) =>
          prev.map((m) => {
            if (m.id !== aid) return m

            // Build content if not already set by the ai_response SSE event
            let content = m.content
            if (!content || m.isLoading) {
              if (r.error_message) {
                content = `⚠ Error: ${r.error_message}`
              } else if (r.response_text) {
                content = r.response_text
              } else if (r.generated_code) {
                const ext = r.artifact_path?.split('.').pop() ?? 'python'
                content = `Here's the generated code:\n\`\`\`${ext}\n${r.generated_code}\n\`\`\``
              } else if (r.doc_title) {
                content = `Generated **${r.doc_title}** (${r.doc_format?.toUpperCase() ?? 'file'}).`
              } else if (r.artifact_path) {
                content = 'Task completed. Artifact ready for download.'
              } else {
                content = 'Task completed.'
              }
            }

            // Attach artifact card if applicable
            const artifact: Artifact | null = r.artifact_path
              ? {
                  path: r.artifact_path,
                  name: r.artifact_path.split(/[/\\]/).pop() ?? 'artifact',
                  format: r.doc_format ?? r.artifact_path.split('.').pop() ?? 'file',
                }
              : null

            return { ...m, content, artifact, isLoading: false, isApproval: false }
          }),
        )
      })
      .catch(() => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === aid ? { ...m, content: m.content || 'Task completed.', isLoading: false } : m,
          ),
        )
      })
  }, [status, activeTaskId, activeAssistantId])

  // ── File handling ────────────────────────────────────────────────────────────

  async function handleFileSelect(file: File | undefined) {
    if (!file) return
    setUploadedFile(file)
    try {
      const doc = await uploadDocument(file)
      setUploadedPath(doc.path)
    } catch {
      setUploadedPath(null)
    }
  }

  // ── Submit ───────────────────────────────────────────────────────────────────

  async function handleSubmit() {
    const task = input.trim()
    if (!task || isSubmitting) return

    setInput('')
    setIsSubmitting(true)

    const userMsgId = uid()
    const assistantMsgId = uid()

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: 'user', content: task },
      { id: assistantMsgId, role: 'assistant', content: '', isLoading: true },
    ])

    try {
      const { task_id } = await runTask(task, uploadedPath ?? undefined)
      setActiveTaskId(task_id)
      setActiveAssistantId(assistantMsgId)
      setCurrentTaskId(task_id)
      setUploadedFile(null)
      setUploadedPath(null)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to start task'
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId ? { ...m, content: `⚠ ${msg}`, isLoading: false } : m,
        ),
      )
      setIsSubmitting(false)
    }
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault()
      void handleSubmit()
    }
  }

  const canSend = input.trim().length > 0 && !isSubmitting

  return (
    <div className="chat-shell">
      {/* ── Messages ── */}
      <div className="chat-messages" role="log" aria-live="polite">
        {messages.map((msg) => (
          <div key={msg.id} className={`chat-msg ${msg.role}`}>
            {msg.role !== 'system' && (
              <div className="chat-avatar" aria-hidden="true">
                {msg.role === 'user' ? 'You' : 'AI'}
              </div>
            )}

            <div className="chat-bubble">
              {msg.isLoading ? (
                <div className="chat-typing" aria-label="AI is thinking">
                  <span className="chat-typing-dot" />
                  <span className="chat-typing-dot" />
                  <span className="chat-typing-dot" />
                </div>
              ) : msg.role === 'assistant' && msg.content ? (
                <MarkdownBubble text={msg.content} />
              ) : (
                msg.content
              )}

              {/* Approval card — only for doc workflows */}
              {msg.isApproval && msg.taskId && msg.approvalArtifact && (
                <ApprovalCard
                  taskId={msg.taskId}
                  artifactPath={msg.approvalArtifact}
                  onDecision={() =>
                    setMessages((prev) =>
                      prev.map((m) =>
                        m.id === msg.id ? { ...m, isApproval: false, content: 'Reviewing decision…', isLoading: true } : m,
                      ),
                    )
                  }
                />
              )}

              {/* Artifact download card */}
              {msg.artifact && <ArtifactCard artifact={msg.artifact} />}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* ── Input area ── */}
      <div className="chat-input-area">
        <div className="chat-input-row">
          <textarea
            ref={textareaRef}
            className="chat-textarea"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask anything, write code, analyze a document…"
            disabled={isSubmitting}
            rows={1}
            aria-label="Chat input"
          />

          {/* Attach file */}
          <button
            className="chat-attach-btn"
            type="button"
            title="Attach file"
            onClick={() => fileInputRef.current?.click()}
            disabled={isSubmitting}
            aria-label="Attach file"
          >
            ⌕
          </button>
          <input
            ref={fileInputRef}
            type="file"
            style={{ display: 'none' }}
            onChange={(e: ChangeEvent<HTMLInputElement>) => void handleFileSelect(e.target.files?.[0])}
          />

          {/* Send */}
          <button
            className="chat-send-btn"
            type="button"
            disabled={!canSend}
            onClick={() => void handleSubmit()}
            aria-label="Send message"
          >
            ↑
          </button>
        </div>

        <div className="chat-meta">
          <span>
            {uploadedFile && (
              <span className="chat-attached-file">
                ⌕ {uploadedFile.name}
                <button
                  style={{ background: 'none', border: 'none', color: 'inherit', cursor: 'pointer', padding: 0 }}
                  onClick={() => { setUploadedFile(null); setUploadedPath(null) }}
                  aria-label="Remove attached file"
                >
                  ×
                </button>
              </span>
            )}
          </span>
          <span>⌘ ↵ to send</span>
        </div>
      </div>
    </div>
  )
}
