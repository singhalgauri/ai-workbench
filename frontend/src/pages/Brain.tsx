import { useState } from 'react'

export type Memory = {
  id: number
  text: string
  enabled: boolean
  category?: string
  dateAdded?: string
}

export type Skill = {
  id: number
  name: string
  description: string
  enabled: boolean
  category?: string
  icon?: string
}

export type Agent = {
  id: string
  name: string
  role: string
  description: string
  avatar: string
  model: string
  status: 'active' | 'idle' | 'standby'
  skills: string[]
  systemPrompt: string
  isCustom?: boolean
  tasksCompleted: number
}

const initialMemories: Memory[] = [
  {
    id: 1,
    text: 'User prefers Python for AI projects',
    enabled: true,
    category: 'Preferences',
    dateAdded: 'Sep 12, 2026',
  },
  {
    id: 2,
    text: 'User is working on AI projects',
    enabled: true,
    category: 'Context',
    dateAdded: 'Sep 15, 2026',
  },
  {
    id: 3,
    text: 'User prefers concise responses',
    enabled: false,
    category: 'Preferences',
    dateAdded: 'Sep 18, 2026',
  },
  {
    id: 4,
    text: 'Local repository uses Vite + React frontend with FastAPI backend',
    enabled: true,
    category: 'System',
    dateAdded: 'Sep 20, 2026',
  },
  {
    id: 5,
    text: 'Strict air-gapped security mode: no external telemetry transmission',
    enabled: true,
    category: 'Security',
    dateAdded: 'Sep 22, 2026',
  },
]

const initialSkills: Skill[] = [
  {
    id: 1,
    name: 'Web Research',
    description: 'Search, crawl, and summarize information from online and local documentation',
    enabled: true,
    category: 'Research',
    icon: '⌕',
  },
  {
    id: 2,
    name: 'Code Analysis',
    description: 'Parse syntax, inspect ASTs, and explain complex source code modules',
    enabled: true,
    category: 'Coding',
    icon: '{ }',
  },
  {
    id: 3,
    name: 'Document Analysis',
    description: 'Deep semantic extraction and indexing of uploaded PDFs, markdown, and text',
    enabled: true,
    category: 'Documents',
    icon: '▤',
  },
  {
    id: 4,
    name: 'Git Diff Inspector',
    description: 'Synthesize clean patch hunks, review branch changes, and resolve merge conflicts',
    enabled: true,
    category: 'Coding',
    icon: '⑂',
  },
  {
    id: 5,
    name: 'Vulnerability Scanner',
    description: 'Audit code dependencies for known CVEs, hardcoded secrets, and injection vectors',
    enabled: true,
    category: 'Security',
    icon: '⛨',
  },
  {
    id: 6,
    name: 'Terminal Runner',
    description: 'Execute sandboxed CLI routines, run diagnostics, and stream execution stdout',
    enabled: true,
    category: 'System',
    icon: '❯',
  },
  {
    id: 7,
    name: 'SQL Synthesizer',
    description: 'Design optimized queries, schema index strategies, and database migrations',
    enabled: false,
    category: 'Data',
    icon: '⌸',
  },
]

const initialAgents: Agent[] = [
  {
    id: 'agent-1',
    name: 'Code Architect',
    role: 'Full-Stack Architecture & Refactoring',
    description: 'Analyzes project architecture, enforces type safety, and drafts verified patch hunks.',
    avatar: '◈',
    model: 'Claude 3.5 Sonnet',
    status: 'active',
    skills: ['Code Analysis', 'Git Diff Inspector'],
    systemPrompt: 'You are an elite code architect. Review diffs with rigor, enforce modular abstractions, and verify type safety.',
    tasksCompleted: 142,
  },
  {
    id: 'agent-2',
    name: 'Deep Research Analyst',
    role: 'Knowledge & Synthesis Specialist',
    description: 'Conducts multi-step literature queries, cross-references source citations, and creates structured briefings.',
    avatar: '⌕',
    model: 'Gemini 1.5 Pro',
    status: 'active',
    skills: ['Web Research', 'Document Analysis'],
    systemPrompt: 'You are a research analyst. Gather evidence, cross-reference multiple sources, and present concise factual findings.',
    tasksCompleted: 98,
  },
  {
    id: 'agent-3',
    name: 'Security & Compliance Auditor',
    role: 'Vulnerability & Air-Gap Sentinel',
    description: 'Monitors incoming dependencies, guards against secret leakage, and verifies compliance policies.',
    avatar: '⛨',
    model: 'Llama 3.1 70B (Local)',
    status: 'standby',
    skills: ['Vulnerability Scanner', 'Code Analysis'],
    systemPrompt: 'Audit code and configurations for credentials, injection risks, and air-gap policy violations.',
    tasksCompleted: 64,
  },
  {
    id: 'agent-4',
    name: 'DevOps & SRE Specialist',
    role: 'Runtime Operations & Diagnostic Agent',
    description: 'Monitors container processes, inspects logs for exceptions, and triggers safe automated maintenance.',
    avatar: '⚙',
    model: 'Gemini 1.5 Flash',
    status: 'idle',
    skills: ['Terminal Runner', 'Code Analysis'],
    systemPrompt: 'Monitor container and server diagnostics. Execute commands safely in sandbox and detect anomalies.',
    tasksCompleted: 37,
  },
]

const AVAILABLE_AVATARS = ['◈', '◎', '◇', '⬡', '⊛', '✦', '⛨', '⚙', '⌕', '▤']
const AVAILABLE_MODELS = [
  'Gemini 1.5 Pro',
  'Gemini 1.5 Flash',
  'Claude 3.5 Sonnet',
  'Llama 3.1 70B (Local)',
  'DeepSeek Coder V2 (Local)',
]

export function Brain() {
  const [activeTab, setActiveTab] = useState<'agents' | 'skills' | 'memory'>('agents')

  // Core state
  const [memories, setMemories] = useState<Memory[]>(initialMemories)
  const [skills, setSkills] = useState<Skill[]>(initialSkills)
  const [agents, setAgents] = useState<Agent[]>(initialAgents)

  // Filters & searches
  const [agentSearch, setAgentSearch] = useState('')
  const [agentStatusFilter, setAgentStatusFilter] = useState<'all' | 'active' | 'idle' | 'standby' | 'custom'>('all')
  const [skillSearch, setSkillSearch] = useState('')
  const [memorySearch, setMemorySearch] = useState('')

  // Popups & modals
  const [showMemoryForm, setShowMemoryForm] = useState(false)
  const [showSkillForm, setShowSkillForm] = useState(false)
  const [showForgeModal, setShowForgeModal] = useState(false)

  // Form states for memory
  const [memoryText, setMemoryText] = useState('')
  const [memoryCategory, setMemoryCategory] = useState('Preferences')

  // Form states for skill
  const [skillName, setSkillName] = useState('')
  const [skillDescription, setSkillDescription] = useState('')
  const [skillCategory, setSkillCategory] = useState('Coding')
  const [skillIcon, setSkillIcon] = useState('✦')

  // Form states for Custom Agent Forge
  const [forgeName, setForgeName] = useState('')
  const [forgeRole, setForgeRole] = useState('')
  const [forgeDescription, setForgeDescription] = useState('')
  const [forgeModel, setForgeModel] = useState('Gemini 1.5 Pro')
  const [forgeAvatar, setForgeAvatar] = useState('◈')
  const [forgePrompt, setForgePrompt] = useState(
    'You are a specialized agent built for precise workflows. Follow instructions methodically and utilize your assigned skills.',
  )
  const [selectedSkills, setSelectedSkills] = useState<string[]>([])
  const [forgeError, setForgeError] = useState<string | null>(null)
  const [successToast, setSuccessToast] = useState<string | null>(null)

  // Flash notification helper
  const triggerToast = (msg: string) => {
    setSuccessToast(msg)
    setTimeout(() => setSuccessToast(null), 3500)
  }

  // --- MEMORY HANDLERS ---
  const toggleMemory = (id: number) => {
    setMemories((current) =>
      current.map((memory) =>
        memory.id === id ? { ...memory, enabled: !memory.enabled } : memory,
      ),
    )
  }

  const deleteMemory = (id: number) => {
    setMemories((current) => current.filter((memory) => memory.id !== id))
    triggerToast('Memory deleted')
  }

  const addMemory = () => {
    if (!memoryText.trim()) return

    const newMemory: Memory = {
      id: Date.now(),
      text: memoryText.trim(),
      enabled: true,
      category: memoryCategory,
      dateAdded: 'Today',
    }

    setMemories((current) => [newMemory, ...current])
    setMemoryText('')
    setShowMemoryForm(false)
    triggerToast('New memory saved to Brain')
  }

  // --- SKILL HANDLERS ---
  const toggleSkill = (id: number) => {
    setSkills((current) =>
      current.map((skill) =>
        skill.id === id ? { ...skill, enabled: !skill.enabled } : skill,
      ),
    )
  }

  const deleteSkill = (id: number) => {
    const target = skills.find((s) => s.id === id)
    setSkills((current) => current.filter((skill) => skill.id !== id))
    if (target) {
      setSelectedSkills((prev) => prev.filter((s) => s !== target.name))
    }
    triggerToast('Skill removed from library')
  }

  const addSkill = () => {
    if (!skillName.trim() || !skillDescription.trim()) return

    const newSkill: Skill = {
      id: Date.now(),
      name: skillName.trim(),
      description: skillDescription.trim(),
      enabled: true,
      category: skillCategory,
      icon: skillIcon,
    }

    setSkills((current) => [...current, newSkill])
    setSkillName('')
    setSkillDescription('')
    setShowSkillForm(false)
    triggerToast(`Skill "${newSkill.name}" created and ready for Agent mixing!`)
  }

  // --- AGENT HANDLERS ---
  const toggleSelectSkillForAgent = (sName: string) => {
    setSelectedSkills((prev) =>
      prev.includes(sName)
        ? prev.filter((s) => s !== sName)
        : [...prev, sName],
    )
  }

  const resetForgeForm = () => {
    setForgeName('')
    setForgeRole('')
    setForgeDescription('')
    setForgeModel('Gemini 1.5 Pro')
    setForgeAvatar('◈')
    setForgePrompt(
      'You are a specialized agent built for precise workflows. Follow instructions methodically and utilize your assigned skills.',
    )
    setSelectedSkills([])
    setForgeError(null)
  }

  const createCustomAgent = () => {
    if (!forgeName.trim()) {
      setForgeError('Please enter an agent name.')
      return
    }
    if (!forgeRole.trim()) {
      setForgeError('Please specify the agent role or specialization.')
      return
    }
    if (selectedSkills.length === 0) {
      setForgeError('Please mix in at least one pre-saved skill for this agent.')
      return
    }

    const newAgent: Agent = {
      id: `agent-custom-${Date.now()}`,
      name: forgeName.trim(),
      role: forgeRole.trim(),
      description:
        forgeDescription.trim() ||
        `Custom agent configured with ${selectedSkills.length} mixed skills.`,
      avatar: forgeAvatar,
      model: forgeModel,
      status: 'active',
      skills: [...selectedSkills],
      systemPrompt: forgePrompt.trim(),
      isCustom: true,
      tasksCompleted: 0,
    }

    setAgents((prev) => [newAgent, ...prev])
    setShowForgeModal(false)
    resetForgeForm()
    setActiveTab('agents')
    triggerToast(`Custom Agent "${newAgent.name}" successfully forged!`)
  }

  const deleteAgent = (id: string) => {
    setAgents((prev) => prev.filter((a) => a.id !== id))
    triggerToast('Agent removed')
  }

  // Filtering
  const filteredAgents = agents.filter((agent) => {
    const matchesSearch =
      agent.name.toLowerCase().includes(agentSearch.toLowerCase()) ||
      agent.role.toLowerCase().includes(agentSearch.toLowerCase()) ||
      agent.skills.some((s) => s.toLowerCase().includes(agentSearch.toLowerCase()))

    if (agentStatusFilter === 'custom') {
      return matchesSearch && agent.isCustom
    }
    if (agentStatusFilter !== 'all') {
      return matchesSearch && agent.status === agentStatusFilter
    }
    return matchesSearch
  })

  const filteredSkills = skills.filter(
    (skill) =>
      skill.name.toLowerCase().includes(skillSearch.toLowerCase()) ||
      skill.description.toLowerCase().includes(skillSearch.toLowerCase()) ||
      (skill.category && skill.category.toLowerCase().includes(skillSearch.toLowerCase())),
  )

  const filteredMemories = memories.filter(
    (mem) =>
      mem.text.toLowerCase().includes(memorySearch.toLowerCase()) ||
      (mem.category && mem.category.toLowerCase().includes(memorySearch.toLowerCase())),
  )

  return (
    <div className="brain-container">
      {/* Toast Notification */}
      {successToast && (
        <div className="brain-toast" role="status">
          <span className="toast-icon">✓</span>
          <span>{successToast}</span>
        </div>
      )}

      {/* Page Heading */}
      <div className="brain-header">
        <div>
          <p className="page-kicker">INTELLIGENCE &amp; COGNITION</p>
          <h1 className="page-title">Brain</h1>
          <p className="page-description">
            Manage autonomous agents, orchestrate modular skills, and inspect neural memory context.
          </p>
        </div>

        <div className="brain-header-metrics">
          <div className="metric-pill">
            <span className="metric-label">AGENTS</span>
            <span className="metric-value">{agents.length}</span>
          </div>
          <div className="metric-pill">
            <span className="metric-label">SKILLS</span>
            <span className="metric-value">{skills.length}</span>
          </div>
          <div className="metric-pill">
            <span className="metric-label">MEMORIES</span>
            <span className="metric-value">{memories.length}</span>
          </div>
        </div>
      </div>

      {/* Tabs Switcher */}
      <nav className="brain-tabs" aria-label="Brain sections">
        <button
          id="tab-agents"
          type="button"
          className={`brain-tab-btn ${activeTab === 'agents' ? 'active' : ''}`}
          onClick={() => setActiveTab('agents')}
        >
          <span className="tab-icon">◈</span>
          <span>Agents</span>
          <span className="tab-badge">{agents.length}</span>
        </button>
        <button
          id="tab-skills"
          type="button"
          className={`brain-tab-btn ${activeTab === 'skills' ? 'active' : ''}`}
          onClick={() => setActiveTab('skills')}
        >
          <span className="tab-icon">✦</span>
          <span>Skills</span>
          <span className="tab-badge">{skills.length}</span>
        </button>
        <button
          id="tab-memory"
          type="button"
          className={`brain-tab-btn ${activeTab === 'memory' ? 'active' : ''}`}
          onClick={() => setActiveTab('memory')}
        >
          <span className="tab-icon">◎</span>
          <span>Memory</span>
          <span className="tab-badge">{memories.length}</span>
        </button>
      </nav>

      {/* ========================================================================= */}
      {/* SECTION 1: AGENTS GALLERY & FORGE */}
      {/* ========================================================================= */}
      {activeTab === 'agents' && (
        <section className="brain-section" aria-labelledby="tab-agents">
          <div className="section-toolbar">
            <div className="search-filter-group">
              <div className="search-input-wrapper">
                <span className="search-icon" aria-hidden="true">⌕</span>
                <input
                  id="agent-search-input"
                  type="text"
                  placeholder="Search agents by name, role, or skills..."
                  value={agentSearch}
                  onChange={(e) => setAgentSearch(e.target.value)}
                  className="brain-search-input"
                />
              </div>

              <select
                id="agent-status-filter"
                className="brain-select"
                value={agentStatusFilter}
                onChange={(e) =>
                  setAgentStatusFilter(
                    e.target.value as 'all' | 'active' | 'idle' | 'standby' | 'custom',
                  )
                }
                aria-label="Filter agents by status"
              >
                <option value="all">All Agents ({agents.length})</option>
                <option value="active">Active Only</option>
                <option value="idle">Idle Only</option>
                <option value="standby">Standby Only</option>
                <option value="custom">Custom Forged</option>
              </select>
            </div>

            <button
              id="create-agent-btn"
              type="button"
              className="forge-cta-button"
              onClick={() => {
                resetForgeForm()
                setShowForgeModal(true)
              }}
            >
              <span className="btn-sparkle">✦</span>
              <span>Create Custom Agent</span>
            </button>
          </div>

          {/* Agents Grid */}
          <div className="agents-grid">
            {filteredAgents.map((agent) => (
              <div
                className={`agent-card ${agent.isCustom ? 'custom-agent' : ''}`}
                key={agent.id}
                id={`agent-card-${agent.id}`}
              >
                <div className="agent-card-header">
                  <div className="agent-avatar-wrap">
                    <span className="agent-avatar">{agent.avatar}</span>
                  </div>
                  <div className="agent-title-block">
                    <div className="agent-name-row">
                      <h3 className="agent-name">{agent.name}</h3>
                      {agent.isCustom && <span className="custom-badge">CUSTOM</span>}
                    </div>
                    <p className="agent-role">{agent.role}</p>
                  </div>

                  <div className="agent-status-indicator">
                    <span className={`status-dot-sm ${agent.status}`} />
                    <span className="status-label-sm">{agent.status}</span>
                  </div>
                </div>

                <p className="agent-desc">{agent.description}</p>

                <div className="agent-model-pill">
                  <span className="model-label">BASE MODEL:</span>
                  <span className="model-name">{agent.model}</span>
                </div>

                <div className="agent-skills-section">
                  <div className="agent-skills-header">
                    <span>MIXED SKILLS</span>
                    <span className="skills-count">{agent.skills.length}</span>
                  </div>
                  <div className="agent-skills-chips">
                    {agent.skills.map((s) => (
                      <span className="skill-chip" key={s}>
                        <span className="chip-bullet">◆</span>
                        {s}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="agent-card-footer">
                  <span className="agent-stat">
                    <strong>{agent.tasksCompleted}</strong> tasks run
                  </span>
                  <div className="agent-actions">
                    <button
                      type="button"
                      className="card-action-btn primary"
                      onClick={() => triggerToast(`Invoking agent "${agent.name}" in sandbox...`)}
                    >
                      Run
                    </button>
                    {agent.isCustom && (
                      <button
                        type="button"
                        className="card-action-btn delete"
                        onClick={() => deleteAgent(agent.id)}
                        title="Delete custom agent"
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>

          {filteredAgents.length === 0 && (
            <div className="brain-empty-state">
              <span className="empty-icon">◈</span>
              <h3>No agents found</h3>
              <p>Try searching for a different keyword or create a custom agent with your skills.</p>
              <button
                type="button"
                className="add-button"
                style={{ width: 'auto', padding: '0.6rem 1.2rem', marginTop: '1rem' }}
                onClick={() => setShowForgeModal(true)}
              >
                + Create Custom Agent
              </button>
            </div>
          )}
        </section>
      )}

      {/* ========================================================================= */}
      {/* SECTION 2: SKILLS REPOSITORY (RELOCATED FROM SETTINGS) */}
      {/* ========================================================================= */}
      {activeTab === 'skills' && (
        <section className="brain-section" aria-labelledby="tab-skills">
          <div className="section-toolbar">
            <div className="search-input-wrapper">
              <span className="search-icon" aria-hidden="true">⌕</span>
              <input
                id="skill-search-input"
                type="text"
                placeholder="Search skills by name or category..."
                value={skillSearch}
                onChange={(e) => setSkillSearch(e.target.value)}
                className="brain-search-input"
              />
            </div>

            <button
              id="add-skill-btn"
              type="button"
              className="forge-cta-button"
              onClick={() => setShowSkillForm(true)}
            >
              <span>+ Add Skill</span>
            </button>
          </div>

          <div className="skills-relocated-card">
            <div className="memory-skills-header">
              <div>
                <p className="memory-skills-kicker">MODULAR CAPABILITIES</p>
                <h2>Skills Library</h2>
                <p>
                  Modular skills available to the AI Workbench and custom agents. You can toggle them, delete them, or mix them into new agents.
                </p>
              </div>
            </div>

            <div className="feature-list">
              {filteredSkills.map((skill) => (
                <div className="feature-item" key={skill.id}>
                  <div className="feature-item-content">
                    <span className="skill-item-icon" aria-hidden="true">
                      {skill.icon || '✦'}
                    </span>
                    <div>
                      <div className="skill-name-row">
                        <h3>{skill.name}</h3>
                        {skill.category && <span className="category-tag">{skill.category}</span>}
                      </div>
                      <p className="item-description">{skill.description}</p>
                      <span className={skill.enabled ? 'status enabled' : 'status disabled'}>
                        {skill.enabled ? 'Active' : 'Disabled'}
                      </span>
                    </div>
                  </div>

                  <div className="item-actions">
                    <button
                      className="toggle-button"
                      type="button"
                      onClick={() => toggleSkill(skill.id)}
                    >
                      {skill.enabled ? 'ON' : 'OFF'}
                    </button>
                    <button
                      className="delete-button"
                      type="button"
                      onClick={() => deleteSkill(skill.id)}
                    >
                      Delete
                    </button>
                  </div>
                </div>
              ))}

              {filteredSkills.length === 0 && (
                <div className="empty-list-notice">No skills match the query.</div>
              )}
            </div>

            <button
              className="add-button"
              type="button"
              onClick={() => setShowSkillForm(true)}
            >
              + Add New Skill
            </button>
          </div>
        </section>
      )}

      {/* ========================================================================= */}
      {/* SECTION 3: MEMORY REPOSITORY (RELOCATED FROM SETTINGS) */}
      {/* ========================================================================= */}
      {activeTab === 'memory' && (
        <section className="brain-section" aria-labelledby="tab-memory">
          <div className="section-toolbar">
            <div className="search-input-wrapper">
              <span className="search-icon" aria-hidden="true">⌕</span>
              <input
                id="memory-search-input"
                type="text"
                placeholder="Search workspace memory context..."
                value={memorySearch}
                onChange={(e) => setMemorySearch(e.target.value)}
                className="brain-search-input"
              />
            </div>

            <button
              id="add-memory-btn"
              type="button"
              className="forge-cta-button"
              onClick={() => setShowMemoryForm(true)}
            >
              <span>+ Add Memory</span>
            </button>
          </div>

          <div className="skills-relocated-card">
            <div className="memory-skills-header">
              <div>
                <p className="memory-skills-kicker">LONG-TERM WORKSPACE CONTEXT</p>
                <h2>Neural Memories</h2>
                <p>
                  Persistent facts, preferences, and workspace rules remembered by Remi across sessions.
                </p>
              </div>
            </div>

            <div className="feature-list">
              {filteredMemories.map((memory) => (
                <div className="feature-item" key={memory.id}>
                  <div className="feature-item-content">
                    <span className="memory-bullet-icon">◎</span>
                    <div>
                      <div className="skill-name-row">
                        <h3>{memory.text}</h3>
                        {memory.category && (
                          <span className="category-tag">{memory.category}</span>
                        )}
                      </div>
                      {memory.dateAdded && (
                        <p className="item-meta">Added: {memory.dateAdded}</p>
                      )}
                      <span className={memory.enabled ? 'status enabled' : 'status disabled'}>
                        {memory.enabled ? 'Active Context' : 'Inactive'}
                      </span>
                    </div>
                  </div>

                  <div className="item-actions">
                    <button
                      className="toggle-button"
                      type="button"
                      onClick={() => toggleMemory(memory.id)}
                    >
                      {memory.enabled ? 'ON' : 'OFF'}
                    </button>
                    <button
                      className="delete-button"
                      type="button"
                      onClick={() => deleteMemory(memory.id)}
                    >
                      Delete
                    </button>
                  </div>
                </div>
              ))}

              {filteredMemories.length === 0 && (
                <div className="empty-list-notice">No memories match the query.</div>
              )}
            </div>

            <button
              className="add-button"
              type="button"
              onClick={() => setShowMemoryForm(true)}
            >
              + Add New Memory
            </button>
          </div>
        </section>
      )}

      {/* ========================================================================= */}
      {/* MODAL: CREATE CUSTOM AGENT ("AGENT FORGE & SKILL MIXER") */}
      {/* ========================================================================= */}
      {showForgeModal && (
        <div className="popup-overlay" role="dialog" aria-modal="true" aria-labelledby="forge-title">
          <div className="forge-modal">
            <div className="forge-modal-header">
              <div>
                <span className="forge-kicker">AGENT STUDIO</span>
                <h2 id="forge-title">Forge Custom Agent</h2>
                <p>
                  Configure an autonomous agent by assembling pre-saved skills and setting its specialization directives.
                </p>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowForgeModal(false)}
                aria-label="Close modal"
              >
                ✕
              </button>
            </div>

            {forgeError && (
              <div className="forge-error-banner" role="alert">
                <span>⚠ {forgeError}</span>
              </div>
            )}

            <div className="forge-modal-body">
              {/* Left Column: Form Controls */}
              <div className="forge-form-col">
                <div className="form-group">
                  <label htmlFor="agent-name-input">
                    Agent Name <span className="req">*</span>
                  </label>
                  <input
                    id="agent-name-input"
                    type="text"
                    placeholder="e.g. Database Optimization Specialist"
                    value={forgeName}
                    onChange={(e) => {
                      setForgeName(e.target.value)
                      if (forgeError) setForgeError(null)
                    }}
                    autoFocus
                  />
                </div>

                <div className="form-row-2">
                  <div className="form-group">
                    <label htmlFor="agent-role-input">
                      Role / Subtitle <span className="req">*</span>
                    </label>
                    <input
                      id="agent-role-input"
                      type="text"
                      placeholder="e.g. SQL Query & Schema Tuning"
                      value={forgeRole}
                      onChange={(e) => {
                        setForgeRole(e.target.value)
                        if (forgeError) setForgeError(null)
                      }}
                    />
                  </div>

                  <div className="form-group">
                    <label htmlFor="agent-model-select">Base Model</label>
                    <select
                      id="agent-model-select"
                      value={forgeModel}
                      onChange={(e) => setForgeModel(e.target.value)}
                    >
                      {AVAILABLE_MODELS.map((m) => (
                        <option key={m} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="form-group">
                  <label>Avatar / Glyph</label>
                  <div className="avatar-picker">
                    {AVAILABLE_AVATARS.map((av) => (
                      <button
                        type="button"
                        key={av}
                        className={`avatar-option ${forgeAvatar === av ? 'selected' : ''}`}
                        onClick={() => setForgeAvatar(av)}
                      >
                        {av}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="form-group">
                  <label htmlFor="agent-desc-input">Brief Description</label>
                  <input
                    id="agent-desc-input"
                    type="text"
                    placeholder="e.g. Inspects slow queries and rewrites joins with optimal indexes."
                    value={forgeDescription}
                    onChange={(e) => setForgeDescription(e.target.value)}
                  />
                </div>

                {/* SKILL MIXER */}
                <div className="skill-mixer-section">
                  <div className="skill-mixer-header">
                    <div>
                      <label className="mixer-label">
                        Mix Pre-Saved Skills <span className="req">*</span>
                      </label>
                      <p className="mixer-sub">
                        Select which skills from your library this agent can invoke:
                      </p>
                    </div>
                    <span className="selected-count-badge">
                      {selectedSkills.length} selected
                    </span>
                  </div>

                  <div className="skills-mixer-grid">
                    {skills.map((skill) => {
                      const isChecked = selectedSkills.includes(skill.name)
                      return (
                        <div
                          key={skill.id}
                          className={`skill-mix-card ${isChecked ? 'selected' : ''}`}
                          onClick={() => toggleSelectSkillForAgent(skill.name)}
                          role="checkbox"
                          aria-checked={isChecked}
                          tabIndex={0}
                          onKeyDown={(e) => {
                            if (e.key === ' ' || e.key === 'Enter') {
                              e.preventDefault()
                              toggleSelectSkillForAgent(skill.name)
                            }
                          }}
                        >
                          <div className="mix-checkbox">
                            {isChecked ? '✓' : ''}
                          </div>
                          <div className="mix-content">
                            <div className="mix-title-row">
                              <span className="mix-icon">{skill.icon || '✦'}</span>
                              <strong>{skill.name}</strong>
                            </div>
                            <p className="mix-desc">{skill.description}</p>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>

                <div className="form-group">
                  <label htmlFor="agent-prompt-input">System Persona Directives</label>
                  <textarea
                    id="agent-prompt-input"
                    rows={3}
                    value={forgePrompt}
                    onChange={(e) => setForgePrompt(e.target.value)}
                    placeholder="Instruct the agent on tone, constraints, and execution style..."
                  />
                </div>
              </div>

              {/* Right Column: Live Agent Preview */}
              <div className="forge-preview-col">
                <p className="preview-label">LIVE PREVIEW</p>
                <div className="agent-card preview-card">
                  <div className="agent-card-header">
                    <div className="agent-avatar-wrap">
                      <span className="agent-avatar">{forgeAvatar}</span>
                    </div>
                    <div className="agent-title-block">
                      <div className="agent-name-row">
                        <h3 className="agent-name">{forgeName || 'Untitled Agent'}</h3>
                        <span className="custom-badge">CUSTOM</span>
                      </div>
                      <p className="agent-role">{forgeRole || 'Specialized Operator'}</p>
                    </div>
                    <div className="agent-status-indicator">
                      <span className="status-dot-sm active" />
                      <span className="status-label-sm">ready</span>
                    </div>
                  </div>

                  <p className="agent-desc">
                    {forgeDescription ||
                      'Add a description above to summarize the purpose of this custom agent.'}
                  </p>

                  <div className="agent-model-pill">
                    <span className="model-label">BASE MODEL:</span>
                    <span className="model-name">{forgeModel}</span>
                  </div>

                  <div className="agent-skills-section">
                    <div className="agent-skills-header">
                      <span>MIXED SKILLS</span>
                      <span className="skills-count">{selectedSkills.length}</span>
                    </div>
                    <div className="agent-skills-chips">
                      {selectedSkills.length > 0 ? (
                        selectedSkills.map((s) => (
                          <span className="skill-chip" key={s}>
                            <span className="chip-bullet">◆</span>
                            {s}
                          </span>
                        ))
                      ) : (
                        <span className="no-skills-preview">No skills mixed in yet.</span>
                      )}
                    </div>
                  </div>

                  <div className="agent-card-footer">
                    <span className="agent-stat">
                      <strong>0</strong> tasks run
                    </span>
                    <span className="agent-stat">Ready to dispatch</span>
                  </div>
                </div>

                <div className="preview-tips">
                  <strong>✦ Pro-tip:</strong>
                  <p>
                    Custom agents inherit all skills checked in the mixer. When executed in tasks, Remi will route capabilities dynamically through this agent's persona.
                  </p>
                </div>
              </div>
            </div>

            <div className="forge-modal-footer">
              <button
                type="button"
                className="delete-button"
                onClick={() => setShowForgeModal(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="forge-cta-button submit-btn"
                onClick={createCustomAgent}
              >
                <span>✦ Forge Agent</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* POPUP: ADD SKILL (RELOCATED FROM SETTINGS) */}
      {/* ========================================================================= */}
      {showSkillForm && (
        <div className="popup-overlay" role="dialog" aria-modal="true" aria-labelledby="add-skill-title">
          <div className="popup">
            <h2 id="add-skill-title">Add Skill</h2>
            <p>Add a capability that can be toggled and mixed into custom agents.</p>

            <input
              type="text"
              placeholder="Skill name (e.g. Kubernetes Manifest Auditor)"
              value={skillName}
              onChange={(e) => setSkillName(e.target.value)}
              autoFocus
            />

            <div className="form-row-2" style={{ marginBottom: '0.8rem' }}>
              <select
                value={skillCategory}
                onChange={(e) => setSkillCategory(e.target.value)}
                style={{
                  padding: '0.75rem',
                  border: '1px solid var(--border)',
                  borderRadius: '7px',
                  background: 'var(--surface)',
                  color: 'var(--text-primary)',
                  outline: 'none',
                }}
              >
                <option value="Coding">Coding</option>
                <option value="Research">Research</option>
                <option value="Security">Security</option>
                <option value="Documents">Documents</option>
                <option value="System">System</option>
                <option value="Data">Data</option>
              </select>

              <input
                type="text"
                placeholder="Icon symbol (e.g. ⚙, ✦, ⌕)"
                value={skillIcon}
                onChange={(e) => setSkillIcon(e.target.value)}
                maxLength={4}
              />
            </div>

            <textarea
              placeholder="Skill description: what does this skill enable the model or agent to do?"
              value={skillDescription}
              onChange={(e) => setSkillDescription(e.target.value)}
              rows={4}
            />

            <div className="popup-actions">
              <button
                className="delete-button"
                type="button"
                onClick={() => {
                  setSkillName('')
                  setSkillDescription('')
                  setShowSkillForm(false)
                }}
              >
                Cancel
              </button>
              <button
                className="add-button popup-add"
                type="button"
                onClick={addSkill}
              >
                Add Skill
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* POPUP: ADD MEMORY (RELOCATED FROM SETTINGS) */}
      {/* ========================================================================= */}
      {showMemoryForm && (
        <div className="popup-overlay" role="dialog" aria-modal="true" aria-labelledby="add-memory-title">
          <div className="popup">
            <h2 id="add-memory-title">Add Memory</h2>
            <p>Add persistent facts, user preferences, or workspace constraints for the AI.</p>

            <input
              type="text"
              placeholder="Example: User prefers dark mode and TypeScript strictly"
              value={memoryText}
              onChange={(e) => setMemoryText(e.target.value)}
              autoFocus
            />

            <select
              value={memoryCategory}
              onChange={(e) => setMemoryCategory(e.target.value)}
              style={{
                width: '100%',
                padding: '0.75rem',
                marginBottom: '0.8rem',
                border: '1px solid var(--border)',
                borderRadius: '7px',
                background: 'var(--surface)',
                color: 'var(--text-primary)',
                outline: 'none',
              }}
            >
              <option value="Preferences">Preferences</option>
              <option value="Context">Context</option>
              <option value="System">System</option>
              <option value="Security">Security</option>
            </select>

            <div className="popup-actions">
              <button
                className="delete-button"
                type="button"
                onClick={() => {
                  setMemoryText('')
                  setShowMemoryForm(false)
                }}
              >
                Cancel
              </button>
              <button
                className="add-button popup-add"
                type="button"
                onClick={addMemory}
              >
                Add Memory
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
