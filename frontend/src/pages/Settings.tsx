import { useState } from 'react'

type Memory = {
  id: number
  text: string
  enabled: boolean
}

type Skill = {
  id: number
  name: string
  description: string
  enabled: boolean
}

const initialMemories: Memory[] = [
  {
    id: 1,
    text: 'User prefers Python for AI projects',
    enabled: true,
  },
  {
    id: 2,
    text: 'User is working on AI projects',
    enabled: true,
  },
  {
    id: 3,
    text: 'User prefers concise responses',
    enabled: false,
  },
]

const initialSkills: Skill[] = [
  {
    id: 1,
    name: 'Web Research',
    description: 'Search and summarize information',
    enabled: true,
  },
  {
    id: 2,
    name: 'Code Analysis',
    description: 'Analyze and explain source code',
    enabled: true,
  },
  {
    id: 3,
    name: 'Document Analysis',
    description: 'Analyze uploaded documents',
    enabled: false,
  },
]

export function Settings() {
  const [memories, setMemories] = useState(initialMemories)
  const [skills, setSkills] = useState(initialSkills)

  const [showMemoryForm, setShowMemoryForm] = useState(false)
  const [showSkillForm, setShowSkillForm] = useState(false)

  const [memoryText, setMemoryText] = useState('')
  const [skillName, setSkillName] = useState('')
  const [skillDescription, setSkillDescription] = useState('')

  const toggleMemory = (id: number) => {
    setMemories((current) =>
      current.map((memory) =>
        memory.id === id
          ? { ...memory, enabled: !memory.enabled }
          : memory,
      ),
    )
  }

  const toggleSkill = (id: number) => {
    setSkills((current) =>
      current.map((skill) =>
        skill.id === id
          ? { ...skill, enabled: !skill.enabled }
          : skill,
      ),
    )
  }

  const deleteMemory = (id: number) => {
    setMemories((current) =>
      current.filter((memory) => memory.id !== id),
    )
  }

  const deleteSkill = (id: number) => {
    setSkills((current) =>
      current.filter((skill) => skill.id !== id),
    )
  }

  // ADD MEMORY
  const addMemory = () => {
    if (!memoryText.trim()) return

    const newMemory: Memory = {
      id: Date.now(),
      text: memoryText,
      enabled: true,
    }

    setMemories((current) => [...current, newMemory])
    setMemoryText('')
    setShowMemoryForm(false)
  }

  // ADD SKILL
  const addSkill = () => {
    if (!skillName.trim() || !skillDescription.trim()) return

    const newSkill: Skill = {
      id: Date.now(),
      name: skillName,
      description: skillDescription,
      enabled: true,
    }

    setSkills((current) => [...current, newSkill])
    setSkillName('')
    setSkillDescription('')
    setShowSkillForm(false)
  }

  return (
    <>
      <p className="page-kicker">Configure</p>

      <h1 className="page-title">Settings</h1>

      <p className="page-description">
        Manage workspace preferences, access, and integrations.
      </p>

      <div className="memory-skills-container">

        {/* ================= MEMORIES ================= */}

        <section className="memory-skills-card">

          <div className="memory-skills-header">
            <div>
              <p className="memory-skills-kicker">MEMORY</p>

              <h2>Memories</h2>

              <p>
                Information the AI can remember about your workspace.
              </p>
            </div>

            
          </div>

          <div className="feature-list">

            {memories.map((memory) => (
              <div className="feature-item" key={memory.id}>

                <div className="feature-item-content">

                  

                  <div>
                    <h3>{memory.text}</h3>

                    <span
                      className={
                        memory.enabled
                          ? 'status enabled'
                          : 'status disabled'
                      }
                    >
                      {memory.enabled ? 'Enabled' : 'Disabled'}
                    </span>
                  </div>

                </div>

                <div className="item-actions">

                  <button
                    className="toggle-button"
                    onClick={() => toggleMemory(memory.id)}
                  >
                    {memory.enabled ? 'ON' : 'OFF'}
                  </button>

                  <button
                    className="delete-button"
                    onClick={() => deleteMemory(memory.id)}
                  >
                    Delete
                  </button>

                </div>

              </div>
            ))}

          </div>

          <button
            className="add-button"
            onClick={() => setShowMemoryForm(true)}
          >
            + Add Memory
          </button>

        </section>


        {/* ================= SKILLS ================= */}

        <section className="memory-skills-card">

          <div className="memory-skills-header">

            <div>
              <p className="memory-skills-kicker">
                CAPABILITIES
              </p>

              <h2>Skills</h2>

              <p>
                Skills that are available to the AI Workbench.
              </p>
            </div>

            

          </div>

          <div className="feature-list">

            {skills.map((skill) => (
              <div className="feature-item" key={skill.id}>

                <div className="feature-item-content">

                  

                  <div>

                    <h3>{skill.name}</h3>

                    <p className="item-description">
                      {skill.description}
                    </p>

                    <span
                      className={
                        skill.enabled
                          ? 'status enabled'
                          : 'status disabled'
                      }
                    >
                      {skill.enabled ? 'Enabled' : 'Disabled'}
                    </span>

                  </div>

                </div>

                <div className="item-actions">

                  <button
                    className="toggle-button"
                    onClick={() => toggleSkill(skill.id)}
                  >
                    {skill.enabled ? 'ON' : 'OFF'}
                  </button>

                  <button
                    className="delete-button"
                    onClick={() => deleteSkill(skill.id)}
                  >
                    Delete
                  </button>

                </div>

              </div>
            ))}

          </div>

          <button
            className="add-button"
            onClick={() => setShowSkillForm(true)}
          >
            + Add Skill
          </button>

        </section>

      </div>


      {/* ================= ADD MEMORY POPUP ================= */}

      {showMemoryForm && (
        <div className="popup-overlay">

          <div className="popup">

            <h2>Add Memory</h2>

            <p>
              Add something you want the AI to remember.
            </p>

            <input
              type="text"
              placeholder="Example: User prefers C++"
              value={memoryText}
              onChange={(e) => setMemoryText(e.target.value)}
              autoFocus
            />

            <div className="popup-actions">

              <button
                className="delete-button"
                onClick={() => {
                  setMemoryText('')
                  setShowMemoryForm(false)
                }}
              >
                Cancel
              </button>

              <button
                className="add-button popup-add"
                onClick={addMemory}
              >
                Add Memory
              </button>

            </div>

          </div>

        </div>
      )}


      {/* ================= ADD SKILL POPUP ================= */}

      {showSkillForm && (
        <div className="popup-overlay">

          <div className="popup">

            <h2>Add Skill</h2>

            <p>
              Add a skill that the AI Workbench can use.
            </p>

            <input
              type="text"
              placeholder="Skill name"
              value={skillName}
              onChange={(e) => setSkillName(e.target.value)}
              autoFocus
            />

            <textarea
              placeholder="Skill description"
              value={skillDescription}
              onChange={(e) => setSkillDescription(e.target.value)}
              rows={4}
            />

            <div className="popup-actions">

              <button
                className="delete-button"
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
                onClick={addSkill}
              >
                Add Skill
              </button>

            </div>

          </div>

        </div>
      )}

    </>
  )
}