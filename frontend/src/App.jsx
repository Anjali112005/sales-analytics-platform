import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { session } from './lib/api'
import AuthPage from './pages/AuthPage.jsx'
import HomePage from './pages/HomePage.jsx'
import PreparePage from './pages/PreparePage.jsx'
import { Loading } from './components/ui.jsx'

// Plotly is large, so it only loads when a dashboard is opened.
const DashboardPage = lazy(() => import('./pages/DashboardPage.jsx'))

const Private = ({ children }) => (session.get() ? children : <Navigate to="/login" replace />)

export default function App() {
  return (
    <Suspense fallback={<Loading text="Opening the dashboard" />}>
      <Routes>
        <Route path="/login" element={<AuthPage />} />
        <Route path="/signup" element={<AuthPage />} />
        <Route path="/" element={<Private><HomePage /></Private>} />
        <Route path="/data/:id" element={<Private><PreparePage /></Private>} />
        <Route path="/dashboard/:id" element={<Private><DashboardPage /></Private>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  )
}
