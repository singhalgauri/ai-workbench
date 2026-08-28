import { useMemo, useState } from 'react'
import type { ChangeEvent } from 'react'

type Document = {
  id: number
  name: string
  type: string
  size: string
  updated: string
  owner: string
}

const initialDocuments: Document[] = [
  {
    id: 1,
    name: 'Q4 Product Strategy.pdf',
    type: 'PDF',
    size: '2.4 MB',
    updated: 'Today, 9:42 AM',
    owner: 'AS',
  },
  {
    id: 2,
    name: 'Customer Research Synthesis.docx',
    type: 'DOCX',
    size: '846 KB',
    updated: 'Yesterday',
    owner: 'MC',
  },
  {
    id: 3,
    name: 'Engineering Roadmap 2025.xlsx',
    type: 'XLSX',
    size: '1.1 MB',
    updated: 'Aug 23, 2025',
    owner: 'JL',
  },
  {
    id: 4,
    name: 'Brand Guidelines.pdf',
    type: 'PDF',
    size: '5.8 MB',
    updated: 'Aug 18, 2025',
    owner: 'AS',
  },
  {
    id: 5,
    name: 'Launch Plan - Enterprise.md',
    type: 'MD',
    size: '24 KB',
    updated: 'Aug 15, 2025',
    owner: 'RK',
  },
]

function getFileType(fileName: string) {
  return fileName.split('.').pop()?.toUpperCase() ?? 'FILE'
}

export function Documents() {
  const [documents, setDocuments] = useState(initialDocuments)
  const [search, setSearch] = useState('')

  const filteredDocuments = useMemo(() => {
    const query = search.trim().toLowerCase()
    if (!query) return documents

    return documents.filter((document) =>
      document.name.toLowerCase().includes(query),
    )
  }, [documents, search])

  function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file) return

    setDocuments((currentDocuments) => [
      {
        id: Date.now(),
        name: file.name,
        type: getFileType(file.name),
        size: `${Math.max(1, Math.round(file.size / 1024))} KB`,
        updated: 'Just now',
        owner: 'AS',
      },
      ...currentDocuments,
    ])
    event.target.value = ''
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
        <label className="upload-button">
          <span aria-hidden="true">↑</span>
          Upload file
          <input type="file" onChange={handleUpload} />
        </label>
      </div>

      <section className="documents-card" aria-label="Document library">
        <div className="documents-toolbar">
          <div className="search-field">
            <span aria-hidden="true">⌕</span>
            <input
              aria-label="Search documents"
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search documents..."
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
                <span className="mini-avatar">{document.owner}</span>
                {document.owner === 'AS' ? 'Alex Smith' : 'Team member'}
              </span>
              <button className="document-menu" type="button" aria-label={`More options for ${document.name}`}>
                •••
              </button>
            </div>
          ))}
          {filteredDocuments.length === 0 && (
            <div className="empty-documents">No documents match your search.</div>
          )}
        </div>
      </section>
    </>
  )
}
