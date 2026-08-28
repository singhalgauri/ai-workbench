/**
 * taskStore.ts — Zustand store for the "currently active task"
 *
 * When the Dashboard fires a task, it stores the resulting task_id here.
 * ActivityFeed reads it to start streaming the live execution timeline.
 */

import { create } from 'zustand'

interface TaskStore {
  currentTaskId: string | null
  setCurrentTaskId: (id: string | null) => void
}

export const useTaskStore = create<TaskStore>((set) => ({
  currentTaskId: null,
  setCurrentTaskId: (id) => set({ currentTaskId: id }),
}))
