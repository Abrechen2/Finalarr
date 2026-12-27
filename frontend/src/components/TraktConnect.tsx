import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQueryClient } from '@tanstack/react-query'
import { apiFetch, errorText } from '../lib/api'

type Device = { ticket: string; user_code: string; url: string; interval: number; expires: number }
type Preview = {
  ticket: string
  name: string
  matched: string[]
  episodes: number
  missing: string[]
  listed: number
}
// Must match the redirect URI the backend sends when it renews a login.
const REDIRECT_URI = 'urn:ietf:wg:oauth:2.0:oob'
const button =
  'rounded-control bg-accent px-3 py-2 text-sm font-bold text-on-accent disabled:opacity-60'
const post = <T,>(action: string, body: object, signal?: AbortSignal) =>
  apiFetch<T>('/api/v1/media-servers/trakt/' + action, {
    method: 'POST',
    body: JSON.stringify(body),
    signal,
  })

export function TraktConnect() {
  const { t } = useTranslation()
  const client = useQueryClient()
  const [device, setDevice] = useState<Device>()
  const [preview, setPreview] = useState<Preview>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [follow, setFollow] = useState(false)
  const [done, setDone] = useState(false)
  useEffect(() => {
    if (!device) return
    const abort = new AbortController()
    let interval = device.interval * 1000
    async function poll() {
      if (!device) return
      if (Date.now() >= device.expires * 1000) {
        setError(t('view.expired'))
        setDevice(undefined)
        return
      }
      try {
        const data = await post<Preview | { pending: true; slow?: boolean }>(
          'preview',
          { ticket: device.ticket },
          abort.signal,
        )
        if (abort.signal.aborted) return
        if ('pending' in data) {
          if (data.slow) interval += 5000
          timer = setTimeout(poll, interval)
          return
        }
        setDevice(undefined)
        setPreview(data)
      } catch (e) {
        if (!abort.signal.aborted) {
          setError(errorText(t, e))
          setDevice(undefined)
        }
      }
    }
    let timer = setTimeout(poll, interval)
    return () => {
      clearTimeout(timer)
      abort.abort()
    }
  }, [device, t])
  return (
    <details className="rounded-card border border-line bg-surface p-4 text-sm">
      <summary className="cursor-pointer font-bold">{t('view.connect')}</summary>
      <p className="my-3 text-muted">{t('view.readOnly')}</p>
      {error && (
        <p role="alert" className="text-bad">
          {error}
        </p>
      )}
      {done && (
        <p role="status" className="my-2 text-ok">
          {t('view.linked')}
        </p>
      )}
      {device ? (
        <p role="status">
          {t('view.activate')}{' '}
          <a href={device.url} target="_blank" rel="noreferrer" className="text-accent underline">
            {device.url}
          </a>{' '}
          <strong className="font-mono text-lg">{device.user_code}</strong>
        </p>
      ) : preview ? (
        <div className="grid gap-3">
          <strong>{preview.name}</strong>
          <p>
            {t('view.preview', {
              shows: preview.matched.length,
              episodes: preview.episodes,
              listed: preview.listed,
            })}
          </p>
          <details>
            <summary>{t('view.matches')}</summary>
            {preview.matched.join(' · ')}
          </details>
          {preview.missing.length > 0 && (
            <details>
              <summary>
                {t('view.unmatched')} ({preview.missing.length})
              </summary>
              {preview.missing.join(' · ')}
            </details>
          )}
          <label>
            <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} />{' '}
            {t('view.follow')}
          </label>
          <button
            disabled={busy}
            className={button}
            onClick={async () => {
              setBusy(true)
              setError('')
              try {
                await post('confirm', { ticket: preview.ticket, follow })
                setPreview(undefined)
                setFollow(false)
                setDone(true)
                await client.invalidateQueries()
              } catch (e) {
                setError(errorText(t, e))
              } finally {
                setBusy(false)
              }
            }}
          >
            {t('view.import')}
          </button>
        </div>
      ) : (
        <form
          className="grid max-w-md gap-3"
          onSubmit={async (e) => {
            e.preventDefault()
            const form = e.currentTarget
            setDone(false)
            setError('')
            setBusy(true)
            try {
              setDevice(await post<Device>('device', Object.fromEntries(new FormData(form))))
              form.reset()
            } catch (e) {
              setError(errorText(t, e))
            } finally {
              setBusy(false)
            }
          }}
        >
          <a
            className="text-accent underline"
            target="_blank"
            rel="noreferrer"
            href="https://developer.trakt.tv/apps/new"
          >
            {t('view.register')}
          </a>
          <dl className="grid gap-1 text-muted">
            <dt className="font-bold">Redirect URIs</dt>
            <dd>
              <code className="select-all break-all">{REDIRECT_URI}</code>
              <p>{t('view.redirectHint')}</p>
            </dd>
            <dt className="font-bold">Allowed origins</dt>
            <dd>{t('view.originsHint')}</dd>
          </dl>
          {['client_id', 'client_secret'].map((key, i) => (
            <label key={key}>
              {i ? t('view.secret') : 'Client ID'}
              <input
                autoComplete="off"
                className="block w-full rounded-control border border-line bg-bg p-2"
                required={!i}
                name={key}
                type={i ? 'password' : 'text'}
              />
            </label>
          ))}
          <button disabled={busy} className={button}>
            {t('view.code')}
          </button>
        </form>
      )}
      {(preview || device) && (
        <button
          disabled={busy}
          className="mt-3 text-muted"
          onClick={() => {
            setPreview(undefined)
            setDevice(undefined)
            setFollow(false)
            setError('')
          }}
        >
          {t('view.cancel')}
        </button>
      )}
    </details>
  )
}
