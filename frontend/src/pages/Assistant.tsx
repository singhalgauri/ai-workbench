import { Navigate } from 'react-router-dom'

/** Assistant merged into Dashboard. Redirect so old links don't 404. */
export function Assistant() {
  return <Navigate to="/" replace />
}
