import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Copy, Download, Trash2 } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { Markdown } from '../components/domain'
import { Button, Empty, ErrorState, Page, Panel, Skeleton, useConfirm, useToast } from '../components/ui'
import { useGet } from '../hooks'
import { api, message } from '../services/api'
import { when } from '../services/format'
import type { Report } from '../types'

export default function Research() {
  const list = useGet<Report[]>('/reports'),
    [params, setParams] = useSearchParams(),
    qc = useQueryClient(),
    toast = useToast(),
    [confirmView, ask] = useConfirm()
  const id = params.get('open') ?? list.data?.[0]?.id,
    r = useGet<Report>(id ? `/reports/${id}` : null)
  const del = useMutation({
    mutationFn: (x: string) => api(`/reports/${x}`, { method: 'DELETE' }),
    onSuccess: () => {
      setParams({})
      qc.invalidateQueries({ queryKey: ['/reports'] })
      toast('Report deleted')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const save = () => {
    const u = URL.createObjectURL(new Blob([r.data!.markdown!], { type: 'text/markdown' }))
    const a = Object.assign(document.createElement('a'), {
      href: u,
      download: r.data!.title.replace(/[^\p{L}\d]+/gu, '_') + '.md',
    })
    a.click()
    URL.revokeObjectURL(u)
  }
  return (
    <Page title="Research Centre">
      {confirmView}
      {list.error ? (
        <ErrorState error={list.error} />
      ) : !list.data ? (
        <Skeleton className="h-96" />
      ) : !list.data.length ? (
        <Empty title="No reports yet">Save one from a simulation, an experiment or a model.</Empty>
      ) : (
        <div className="grid items-start gap-6 xl:grid-cols-[320px_minmax(0,1fr)]">
          <ul className="space-y-1">
            {list.data.map((x) => (
              <li key={x.id}>
                <button
                  onClick={() => setParams({ open: x.id })}
                  aria-current={x.id === id || undefined}
                  className={`w-full rounded-[10px] border p-3 text-left ${x.id === id ? 'border-line-strong bg-surface' : 'border-transparent hover:bg-sage-tint'}`}
                >
                  <b className="leading-snug">{x.title}</b>
                  <span className="block text-[0.9rem] text-moss">
                    {when(x.created_at)}
                    {x.shared_with_team && ', shared with your team'}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {r.data ? (
            <Panel>
              <div className="mb-5 flex flex-wrap justify-end gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    navigator.clipboard.writeText(r.data!.markdown!).then(
                      () => toast('Report copied'),
                      () => toast('Your browser blocked copying', 'error'),
                    )
                  }
                >
                  <Copy className="size-4" />
                  Copy
                </Button>
                <Button size="sm" variant="secondary" onClick={save}>
                  <Download className="size-4" />
                  Download
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() =>
                    ask({
                      title: 'Delete this report?',
                      body: 'The results it describes are kept, so you can make it again.',
                      action: 'Delete report',
                      run: () => del.mutate(id!),
                    })
                  }
                >
                  <Trash2 className="size-4" />
                  Delete
                </Button>
              </div>
              <Markdown text={r.data.markdown!} />
            </Panel>
          ) : r.error ? (
            <ErrorState error={r.error} />
          ) : (
            <Skeleton className="h-96" />
          )}
        </div>
      )}
    </Page>
  )
}
