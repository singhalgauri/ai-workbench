

import { NavLink } from 'react-router-dom'

const navigation = [
  { label: 'Dashboard', path: '/', icon: '◈' },
  { label: 'Assistant', path: '/assistant', icon: '✦' },
  { label: 'Documents', path: '/documents', icon: '▤' },
  { label: 'Tasks', path: '/tasks', icon: '✓' },
  { label: 'Artifacts', path: '/artifacts', icon: '◇' },
  { label: 'Cookbook', path: '/cookbook', icon: '⊞' },
]

export function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-mark">S</span>
        Enclave AI
      </div>

      <p className="workspace-label">Workspace</p>
      <nav aria-label="Main navigation">
        <ul className="nav-list">
          {navigation.map((item) => (
            <li key={item.path}>
              <NavLink
                className={({ isActive }) =>
                  `nav-link${isActive ? ' active' : ''}`
                }
                end={item.path === '/'}
                to={item.path}
              >
                <span className="nav-icon" aria-hidden="true">
                  {item.icon}
                </span>
                {item.label}
              </NavLink>
            </li>
          ))}
          <li>
            <NavLink
              className={({ isActive }) =>
                `nav-link${isActive ? ' active' : ''}`
              }
              to="/settings"
            >
              <span className="nav-icon" aria-hidden="true">
                ⚙
              </span>
              Settings
            </NavLink>
          </li>
        </ul>
      </nav>

      <div className="sidebar-footer">
        <div className="user-card">
          <span className="avatar">AS</span>
          <div>
            <p className="user-name">AirWind Iyer

            </p>
            <p className="user-role">Workspace admin</p>
          </div>
        </div>
      </div>
    </aside>
  )
}
