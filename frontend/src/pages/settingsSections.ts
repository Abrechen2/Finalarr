import { useSearchParams } from 'react-router'
export const groups = [
  ['general', ['appearance']],
  ['connections', ['sonarr', 'media', 'sources']],
  ['automation', ['rules', 'calendar']],
  ['notifications', ['channels']],
  ['system', ['system']],
] as const

export type SettingsTab = (typeof groups)[number][1][number]
export const tabs: readonly SettingsTab[] = groups.flatMap(([, items]) => [...items])
export const labels: Record<SettingsTab, string> = {
  sonarr: 'settings.tabSonarr',
  media: 'settingsNav.media',
  sources: 'settings.tabSources',
  channels: 'settings.tabChannels',
  rules: 'settings.tabRules',
  calendar: 'settings.tabCalendar',
  appearance: 'settings.tabAppearance',
  system: 'settingsNav.status',
}

export function useSettingsTab() {
  const [params] = useSearchParams()
  return tabs.find((tab) => tab === params.get('tab')) ?? 'appearance'
}
