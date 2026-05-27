import client from './client'
import type { StartupAnalysisResult, StartupFilteredResult } from '@/types'

export const startupApi = {
  analyze: () =>
    client.get<StartupAnalysisResult>('/startup/analyze').then((r) => r.data),

  results: () =>
    client.get<StartupAnalysisResult>('/startup/results').then((r) => r.data),

  heavy: (threshold = 0.55) =>
    client.get<StartupFilteredResult>('/startup/heavy', { params: { threshold } }).then((r) => r.data),

  suspicious: (threshold = 0.40) =>
    client.get<StartupFilteredResult>('/startup/suspicious', { params: { threshold } }).then((r) => r.data),
}
