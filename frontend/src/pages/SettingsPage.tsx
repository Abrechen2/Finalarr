import { useSearchParams } from 'react-router'
import { usePreference } from '../lib/preferences'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageTitle } from '../components/EmptyState'
import { CalendarSettings } from './CalendarSettings'
import { ChannelsSettings } from './ChannelsSettings'
import { InstancesSettings } from './InstancesSettings'
import { MediaServersSettings } from './MediaServersSettings'
import { SystemSettings } from './SystemSettings'
import { RulesSettings } from './RulesSettings'
import { SourcesSettings } from './SourcesSettings'
import { LANGUAGES } from '../i18n'
import { THEMES, type Theme, applyTheme, storedTheme } from '../lib/theme'

const THEME_LABEL = { system: 'themeSystem', dark: 'themeDark', light: 'themeLight' } as const

function Choice<T extends string>(props: {
  legend: string
  name: string
  options: readonly T[]
  value: T
  label: (option: T) => string
  onChange: (option: T) => void
}) {
  return (
    <fieldset className="mb-6">
      <legend className="mb-2 text-sm font-medium">{props.legend}</legend>
      <div className="flex flex-wrap gap-2">
        {props.options.map((option) => (
          <label
            key={option}
            className={`cursor-pointer rounded-card border px-3 py-1.5 text-sm ${
              props.value === option ? 'border-accent text-ink' : 'border-line text-muted'
            }`}
          >
            <input
              type="radio"
              name={props.name}
              value={option}
              checked={props.value === option}
              onChange={() => props.onChange(option)}
              className="sr-only"
            />
            {props.label(option)}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

const TABS = [
  'sonarr',
  'media',
  'channels',
  'rules',
  'calendar',
  'sources',
  'appearance',
  'system',
] as const
const TAB_LABEL = {
  sonarr: 'settings.tabSonarr',
  media: 'settings.tabMedia',
  channels: 'settings.tabChannels',
  rules: 'settings.tabRules',
  calendar: 'settings.tabCalendar',
  sources: 'settings.tabSources',
  appearance: 'settings.tabAppearance',
  system: 'settings.tabSystem',
} as const
const PANELS = {
  sonarr: InstancesSettings,
  media: MediaServersSettings,
  channels: ChannelsSettings,
  rules: RulesSettings,
  calendar: CalendarSettings,
  sources: SourcesSettings,
  appearance: AppearanceSettings,
  system: SystemSettings,
}

export function SettingsPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((v) => v === params.get('tab')) ?? 'sonarr'
  const setTab = (tab: string) => setParams({ tab }, { replace: true })
  const Panel = PANELS[tab]
  return (
    <>
      <PageTitle>{t('settings.title')}</PageTitle>
      <select
        aria-label={t('settings.title')}
        className="mb-4 w-full rounded-control border border-line bg-surface p-3 min-[900px]:hidden"
        value={tab}
        onChange={(e) => setTab(e.target.value)}
      >
        {TABS.map((v) => (
          <option key={v} value={v}>
            {t(TAB_LABEL[v])}
          </option>
        ))}
      </select>
      <div
        role="tablist"
        className="mb-4 hidden flex-wrap gap-1 border-b border-line min-[900px]:flex"
      >
        {TABS.map((value) => (
          <button
            key={value}
            role="tab"
            type="button"
            aria-selected={tab === value}
            onClick={() => setTab(value)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${
              tab === value
                ? 'border-accent text-ink'
                : 'border-transparent text-muted hover:text-ink'
            }`}
          >
            {t(TAB_LABEL[value])}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        <Panel />
      </div>
    </>
  )
}

function AppearanceSettings() {
  const { t, i18n } = useTranslation()
  const [spoilers, setSpoilers] = usePreference('hideSpoilers', false)
  const [theme, setTheme] = useState<Theme>(storedTheme)

  return (
    <>
      <section className="rounded-card border border-line bg-surface p-6">
        <h2 className="mb-4 font-medium">{t('settings.appearance')}</h2>
        <Choice
          legend={t('settings.theme')}
          name="theme"
          options={THEMES}
          value={theme}
          label={(option) => t(`settings.${THEME_LABEL[option]}`)}
          onChange={(option) => {
            applyTheme(option)
            setTheme(option)
          }}
        />
        <Choice
          legend={t('settings.language')}
          name="language"
          options={LANGUAGES}
          value={i18n.language === 'en' ? 'en' : 'de'}
          label={(option) => (option === 'de' ? 'Deutsch' : 'English')}
          onChange={(option) => void i18n.changeLanguage(option)}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={spoilers}
            onChange={(e) => setSpoilers(e.target.checked)}
          />
          {t('view.spoilers')}
        </label>
      </section>
    </>
  )
}
