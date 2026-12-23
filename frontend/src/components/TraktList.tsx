import { Poster } from './Poster'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'
import { apiFetch, errorText } from '../lib/api'
import { rememberScroll, useRestoreScroll } from '../lib/scroll'

interface Show {
  trakt: number | null
  user: string
  user_id: number
  title: string
  ids: number[]
}
export function TraktList({ user, search }: { user: string; search: string }) {
  const { t } = useTranslation()
  const location = useLocation()
  const from = location.pathname + location.search
  const list = useQuery({
    queryKey: ['trakt-list'],
    queryFn: () =>
      apiFetch<{ shows: Show[]; posters?: Record<number, string | null> }>(
        '/api/v1/media-servers/trakt/watchlist',
      ),
  })
  useRestoreScroll(from, list.isSuccess)
  const shows = list.data?.shows.filter((s) => !user || String(s.user_id) === user) ?? []
  if (list.error) return <p role="alert">{errorText(t, list.error)}</p>
  if (!list.data) return null
  if (!shows.length)
    return (
      <Link className="text-accent underline" to="/settings?tab=media">
        {t('view.noList')}
      </Link>
    )
  const filtered = shows.filter((s) => s.title.toLowerCase().includes(search.trim().toLowerCase()))
  if (!filtered.length) return <p className="text-sm text-muted">{t('tracker.none')}</p>
  return (
    <>
      {[true, false].map((local) => {
        const rows = filtered.filter((s) => Boolean(s.ids.length) === local)
        return (
          rows.length > 0 && (
            <section
              key={String(local)}
              className="mb-4 rounded-card border border-line bg-surface p-4"
            >
              <h2 className="mb-3 font-bold">
                {t(local ? 'view.library' : 'view.outside')} · {rows.length}
              </h2>
              <ul>
                {rows.map((s) => (
                  <li
                    key={s.user_id + '-' + s.trakt}
                    className="flex flex-wrap items-center justify-between gap-2 border-t border-line py-3 text-sm"
                  >
                    {local ? (
                      s.ids.map((id) => (
                        <Link
                          className="flex items-center gap-3 font-medium hover:text-accent"
                          key={id}
                          to={'/series/' + id}
                          state={{ from }}
                          onClick={() => rememberScroll(from)}
                        >
                          <Poster url={list.data?.posters?.[id] ?? null} />
                          <span>
                            {s.title}
                            {s.ids.length > 1 ? ' #' + id : ''}
                          </span>
                        </Link>
                      ))
                    ) : !s.trakt ? (
                      <span>{s.title}</span>
                    ) : (
                      <a
                        href={'https://trakt.tv/shows/' + s.trakt}
                        target="_blank"
                        rel="noreferrer"
                        className="text-accent"
                      >
                        {s.title} ↗
                      </a>
                    )}
                    <span className="text-muted">{s.user}</span>
                  </li>
                ))}
              </ul>
            </section>
          )
        )
      })}
    </>
  )
}
