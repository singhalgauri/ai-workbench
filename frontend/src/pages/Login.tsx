import { useNavigate } from 'react-router-dom'

export function Login() {
  const navigate = useNavigate()

  return (
    <main className="login-page">
      <div className="login-grid" aria-hidden="true" />
      <section className="login-panel">
        <div className="login-brand">
          <span className="brand-mark">S</span>
          <span>Enclave AI Workbench</span>
        </div>
        <div className="keyboard-art" aria-hidden="true">
          <span className="key key-wide">⌘</span>
          <span className="key">S</span>
          <span className="key key-accent">AI</span>
          <span className="key">↵</span>
        </div>
        <p className="login-eyebrow">SECURE COMPUTE / 01</p>
        <h1>Air-Gapped<br /><em>Intelligence.</em></h1>
        <p className="login-subtitle">Air-Gapped Intelligence Platform</p>
        <button className="login-button" onClick={() => navigate('/')} type="button">
          Login to workbench <span aria-hidden="true">→</span>
        </button>
        <p className="login-footnote"><span className="status-dot" /> Offline environment · No external connection</p>
      </section>
    </main>
  )
}
