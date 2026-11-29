import { Check } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { startText } from '../lib/format'
import type { SeriesSummary, WaitingState } from '../lib/types'

// DESIGN.md: rose = airing, sky = waiting on the library or a date, gold = done,
// red = disputed; everything else stays quiet.
const NEXT_TONE: Partial<Record<WaitingState['key'], string>> = {
  airing: 'border-accent text-accent',
  count_unknown: 'border-accent text-accent',
  scheduled: 'border-sky text-sky',
  announced: 'border-sky text-sky',
  renewed_open: 'border-sky text-sky',
  missing: 'border-sky text-sky',
  disputed: 'border-bad text-bad',
  complete_no_sequel: 'border-gold text-gold',
  ended: 'border-gold text-gold',
}
const WATCH_TONE: Record<string, string> = {
  finished: 'border-gold text-gold',
  behind: 'border-accent text-accent',
}
const CHIP =
  'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs whitespace-nowrap'

/** Two short chips: what comes next for the series, and how far it was watched. */
export function SeriesChips({ series }: { series: SeriesSummary }) {
  const { t, i18n } = useTranslation()
  const waiting = series.waiting
  const chips = []
  if (waiting && waiting.key !== 'not_followed') {
    const sequel = waiting.sequel_title && ['announced', 'renewed_open'].includes(waiting.key)
    chips.push(
      <span
        key="next"
        title={t('card.nextLabel')}
        className={`${CHIP} ${NEXT_TONE[waiting.key] ?? 'border-line text-muted'}`}
      >
        {t(`card.next.${waiting.key}${sequel ? '_sequel' : ''}`, {
          season: waiting.season,
          have: waiting.have,
          expected: waiting.expected ?? '?',
          count: waiting.missing,
          date: waiting.first_air ? startText(waiting.first_air, i18n.language) : '',
        })}
      </span>,
    )
  }
  const state = series.watch_state
  if (state) {
    chips.push(
      <span
        key="watch"
        title={t('card.watchLabel')}
        className={`${CHIP} ${WATCH_TONE[state] ?? 'border-line text-muted'}`}
      >
        {state === 'finished' && <Check size={12} aria-hidden="true" />}
        {t(`card.watch.${state}`, {
          count: state === 'unknown' ? (series.watched ?? 0) : (series.unwatched ?? 0),
        })}
      </span>,
    )
  }
  return chips.length ? <div className="mt-1.5 flex flex-wrap gap-1.5">{chips}</div> : null
}
