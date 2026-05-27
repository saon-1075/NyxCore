import client from './client'
import type { ScanRequest, ScanResult, FileEntry, CategoryBreakdown, RiskDistribution } from '@/types'

// ── Backend shapes (what the API actually returns) ────────────────────────────

interface BackendFinding {
  path: string
  size_bytes: number
  extension: string
  last_modified: string
  classification?: {
    category: string
    risk_score: number   // 0-100 int
    risk_level: string
    reasons: { rule_id: string; weight: number; message: string }[]
  }
}

interface BackendScan {
  id: string
  status: string
  root: string
  created_at: string
  started_at?: string
  completed_at?: string
  error?: string
  files_scanned: number
  bytes_scanned: number
  current_path: string
  summary?: {
    files_yielded: number
    bytes_seen: number
    by_category: Record<string, number>
    by_risk_level: Record<string, number>
    duration_seconds: number
    errors: number
  }
  top_findings: BackendFinding[]
  findings_truncated: boolean
}

// ── Adapter ───────────────────────────────────────────────────────────────────

function adaptFinding(f: BackendFinding): FileEntry {
  const c = f.classification
  return {
    path: f.path,
    size_bytes: f.size_bytes,
    extension: f.extension,
    is_hidden: false,
    modified_time: f.last_modified,
    risk_score: c ? c.risk_score / 100 : 0,
    risk_flags: c?.reasons?.map((r) => r.message) ?? [],
    category: c?.category ?? 'unknown',
  }
}

function adaptScan(job: BackendScan): ScanResult {
  const byRisk = job.summary?.by_risk_level ?? {}
  const riskDist: RiskDistribution = {
    low:      byRisk['low']      ?? 0,
    medium:   byRisk['medium']   ?? 0,
    high:     byRisk['high']     ?? 0,
    critical: byRisk['critical'] ?? 0,
  }

  const categoryBreakdown: CategoryBreakdown[] = Object.entries(
    job.summary?.by_category ?? {}
  ).map(([category, file_count]) => ({
    category,
    file_count,
    total_size_bytes: 0,
  }))

  const progressByStatus: Record<string, number> = {
    pending: 0, running: 0.5, completed: 1, failed: 1, cancelled: 1,
  }

  return {
    scan_id:           job.id,
    root_path:         job.root,
    status:            job.status as ScanResult['status'],
    progress:          progressByStatus[job.status] ?? 0,
    started_at:        job.started_at ?? job.created_at,
    completed_at:      job.completed_at,
    total_files:       job.summary?.files_yielded ?? 0,
    total_size_bytes:  job.summary?.bytes_seen ?? 0,
    files_scanned:     job.files_scanned ?? 0,
    bytes_scanned:     job.bytes_scanned ?? 0,
    current_path:      job.current_path ?? '',
    suspicious_files:  (job.top_findings ?? []).map(adaptFinding),
    category_breakdown: categoryBreakdown,
    risk_distribution:  riskDist,
    error_message:     job.error,
  }
}

// ── API calls ─────────────────────────────────────────────────────────────────

export const scansApi = {
  start: (req: ScanRequest) =>
    client
      .post<BackendScan>('/scan', { root: req.root_path })
      .then((r) => adaptScan(r.data)),

  get: (scanId: string) =>
    client.get<BackendScan>(`/scan/${scanId}`).then((r) => adaptScan(r.data)),

  list: () =>
    client.get<BackendScan[]>('/scan').then((r) => r.data.map(adaptScan)),

  cancel: (scanId: string) =>
    client.post<BackendScan>(`/scan/${scanId}/cancel`).then((r) => adaptScan(r.data)),
}
