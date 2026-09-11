/**
 * api.ts — Central API client for the AI Workbench backend (port 3001)
 *
 * All fetch calls go through these typed helpers so the rest of the
 * frontend never hardcodes URLs or wrestles with Content-Type headers.
 */

export const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:3001'

// ── types ──────────────────────────────────────────────────────────────────────

export interface RunTaskResponse {
  task_id: string
  status: string
  message: string
}

export interface Task {
  id: string
  name: string
  description: string
  status: 'Running' | 'Queued' | 'Completed'
  progress: number
  started: string
  logs: string[]
}

export interface TaskResult {
  task_id: string
  status: string
  result: {
    artifact_path?: string
    validation_status?: string
    guardrails_passed?: boolean
    human_approved?: boolean
    error_message?: string
    response_text?: string
    doc_title?: string
    doc_format?: string
    doc_content?: string
    generated_code?: string
    step_models?: Record<string, string>
  } | null
  history: SSEEvent[]
}

export interface Artifact {
  id: number
  name: string
  format: string
  size: string
  created: string
  download_url: string
}

export interface Document {
  id: number
  name: string
  type: string
  size: string
  updated: string
  owner: string
  path: string
  truthStatus?: 'kb_baseline' | 'incoming_revision' | 'canonical'
  hasContradictions?: boolean
  contradictionCount?: number
}

export interface ContradictionItem {
  id: string
  title: string
  category: string
  severity: 'critical' | 'high' | 'medium'
  risk: string
  old_line: string
  new_line: string
}

export interface IngestionCheckResponse {
  status: string
  baseline_doc: string
  incoming_doc: string
  contradiction_count: number
  message: string
  contradictions: ContradictionItem[]
}

export interface SystemStatus {
  connection: string
  models: number
  tasks: number
  gpu_pct: number | null
  kb_docs: number
}

export interface SSEEvent {
  type: 'event' | 'approval_required' | 'done' | 'ping' | 'ai_response'
  node?: string
  status?: string
  timestamp?: number
  artifact?: string
  validation?: string
  guardrails?: boolean
  error?: string
  task?: string
  artifact_path?: string
  [key: string]: unknown
}

// ── helpers ────────────────────────────────────────────────────────────────────

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`${res.status}: ${text}`)
  }
  return res.json() as Promise<T>
}

// ── tasks ──────────────────────────────────────────────────────────────────────

export function runTask(task: string, filePath?: string): Promise<RunTaskResponse> {
  return request<RunTaskResponse>('/tasks/run', {
    method: 'POST',
    body: JSON.stringify({ task, file_path: filePath }),
  })
}

export function fetchTasks(): Promise<Task[]> {
  return request<Task[]>('/tasks')
}

export function fetchTask(taskId: string): Promise<Task> {
  return request<Task>(`/tasks/${taskId}`)
}

export function fetchTaskResult(taskId: string): Promise<TaskResult> {
  return request<TaskResult>(`/tasks/${taskId}/result`)
}

export function approveTask(taskId: string, decision: 'yes' | 'no'): Promise<{ task_id: string; decision: string }> {
  return request(`/tasks/${taskId}/approve`, {
    method: 'POST',
    body: JSON.stringify({ decision }),
  })
}

/** Returns a native EventSource for SSE streaming. Close it when done. */
export function streamTask(taskId: string): EventSource {
  return new EventSource(`${BASE_URL}/tasks/${taskId}/stream`)
}

// ── documents ──────────────────────────────────────────────────────────────────

export function fetchDocuments(): Promise<Document[]> {
  return request<Document[]>('/documents')
}

export async function uploadDocument(file: File): Promise<Document> {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(`${BASE_URL}/documents/upload`, { method: 'POST', body: form })
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`)
  return res.json() as Promise<Document>
}

export function checkDocumentContradictions(filename: string = 'task 2_ hhg.pdf'): Promise<IngestionCheckResponse> {
  return request<IngestionCheckResponse>('/documents/ingest/check-contradictions', {
    method: 'POST',
    body: JSON.stringify({ filename }),
  })
}

export function resolveDocumentIngestion(
  filename: string,
  truthDecision: 'kb_baseline' | 'incoming_revision',
  hunkResolutions?: Record<string, string>
): Promise<{ status: string; filename: string; truth_decision: string; message: string }> {
  return request('/documents/ingest/resolve', {
    method: 'POST',
    body: JSON.stringify({
      filename,
      truth_decision: truthDecision,
      hunk_resolutions: hunkResolutions,
    }),
  })
}

// ── artifacts ──────────────────────────────────────────────────────────────────

export function fetchArtifacts(): Promise<Artifact[]> {
  return request<Artifact[]>('/artifacts')
}

export function artifactDownloadUrl(name: string): string {
  return `${BASE_URL}/artifacts/${encodeURIComponent(name)}/download`
}

// ── system status ──────────────────────────────────────────────────────────────

export function fetchSystemStatus(): Promise<SystemStatus> {
  return request<SystemStatus>('/system/status')
}
