import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { apiFetch, errorText } from '../lib/api'
import { pad } from '../lib/episodes'
import type { SeasonDetail, SeriesDetail, WatchState } from '../lib/types'
import { EpisodeGrid } from './EpisodeGrid'

const BUTTON = 'rounded-control border border-line px-2.5 py-1 text-xs hover:border-accent'
const ITEM = 'w-full rounded-control px-2 py-1 text-left text-sm hover:bg-bg disabled:opacity-60'

/** The episode grid with watched marks; with a media server connected, the whole season
 *  can be marked from the row above it, and a click on an episode opens a small menu
 *  right at that episode. Corrections are per person. */
export function WatchCorrector({ series, season }: { series: SeriesDetail; season: SeasonDetail }) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const watch = series.watch
  const viewers = watch?.viewers ?? []
  const [selected, setSelected] = useState<number | undefined>()
  const [userId, setUserId] = useState<number | undefined>(viewers[0]?.id)
  const menuRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const menu = menuRef.current
    if (!menu) return
    const { right } = menu.getBoundingClientRect()
    menu.style.left = Math.min(0, window.innerWidth - right - 16) + 'px'
  }, [selected])
  const names = Object.fromEntries(viewers.map((v) => [v.id, v.name]))
  const watched = Object.fromEntries(
    Object.entries(watch?.episodes ?? {}).map(([key, ids]) => [
      key,
      ids.map((id) => names[id] ?? '?'),
    ]),
  )
  const correct = useMutation({
    mutationFn: (body: { episodes: [number, number][]; watched: boolean | null }) =>
      apiFetch<WatchState>(`/api/v1/series/${series.id}/watched`, {
        method: 'POST',
        body: JSON.stringify({ user_id: userId, ...body }),
      }),
    onSuccess: (state) => {
      client.setQueryData<SeriesDetail>(['series', 'detail', series.id], (old) =>
        old ? { ...old, watch: state } : old,
      )
      setSelected(undefined)
    },
  })
  // The menu closes with Escape or a click outside it and its episode (the episode
  // button itself toggles it).
  useEffect(() => {
    if (selected === undefined) return
    const close = (event: Event) => {
      if (
        event instanceof KeyboardEvent
          ? event.key === 'Escape'
          : !menuRef.current?.parentElement?.contains(event.target as Node)
      )
        setSelected(undefined)
    }
    document.addEventListener('keydown', close)
    document.addEventListener('mousedown', close)
    return () => {
      document.removeEventListener('keydown', close)
      document.removeEventListener('mousedown', close)
    }
  }, [selected])
  const interactive = Boolean(watch?.enabled && viewers.length && userId !== undefined)
  const numbers = season.episodes.map((e) => e.number)
  const pairs = (list: number[]): [number, number][] => list.map((n) => [season.number, n])
  const key = selected !== undefined ? `${season.number}x${selected}` : ''
  const title =
    selected !== undefined
      ? t('watch.correctTitle', { s: pad(season.number), e: pad(selected) })
      : ''
  const menu = selected !== undefined && (
    <div
      ref={menuRef}
      role="group"
      aria-label={title}
      className="absolute left-0 top-full z-20 mt-1 flex w-48 flex-col gap-0.5 rounded-card border border-line bg-surface p-1.5 shadow-lg"
    >
      <p className="px-2 pb-1 text-xs font-bold">{title}</p>
      <button
        type="button"
        className={ITEM}
        disabled={correct.isPending}
        onClick={() => correct.mutate({ episodes: pairs([selected]), watched: true })}
      >
        {t('watch.markWatched')}
      </button>
      <button
        type="button"
        className={ITEM}
        disabled={correct.isPending}
        onClick={() => correct.mutate({ episodes: pairs([selected]), watched: false })}
      >
        {t('watch.markUnwatched')}
      </button>
      <button
        type="button"
        className={ITEM}
        disabled={correct.isPending}
        onClick={() =>
          correct.mutate({ episodes: pairs(numbers.filter((n) => n <= selected)), watched: true })
        }
      >
        {t('watch.markUpTo')}
      </button>
      {watch?.corrected.includes(key) && (
        <button
          type="button"
          className={ITEM}
          disabled={correct.isPending}
          onClick={() => correct.mutate({ episodes: pairs([selected]), watched: null })}
        >
          {t('watch.undo')}
        </button>
      )}
    </div>
  )
  return (
    <>
      <EpisodeGrid
        season={season.number}
        episodes={season.episodes}
        partStarts={season.parts.slice(1).map((p) => p.from)}
        watched={watched}
        markedThrough={watch?.watched_through}
        corrected={watch?.corrected}
        selected={selected}
        onSelect={interactive ? (n) => setSelected(n === selected ? undefined : n) : undefined}
        menu={interactive ? menu : undefined}
      />
      {interactive && (
        <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
          {viewers.length > 1 && (
            <label className="flex items-center gap-1 text-xs text-muted">
              {t('watch.correctFor')}
              <select
                value={userId}
                onChange={(e) => setUserId(Number(e.target.value))}
                className="rounded-control border border-line bg-bg px-1 py-0.5 text-sm text-ink"
              >
                {viewers.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button
            type="button"
            className={BUTTON}
            disabled={correct.isPending}
            onClick={() => correct.mutate({ episodes: pairs(numbers), watched: true })}
          >
            {t('watch.markSeason')}
          </button>
          <button
            type="button"
            className={BUTTON}
            disabled={correct.isPending}
            onClick={() => correct.mutate({ episodes: pairs(numbers), watched: false })}
          >
            {t('watch.unmarkSeason')}
          </button>
          <span className="text-xs text-muted">{t('watch.correctHint')}</span>
        </div>
      )}
      {Boolean(correct.data?.write_back?.length) && (
        <p role="alert" className="mt-2 text-sm text-bad">
          {t('media.writeBackProblem', { problems: correct.data?.write_back?.join('; ') })}
        </p>
      )}
      {correct.isError && <p className="mt-2 text-sm text-bad">{errorText(t, correct.error)}</p>}
    </>
  )
}
