import React, { useState, useRef, useEffect, useCallback } from 'react'

// ─────────────────────────────────────────────────────────────────────────────
// TYPES
// ─────────────────────────────────────────────────────────────────────────────

type FitLevel = 'excellent' | 'good' | 'possible' | 'not-recommended'
type ModelType = 'LLM' | 'Vision' | 'Coding' | 'Embedding' | 'Multilingual'
type ModelStatus = 'not-downloaded' | 'downloading' | 'downloaded' | 'serving' | 'running' | 'stopped'
type ProfileKey = 'quality' | 'balanced' | 'speed'
type DiagStatus = 'passed' | 'warning' | 'failed' | 'pending'
type DepStatus = 'installed' | 'available' | 'not-found'
type ServerStatus = 'online' | 'connected' | 'offline'
type PortStatus = 'active' | 'inactive'

interface Profile {
  key: ProfileKey
  label: string
  quant: string
  vramGB: number
  contextK: number
  fit: FitLevel
  description: string
  recommended?: boolean
}

interface Model {
  id: string
  name: string
  family: string
  params: string
  type: ModelType
  modality: string
  quant: string
  sizeLabel: string
  sizeGB: number
  vramGB: number
  contextK: number
  runtime: string
  fit: FitLevel
  architecture: string
  license: string
  description: string
  profiles: Profile[]
}

interface ModelState {
  status: ModelStatus
  progress: number
  downloadedGB: number
  speed: number
  eta: string
}

interface ServeConfig {
  runtime: string
  quant: string
  contextLength: number
  gpuLayers: string
  host: string
  port: number
  workers: number
}

interface RunningModel {
  id: string
  name: string
  runtime: string
  gpu: string
  vramGB: number
  contextK: number
  port: number
  tokensPerSec: number
  uptime: string
}

interface Dependency {
  id: string
  label: string
  version: string
  status: DepStatus
  description: string
}

interface DiagnosticCheck {
  id: string
  label: string
  status: DiagStatus
  detail: string
}

interface Server {
  id: string
  label: string
  status: ServerStatus
  gpu: string
  vramGB: number
  runningModels: number
  host: string
  type: 'local' | 'remote'
}

interface PortEntry {
  modelId: string
  modelName: string
  port: number
  status: PortStatus
  endpoint: string
}

interface ScheduleEntry {
  id: string
  time: string
  action: string
  modelName: string
  enabled: boolean
}

// ─────────────────────────────────────────────────────────────────────────────
// MOCK DATA
// ─────────────────────────────────────────────────────────────────────────────

const HARDWARE = {
  cpu: 'Intel Core i9-14900K',
  cpuCores: '24C / 32T',
  ram: '32 GB DDR5',
  gpu: 'NVIDIA RTX 4070 Ti',
  vramGB: 12,
  availableVramGB: 9.6,
  gpuUtilization: 38,
  gpuDriver: 'CUDA 12.4 · Driver 551.61',
  architecture: 'Ada Lovelace',
}

const MODELS: Model[] = [
  {
    id: 'qwen25-7b',
    name: 'Qwen 2.5-7B-Instruct',
    family: 'Qwen2.5',
    params: '7B',
    type: 'LLM',
    modality: 'Text',
    quant: 'Q4_K_M',
    sizeLabel: '4.7 GB',
    sizeGB: 4.7,
    vramGB: 5.8,
    contextK: 32,
    runtime: 'llama.cpp',
    fit: 'excellent',
    architecture: 'Qwen2',
    license: 'Apache 2.0',
    description: 'Strong all-around instruction model. Excellent coding, math, and reasoning at 7B scale. Ideal for everyday assistant tasks.',
    profiles: [
      { key: 'quality', label: 'Quality', quant: 'Q6_K', vramGB: 7.2, contextK: 32, fit: 'good', description: 'Higher memory, better quality' },
      { key: 'balanced', label: 'Balanced', quant: 'Q4_K_M', vramGB: 5.8, contextK: 32, fit: 'excellent', description: 'Recommended', recommended: true },
      { key: 'speed', label: 'Speed', quant: 'Q2_K', vramGB: 3.4, contextK: 32, fit: 'excellent', description: 'Lower memory, faster' },
    ],
  },
  {
    id: 'llama31-8b',
    name: 'Llama 3.1-8B-Instruct',
    family: 'Llama 3.1',
    params: '8B',
    type: 'LLM',
    modality: 'Text',
    quant: 'Q4_K_M',
    sizeLabel: '5.2 GB',
    sizeGB: 5.2,
    vramGB: 6.4,
    contextK: 128,
    runtime: 'llama.cpp',
    fit: 'excellent',
    architecture: 'LLaMA',
    license: 'Llama 3.1',
    description: "Meta's flagship small model. Exceptional multilingual support, tool-use, and long-context reasoning up to 128K tokens.",
    profiles: [
      { key: 'quality', label: 'Quality', quant: 'Q6_K', vramGB: 8.1, contextK: 128, fit: 'good', description: 'Higher memory, better quality' },
      { key: 'balanced', label: 'Balanced', quant: 'Q4_K_M', vramGB: 6.4, contextK: 128, fit: 'excellent', description: 'Recommended', recommended: true },
      { key: 'speed', label: 'Speed', quant: 'Q2_K', vramGB: 3.9, contextK: 128, fit: 'excellent', description: 'Fastest inference' },
    ],
  },
  {
    id: 'phi35-mini',
    name: 'Phi-3.5-mini-instruct',
    family: 'Phi',
    params: '3.8B',
    type: 'LLM',
    modality: 'Text',
    quant: 'Q4_K_M',
    sizeLabel: '2.4 GB',
    sizeGB: 2.4,
    vramGB: 3.2,
    contextK: 128,
    runtime: 'llama.cpp',
    fit: 'excellent',
    architecture: 'Phi-3',
    license: 'MIT',
    description: "Microsoft's compact powerhouse. Punches far above its weight class for reasoning tasks. Best-in-class at sub-4B scale.",
    profiles: [
      { key: 'quality', label: 'Quality', quant: 'Q6_K', vramGB: 3.9, contextK: 128, fit: 'excellent', description: 'Slightly more memory' },
      { key: 'balanced', label: 'Balanced', quant: 'Q4_K_M', vramGB: 3.2, contextK: 128, fit: 'excellent', description: 'Recommended', recommended: true },
      { key: 'speed', label: 'Speed', quant: 'Q2_K', vramGB: 2.1, contextK: 128, fit: 'excellent', description: 'Minimum footprint' },
    ],
  },
  {
    id: 'llava-next-7b',
    name: 'LLaVA-NeXT-7B',
    family: 'LLaVA',
    params: '7B',
    type: 'Vision',
    modality: 'Vision + Text',
    quant: 'Q4_K_M',
    sizeLabel: '5.4 GB',
    sizeGB: 5.4,
    vramGB: 6.8,
    contextK: 8,
    runtime: 'llama.cpp',
    fit: 'good',
    architecture: 'LLaVA',
    license: 'Apache 2.0',
    description: 'Vision-language model supporting image understanding, captioning, and visual Q&A. Supports high-res image tiles.',
    profiles: [
      { key: 'quality', label: 'Quality', quant: 'Q5_K_M', vramGB: 8.0, contextK: 8, fit: 'good', description: 'Better visual grounding' },
      { key: 'balanced', label: 'Balanced', quant: 'Q4_K_M', vramGB: 6.8, contextK: 8, fit: 'good', description: 'Recommended', recommended: true },
      { key: 'speed', label: 'Speed', quant: 'Q3_K_M', vramGB: 5.2, contextK: 8, fit: 'excellent', description: 'Faster for batch images' },
    ],
  },
  {
    id: 'deepseek-coder-7b',
    name: 'DeepSeek-Coder-V2-Lite',
    family: 'DeepSeek',
    params: '7B',
    type: 'Coding',
    modality: 'Text',
    quant: 'Q4_K_M',
    sizeLabel: '4.6 GB',
    sizeGB: 4.6,
    vramGB: 5.6,
    contextK: 64,
    runtime: 'llama.cpp',
    fit: 'excellent',
    architecture: 'DeepSeek-V2',
    license: 'DeepSeek',
    description: 'State-of-the-art code generation and completion. Supports 338 programming languages. Excellent for FIM and repo-level tasks.',
    profiles: [
      { key: 'quality', label: 'Quality', quant: 'Q6_K', vramGB: 6.9, contextK: 64, fit: 'excellent', description: 'Best code accuracy' },
      { key: 'balanced', label: 'Balanced', quant: 'Q4_K_M', vramGB: 5.6, contextK: 64, fit: 'excellent', description: 'Recommended', recommended: true },
      { key: 'speed', label: 'Speed', quant: 'Q2_K', vramGB: 3.3, contextK: 64, fit: 'excellent', description: 'Fastest completions' },
    ],
  },
  {
    id: 'nomic-embed',
    name: 'Nomic Embed Text v1.5',
    family: 'Nomic',
    params: '137M',
    type: 'Embedding',
    modality: 'Text',
    quant: 'F16',
    sizeLabel: '0.3 GB',
    sizeGB: 0.3,
    vramGB: 0.6,
    contextK: 8,
    runtime: 'llama.cpp',
    fit: 'excellent',
    architecture: 'BERT',
    license: 'Apache 2.0',
    description: 'High-performance text embedding model with Matryoshka representation. Ideal for RAG, semantic search, and clustering.',
    profiles: [
      { key: 'balanced', label: 'Standard', quant: 'F16', vramGB: 0.6, contextK: 8, fit: 'excellent', description: 'Recommended', recommended: true },
      { key: 'speed', label: 'Quantized', quant: 'Q8_0', vramGB: 0.3, contextK: 8, fit: 'excellent', description: 'Slightly lower quality' },
      { key: 'quality', label: 'Precision', quant: 'F32', vramGB: 1.1, contextK: 8, fit: 'excellent', description: 'Full precision' },
    ],
  },
  {
    id: 'qwen25-32b',
    name: 'Qwen 2.5-32B-Instruct',
    family: 'Qwen2.5',
    params: '32B',
    type: 'LLM',
    modality: 'Text',
    quant: 'Q4_K_M',
    sizeLabel: '19.8 GB',
    sizeGB: 19.8,
    vramGB: 22.4,
    contextK: 128,
    runtime: 'llama.cpp',
    fit: 'not-recommended',
    architecture: 'Qwen2',
    license: 'Apache 2.0',
    description: 'Near-frontier performance at 32B. Extremely strong coding and long-context reasoning. Requires GPU offload + host RAM.',
    profiles: [
      { key: 'quality', label: 'Quality', quant: 'Q6_K', vramGB: 28.0, contextK: 128, fit: 'not-recommended', description: 'Exceeds VRAM' },
      { key: 'balanced', label: 'Balanced', quant: 'Q4_K_M', vramGB: 22.4, contextK: 128, fit: 'not-recommended', description: 'Requires offload', recommended: true },
      { key: 'speed', label: 'Speed', quant: 'Q2_K', vramGB: 13.2, contextK: 128, fit: 'possible', description: 'Marginal with offload' },
    ],
  },
  {
    id: 'aya-23-8b',
    name: 'Aya-23-8B',
    family: 'Aya',
    params: '8B',
    type: 'Multilingual',
    modality: 'Text',
    quant: 'Q4_K_M',
    sizeLabel: '5.0 GB',
    sizeGB: 5.0,
    vramGB: 6.2,
    contextK: 8,
    runtime: 'llama.cpp',
    fit: 'good',
    architecture: 'Command-R',
    license: 'CC-BY-NC',
    description: "Cohere's multilingual model supporting 23 languages. Strong cross-lingual reasoning and translation capabilities.",
    profiles: [
      { key: 'quality', label: 'Quality', quant: 'Q6_K', vramGB: 7.8, contextK: 8, fit: 'good', description: 'Better multilingual coverage' },
      { key: 'balanced', label: 'Balanced', quant: 'Q4_K_M', vramGB: 6.2, contextK: 8, fit: 'good', description: 'Recommended', recommended: true },
      { key: 'speed', label: 'Speed', quant: 'Q2_K', vramGB: 3.8, contextK: 8, fit: 'excellent', description: 'Minimal footprint' },
    ],
  },
]

const INITIAL_MODEL_STATES: Record<string, ModelState> = (() => {
  const s: Record<string, ModelState> = {}
  MODELS.forEach((m) => {
    let status: ModelStatus = 'not-downloaded'
    if (m.id === 'qwen25-7b') status = 'running'
    if (m.id === 'phi35-mini') status = 'downloaded'
    if (m.id === 'nomic-embed') status = 'downloaded'
    s[m.id] = { status, progress: 0, downloadedGB: 0, speed: 0, eta: '' }
  })
  return s
})()

const INITIAL_SERVE_CONFIGS: Record<string, ServeConfig> = (() => {
  const c: Record<string, ServeConfig> = {}
  MODELS.forEach((m, i) => {
    c[m.id] = {
      runtime: m.runtime,
      quant: m.quant,
      contextLength: m.contextK * 1024,
      gpuLayers: 'Auto',
      host: '127.0.0.1',
      port: 8001 + i,
      workers: 1,
    }
  })
  return c
})()

const INITIAL_RUNNING: RunningModel[] = [
  {
    id: 'qwen25-7b',
    name: 'Qwen 2.5-7B-Instruct',
    runtime: 'llama.cpp',
    gpu: 'NVIDIA RTX 4070 Ti',
    vramGB: 5.8,
    contextK: 32,
    port: 8001,
    tokensPerSec: 42,
    uptime: '1h 12m',
  },
]

const DEPENDENCIES: Dependency[] = [
  { id: 'llama-cpp', label: 'llama.cpp', version: 'b3612', status: 'installed', description: 'Primary CPU/GPU inference backend' },
  { id: 'ollama', label: 'Ollama', version: '0.3.12', status: 'installed', description: 'Simplified local model runner' },
  { id: 'vllm', label: 'vLLM', version: '0.6.3', status: 'available', description: 'High-throughput GPU inference server' },
  { id: 'cuda', label: 'CUDA Toolkit', version: '12.4', status: 'installed', description: 'GPU acceleration layer' },
  { id: 'python', label: 'Python', version: '3.11.9', status: 'installed', description: 'Required for vLLM and tooling' },
  { id: 'cmake', label: 'CMake', version: '3.28.1', status: 'installed', description: 'Build system for llama.cpp' },
  { id: 'gcc', label: 'GCC / Clang', version: '13.2', status: 'available', description: 'C++ compiler for native builds' },
]

const DIAGNOSTICS_INITIAL: DiagnosticCheck[] = [
  { id: 'gpu', label: 'GPU Availability', status: 'pending', detail: 'Checking NVIDIA RTX 4070 Ti' },
  { id: 'vram', label: 'VRAM Availability', status: 'pending', detail: 'Available VRAM ≥ 4 GB' },
  { id: 'runtime', label: 'Runtime Availability', status: 'pending', detail: 'llama.cpp b3612 installed' },
  { id: 'compat', label: 'Model Compatibility', status: 'pending', detail: 'GGUF format support' },
  { id: 'ctx', label: 'Context Compatibility', status: 'pending', detail: 'Requested context fits in VRAM' },
  { id: 'port', label: 'Port Availability', status: 'pending', detail: 'Port 8001 is free' },
  { id: 'config', label: 'Serving Configuration', status: 'pending', detail: 'Config file is valid' },
  { id: 'driver', label: 'Driver Version', status: 'pending', detail: 'CUDA driver ≥ 12.0' },
]

const DIAGNOSTICS_DONE: DiagnosticCheck[] = [
  { id: 'gpu', label: 'GPU Availability', status: 'passed', detail: 'NVIDIA RTX 4070 Ti detected' },
  { id: 'vram', label: 'VRAM Availability', status: 'passed', detail: '9.6 GB available' },
  { id: 'runtime', label: 'Runtime Availability', status: 'passed', detail: 'llama.cpp b3612 found' },
  { id: 'compat', label: 'Model Compatibility', status: 'passed', detail: 'GGUF v3 supported' },
  { id: 'ctx', label: 'Context Compatibility', status: 'warning', detail: '128K context may require offload' },
  { id: 'port', label: 'Port Availability', status: 'passed', detail: 'Port 8001 is free' },
  { id: 'config', label: 'Serving Configuration', status: 'passed', detail: 'All config fields valid' },
  { id: 'driver', label: 'Driver Version', status: 'passed', detail: 'Driver 551.61, CUDA 12.4' },
]

const SERVERS: Server[] = [
  { id: 'local', label: 'Local Server', status: 'online', gpu: 'NVIDIA RTX 4070 Ti', vramGB: 12, runningModels: 1, host: 'localhost', type: 'local' },
  { id: 'remote-1', label: 'Remote Node Alpha', status: 'connected', gpu: 'NVIDIA A100 80GB', vramGB: 80, runningModels: 4, host: '192.168.1.42', type: 'remote' },
]

const INITIAL_PORTS: PortEntry[] = [
  { modelId: 'qwen25-7b', modelName: 'Qwen 2.5-7B', port: 8001, status: 'active', endpoint: 'localhost:8001' },
  { modelId: 'llava-next-7b', modelName: 'LLaVA-NeXT-7B', port: 8002, status: 'inactive', endpoint: 'localhost:8002' },
  { modelId: 'nomic-embed', modelName: 'Nomic Embed', port: 8003, status: 'inactive', endpoint: 'localhost:8003' },
]

const INITIAL_SCHEDULES: ScheduleEntry[] = [
  { id: 's1', time: '08:00', action: 'Start', modelName: 'Qwen 2.5-7B', enabled: true },
  { id: 's2', time: '12:00', action: 'Start', modelName: 'LLaVA-NeXT-7B', enabled: true },
  { id: 's3', time: '18:00', action: 'Stop', modelName: 'LLaVA-NeXT-7B', enabled: true },
  { id: 's4', time: '23:00', action: 'Stop', modelName: 'All Idle Models', enabled: false },
]

// ─────────────────────────────────────────────────────────────────────────────
// HELPERS
// ─────────────────────────────────────────────────────────────────────────────

function fitLabel(fit: FitLevel): string {
  return { excellent: 'Excellent Fit', good: 'Good Fit', possible: 'Possible', 'not-recommended': 'Not Recommended' }[fit]
}

function fitClass(fit: FitLevel): string {
  return { excellent: 'ck-fit--excellent', good: 'ck-fit--good', possible: 'ck-fit--possible', 'not-recommended': 'ck-fit--bad' }[fit]
}

function statusLabel(status: ModelStatus): string {
  const m: Record<ModelStatus, string> = {
    'not-downloaded': 'Not Downloaded',
    downloading: 'Downloading',
    downloaded: 'Downloaded',
    serving: 'Starting…',
    running: 'Running',
    stopped: 'Stopped',
  }
  return m[status]
}

function applySort(models: Model[], sortBy: string): Model[] {
  const fitOrder: FitLevel[] = ['excellent', 'good', 'possible', 'not-recommended']
  const copy = [...models]
  if (sortBy === 'name') return copy.sort((a, b) => a.name.localeCompare(b.name))
  if (sortBy === 'size') return copy.sort((a, b) => a.sizeGB - b.sizeGB)
  if (sortBy === 'vram') return copy.sort((a, b) => a.vramGB - b.vramGB)
  if (sortBy === 'params') return copy.sort((a, b) => parseFloat(a.params) - parseFloat(b.params))
  // recommended
  return copy.sort((a, b) => fitOrder.indexOf(a.fit) - fitOrder.indexOf(b.fit))
}

// ─────────────────────────────────────────────────────────────────────────────
// SUB-COMPONENTS
// ─────────────────────────────────────────────────────────────────────────────

function VramBar({ used, total, className }: { used: number; total: number; className?: string }) {
  const pct = Math.min(100, Math.round((used / total) * 100))
  const level = pct < 70 ? 'good' : pct < 90 ? 'warn' : 'bad'
  return (
    <div className={`ck-vbar-wrap ${className ?? ''}`}>
      <div className={`ck-vbar-fill ck-vbar-fill--${level}`} style={{ width: `${pct}%` }} />
    </div>
  )
}

function FitBadge({ fit }: { fit: FitLevel }) {
  return <span className={`ck-badge ${fitClass(fit)}`}>{fitLabel(fit)}</span>
}

function StatusPip({ status }: { status: ModelStatus }) {
  const cls = {
    'not-downloaded': 'ck-pip--off',
    downloading: 'ck-pip--busy',
    downloaded: 'ck-pip--ready',
    serving: 'ck-pip--busy',
    running: 'ck-pip--run',
    stopped: 'ck-pip--off',
  }[status]
  return <span className={`ck-pip ${cls}`} />
}

// ─────────────────────────────────────────────────────────────────────────────
// OVERVIEW TAB
// ─────────────────────────────────────────────────────────────────────────────

function OverviewTab({ modelStates }: { modelStates: Record<string, ModelState> }) {
  const downloadedCount = MODELS.filter((m) => {
    const s = modelStates[m.id]?.status
    return s === 'downloaded' || s === 'running' || s === 'serving'
  }).length

  const whatFits: Array<{ fit: FitLevel; models: Model[] }> = [
    { fit: 'excellent', models: MODELS.filter((m) => m.fit === 'excellent') },
    { fit: 'good', models: MODELS.filter((m) => m.fit === 'good') },
    { fit: 'possible', models: MODELS.filter((m) => m.fit === 'possible') },
    { fit: 'not-recommended', models: MODELS.filter((m) => m.fit === 'not-recommended') },
  ]

  return (
    <div className="ck-overview">
      {/* System panel */}
      <div className="ck-section-title">SYSTEM</div>
      <div className="ck-hw-grid">
        {[
          { key: 'CPU', val: HARDWARE.cpu, sub: HARDWARE.cpuCores },
          { key: 'RAM', val: HARDWARE.ram },
          { key: 'GPU', val: HARDWARE.gpu },
          { key: 'VRAM', val: `${HARDWARE.vramGB} GB` },
          { key: 'Available VRAM', val: `${HARDWARE.availableVramGB} GB`, accent: true },
          { key: 'GPU Utilization', val: `${HARDWARE.gpuUtilization}%` },
          { key: 'Driver', val: HARDWARE.gpuDriver, mono: true },
          { key: 'Architecture', val: HARDWARE.architecture },
          { key: 'Models Cached', val: `${downloadedCount} / ${MODELS.length}` },
        ].map(({ key, val, sub, accent, mono }) => (
          <div className="ck-hw-spec" key={key}>
            <span className="ck-hw-key">{key}</span>
            <span className={`ck-hw-val${accent ? ' ck-hw-val--accent' : ''}${mono ? ' ck-mono' : ''}`}>{val}</span>
            {sub && <span className="ck-hw-sub ck-mono">{sub}</span>}
          </div>
        ))}
      </div>

      {/* VRAM usage overview */}
      <div className="ck-vram-overview">
        <span className="ck-hw-key">VRAM USAGE</span>
        <div className="ck-vram-overview-bar-wrap">
          <VramBar used={HARDWARE.vramGB - HARDWARE.availableVramGB} total={HARDWARE.vramGB} />
          <span className="ck-mono ck-muted-sm">{(HARDWARE.vramGB - HARDWARE.availableVramGB).toFixed(1)} / {HARDWARE.vramGB} GB</span>
        </div>
      </div>

      {/* What Fits */}
      <div className="ck-whatfits-header">
        <div className="ck-section-title">WHAT FITS?</div>
        <span className="ck-muted-sm ck-mono">Based on {HARDWARE.availableVramGB} GB available VRAM</span>
      </div>

      <div className="ck-whatfits-groups">
        {whatFits.map(({ fit, models }) => (
          models.length > 0 && (
            <div key={fit} className="ck-whatfits-group">
              <div className={`ck-whatfits-group-label ${fitClass(fit)}`}>{fitLabel(fit)}</div>
              {models.map((m) => (
                <div key={m.id} className="ck-whatfits-row">
                  <span className="ck-whatfits-name">{m.name}</span>
                  <span className="ck-mono ck-muted-sm">{m.params} · {m.vramGB} GB VRAM</span>
                  <FitBadge fit={m.fit} />
                </div>
              ))}
            </div>
          )
        ))}
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// MODEL DETAIL MODAL
// ─────────────────────────────────────────────────────────────────────────────

function ModelDetailModal({
  model,
  state,
  serveConfig,
  selectedProfile,
  onClose,
  onDownload,
  onServe,
  onStop,
  onSelectProfile,
  onServeConfigChange,
}: {
  model: Model
  state: ModelState
  serveConfig: ServeConfig
  selectedProfile: ProfileKey
  onClose: () => void
  onDownload: () => void
  onServe: () => void
  onStop: () => void
  onSelectProfile: (p: ProfileKey) => void
  onServeConfigChange: (c: Partial<ServeConfig>) => void
}) {
  const profile = model.profiles.find((p) => p.key === selectedProfile) ?? model.profiles[0]

  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [onClose])

  return (
    <div className="ck-modal-backdrop" onClick={onClose}>
      <div className="ck-modal" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="ck-modal-header">
          <div>
            <div className="ck-modal-kicker">{model.family} · {model.type}</div>
            <h2 className="ck-modal-title">{model.name}</h2>
            <p className="ck-modal-desc">{model.description}</p>
          </div>
          <button className="ck-modal-close" onClick={onClose} aria-label="Close">✕</button>
        </div>

        <div className="ck-modal-body">
          {/* Left column */}
          <div className="ck-modal-col">
            {/* Model Info */}
            <div className="ck-modal-section">
              <div className="ck-modal-section-title">Model Information</div>
              <div className="ck-detail-grid">
                {[
                  ['Parameters', model.params],
                  ['Architecture', model.architecture],
                  ['Modality', model.modality],
                  ['Quantization', model.quant],
                  ['Context Length', `${model.contextK}K tokens`],
                  ['Model Format', 'GGUF'],
                  ['Model Size', model.sizeLabel],
                  ['License', model.license],
                ].map(([k, v]) => (
                  <div key={k} className="ck-detail-row">
                    <span className="ck-detail-key">{k}</span>
                    <span className="ck-detail-val">{v}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Hardware Requirements */}
            <div className="ck-modal-section">
              <div className="ck-modal-section-title">Hardware Requirements</div>
              <div className="ck-detail-grid">
                <div className="ck-detail-row">
                  <span className="ck-detail-key">Required VRAM</span>
                  <span className="ck-detail-val">{profile.vramGB} GB</span>
                </div>
                <div className="ck-detail-row">
                  <span className="ck-detail-key">Available VRAM</span>
                  <span className="ck-detail-val">{HARDWARE.availableVramGB} GB</span>
                </div>
                <div className="ck-detail-row">
                  <span className="ck-detail-key">System RAM</span>
                  <span className="ck-detail-val">{HARDWARE.ram}</span>
                </div>
                <div className="ck-detail-row">
                  <span className="ck-detail-key">Hardware Fit</span>
                  <span className="ck-detail-val"><FitBadge fit={profile.fit} /></span>
                </div>
              </div>
              <div className="ck-vram-meter">
                <div className="ck-vram-meter-row">
                  <span className="ck-muted-sm">Memory: {profile.vramGB} / {HARDWARE.availableVramGB} GB</span>
                  <span className="ck-mono ck-muted-sm">{Math.round((profile.vramGB / HARDWARE.availableVramGB) * 100)}%</span>
                </div>
                <VramBar used={profile.vramGB} total={HARDWARE.availableVramGB} />
              </div>
            </div>

            {/* Status */}
            <div className="ck-modal-section">
              <div className="ck-modal-section-title">Status</div>
              <div className="ck-detail-grid">
                <div className="ck-detail-row">
                  <span className="ck-detail-key">Download State</span>
                  <span className="ck-detail-val"><StatusPip status={state.status} /> {statusLabel(state.status)}</span>
                </div>
                <div className="ck-detail-row">
                  <span className="ck-detail-key">Serving State</span>
                  <span className="ck-detail-val">{state.status === 'running' ? 'Active' : 'Inactive'}</span>
                </div>
                {state.status === 'running' && (
                  <div className="ck-detail-row">
                    <span className="ck-detail-key">Endpoint</span>
                    <span className="ck-detail-val ck-mono">localhost:{serveConfig.port}</span>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Right column */}
          <div className="ck-modal-col">
            {/* Runtime */}
            <div className="ck-modal-section">
              <div className="ck-modal-section-title">Runtime</div>
              <div className="ck-detail-grid">
                {[
                  ['Recommended Runtime', model.runtime],
                  ['Backend', 'GGUF / Metal / CUDA'],
                  ['Context Config', `${profile.contextK}K tokens`],
                  ['GPU Layers', serveConfig.gpuLayers],
                  ['Profile', profile.label],
                ].map(([k, v]) => (
                  <div key={k} className="ck-detail-row">
                    <span className="ck-detail-key">{k}</span>
                    <span className="ck-detail-val">{v}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Serving Profiles */}
            <div className="ck-modal-section">
              <div className="ck-modal-section-title">Serving Profiles</div>
              <div className="ck-profiles">
                {model.profiles.map((p) => (
                  <button
                    key={p.key}
                    className={`ck-profile-card${selectedProfile === p.key ? ' ck-profile-card--active' : ''}`}
                    onClick={() => onSelectProfile(p.key)}
                  >
                    <div className="ck-profile-label">
                      {p.label}
                      {p.recommended && <span className="ck-profile-rec-badge">Recommended</span>}
                    </div>
                    <div className="ck-profile-quant ck-mono">{p.quant}</div>
                    <div className="ck-profile-meta">
                      <span>{p.vramGB} GB VRAM</span>
                      <span>{p.contextK}K ctx</span>
                      <FitBadge fit={p.fit} />
                    </div>
                    <div className="ck-profile-desc">{p.description}</div>
                  </button>
                ))}
              </div>
            </div>

            {/* Config if downloaded */}
            {(state.status === 'downloaded' || state.status === 'running') && (
              <div className="ck-modal-section">
                <div className="ck-modal-section-title">Serving Configuration</div>
                <div className="ck-serve-form">
                  {[
                    { label: 'Host', key: 'host' as const, type: 'text' },
                    { label: 'Port', key: 'port' as const, type: 'number' },
                    { label: 'Context Length', key: 'contextLength' as const, type: 'number' },
                    { label: 'Workers', key: 'workers' as const, type: 'number' },
                  ].map(({ label, key, type }) => (
                    <div key={key} className="ck-form-row">
                      <label className="ck-form-label">{label}</label>
                      <input
                        className="ck-form-input ck-mono"
                        type={type}
                        value={serveConfig[key]}
                        onChange={(e) => onServeConfigChange({ [key]: type === 'number' ? Number(e.target.value) : e.target.value })}
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Footer actions */}
        <div className="ck-modal-footer">
          {state.status === 'not-downloaded' && (
            <button className="ck-btn ck-btn--primary" onClick={onDownload}>↓ Download</button>
          )}
          {state.status === 'downloading' && (
            <div className="ck-modal-progress">
              <div className="ck-dl-bar-wrap">
                <div className="ck-dl-bar-fill" style={{ width: `${state.progress}%` }} />
              </div>
              <span className="ck-mono">{state.progress}% · {state.downloadedGB.toFixed(1)} GB · {state.speed} MB/s · ETA {state.eta}</span>
            </div>
          )}
          {state.status === 'downloaded' && (
            <button className="ck-btn ck-btn--serve" onClick={onServe}>▶ Serve</button>
          )}
          {state.status === 'serving' && (
            <button className="ck-btn ck-btn--disabled" disabled>Preparing…</button>
          )}
          {state.status === 'running' && (
            <button className="ck-btn ck-btn--stop" onClick={onStop}>■ Stop</button>
          )}
          <button className="ck-btn ck-btn--ghost" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// MODELS TAB
// ─────────────────────────────────────────────────────────────────────────────

function ModelsTab({
  modelStates,
  serveConfigs,
  selectedProfiles,
  onDownload,
  onServe,
  onStop,
  onOpenDetail,
  onSelectProfile: _onSelectProfile,
  onServeConfigChange: _onServeConfigChange,
}: {
  modelStates: Record<string, ModelState>
  serveConfigs: Record<string, ServeConfig>
  selectedProfiles: Record<string, ProfileKey>
  onDownload: (id: string) => void
  onServe: (id: string) => void
  onStop: (id: string) => void
  onOpenDetail: (id: string) => void
  onSelectProfile: (id: string, p: ProfileKey) => void
  onServeConfigChange: (id: string, c: Partial<ServeConfig>) => void
}) {

  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('All')
  const [fitFilter, setFitFilter] = useState('All')
  const [sortBy, setSortBy] = useState('recommended')

  const TYPE_FILTERS = ['All', 'LLM', 'Vision', 'Coding', 'Embedding', 'Multilingual']
  const FIT_FILTERS = ['All', 'Excellent', 'Good', 'Possible', 'Not Recommended']
  const SORT_OPTIONS = [
    { value: 'recommended', label: 'Recommended' },
    { value: 'name', label: 'Name' },
    { value: 'size', label: 'Size' },
    { value: 'vram', label: 'VRAM' },
    { value: 'params', label: 'Parameters' },
  ]

  const visible = applySort(
    MODELS.filter((m) => {
      const q = search.toLowerCase()
      if (q && !m.name.toLowerCase().includes(q) && !m.family.toLowerCase().includes(q) && !m.type.toLowerCase().includes(q)) return false
      if (typeFilter !== 'All' && m.type !== typeFilter) return false
      if (fitFilter !== 'All') {
        const map: Record<string, FitLevel> = { Excellent: 'excellent', Good: 'good', Possible: 'possible', 'Not Recommended': 'not-recommended' }
        if (m.fit !== map[fitFilter]) return false
      }
      return true
    }),
    sortBy,
  )

  return (
    <div className="ck-models-tab">
      {/* Toolbar */}
      <div className="ck-toolbar">
        <div className="ck-search-wrap">
          <span className="ck-search-icon">⌕</span>
          <input
            className="ck-search-input"
            placeholder="Search models…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="ck-filter-group">
          {TYPE_FILTERS.map((f) => (
            <button
              key={f}
              className={`ck-filter-btn${typeFilter === f ? ' ck-filter-btn--active' : ''}`}
              onClick={() => setTypeFilter(f)}
            >
              {f}
            </button>
          ))}
        </div>
        <div className="ck-filter-group">
          {FIT_FILTERS.map((f) => (
            <button
              key={f}
              className={`ck-filter-btn${fitFilter === f ? ' ck-filter-btn--active' : ''}`}
              onClick={() => setFitFilter(f)}
            >
              {f}
            </button>
          ))}
        </div>
        <div className="ck-sort-wrap">
          <span className="ck-muted-sm">Sort:</span>
          <select className="ck-sort-select ck-mono" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
            {SORT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        </div>
        <span className="ck-mono ck-muted-sm">{visible.length} models</span>
      </div>

      {/* Cards */}
      {visible.length === 0 ? (
        <div className="ck-empty">No models match the current filters.</div>
      ) : (
        <div className="ck-card-grid">
          {visible.map((model) => {
            const st = modelStates[model.id]
            const profile = model.profiles.find((p) => p.key === (selectedProfiles[model.id] ?? 'balanced')) ?? model.profiles[0]
            return (
              <div
                key={model.id}
                className={`ck-model-card ck-model-card--${st.status}`}
              >
                {/* Card Header */}
                <div className="ck-card-header">
                  <div>
                    <div className="ck-card-family ck-mono">{model.family}</div>
                    <div className="ck-card-name">{model.name}</div>
                    <div className="ck-card-chips">
                      <span className="ck-chip ck-mono">{model.params}</span>
                      <span className="ck-chip">{model.type}</span>
                      <span className="ck-chip ck-mono">{profile.quant}</span>
                    </div>
                  </div>
                  <div className="ck-card-status-wrap">
                    <StatusPip status={st.status} />
                    <span className="ck-card-status-label">{statusLabel(st.status)}</span>
                  </div>
                </div>

                {/* Metadata grid */}
                <div className="ck-card-meta-grid">
                  <div className="ck-card-meta-item">
                    <span className="ck-card-meta-key">Context</span>
                    <span className="ck-card-meta-val ck-mono">{model.contextK}K</span>
                  </div>
                  <div className="ck-card-meta-item">
                    <span className="ck-card-meta-key">Model Size</span>
                    <span className="ck-card-meta-val ck-mono">{model.sizeLabel}</span>
                  </div>
                  <div className="ck-card-meta-item">
                    <span className="ck-card-meta-key">Est. VRAM</span>
                    <span className="ck-card-meta-val ck-mono">{profile.vramGB} GB</span>
                  </div>
                  <div className="ck-card-meta-item">
                    <span className="ck-card-meta-key">Runtime</span>
                    <span className="ck-card-meta-val">{model.runtime}</span>
                  </div>
                </div>

                {/* VRAM bar */}
                <div className="ck-card-vram">
                  <div className="ck-card-vram-row">
                    <span className="ck-muted-sm">VRAM {profile.vramGB} / {HARDWARE.availableVramGB} GB</span>
                    <FitBadge fit={profile.fit} />
                  </div>
                  <VramBar used={profile.vramGB} total={HARDWARE.availableVramGB} />
                </div>

                {/* Download progress */}
                {st.status === 'downloading' && (
                  <div className="ck-card-dl">
                    <div className="ck-dl-bar-wrap">
                      <div className="ck-dl-bar-fill" style={{ width: `${st.progress}%` }} />
                    </div>
                    <div className="ck-dl-meta ck-mono">
                      <span>{st.progress}%</span>
                      <span>{st.downloadedGB.toFixed(1)} / {model.sizeGB} GB</span>
                      <span>{st.speed} MB/s</span>
                      <span>ETA {st.eta}</span>
                    </div>
                  </div>
                )}

                {/* Running endpoint */}
                {st.status === 'running' && (
                  <div className="ck-card-endpoint ck-mono">
                    <span className="ck-pip ck-pip--run" />
                    localhost:{serveConfigs[model.id]?.port ?? 8001}
                  </div>
                )}

                {/* Actions */}
                <div className="ck-card-actions">
                  <button className="ck-btn ck-btn--sm ck-btn--ghost" onClick={() => onOpenDetail(model.id)}>
                    View Details
                  </button>
                  {st.status === 'not-downloaded' && (
                    <button
                      className={`ck-btn ck-btn--sm${model.fit === 'not-recommended' ? ' ck-btn--disabled' : ''}`}
                      onClick={() => model.fit !== 'not-recommended' && onDownload(model.id)}
                      title={model.fit === 'not-recommended' ? 'Exceeds available VRAM' : 'Download model weights'}
                    >
                      {model.fit === 'not-recommended' ? '— No VRAM' : '↓ Download'}
                    </button>
                  )}
                  {st.status === 'downloading' && (
                    <button className="ck-btn ck-btn--sm ck-btn--disabled" disabled>Downloading…</button>
                  )}
                  {st.status === 'downloaded' && (
                    <button className="ck-btn ck-btn--sm ck-btn--serve" onClick={() => onServe(model.id)}>▶ Serve</button>
                  )}
                  {st.status === 'serving' && (
                    <button className="ck-btn ck-btn--sm ck-btn--disabled" disabled>Starting…</button>
                  )}
                  {st.status === 'running' && (
                    <button className="ck-btn ck-btn--sm ck-btn--stop" onClick={() => onStop(model.id)}>■ Stop</button>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// RUNNING TAB
// ─────────────────────────────────────────────────────────────────────────────

function RunningTab({
  running,
  onStop,
  onOpenDetail,
}: {
  running: RunningModel[]
  onStop: (id: string) => void
  onOpenDetail: (id: string) => void
}) {
  if (running.length === 0) {
    return (
      <div className="ck-empty">
        <div className="ck-empty-icon">◌</div>
        <div>No models are currently running.</div>
        <div className="ck-muted-sm">Download and serve a model from the Models tab.</div>
      </div>
    )
  }

  return (
    <div className="ck-running-tab">
      <div className="ck-table-wrap">
        <table className="ck-table">
          <thead>
            <tr>
              <th>Model</th>
              <th>Status</th>
              <th>Runtime</th>
              <th>GPU</th>
              <th>VRAM</th>
              <th>Context</th>
              <th>Port</th>
              <th>Endpoint</th>
              <th>Tok/s</th>
              <th>Uptime</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {running.map((r) => (
              <tr key={r.id}>
                <td>
                  <div className="ck-running-name">
                    <span className="ck-pip ck-pip--run" />
                    {r.name}
                  </div>
                </td>
                <td><span className="ck-badge ck-badge--run">Running</span></td>
                <td className="ck-mono">{r.runtime}</td>
                <td className="ck-mono ck-small">{r.gpu}</td>
                <td className="ck-mono">{r.vramGB} GB</td>
                <td className="ck-mono">{r.contextK}K</td>
                <td className="ck-mono">{r.port}</td>
                <td><code className="ck-endpoint">localhost:{r.port}</code></td>
                <td className="ck-mono">{r.tokensPerSec}</td>
                <td className="ck-mono ck-muted-sm">{r.uptime}</td>
                <td>
                  <div className="ck-table-actions">
                    <button className="ck-btn ck-btn--xs" onClick={() => onOpenDetail(r.id)}>Details</button>
                    <button className="ck-btn ck-btn--xs ck-btn--stop" onClick={() => onStop(r.id)}>Stop</button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// SERVERS TAB
// ─────────────────────────────────────────────────────────────────────────────

function ServersTab({ ports, onPortEdit }: { ports: PortEntry[]; onPortEdit: (i: number, p: Partial<PortEntry>) => void }) {
  const [serverStates, setServerStates] = useState<Record<string, ServerStatus>>(
    Object.fromEntries(SERVERS.map((s) => [s.id, s.status]))
  )

  function toggleServer(id: string) {
    setServerStates((prev) => ({ ...prev, [id]: prev[id] === 'offline' ? 'connected' : 'offline' }))
  }

  return (
    <div className="ck-servers-tab">
      <div className="ck-section-title">SERVERS</div>
      <div className="ck-server-cards">
        {SERVERS.map((s) => {
          const status = serverStates[s.id]
          return (
            <div key={s.id} className={`ck-server-card ck-server-card--${status}`}>
              <div className="ck-server-header">
                <div>
                  <div className="ck-server-type ck-mono">{s.type.toUpperCase()}</div>
                  <div className="ck-server-name">{s.label}</div>
                  <div className="ck-server-host ck-mono">{s.host}</div>
                </div>
                <span className={`ck-badge ck-badge--server-${status}`}>
                  {status.charAt(0).toUpperCase() + status.slice(1)}
                </span>
              </div>
              <div className="ck-server-meta-grid">
                <div className="ck-server-meta-item">
                  <span className="ck-hw-key">GPU</span>
                  <span className="ck-hw-val">{s.gpu}</span>
                </div>
                <div className="ck-server-meta-item">
                  <span className="ck-hw-key">VRAM</span>
                  <span className="ck-hw-val">{s.vramGB} GB</span>
                </div>
                <div className="ck-server-meta-item">
                  <span className="ck-hw-key">Running Models</span>
                  <span className="ck-hw-val">{status === 'offline' ? 0 : s.runningModels}</span>
                </div>
              </div>
              <div className="ck-server-actions">
                <button className="ck-btn ck-btn--sm">View</button>
                <button className="ck-btn ck-btn--sm">Configure</button>
                <button
                  className={`ck-btn ck-btn--sm${status === 'offline' ? ' ck-btn--serve' : ' ck-btn--stop'}`}
                  onClick={() => toggleServer(s.id)}
                >
                  {status === 'offline' ? 'Connect' : 'Disconnect'}
                </button>
              </div>
            </div>
          )
        })}
      </div>

      <div className="ck-section-title" style={{ marginTop: 32 }}>PORTS / ENDPOINTS</div>
      <div className="ck-table-wrap">
        <table className="ck-table">
          <thead>
            <tr>
              <th>Model</th>
              <th>Port</th>
              <th>Status</th>
              <th>Endpoint</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {ports.map((p, i) => (
              <tr key={p.modelId}>
                <td>{p.modelName}</td>
                <td className="ck-mono">{p.port}</td>
                <td>
                  <span className={`ck-badge ${p.status === 'active' ? 'ck-badge--run' : 'ck-badge--off'}`}>
                    {p.status.charAt(0).toUpperCase() + p.status.slice(1)}
                  </span>
                </td>
                <td><code className="ck-endpoint">{p.endpoint}</code></td>
                <td>
                  <div className="ck-table-actions">
                    <button
                      className="ck-btn ck-btn--xs"
                      onClick={() => onPortEdit(i, { status: p.status === 'active' ? 'inactive' : 'active' })}
                    >
                      Toggle
                    </button>
                    <button className="ck-btn ck-btn--xs">Edit</button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// SCHEDULE TAB
// ─────────────────────────────────────────────────────────────────────────────

function ScheduleTab() {
  const [schedules, setSchedules] = useState<ScheduleEntry[]>(INITIAL_SCHEDULES)
  const [showAdd, setShowAdd] = useState(false)
  const [newEntry, setNewEntry] = useState({ time: '09:00', action: 'Start', modelName: '' })

  function toggle(id: string) {
    setSchedules((prev) => prev.map((s) => s.id === id ? { ...s, enabled: !s.enabled } : s))
  }
  function remove(id: string) {
    setSchedules((prev) => prev.filter((s) => s.id !== id))
  }
  function add() {
    if (!newEntry.modelName) return
    setSchedules((prev) => [...prev, { id: `s${Date.now()}`, ...newEntry, enabled: true }])
    setShowAdd(false)
    setNewEntry({ time: '09:00', action: 'Start', modelName: '' })
  }

  return (
    <div className="ck-schedule-tab">
      <div className="ck-schedule-header">
        <div className="ck-section-title">SCHEDULE</div>
        <button className="ck-btn ck-btn--sm ck-btn--primary" onClick={() => setShowAdd(!showAdd)}>
          {showAdd ? '✕ Cancel' : '+ Add Schedule'}
        </button>
      </div>

      {showAdd && (
        <div className="ck-schedule-add">
          <input className="ck-form-input ck-mono" type="time" value={newEntry.time} onChange={(e) => setNewEntry((p) => ({ ...p, time: e.target.value }))} />
          <select className="ck-sort-select" value={newEntry.action} onChange={(e) => setNewEntry((p) => ({ ...p, action: e.target.value }))}>
            <option>Start</option>
            <option>Stop</option>
          </select>
          <input className="ck-form-input" placeholder="Model name…" value={newEntry.modelName} onChange={(e) => setNewEntry((p) => ({ ...p, modelName: e.target.value }))} />
          <button className="ck-btn ck-btn--sm ck-btn--serve" onClick={add}>Add</button>
        </div>
      )}

      <div className="ck-schedule-list">
        {schedules.sort((a, b) => a.time.localeCompare(b.time)).map((s) => (
          <div key={s.id} className={`ck-schedule-row${!s.enabled ? ' ck-schedule-row--disabled' : ''}`}>
            <span className="ck-schedule-time ck-mono">{s.time}</span>
            <div className="ck-schedule-info">
              <span className={`ck-schedule-action ck-badge ${s.action === 'Start' ? 'ck-badge--run' : 'ck-badge--off'}`}>{s.action}</span>
              <span className="ck-schedule-model">{s.modelName}</span>
            </div>
            <div className="ck-schedule-controls">
              <button
                className={`ck-toggle${s.enabled ? ' ck-toggle--on' : ''}`}
                onClick={() => toggle(s.id)}
                title={s.enabled ? 'Disable' : 'Enable'}
              >
                <span className="ck-toggle-thumb" />
              </button>
              <button className="ck-btn ck-btn--xs">Edit</button>
              <button className="ck-btn ck-btn--xs ck-btn--stop" onClick={() => remove(s.id)}>Delete</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// DIAGNOSTICS TAB
// ─────────────────────────────────────────────────────────────────────────────

function DiagnosticsTab() {
  const [deps] = useState<Dependency[]>(DEPENDENCIES)
  const [diagnostics, setDiagnostics] = useState<DiagnosticCheck[]>(DIAGNOSTICS_INITIAL)
  const [running, setRunning] = useState(false)
  const [done, setDone] = useState(false)

  function runDiagnostics() {
    setRunning(true)
    setDone(false)
    setDiagnostics(DIAGNOSTICS_INITIAL)
    let i = 0
    const interval = setInterval(() => {
      setDiagnostics((prev) => {
        const next = [...prev]
        if (i < DIAGNOSTICS_DONE.length) next[i] = DIAGNOSTICS_DONE[i]
        return next
      })
      i++
      if (i >= DIAGNOSTICS_DONE.length) {
        clearInterval(interval)
        setRunning(false)
        setDone(true)
      }
    }, 300)
  }

  const depStatusClass = (s: DepStatus) =>
    s === 'installed' ? 'ck-dep--installed' : s === 'available' ? 'ck-dep--available' : 'ck-dep--missing'
  const depStatusLabel = (s: DepStatus) =>
    s === 'installed' ? 'Installed' : s === 'available' ? 'Available' : 'Not Found'

  const diagClass = (s: DiagStatus) =>
    s === 'passed' ? 'ck-diag--pass' : s === 'warning' ? 'ck-diag--warn' : s === 'failed' ? 'ck-diag--fail' : 'ck-diag--pending'
  const diagIcon = (s: DiagStatus) =>
    s === 'passed' ? '✓' : s === 'warning' ? '⚠' : s === 'failed' ? '✕' : '○'

  return (
    <div className="ck-diag-tab">
      {/* Dependencies */}
      <div className="ck-section-title">RUNTIME DEPENDENCIES</div>
      <div className="ck-deps-grid">
        {deps.map((d) => (
          <div key={d.id} className="ck-dep-card">
            <div className="ck-dep-header">
              <div>
                <div className="ck-dep-name">{d.label}</div>
                <div className="ck-dep-version ck-mono">{d.version}</div>
              </div>
              <span className={`ck-dep-badge ${depStatusClass(d.status)}`}>{depStatusLabel(d.status)}</span>
            </div>
            <div className="ck-dep-desc">{d.description}</div>
            <div className="ck-dep-actions">
              <button className="ck-btn ck-btn--xs">Check</button>
              <button className="ck-btn ck-btn--xs">Configure</button>
              <button className="ck-btn ck-btn--xs">Reinstall</button>
            </div>
          </div>
        ))}
      </div>

      {/* Diagnostics */}
      <div className="ck-diag-header">
        <div className="ck-section-title">SYSTEM DIAGNOSTICS</div>
        <button
          className={`ck-btn ck-btn--sm${running ? ' ck-btn--disabled' : ''}`}
          onClick={runDiagnostics}
          disabled={running}
        >
          {running ? '⟳ Running…' : done ? '↺ Re-run' : '▶ Run Diagnostics'}
        </button>
      </div>

      <div className="ck-diag-list">
        {diagnostics.map((d) => (
          <div key={d.id} className={`ck-diag-row ${diagClass(d.status)}`}>
            <span className="ck-diag-icon">{diagIcon(d.status)}</span>
            <div className="ck-diag-info">
              <span className="ck-diag-label">{d.label}</span>
              <span className="ck-diag-detail ck-mono">{d.detail}</span>
            </div>
            <span className={`ck-badge ck-diag-status-badge ${diagClass(d.status)}`}>
              {d.status === 'pending' ? 'Pending' : d.status.charAt(0).toUpperCase() + d.status.slice(1)}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// MAIN COOKBOOK COMPONENT
// ─────────────────────────────────────────────────────────────────────────────

type Tab = 'overview' | 'models' | 'running' | 'servers' | 'schedule' | 'diagnostics'

const TABS: Array<{ id: Tab; label: string }> = [
  { id: 'overview', label: 'Overview' },
  { id: 'models', label: 'Models' },
  { id: 'running', label: 'Running' },
  { id: 'servers', label: 'Servers' },
  { id: 'schedule', label: 'Schedule' },
  { id: 'diagnostics', label: 'Diagnostics' },
]

export function Cookbook(): React.JSX.Element {
  const [activeTab, setActiveTab] = useState<Tab>('overview')
  const [modelStates, setModelStates] = useState<Record<string, ModelState>>(INITIAL_MODEL_STATES)
  const [serveConfigs, setServeConfigs] = useState<Record<string, ServeConfig>>(INITIAL_SERVE_CONFIGS)
  const [selectedProfiles, setSelectedProfiles] = useState<Record<string, ProfileKey>>(() => {
    const s: Record<string, ProfileKey> = {}
    MODELS.forEach((m) => { s[m.id] = 'balanced' })
    return s
  })
  const [running, setRunning] = useState<RunningModel[]>(INITIAL_RUNNING)
  const [detailModelId, setDetailModelId] = useState<string | null>(null)
  const [ports, setPorts] = useState<PortEntry[]>(INITIAL_PORTS)

  const intervalsRef = useRef<Record<string, ReturnType<typeof setInterval>>>({})

  useEffect(() => () => { Object.values(intervalsRef.current).forEach(clearInterval) }, [])

  function patchState(id: string, update: Partial<ModelState>) {
    setModelStates((prev) => ({ ...prev, [id]: { ...prev[id], ...update } }))
  }

  const startDownload = useCallback((id: string) => {
    const model = MODELS.find((m) => m.id === id)
    if (!model) return
    patchState(id, { status: 'downloading', progress: 0, downloadedGB: 0, speed: 0, eta: '' })
    const interval = setInterval(() => {
      setModelStates((prev) => {
        const cur = prev[id]
        const increment = 2 + Math.random() * 5
        const next = Math.min(100, cur.progress + increment)
        const speedMBs = Math.round(30 + Math.random() * 30)
        const dlGB = (next / 100) * model.sizeGB
        const remainGB = model.sizeGB - dlGB
        const etaSec = Math.round((remainGB * 1024) / speedMBs)
        const etaStr = etaSec > 60 ? `${Math.floor(etaSec / 60)}m ${etaSec % 60}s` : `${etaSec}s`
        const done = next >= 100
        if (done) { clearInterval(intervalsRef.current[id]); delete intervalsRef.current[id] }
        return {
          ...prev,
          [id]: {
            status: done ? 'downloaded' : 'downloading',
            progress: Math.round(next),
            downloadedGB: dlGB,
            speed: speedMBs,
            eta: done ? '' : etaStr,
          },
        }
      })
    }, 300)
    intervalsRef.current[id] = interval
  }, [])

  const serveModel = useCallback((id: string) => {
    const model = MODELS.find((m) => m.id === id)
    if (!model) return
    patchState(id, { status: 'serving' })
    setTimeout(() => {
      patchState(id, { status: 'running' })
      const cfg = serveConfigs[id]
      setRunning((prev) => {
        if (prev.find((r) => r.id === id)) return prev
        return [...prev, {
          id,
          name: model.name,
          runtime: model.runtime,
          gpu: HARDWARE.gpu,
          vramGB: model.vramGB,
          contextK: model.contextK,
          port: cfg?.port ?? 8001,
          tokensPerSec: Math.round(30 + Math.random() * 30),
          uptime: '0m',
        }]
      })
      setPorts((prev) => prev.map((p) => p.modelId === id ? { ...p, status: 'active' } : p))
    }, 1800)
  }, [serveConfigs])

  const stopModel = useCallback((id: string) => {
    patchState(id, { status: 'downloaded' })
    setRunning((prev) => prev.filter((r) => r.id !== id))
    setPorts((prev) => prev.map((p) => p.modelId === id ? { ...p, status: 'inactive' } : p))
  }, [])

  const updateServeConfig = useCallback((id: string, update: Partial<ServeConfig>) => {
    setServeConfigs((prev) => ({ ...prev, [id]: { ...prev[id], ...update } }))
  }, [])

  const selectProfile = useCallback((id: string, p: ProfileKey) => {
    setSelectedProfiles((prev) => ({ ...prev, [id]: p }))
  }, [])

  const editPort = useCallback((i: number, update: Partial<PortEntry>) => {
    setPorts((prev) => prev.map((p, idx) => idx === i ? { ...p, ...update } : p))
  }, [])

  const detailModel = detailModelId ? MODELS.find((m) => m.id === detailModelId) ?? null : null
  const activeRunningCount = running.length

  return (
    <div className="ck-shell">
      {/* Page Header */}
      <div className="ck-header">
        <div className="ck-header-text">
          <p className="page-kicker">Local AI Infrastructure</p>
          <h1 className="page-title">Cookbook</h1>
          <p className="page-description">
            Hardware-aware local model management. Download, configure, and serve open-weight models entirely on this machine.
          </p>
        </div>
        <div className="ck-header-badges">
          {activeRunningCount > 0 && (
            <div className="ck-active-badge">
              <span className="ck-pulse" />
              <div>
                <div className="ck-active-badge-label">SERVING</div>
                <div className="ck-active-badge-val">{activeRunningCount} model{activeRunningCount !== 1 ? 's' : ''}</div>
              </div>
            </div>
          )}
          <div className="ck-hw-kicker">
            <span className="ck-mono ck-muted-sm">{HARDWARE.gpu}</span>
            <span className="ck-hw-kicker-vram">{HARDWARE.availableVramGB} GB avail.</span>
          </div>
        </div>
      </div>

      {/* Tab Bar */}
      <div className="ck-tab-bar" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.id}
            id={`ck-tab-${t.id}`}
            role="tab"
            aria-selected={activeTab === t.id}
            className={`ck-tab-btn${activeTab === t.id ? ' ck-tab-btn--active' : ''}`}
            onClick={() => setActiveTab(t.id)}
          >
            {t.label}
            {t.id === 'running' && activeRunningCount > 0 && (
              <span className="ck-tab-count">{activeRunningCount}</span>
            )}
          </button>
        ))}
      </div>

      {/* Tab Panels */}
      <div className="ck-tab-panel">
        {activeTab === 'overview' && <OverviewTab modelStates={modelStates} />}
        {activeTab === 'models' && (
          <ModelsTab
            modelStates={modelStates}
            serveConfigs={serveConfigs}
            selectedProfiles={selectedProfiles}
            onDownload={startDownload}
            onServe={serveModel}
            onStop={stopModel}
            onOpenDetail={setDetailModelId}
            onSelectProfile={selectProfile}
            onServeConfigChange={updateServeConfig}
          />
        )}
        {activeTab === 'running' && (
          <RunningTab
            running={running}
            onStop={stopModel}
            onOpenDetail={setDetailModelId}
          />
        )}
        {activeTab === 'servers' && (
          <ServersTab ports={ports} onPortEdit={editPort} />
        )}
        {activeTab === 'schedule' && <ScheduleTab />}
        {activeTab === 'diagnostics' && <DiagnosticsTab />}
      </div>

      {/* Model Detail Modal */}
      {detailModel && (
        <ModelDetailModal
          model={detailModel}
          state={modelStates[detailModel.id]}
          serveConfig={serveConfigs[detailModel.id]}
          selectedProfile={selectedProfiles[detailModel.id] ?? 'balanced'}
          onClose={() => setDetailModelId(null)}
          onDownload={() => startDownload(detailModel.id)}
          onServe={() => serveModel(detailModel.id)}
          onStop={() => stopModel(detailModel.id)}
          onSelectProfile={(p) => selectProfile(detailModel.id, p)}
          onServeConfigChange={(c) => updateServeConfig(detailModel.id, c)}
        />
      )}
    </div>
  )
}
