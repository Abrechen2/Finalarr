import { CalendarDays, CirclePlay, FileQuestion, ArrowDownRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { airTime, relativeTime } from '../lib/format'
import { isSeasonFinale } from '../lib/episodes'
import type { SeriesDetail } from '../lib/types'
import type { seriesHighlights } from '../lib/seriesHighlights'

type Summary = ReturnType<typeof seriesHighlights>
export function SeriesHighlights({ info, series }: { info: Summary; series: SeriesDetail }) {
  const { t, i18n } = useTranslation()
  const { next, gap, airing, playable } = info
  const minutes = (series.details?.runtime ?? 0) * playable.length
  const hours = Math.floor(minutes / 60)
  const time = hours
    ? t('focus.hours', { hours, minutes: minutes % 60 })
    : t('focus.minutes', { minutes })
  const cards = [
    next && {
      item: next,
      icon: CirclePlay,
      tone: 'text-accent',
      label: t(info.started ? 'focus.continue' : 'focus.start'),
      hint: t('focus.ready', { count: playable.length }) + (minutes ? ' · ' + time : ''),
    },
    gap && {
      item: gap,
      icon: FileQuestion,
      tone: 'text-sky',
      label: t(info.waitingFor?.code === gap.code ? 'focus.blocked' : 'focus.gap'),
      hint:
        info.gaps.length > 1
          ? t('view.missing', { count: info.gaps.length })
          : t('episode.missing'),
    },
    airing && {
      item: airing,
      icon: CalendarDays,
      tone: 'text-gold',
      label: t(isSeasonFinale(airing.episode) ? 'focus.finale' : 'focus.nextAir'),
      hint:
        airTime(airing.episode.air_date!, i18n.language) +
        ' · ' +
        relativeTime(airing.episode.air_date!, i18n.language),
    },
  ].filter((c) => c !== undefined)
  if (!cards.length) return null
  return (
    <div className="mb-4 grid gap-2 min-[740px]:grid-cols-[repeat(auto-fit,minmax(182px,1fr))]">
      {cards.map(({ item, icon: Icon, label, tone, hint }) => (
        <a
          key={label}
          href={'#episode-' + item.code}
          className="group flex min-w-0 items-center gap-3 rounded-card border border-line bg-surface px-4 py-2 sm:py-3 hover:border-accent focus-visible:ring-2 focus-visible:ring-accent"
        >
          <Icon size={21} className={'shrink-0 ' + tone} aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <span className="text-sm font-bold">{label}</span>
              <b className={'font-mono text-sm ' + tone}>{item.code}</b>
            </div>
            <p className="mt-1 text-xs text-muted">{hint}</p>
          </div>
          <ArrowDownRight
            aria-hidden="true"
            size={16}
            className="shrink-0 text-muted group-hover:text-accent"
          />
        </a>
      ))}
    </div>
  )
}
