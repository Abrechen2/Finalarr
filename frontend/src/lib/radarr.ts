import { useQuery } from '@tanstack/react-query'
import { apiFetch } from './api'

export interface RadarrView {
  id: number
  name: string
  url: string
  api_key: string
  enabled: boolean
  last_sync_at: string | null
  last_error: string | null
  collections: number
  complete: number
}

export function useRadarr() {
  return useQuery({
    queryKey: ['radarr'],
    queryFn: () => apiFetch<RadarrView[]>('/api/v1/radarr'),
  })
}
