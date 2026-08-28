import { useState } from 'react'

export function Assistant() {
  const [message, setMessage] = useState('')
  const [response, setResponse] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleRunTask() {
    const trimmedMessage = message.trim()

    if (!trimmedMessage || isLoading) {
      return
    }

    setIsLoading(true)
    setResponse('')
    setError(null)

    try {
      const result = await fetch('http://localhost:3001/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ message: trimmedMessage }),
      })

      if (!result.ok) {
        throw new Error(`Failed to send message (${result.status})`)
      }

      const data: { response: string } = await result.json()
      setResponse(data.response)
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Failed to send message',
      )
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <>
      <section className="workbench-intro">
        <div>
          <p className="eyebrow">Workspace</p>
          <h1>Assistant</h1>
          <p className="intro-copy">
            Your AI copilot for research, analysis, and execution.
          </p>
        </div>
      </section>

      <section className="prompt-composer">
        <textarea
          aria-label="Message"
          onChange={(event) => setMessage(event.target.value)}
          placeholder="Ask your assistant..."
          value={message}
        />
        <div className="composer-toolbar">
          <span className="composer-hint">⌘ ↵ to run</span>
          <button
            className="run-button"
            disabled={!message.trim() || isLoading}
            onClick={() => void handleRunTask()}
            type="button"
          >
            {isLoading ? 'Running...' : 'Run task'} <span aria-hidden="true">→</span>
          </button>
        </div>
      </section>

      {response && (
        <p aria-live="polite">
          {response}
        </p>
      )}
      {error && (
        <p aria-live="assertive" role="alert">
          {error}
        </p>
      )}
    </>
  )
}
