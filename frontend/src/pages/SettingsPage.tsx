import { SettingsNav, SettingsHeading } from './SettingsNav'
import { useSettingsTab } from './settingsSections'
import { CheckCircle2 } from 'lucide-react'
import { usePreference } from '../lib/preferences'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageTitle } from '../components/EmptyState'
import { CalendarSettings } from './CalendarSettings'
import { ChannelsSettings } from './ChannelsSettings'
import { InstancesSettings } from './InstancesSettings'
import { RadarrSettings } from './RadarrSettings'
import { MediaServersSettings } from './MediaServersSettings'
import { SystemSettings } from './SystemSettings'
import { RulesSettings } from './RulesSettings'
import { SourcesSettings } from './SourcesSettings'
import { LANGUAGES } from '../i18n'
import { THEMES, type Theme, applyTheme, storedTheme } from '../lib/theme'

const THEME_LABEL = { system: 'themeSystem', dark: 'themeDark', light: 'themeLight' } as const

function ThemeSample({ mode }: { mode: string }) {
  const dark = mode === 'dark'
  return (
    <span
      aria-hidden="true"
      className={`relative mb-2 flex h-16 overflow-hidden rounded-control border border-line ${dark ? 'bg-[#191628] text-[#eeeaf8]' : 'bg-[#f6f4fb] text-[#362e4c]'}`}
    >
      <span className="flex w-1/4 flex-col gap-1.5 border-r border-current/10 p-2">
        <span className="h-1 w-2/3 rounded-full bg-accent" />
        <span className="h-1 rounded-full bg-current/25" />
        <span className="h-1 rounded-full bg-current/25" />
      </span>
      <span className="flex flex-1 flex-col gap-2 p-2">
        <span className="h-1.5 w-1/2 rounded-full bg-current/70" />
        <span className="flex flex-1 items-end gap-1 rounded bg-current/10 p-1.5">
          <span className="h-1 flex-1 rounded-full bg-accent" />
          <span className="h-1 w-1/4 rounded-full bg-current/25" />
        </span>
      </span>
      {mode === 'system' && (
        <span className="absolute inset-0 bg-white mix-blend-difference [clip-path:polygon(55%_0,100%_0,100%_100%,35%_100%)]" />
      )}
    </span>
  )
}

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
      <div
        className={
          props.name === 'theme'
            ? 'grid max-w-xl grid-cols-1 gap-3 min-[580px]:grid-cols-3'
            : 'flex flex-wrap gap-2'
        }
      >
        {props.options.map((option) => (
          <label
            key={option}
            className={`cursor-pointer rounded-card border px-3 py-2 text-sm focus-within:ring-2 focus-within:ring-accent/50 ${
              props.value === option
                ? 'border-accent bg-accent/5 text-ink'
                : 'border-line text-muted'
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
            {props.name === 'theme' && <ThemeSample mode={option} />}
            <span className="flex items-center justify-between gap-1">
              {props.label(option)}
              {props.value === option && (
                <CheckCircle2 size={16} aria-hidden="true" className="shrink-0 text-accent" />
              )}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function ArrSettings() {
  return (
    <>
      <InstancesSettings />
      <RadarrSettings />
    </>
  )
}

const PANELS = {
  sonarr: ArrSettings,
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
  const tab = useSettingsTab()
  const Panel = PANELS[tab]
  return (
    <>
      <PageTitle>{t('settings.title')}</PageTitle>
      <div className="grid min-w-0 gap-5 min-[1050px]:grid-cols-[14rem_minmax(0,1fr)] min-[1050px]:items-start min-[1050px]:gap-0">
        <SettingsNav active={tab} />
        <div className="min-w-0 min-[1050px]:min-h-[34rem] min-[1050px]:border-l min-[1050px]:border-line min-[1050px]:pl-7">
          <div className="max-w-4xl [overflow-wrap:anywhere]">
            <SettingsHeading active={tab} />
            <Panel />
          </div>
        </div>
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
        <label className="flex items-start gap-3 border-t border-line pt-4 text-sm">
          <input
            className="mt-1 shrink-0"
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
