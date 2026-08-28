import { createBrowserRouter, Navigate } from 'react-router-dom'
import { MainLayout } from '../layouts/MainLayout'
import { Artifacts } from '../pages/Artifacts'
import { Assistant } from '../pages/Assistant'
import { Dashboard } from '../pages/Dashboard'
import { Documents } from '../pages/Documents'
import { Settings } from '../pages/Settings'
import { Tasks, TaskDetail } from '../pages/Tasks'
import { Login } from '../pages/Login'

export const router = createBrowserRouter([
  { path: '/login', element: <Login /> },
  {
    element: <MainLayout />,
    children: [
      { index: true, element: <Dashboard /> },
      { path: 'assistant', element: <Assistant /> },
      { path: 'documents', element: <Documents /> },
      { path: 'tasks', element: <Tasks /> },
      { path: 'tasks/:taskId', element: <TaskDetail /> },
      { path: 'artifacts', element: <Artifacts /> },
      { path: 'settings', element: <Settings /> },
      // Catch-all redirect
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
])
