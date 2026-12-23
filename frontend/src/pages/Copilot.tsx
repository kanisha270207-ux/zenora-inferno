import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowUp, MessageSquarePlus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Evidence, Markdown } from '../components/domain'
import { Button, Note, Page, useToast } from '../components/ui'
import { useCan, useGet } from '../hooks'
import { api, message } from '../services/api'
import { when } from '../services/format'
import type { ChatMessage, ExperimentSummary, PredictionSummary, SimulationSummary } from '../types'

const SUGGEST = [
  'How fast is Fire 1 spreading?',
  'Which sensors are unreliable in Fire 1?',
  'Where should the units go in Fire 2?',
  'Explain the current simulation',
  'What are the highest-risk places?',
  'Compare the scenarios in my latest experiment',
]
export default function Copilot() {
  const list = useGet<{ id: string; title: string; created_at: string }[]>('/copilot/conversations'),
    qc = useQueryClient(),
    toast = useToast(),
    can = useCan('experiment')
  const sims = useGet<SimulationSummary[]>('/simulations'),
    exps = useGet<ExperimentSummary[]>(can ? '/experiments' : null),
    preds = useGet<PredictionSummary[]>('/predictions')
  const [id, setId] = useState<string | null>(null),
    [text, setText] = useState(''),
    [ctx, setCtx] = useState({ simulation_id: '', experiment_id: '', prediction_id: '' }),
    end = useRef<HTMLDivElement>(null)
  const chat = useGet<{ messages: ChatMessage[] }>(id ? `/copilot/conversations/${id}` : null)
  const ask = useMutation({
    mutationFn: (question: string) =>
      api<{ conversation_id: string; messages: ChatMessage[] }>('/copilot/ask', {
        json: { question, conversation_id: id, ...Object.fromEntries(Object.entries(ctx).filter(([, v]) => v)) },
      }),
    onSuccess: (r) => {
      qc.setQueryData([`/copilot/conversations/${r.conversation_id}`], { messages: r.messages })
      setId(r.conversation_id)
      qc.invalidateQueries({ queryKey: ['/copilot/conversations'] })
    },
    onError: (_, q) => setText(q),
  })
  const del = useMutation({
    mutationFn: (x: string) => api(`/copilot/conversations/${x}`, { method: 'DELETE' }),
    onSuccess: (_, x) => {
      if (x === id) setId(null)
      qc.invalidateQueries({ queryKey: ['/copilot/conversations'] })
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const send = (q: string) => {
    if (q.trim().length > 1 && !ask.isPending) {
      ask.mutate(q.trim())
      setText('')
    }
  }
  const msgs = id ? (chat.data?.messages ?? []) : []
  useEffect(() => {
    if (msgs.length || ask.isPending) end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' })
  }, [msgs.length, ask.isPending])
  const pick = (k: keyof typeof ctx, label: string, opts: { id: string; name: string }[]) => (
    <label className="block">
      <span className="text-[0.9rem] text-moss">{label}</span>
      <select className="input" value={ctx[k]} onChange={(e) => setCtx({ ...ctx, [k]: e.target.value })}>
        <option value="">Latest</option>
        {opts.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
      </select>
    </label>
  )
  return (
    <Page title="ZENORA AI COPILOT">
      <div className="grid gap-6 lg:grid-cols-[270px_minmax(0,1fr)]">
        <aside className="order-2 min-w-0 space-y-6 lg:order-1">
          <section>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-lg!">Conversations</h2>
              <Button size="sm" variant="quiet" aria-label="New conversation" onClick={() => setId(null)}>
                <MessageSquarePlus className="size-4" />
                New
              </Button>
            </div>
            <ul className="max-h-72 overflow-y-auto">
              {list.data?.map((c) => (
                <li
                  key={c.id}
                  className={`group flex items-center rounded-lg ${c.id === id ? 'bg-sage-tint' : 'hover:bg-sage-tint'}`}
                >
                  <button className="min-w-0 flex-1 px-3 py-2 text-left" onClick={() => setId(c.id)}>
                    <span className="block truncate font-medium">{c.title}</span>
                    <span className="text-[0.85rem] text-moss">{when(c.created_at)}</span>
                  </button>
                  <button
                    aria-label={`Delete conversation: ${c.title}`}
                    className="p-2 text-moss hover:text-ember"
                    onClick={() => del.mutate(c.id)}
                  >
                    <Trash2 className="size-4" />
                  </button>
                </li>
              ))}
              {list.data?.length === 0 && <li className="text-moss">None yet.</li>}
            </ul>
          </section>
          <section className="space-y-3">
            <h2 className="text-lg!">Talk about</h2>
            {pick(
              'simulation_id',
              'Simulation',
              sims.data?.map((s) => ({ id: s.id, name: `${s.name}, seed ${s.seed}` })) ?? [],
            )}
            {can && pick('experiment_id', 'Experiment', exps.data ?? [])}
            {pick(
              'prediction_id',
              'Prediction',
              preds.data?.map((p) => ({
                id: p.id,
                name: `${p.scope === 'region' ? 'Region' : 'Landscape'}, ${p.inputs.date}`,
              })) ?? [],
            )}
          </section>
        </aside>
        <section
          className="panel order-1 flex min-h-[62dvh] min-w-0 flex-col lg:order-2 lg:h-[calc(100dvh-230px)]"
          aria-label="Conversation"
        >
          <div className="flex-1 space-y-6 overflow-y-auto p-5 sm:p-7" aria-live="polite">
            {!msgs.length && !ask.isPending && (
              <div className="mx-auto max-w-2xl py-6">
                <img src="/icon-192.png" alt="" className="mb-3 size-16" />
                <p className="font-display text-2xl">Ask anything about your fires</p>
                <div className="mt-5 grid gap-2 sm:grid-cols-2">
                  {SUGGEST.map((s) => (
                    <button
                      key={s}
                      onClick={() => send(s)}
                      className="rounded-[10px] border border-line-strong px-4 py-3 text-left transition-colors hover:border-sage hover:bg-sage-tint"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {msgs.map((m) =>
              m.role === 'user' ? (
                <div
                  key={m.id}
                  className="ml-auto w-fit max-w-[85%] rounded-[14px] rounded-br-[4px] bg-forest px-4 py-2.5 whitespace-pre-wrap text-cream"
                >
                  {m.content}
                </div>
              ) : (
                <div key={m.id} className="space-y-3">
                  <Markdown text={m.content} />
                  <Evidence items={m.evidence} />
                </div>
              ),
            )}
            {ask.isPending && (
              <>
                <div className="ml-auto w-fit max-w-[85%] rounded-[14px] bg-forest px-4 py-2.5 text-cream">
                  {ask.variables}
                </div>
                <p className="text-moss">Thinking</p>
              </>
            )}
            {ask.error && <Note tone="error">{message(ask.error)}</Note>}
            <div ref={end} />
          </div>
          <form
            className="flex items-end gap-2 border-t border-line p-4"
            onSubmit={(e) => {
              e.preventDefault()
              send(text)
            }}
          >
            <textarea
              className="input min-h-11! max-h-40 resize-none"
              rows={1}
              aria-label="Your question"
              placeholder="Ask a question"
              maxLength={2000}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  send(text)
                }
              }}
            />
            <Button
              type="submit"
              aria-label="Send"
              className="size-11 px-0!"
              disabled={text.trim().length < 2 || ask.isPending}
            >
              <ArrowUp className="size-5" />
            </Button>
          </form>
        </section>
      </div>
    </Page>
  )
}
