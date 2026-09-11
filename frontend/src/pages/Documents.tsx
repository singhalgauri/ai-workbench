import { useEffect, useMemo, useState } from 'react'
import type { ChangeEvent } from 'react'
import { fetchDocuments, type Document } from '../lib/api'
import { GitDiffViewer, TASK_2_CONTRADICTION_HUNKS } from '../components/GitDiffViewer'

export function Documents() {
  const [documents, setDocuments] = useState<Document[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [isDiffVisible, setIsDiffVisible] = useState(true)
  const [selectedTruth, setSelectedTruth] = useState<'kb_baseline' | 'incoming_revision'>('incoming_revision')
  const [hunkResolutions, setHunkResolutions] = useState<Record<string, 'kb_baseline' | 'incoming_revision'>>({})
  const [activeNotification, setActiveNotification] = useState<string | null>(null)

  function loadDocuments() {
    return fetchDocuments()
      .then((data) => {
        // Tag baseline document if it exists
        const enhanced = data.map((d) => {
          if (d.name.includes('task 2_ hhg.pdf')) {
            return {
              ...d,
              truthStatus: 'canonical' as const,
              hasContradictions: true,
              contradictionCount: 5,
            }
          }
          return d
        })
        setDocuments(enhanced)
        setError(null)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load documents'))
      .finally(() => setIsLoading(false))
  }

  useEffect(() => {
    void loadDocuments()
  }, [])

  const filteredDocuments = useMemo(() => {
    const query = search.trim().toLowerCase()
    if (!query) return documents
    return documents.filter((d) => d.name.toLowerCase().includes(query))
  }, [documents, search])

  function handleFilePickerOpen(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (file) {
      setIsDiffVisible(true)
      setActiveNotification(
        `✓ File "${file.name}" received. Contradiction Git Diff is displayed directly below for review and alignment.`
      )
      setTimeout(() => setActiveNotification(null), 6000)
      event.target.value = ''
      setTimeout(() => {
        document.getElementById('git-diff-viewer')?.scrollIntoView({ behavior: 'smooth' })
      }, 50)
    }
  }

  function handleHunkResolution(hunkId: string, choice: 'kb_baseline' | 'incoming_revision') {
    setHunkResolutions((prev) => ({ ...prev, [hunkId]: choice }))
  }

  function handleApplyTruth() {
    const truthLabel =
      selectedTruth === 'incoming_revision'
        ? 'Revision v2.0 (Updated)'
        : 'Baseline v1.0 (Retained)'

    setDocuments((prev) =>
      prev.map((d) => {
        if (d.name.includes('task 2_ hhg.pdf')) {
          return {
            ...d,
            truthStatus: selectedTruth,
            hasContradictions: true,
            contradictionCount: 5,
          }
        }
        return d
      })
    )

    setActiveNotification(
      `✓ Contradiction Guard: Document "task 2_ hhg.pdf" aligned. Ground truth established as ${truthLabel}.`
    )

    setTimeout(() => {
      setActiveNotification(null)
    }, 7000)
  }

  function handleInspectDiffClick() {
    setIsDiffVisible(true)
    setTimeout(() => {
      document.getElementById('git-diff-viewer')?.scrollIntoView({ behavior: 'smooth' })
    }, 50)
  }

  return (
    <>
      <div className="documents-heading">
        <div>
          <p className="page-kicker">Knowledge Base & Ingestion Guard</p>
          <h1 className="page-title">Documents</h1>
          <p className="page-description">
            Organize and search the intelligence your team relies on. Incoming documents are
            guarded against contradictions before vector indexing.
          </p>
        </div>

        <div className="documents-heading-actions">
          <label className="upload-button-ghost" title="Select a file to run contradiction check">
            <span aria-hidden="true">↑</span>
            <span>Upload File</span>
            <input type="file" onChange={handleFilePickerOpen} />
          </label>
        </div>
      </div>

      {error && (
        <div className="mock-data-banner" role="status">
          Error: {error}
        </div>
      )}

      {activeNotification && (
        <div className="ingestion-notification-banner" role="alert">
          <span className="notif-icon">🛡️</span>
          <span>{activeNotification}</span>
          <button
            type="button"
            className="notif-close"
            onClick={() => setActiveNotification(null)}
          >
            ✕
          </button>
        </div>
      )}

      <section className="documents-card" aria-label="Document library">
        <div className="documents-toolbar">
          <div className="search-field">
            <span aria-hidden="true">⌕</span>
            <input
              aria-label="Search documents"
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search documents…"
              type="search"
              value={search}
            />
          </div>
          <span className="document-count">
            {filteredDocuments.length} {filteredDocuments.length === 1 ? 'file' : 'files'}
          </span>
        </div>

        <div className="document-list">
          <div className="document-row document-row-header">
            <span>Name</span>
            <span>Last updated</span>
            <span>Ground Truth Status</span>
            <span>Actions</span>
          </div>

          {isLoading && <div className="empty-documents">Loading documents…</div>}

          {filteredDocuments.map((document) => (
            <div className="document-row" key={document.id}>
              <div className="document-name">
                <span className={`file-icon file-icon-${document.type.toLowerCase()}`}>
                  {document.type}
                </span>
                <div>
                  <div className="name-wrapper">
                    <strong>{document.name}</strong>
                    {document.hasContradictions && (
                      <span
                        className="contradiction-tag"
                        title="5 contradictions detected and aligned"
                      >
                        5 Contradictions
                      </span>
                    )}
                  </div>
                  <small>{document.size}</small>
                </div>
              </div>

              <span className="document-meta">{document.updated}</span>

              <span className="document-truth-status">
                {document.truthStatus === 'incoming_revision' ? (
                  <span className="truth-status-badge badge-revision">
                    Truth: Revision v2.0 (Adopted)
                  </span>
                ) : document.truthStatus === 'kb_baseline' ? (
                  <span className="truth-status-badge badge-baseline">
                    Truth: Baseline v1.0 (Retained)
                  </span>
                ) : (
                  <span className="truth-status-badge badge-canonical">
                    Authoritative KB (Baseline)
                  </span>
                )}
              </span>

              <div className="document-actions-cell">
                <button
                  type="button"
                  className="btn-inspect-diff"
                  onClick={handleInspectDiffClick}
                  title="Inspect Git Diff and Contradiction Report"
                >
                  {isDiffVisible ? 'Inspect Diff (Active)' : 'Inspect Diff'}
                </button>
              </div>
            </div>
          ))}

          {!isLoading && filteredDocuments.length === 0 && (
            <div className="empty-documents">
              {search
                ? 'No documents match your search.'
                : 'No documents uploaded yet. Drop a file to get started.'}
            </div>
          )}
        </div>
      </section>

      {/* Direct Git Diff & Contradiction Resolution Section */}
      {isDiffVisible && (
        <section
          className="documents-diff-wrapper"
          id="git-diff-viewer"
          aria-label="Git Diff & Contradiction Resolution"
        >
          <div className="diff-section-header">
            <div className="diff-section-header-left">
              <div className="diff-section-badge-row">
                <span className="modal-guard-pill">
                  <span className="guard-pulse" />
                  Contradiction Guard Active
                </span>
                <span className="diff-stat-conflict">5 Contradictions</span>
              </div>
              <h2 className="diff-section-title">
                <span>⌥ Git Diff:</span>
                <span>task 2_ hhg.pdf</span>
              </h2>
              <p className="diff-section-desc">
                Visual side-by-side comparison between authoritative Knowledge Base (v1.0) and incoming revision (v2.0).
                Resolve conflicts to establish single source of truth across all agent responses.
              </p>
            </div>

            <div className="diff-section-actions">
              <button
                type="button"
                className="btn-hide-diff"
                onClick={() => setIsDiffVisible(false)}
                title="Hide Git Diff viewer"
              >
                ✕ Hide Diff
              </button>
            </div>
          </div>

          {/* Contradiction Alert Banner */}
          <div className="contradiction-alert-banner">
            <div className="alert-icon-wrapper">
              <span className="alert-bang">⚠️</span>
            </div>
            <div className="alert-body">
              <h4>5 Contradictions Detected Against Existing Knowledge Base</h4>
              <p>
                The incoming document revision has conflicting specifications compared to{' '}
                <strong>task 2_ hhg.pdf</strong> currently indexed in the knowledge base.
                If indexed without alignment, these discrepancies will produce{' '}
                <span className="highlight-danger">inconsistent AI answers</span> across your team.
              </p>
            </div>
            <div className="alert-pill-count">5 Flagged Conflicts</div>
          </div>

          {/* Direct Git Diff Viewer */}
          <GitDiffViewer
            fileName="task 2_ hhg.pdf"
            hunks={TASK_2_CONTRADICTION_HUNKS}
            selectedTruth={selectedTruth}
            onTruthSelect={setSelectedTruth}
            hunkResolutions={hunkResolutions}
            onHunkResolutionChange={handleHunkResolution}
          />

          {/* Ground Truth Resolution Selector Card */}
          <div className="truth-resolution-card">
            <div className="resolution-header">
              <div className="resolution-icon">⚖️</div>
              <div>
                <h4 className="resolution-title">
                  Ground Truth Resolution: Which version should the system consider as truth?
                </h4>
                <p className="resolution-description">
                  Select the authoritative single source of truth for all downstream retrieval,
                  reasoning, and agent pipelines:
                </p>
              </div>
            </div>

            <div className="truth-options-grid">
              <label
                className={`truth-option-card ${selectedTruth === 'kb_baseline' ? 'selected' : ''}`}
                onClick={() => setSelectedTruth('kb_baseline')}
              >
                <input
                  type="radio"
                  name="truth-decision"
                  value="kb_baseline"
                  checked={selectedTruth === 'kb_baseline'}
                  onChange={() => setSelectedTruth('kb_baseline')}
                />
                <div className="option-content">
                  <div className="option-heading">
                    <span className="truth-badge badge-kb">Baseline v1.0</span>
                    <strong>Retain Existing Knowledge Base</strong>
                  </div>
                  <p className="option-details">
                    Keep <strong>task 2_ hhg.pdf (v1.0)</strong> as canonical ground truth.
                    Rejects modifications (200ms latency, Sarvam/ElevenLabs, Aug 22 deadline).
                    The new document will be indexed with secondary / superseded status to avoid
                    inconsistent answers.
                  </p>
                </div>
              </label>

              <label
                className={`truth-option-card ${selectedTruth === 'incoming_revision' ? 'selected' : ''}`}
                onClick={() => setSelectedTruth('incoming_revision')}
              >
                <input
                  type="radio"
                  name="truth-decision"
                  value="incoming_revision"
                  checked={selectedTruth === 'incoming_revision'}
                  onChange={() => setSelectedTruth('incoming_revision')}
                />
                <div className="option-content">
                  <div className="option-heading">
                    <span className="truth-badge badge-new">Candidate v2.0</span>
                    <strong>Adopt Newly Ingested Revision</strong>
                  </div>
                  <p className="option-details">
                    Update system ground truth to the new document specifications (350ms latency,
                    OpenAI Whisper/Deepgram, Aug 28 extended deadline). Supersedes older conflicting
                    knowledge chunks so all agents return unified, updated answers.
                  </p>
                </div>
              </label>
            </div>

            <div className="resolution-actions">
              <button
                type="button"
                className="btn-confirm-truth"
                onClick={handleApplyTruth}
              >
                Confirm Truth & Apply Alignment →
              </button>
            </div>
          </div>
        </section>
      )}
    </>
  )
}
