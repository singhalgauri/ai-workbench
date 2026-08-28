import { useEffect, useMemo, useState } from 'react'
import type { ChangeEvent } from 'react'
import { fetchDocuments, uploadDocument, type Document } from '../lib/api'

function getFileType(fileName: string) {
  return fileName.split('.').pop()?.toUpperCase() ?? 'FILE'
}

export function Documents() {
  const [documents, setDocuments] = useState<Document[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [uploading, setUploading] = useState(false)

  function loadDocuments() {
    return fetchDocuments()
      .then((data) => { setDocuments(data); setError(null) })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load documents'))
      .finally(() => setIsLoading(false))
  }

  useEffect(() => { void loadDocuments() }, [])

  const filteredDocuments = useMemo(() => {
    const query = search.trim().toLowerCase()
    if (!query) return documents
    return documents.filter((d) => d.name.toLowerCase().includes(query))
  }, [documents, search])

  async function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const doc = await uploadDocument(file)
      // Optimistically prepend
      setDocuments((prev) => [
        {
          id: Date.now(),
          name: doc.name,
          type: getFileType(doc.name),
          size: doc.size,
          updated: 'Just now',
          owner: 'You',
          path: doc.path,
        },
        ...prev,
      ])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
    } finally {
      setUploading(false)
      event.target.value = ''
    }
  }

  return (
    <>
      <div className="documents-heading">
        <div>
          <p className="page-kicker">Knowledge</p>
          <h1 className="page-title">Documents</h1>
          <p className="page-description">
            Organize and search the intelligence your team relies on.
          </p>
        </div>
        <label className={`upload-button ${uploading ? 'disabled' : ''}`}>
          <span aria-hidden="true">↑</span>
          {uploading ? 'Uploading…' : 'Upload file'}
          <input type="file" onChange={(e) => void handleUpload(e)} disabled={uploading} />
        </label>
      </div>

      {error && (
        <div className="mock-data-banner" role="alert">
          {error}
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
            <span>Owner</span>
            <span aria-hidden="true" />
          </div>

          {isLoading && (
            <div className="empty-documents">Loading documents…</div>
          )}

          {filteredDocuments.map((document) => (
            <div className="document-row" key={document.id}>
              <div className="document-name">
                <span className={`file-icon file-icon-${document.type.toLowerCase()}`}>
                  {document.type}
                </span>
                <div>
                  <strong>{document.name}</strong>
                  <small>{document.size}</small>
                </div>
              </div>
              <span className="document-meta">{document.updated}</span>
              <span className="document-owner">
                <span className="mini-avatar">
                  {document.owner.slice(0, 2).toUpperCase()}
                </span>
                {document.owner}
              </span>
              <button
                className="document-menu"
                type="button"
                aria-label={`More options for ${document.name}`}
              >
                •••
              </button>
            </div>
          ))}

          {!isLoading && filteredDocuments.length === 0 && (
            <div className="empty-documents">
              {search ? 'No documents match your search.' : 'No documents uploaded yet. Drop a file to get started.'}
            </div>
          )}
        </div>
      </section>
    </>
  )
}
