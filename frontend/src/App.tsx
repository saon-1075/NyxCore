import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AppShell } from '@/components/layout/AppShell'
import DashboardPage from '@/pages/DashboardPage'
import ScanResultsPage from '@/pages/ScanResultsPage'
import ScanDetailPage from '@/pages/ScanDetailPage'
import SuspiciousFilesPage from '@/pages/SuspiciousFilesPage'
import DuplicateFilesPage from '@/pages/DuplicateFilesPage'
import QuarantinePage from '@/pages/QuarantinePage'
import SchedulerPage from '@/pages/SchedulerPage'
import AnalyticsPage from '@/pages/AnalyticsPage'
import StartupPage from '@/pages/StartupPage'
import ChatPage from '@/pages/ChatPage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 5000,
    },
  },
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="scans" element={<ScanResultsPage />} />
            <Route path="scans/:scanId" element={<ScanDetailPage />} />
            <Route path="suspicious" element={<SuspiciousFilesPage />} />
            <Route path="duplicates" element={<DuplicateFilesPage />} />
            <Route path="quarantine" element={<QuarantinePage />} />
            <Route path="scheduler" element={<SchedulerPage />} />
            <Route path="analytics" element={<AnalyticsPage />} />
            <Route path="startup" element={<StartupPage />} />
            <Route path="ai" element={<ChatPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
