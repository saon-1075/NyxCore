// ── Scan ─────────────────────────────────────────────────────────────────────

export type ScanStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'

export interface ScanRequest {
  root_path: string
  min_file_size_mb?: number
  excluded_extensions?: string[]
}

export interface FileEntry {
  path: string
  size_bytes: number
  extension: string
  is_hidden: boolean
  modified_time: string
  risk_score: number
  risk_flags: string[]
  category: string
}

export interface CategoryBreakdown {
  category: string
  file_count: number
  total_size_bytes: number
}

export interface RiskDistribution {
  low: number
  medium: number
  high: number
  critical: number
}

export interface ScanResult {
  scan_id: string
  root_path: string
  status: ScanStatus
  progress: number
  started_at: string
  completed_at?: string
  total_files: number
  total_size_bytes: number
  // Live counters populated while status === 'running'
  files_scanned: number
  bytes_scanned: number
  current_path: string
  suspicious_files: FileEntry[]
  category_breakdown: CategoryBreakdown[]
  risk_distribution: RiskDistribution
  error_message?: string
}

// ── Quarantine ───────────────────────────────────────────────────────────────

export interface QuarantineEntry {
  quarantine_id: string
  original_path: string
  quarantined_at: string
  size_bytes: number
  risk_score: number
  risk_flags: string[]
  status: 'quarantined' | 'restored' | 'deleted'
}

// ── Duplicates ───────────────────────────────────────────────────────────────

export interface DuplicateFile {
  path: string
  size_bytes: number
  modified_time: string
}

export interface DuplicateGroup {
  hash: string
  file_size_bytes: number
  file_count: number
  wasted_bytes: number
  files: DuplicateFile[]
}

export interface DuplicateScanSummary {
  total_duplicate_groups: number
  total_duplicate_files: number
  total_wasted_bytes: number
  scan_duration_seconds: number
}

export interface DuplicateScanResult {
  scan_id: string
  root_path: string
  status: ScanStatus
  started_at: string
  completed_at?: string
  groups: DuplicateGroup[]
  summary: DuplicateScanSummary
  error_message?: string
}

// ── Scheduler ────────────────────────────────────────────────────────────────

export type TaskType = 'scan' | 'duplicate_scan'
export type ScheduleType = 'interval' | 'cron' | 'daily' | 'weekly'
export type JobStatus = 'active' | 'paused' | 'disabled'
export type RunStatus = 'running' | 'completed' | 'failed' | 'skipped'

export interface ScheduleConfig {
  hours?: number
  minutes?: number
  seconds?: number
  expression?: string
  hour?: number
  minute?: number
  day_of_week?: string
}

export interface TaskConfig {
  root?: string
  skip_hidden?: boolean
  use_default_protected_paths?: boolean
  extra_protected_paths?: string[]
  classify?: boolean
  max_depth?: number
  min_size_bytes?: number
  paths?: string[]
  threshold_pct?: number
}

export interface ScheduledJob {
  id: string
  name: string
  task_type: TaskType
  schedule_type: ScheduleType
  schedule_config: Record<string, unknown>
  task_config: Record<string, unknown>
  status: JobStatus
  created_at: string
  next_run?: string
  last_run?: string
  recent_runs: RunHistoryEntry[]
}

export interface RunHistoryEntry {
  id: string
  job_id: string
  triggered_by: string
  status: RunStatus
  started_at: string
  finished_at?: string
  error?: string
}

// ── Startup ──────────────────────────────────────────────────────────────────

export type StartupLocation =
  | 'HKCU\\Run' | 'HKCU\\RunOnce'
  | 'HKLM\\Run' | 'HKLM\\RunOnce' | 'HKLM\\Run (WOW64)'
  | 'Startup Folder (User)' | 'Startup Folder (All Users)'
  | 'Scheduled Task' | 'Unknown'

export type StartupCategory =
  | 'System Critical' | 'Productivity' | 'Background Utility'
  | 'Suspicious' | 'Heavy Startup' | 'Optional' | 'Unknown'

export type ImpactLevel = 'high' | 'medium' | 'low' | 'minimal'

export interface StartupEntry {
  entry_id: string
  name: string
  raw_command: string
  executable_path: string
  arguments: string
  location: StartupLocation
  is_enabled: boolean
  publisher: string | null
  file_size_bytes: number | null
  file_exists: boolean
  impact_score: number
  impact_level: ImpactLevel
  risk_score: number
  risk_flags: string[]
  is_system_critical: boolean
  category: StartupCategory
  recommendation: string
  recommendation_reason: string
}

export interface StartupSummary {
  total_entries: number
  heavy_count: number
  suspicious_count: number
  system_critical: number
  optional_count: number
  analyzed_at: string | null
}

export interface StartupAnalysisResult {
  summary: StartupSummary
  entries: StartupEntry[]
}

export interface StartupFilteredResult {
  count: number
  entries: StartupEntry[]
}

// ── UI helpers ───────────────────────────────────────────────────────────────

export interface NavItem {
  label: string
  path: string
  icon: string
}
