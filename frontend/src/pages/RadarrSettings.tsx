import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Toggle } from '../components/Toggle'
import { apiFetch, errorText } from '../lib/api'
import { formatDate } from '../lib/format'
import { type RadarrView, useRadarr } from '../lib/radarr'

const input = 'mt-1 w-full rounded-card border border-line bg-bg px-2 py-1.5 text-sm'
const button =
  'rounded-card border border-line px-3 py-1.5 text-sm text-muted hover:text-ink disabled:opacity-60'

function RadarrForm({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const [name, setName] = useState('Radarr')
  const [url, setUrl] = useState('')
  const [apiKey, setApiKey] = useState('')
  const body = () => JSON.stringify({ name, url, api_key: apiKey })
  const test = useMutation({
    mutationFn: () =>
      apiFetch<{ version: string }>('/api/v1/radarr/test', { method: 'POST', body: body() }),
  })
  const save = useMutation({
    mutationFn: () => apiFetch('/api/v1/radarr', { method: 'POST', body: body() }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['radarr'] })
      onDone()
    },
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate()
  }
  return (
    <form onSubmit={submit} className="mt-3 rounded-card border border-line p-4">
      <div className="grid gap-3 min-[600px]:grid-cols-3">
        <label className="text-sm">
          {t('instance.name')}
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            className={input}
          />
        </label>
        <label className="text-sm">
          {t('radarr.url')}
          <input
            value={url}
            placeholder={t('radarr.urlHint')}
            onChange={(e) => setUrl(e.target.value)}
            required
            className={input}
          />
        </label>
        <label className="text-sm">
          {t('instance.apiKey')}
          <input
            type="password"
            autoComplete="off"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            required
            className={input}
          />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className={button} onClick={() => test.mutate()}>
          {t('instance.test')}
        </button>
        <button
          type="submit"
          disabled={save.isPending}
          className="rounded-control bg-accent px-3 py-1.5 text-sm font-bold text-on-accent"
        >
          {t('instance.save')}
        </button>
        <button type="button" className={button} onClick={onDone}>
          {t('channel.cancel')}
        </button>
        <span role="status" className="text-sm">
          {test.isSuccess && (
            <span className="text-ok">{t('radarr.testOk', { version: test.data.version })}</span>
          )}
          {(test.isError || save.isError) && (
            <span className="text-bad">{errorText(t, save.error ?? test.error)}</span>
          )}
        </span>
      </div>
    </form>
  )
}

function RadarrRow({ radarr }: { radarr: RadarrView }) {
  const { t, i18n } = useTranslation()
  const client = useQueryClient()
  const refresh = () => client.invalidateQueries({ queryKey: ['radarr'] })
  const call = (path: string, method: string, body?: object) =>
    apiFetch(`/api/v1/radarr/${radarr.id}${path}`, {
      method,
      body: body && JSON.stringify(body),
    })
  const patch = useMutation({
    mutationFn: (enabled: boolean) => call('', 'PATCH', { enabled }),
    onSuccess: refresh,
  })
  const sync = useMutation({ mutationFn: () => call('/sync', 'POST') })
  const remove = useMutation({ mutationFn: () => call('', 'DELETE'), onSuccess: refresh })
  const failed = patch.error ?? sync.error ?? remove.error
  return (
    <li className="rounded-card border border-line p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-medium">{radarr.name}</p>
          <p className="text-xs text-muted">
            {radarr.url} · <span className="font-mono">{radarr.api_key}</span>
          </p>
          <p className="text-xs text-muted">
            {t('radarr.collections', { count: radarr.collections, complete: radarr.complete })} ·{' '}
            {radarr.last_sync_at
              ? t('instance.lastSync', {
                  date: formatDate(radarr.last_sync_at, i18n.language, true),
                })
              : t('instance.neverSynced')}
          </p>
          {radarr.last_error && <p className="text-xs text-bad">{radarr.last_error}</p>}
        </div>
        <Toggle
          label={t('instance.enabled')}
          checked={radarr.enabled}
          onChange={(on) => patch.mutate(on)}
        />
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className={button} onClick={() => sync.mutate()}>
          {t('instance.sync')}
        </button>
        <button
          type="button"
          className={button}
          onClick={() =>
            window.confirm(t('instance.deleteConfirm', { name: radarr.name })) && remove.mutate()
          }
        >
          {t('instance.delete')}
        </button>
      </div>
      {sync.isSuccess && <p className="mt-1 text-xs text-ok">{t('instance.syncQueued')}</p>}
      {failed && (
        <p role="alert" className="mt-1 text-xs text-bad">
          {errorText(t, failed)}
        </p>
      )}
    </li>
  )
}

export function RadarrSettings() {
  const { t } = useTranslation()
  const [adding, setAdding] = useState(false)
  const radarr = useRadarr()
  return (
    <section className="mt-5 rounded-card border border-line bg-surface p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-medium">{t('radarr.title')}</h2>
        {!adding && (
          <button type="button" className={button} onClick={() => setAdding(true)}>
            {t('instance.add')}
          </button>
        )}
      </div>
      <p className="mt-2 text-sm text-muted">{t('radarr.hint')}</p>
      {radarr.isError && (
        <p role="alert" className="mt-3 text-sm text-bad">
          {errorText(t, radarr.error)}
        </p>
      )}
      <ul className="mt-3 flex flex-col gap-2">
        {radarr.data?.map((r) => (
          <RadarrRow key={r.id} radarr={r} />
        ))}
      </ul>
      {adding && <RadarrForm onDone={() => setAdding(false)} />}
    </section>
  )
}
