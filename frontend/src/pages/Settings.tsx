import { useState } from 'react'
import { Link } from 'react-router-dom'

export function Settings() {
  const [workspaceName, setWorkspaceName] = useState('Remi AI Workbench')
  const [airGapMode, setAirGapMode] = useState(true)
  const [defaultModel, setDefaultModel] = useState('Gemini 1.5 Pro')
  const [temperature, setTemperature] = useState(0.2)
  const [maxTokens, setMaxTokens] = useState(4096)
  const [auditLogging, setAuditLogging] = useState(true)
  const [toast, setToast] = useState<string | null>(null)

  const showToast = (msg: string) => {
    setToast(msg)
    setTimeout(() => setToast(null), 3000)
  }

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault()
    showToast('Workspace settings saved successfully.')
  }

  return (
    <>
      {toast && (
        <div className="brain-toast" role="status">
          <span className="toast-icon">✓</span>
          <span>{toast}</span>
        </div>
      )}

      <p className="page-kicker">Configure</p>
      <h1 className="page-title">Settings</h1>
      <p className="page-description">
        Manage workspace preferences, inference configurations, and air-gapped security boundaries.
      </p>

      {/* Relocation Announcement Card */}
      <div className="relocation-banner" role="region" aria-label="Feature relocation announcement">
        <div className="relocation-content">
          <span className="relocation-icon" aria-hidden="true">◎</span>
          <div>
            <h3>Skills &amp; Memory relocated to Brain</h3>
            <p>
              Autonomous Agents, the modular Skills Library, and Neural Memory context have been moved to the new <strong>Brain</strong> studio for unified cognitive management.
            </p>
          </div>
        </div>
        <Link to="/brain" className="forge-cta-button" style={{ textDecoration: 'none' }}>
          <span>Open Brain Studio →</span>
        </Link>
      </div>

      <form onSubmit={handleSave} className="settings-grid">
        {/* General Workspace Card */}
        <section className="settings-card">
          <div className="settings-card-header">
            <h3>General Preferences</h3>
            <p>Core workspace identity and security posture</p>
          </div>

          <div className="form-group">
            <label htmlFor="settings-ws-name">Workspace Name</label>
            <input
              id="settings-ws-name"
              type="text"
              value={workspaceName}
              onChange={(e) => setWorkspaceName(e.target.value)}
              className="brain-search-input"
            />
          </div>

          <div className="settings-toggle-row">
            <div>
              <strong>Enforce Air-Gap Isolation</strong>
              <p className="item-description">
                Disallow external network telemetry; restrict execution strictly to local sandboxes.
              </p>
            </div>
            <button
              type="button"
              className="toggle-button"
              onClick={() => setAirGapMode(!airGapMode)}
            >
              {airGapMode ? 'ENABLED' : 'DISABLED'}
            </button>
          </div>

          <div className="settings-toggle-row">
            <div>
              <strong>Audit Logging</strong>
              <p className="item-description">
                Record all agent task runs and sandbox syscalls into local audit ledger.
              </p>
            </div>
            <button
              type="button"
              className="toggle-button"
              onClick={() => setAuditLogging(!auditLogging)}
            >
              {auditLogging ? 'ENABLED' : 'DISABLED'}
            </button>
          </div>
        </section>

        {/* Model & Inference Card */}
        <section className="settings-card">
          <div className="settings-card-header">
            <h3>Inference Defaults</h3>
            <p>Default parameters for prompt executions</p>
          </div>

          <div className="form-group">
            <label htmlFor="settings-model-select">Default Primary LLM</label>
            <select
              id="settings-model-select"
              value={defaultModel}
              onChange={(e) => setDefaultModel(e.target.value)}
              className="brain-select"
              style={{ width: '100%' }}
            >
              <option value="Gemini 1.5 Pro">Gemini 1.5 Pro</option>
              <option value="Gemini 1.5 Flash">Gemini 1.5 Flash</option>
              <option value="Claude 3.5 Sonnet">Claude 3.5 Sonnet</option>
              <option value="Llama 3.1 70B (Local)">Llama 3.1 70B (Local)</option>
              <option value="DeepSeek Coder V2 (Local)">DeepSeek Coder V2 (Local)</option>
            </select>
          </div>

          <div className="form-group">
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <label htmlFor="settings-temp-slider">Temperature</label>
              <span className="item-meta">{temperature}</span>
            </div>
            <input
              id="settings-temp-slider"
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={temperature}
              onChange={(e) => setTemperature(parseFloat(e.target.value))}
              style={{ width: '100%', accentColor: 'var(--text-primary)' }}
            />
          </div>

          <div className="form-group">
            <label htmlFor="settings-max-tokens">Max Response Tokens</label>
            <input
              id="settings-max-tokens"
              type="number"
              min="512"
              max="32768"
              step="512"
              value={maxTokens}
              onChange={(e) => setMaxTokens(parseInt(e.target.value, 10))}
              className="brain-search-input"
            />
          </div>

          <div style={{ marginTop: '1.5rem', display: 'flex', justifyContent: 'flex-end' }}>
            <button type="submit" className="forge-cta-button">
              <span>Save Workspace Settings</span>
            </button>
          </div>
        </section>
      </form>
    </>
  )
}