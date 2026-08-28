import { useEffect, useState } from 'react'
import { fetchArtifacts, artifactDownloadUrl, type Artifact } from '../lib/api'

export function Artifacts() {
  const [artifacts, setArtifacts] = useState<Artifact[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetchArtifacts()
      .then((data) => { setArtifacts(data); setError(null) })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load artifacts'))
      .finally(() => setIsLoading(false))
  }, [])

  return (
    <>
      <div className="documents-heading">
        <div>
          <p className="page-kicker">Outputs</p>
          <h1 className="page-title">Artifacts</h1>
          <p className="page-description">
            Create, review, and download the outputs of your workspace.
          </p>
        </div>
      </div>

      {isLoading && <p>Loading artifacts…</p>}
      {error && (
        <div className="mock-data-banner" role="alert">
          Backend unreachable — {error}
        </div>
      )}

      <section className="documents-card" aria-label="Artifact library">
        <div className="document-list">
          <div className="document-row document-row-header">
            <span>Name</span>
            <span>Format</span>
            <span>Size</span>
            <span>Created</span>
            <span aria-hidden="true" />
          </div>

          {artifacts.map((artifact) => (
            <div className="document-row" key={artifact.id}>
              <div className="document-name">
                <span className={`file-icon file-icon-${artifact.format.toLowerCase()}`}>
                  {artifact.format}
                </span>
                <div>
                  <strong>{artifact.name}</strong>
                </div>
              </div>
              <span className="document-meta">{artifact.format}</span>
              <span className="document-meta">{artifact.size}</span>
              <span className="document-meta">{artifact.created}</span>
              <a
                href={artifactDownloadUrl(artifact.name)}
                download={artifact.name}
                className="run-button"
                style={{ fontSize: '0.75rem', padding: '0.35rem 0.75rem', textDecoration: 'none' }}
              >
                ↓ Download
              </a>
            </div>
          ))}

          {!isLoading && artifacts.length === 0 && (
            <div className="empty-documents">No artifacts generated yet. Run a task to create one.</div>
          )}
        </div>
      </section>
    </>
  )
}
