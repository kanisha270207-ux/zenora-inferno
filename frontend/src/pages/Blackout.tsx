import { ArrowDown, Download } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Bullets, Details, Empty, ErrorState, Figure, Figures, Note, Origin, Page, Panel, Skeleton, Tabs } from '../components/ui'
import { useCan, useGet } from '../hooks'
import BlackoutMap, { BlackoutLegend, type Layer } from '../maps/BlackoutMap'
import { downloadUrl } from '../services/api'
import { clock, compass, n0, pct } from '../services/format'
import type { BlackoutIndex, Checkpoint, Plan } from '../types/blackout'

const PLANS: Record<Plan, [string, string]> = { optimised: ['Uncertainty-aware', 'Tests each move against 48 possible fires and keeps the one that spares most cells.'], risk: ['Highest risk', 'Sends units one after another to the cell most likely to catch fire next.'], nearest: ['Nearest fire', 'Sends each unit to the closest cell that is probably burning.'] }
const METHODS = ['Zenora reconstruction', 'Latest reading', 'No sensors']
const range = (a: number[]) => `${n0(a[0])} to ${n0(a[2])}`

function Sensors({ d }: { d: Checkpoint }) {
  const steps = d.sensors[0].bias.length, w = 100 / steps
  return <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2">{d.sensors.map((s) => { const worst = s.bias.reduce((m, b, i) => (Math.abs(b) > Math.abs(s.bias[m]) ? i : m), 0), drift = Math.abs(s.bias[worst]) > 0.05; return (
    <figure key={s.source}><figcaption className="flex justify-between gap-2"><b>{s.source.replace('_', ' ')}</b><span className={drift ? 'font-medium text-ember' : 'text-moss'}>{drift ? `${s.bias[worst] > 0 ? 'Reads high' : 'Reads low'} around step ${worst * 4 + 2}` : 'No clear drift'}</span></figcaption>
      <svg viewBox="0 0 100 34" preserveAspectRatio="none" className="mt-1.5 h-20 w-full" role="img" aria-label={`Estimated bias of ${s.source} over time, at most ${s.bias[worst].toFixed(2)}`}><line x1={0} x2={100} y1={17} y2={17} stroke="#cfc4b2" strokeWidth={0.4} />{s.bias.map((b, i) => { const h = Math.min(Math.abs(b) / 0.2, 1) * 16; return <rect key={i} x={i * w + 0.4} width={w - 0.8} y={b > 0 ? 17 - h : 17} height={Math.max(h, 0.4)} fill={Math.abs(b) > 0.05 ? '#d9764f' : '#829b83'}><title>{`Steps ${i * 4} to ${i * 4 + 3}: bias ${b.toFixed(2)}, spread ${s.spread[i].toFixed(2)}, ${s.readings[i] ?? 0} readings`}</title></rect> })}</svg>
      <p className="text-[0.87rem] text-moss">Largest offset {s.bias[worst] >= 0 ? '+' : '−'}{Math.abs(s.bias[worst]).toFixed(2)}, {n0(s.readings.reduce((a, b) => a + b, 0))} readings used</p></figure>) })}</div>
}

export default function Blackout() {
  const idx = useGet<BlackoutIndex>('/blackout'), canExport = useCan('export')
  const [sc, setSc] = useState('BLIND01'), [step, setStep] = useState(18), [layer, setLayer] = useState<Layer>('new_affected_6'), [plan, setPlan] = useState<Plan>('optimised'), [pick, setPick] = useState<number | null>(null)
  const info = idx.data?.scenarios.find((s) => s.id === sc), q = useGet<Checkpoint>(info?.checkpoints.includes(step) ? `/blackout/${sc}/${step}` : null), d = q.data
  useEffect(() => { setPick(null) }, [sc, step, plan])
  useEffect(() => { if (layer === 'check' && sc !== 'CAL01') setLayer('affected_now') }, [sc]) // eslint-disable-line
  const layers: [Layer, string][] = [['burning_now', 'Burning'], ['affected_now', 'Affected'], ['new_affected_3', 'New in 30 min'], ['new_affected_6', 'New in 60 min'], ['unsure', 'Uncertainty'], ['unseen', 'Blind spots'], ...(sc === 'CAL01' ? [['check', 'Against truth'] as [Layer, string]] : [])]
  if (idx.error) return <Page title="The Blackout"><ErrorState error={idx.error} retry={() => idx.refetch()} /></Page>
  if (!idx.data) return <Page title="The Blackout"><Skeleton className="h-[600px]" /></Page>
  const chosen = d?.plans[plan], s120 = (p: Plan) => d!.plans[p].from_true_state?.['120'] ?? d!.plans[p].score['120']
  return (
    <Page title="The Blackout" intro="Mission 01. The sensors are failing. This rebuilds the hidden fire from late, faulty and conflicting readings, forecasts the next hour, and sends the six units where they help most."
      actions={canExport && idx.data.files.length > 0 ? idx.data.files.map((f) => <a key={f} href={downloadUrl(`/blackout/files/${f}`)} className="btn btn-secondary btn-sm"><Download className="size-4" />{{ 'blind_forecasts.csv': 'Forecasts', 'containment_plan.csv': 'Unit plan', 'evaluation.md': 'Evaluation' }[f]}</a>) : undefined}>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <Tabs label="Scenario" value={sc} onChange={setSc} options={idx.data.scenarios.map((s) => [s.id, s.id])} />
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Checkpoint">{[18, 30, 42, 54, 66].map((k) => <button key={k} aria-pressed={k === step} disabled={!info?.checkpoints.includes(k)} onClick={() => setStep(k)} className={`min-h-10 rounded-lg border px-3.5 text-left leading-tight font-semibold transition-colors disabled:opacity-40 ${k === step ? 'border-forest bg-forest text-cream' : 'border-line-strong bg-surface hover:border-sage'}`}>{clock(k * 10)}</button>)}</div>
        <span className="text-moss">{info?.split === 'calibration' ? 'Labelled scenario, used for development and scoring' : 'Blind scenario, no answers available'}</span>
      </div>
      {q.error ? <ErrorState error={q.error} /> : !info?.checkpoints.length ? <Empty title="This scenario has not been run yet">On the server, run <code>python -m app.cli blackout</code> from the backend folder. It works offline.</Empty> : !d || !chosen ? <Skeleton className="h-[640px]" /> : <>
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
          <Panel title="Reconstructed fire" aside={<Origin kind="predicted" />}><div className="space-y-4"><Tabs label="Map layer" value={layer} onChange={setLayer} options={layers} /><div className="mx-auto max-w-[720px]"><BlackoutMap d={d} terrain={idx.data.terrain} layer={layer} missions={chosen.missions} picked={pick} onPick={setPick} /></div><BlackoutLegend layer={layer} /></div></Panel>
          <div className="space-y-6">
            <Panel title={`At ${clock(step * 10)}`}><Figures className="grid-cols-2"><Figure label="Affected so far" value={`${n0(d.area.affected[1])} ha`} note={`90% range ${range(d.area.affected)}`} /><Figure label="Burning now" value={`${n0(d.area.burning_expected)} ha`} note="Expected" /><Figure label="New in 30 min" value={`${n0(d.area.new_3[1])} ha`} note={`90% range ${range(d.area.new_3)}`} /><Figure label="New in 60 min" value={`${n0(d.area.new_6[1])} ha`} note={`90% range ${range(d.area.new_6)}`} /></Figures>
              <div className="mt-5 flex items-center gap-3 border-t border-line pt-4"><span className="grid size-11 place-items-center rounded-full bg-lavender-tint" aria-hidden><ArrowDown className="size-5 text-violet" style={{ transform: `rotate(${d.wind.from_deg}deg)` }} /></span><p><b>{d.wind.speed} m/s from the {compass(d.wind.from_deg)}</b><span className="block text-moss">Assumed to hold for the next hour. A sudden swing would change the forecast.</span></p></div>
              {d.measures && <p className="mt-4 border-t border-line pt-4 text-moss">In truth, {n0(d.measures.affected_now.actual)} ha were affected and {n0(d.measures.new_affected_6.actual)} ha more followed within the hour.</p>}</Panel>
            <Panel title="What the readings were worth"><Figures className="grid-cols-2 sm:grid-cols-3"><Figure label="Packets arrived" value={n0(d.packets.received)} /><Figure label="Usable" value={n0(d.packets.used)} /><Figure label="Still in transit" value={n0(d.packets.still_in_transit)} note="Not used" /><Figure label="False hot spots" value={n0(d.doubt.false_hot)} note="Outvoted" /><Figure label="False cold" value={n0(d.doubt.false_cold)} note="Outvoted" /><Figure label="Contradictions" value={n0(d.doubt.conflicts)} note="Between two sources" /></Figures>
              <div className="mt-3 border-t border-line"><Details summary={<b>Why packets were rejected</b>}><Bullets items={Object.entries(d.packets.rejected).map(([k, v]) => `${n0(v)}: ${k}`)} /></Details><Details summary={<b>Latest readings the system doubted</b>}>{d.doubt.recent.length ? <table className="table"><thead><tr><th>Cell</th><th>Source</th><th className="num">Reading</th><th className="num">Chance it was burning</th></tr></thead><tbody>{d.doubt.recent.slice(0, 10).map((r, i) => <tr key={i}><td>{r.cell}</td><td>{r.source.replace('_', ' ')}, step {r.step}</td><td className="num">{r.value.toFixed(2)}</td><td className="num">{r.p_burning < 0.01 ? 'Under 1%' : pct(r.p_burning)}</td></tr>)}</tbody></table> : <p className="text-moss">None in the last hour.</p>}</Details></div></Panel>
          </div>
        </div>
        <Panel title="Sensor health"><p className="-mt-2 mb-4 max-w-[80ch] text-moss">Each source is compared with the reconstructed fire. A bar above the line means it reads too hot, below means too cold. The reconstruction corrects for it.</p><Sensors d={d} /></Panel>
        <Panel title="Where to send the units" aside={<Tabs label="Plan" value={plan} onChange={setPlan} options={(Object.keys(PLANS) as Plan[]).map((k) => [k, PLANS[k][0]])} />}>
          <p className="-mt-1 mb-4 text-moss">{PLANS[plan][1]}</p>
          <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
            <div><h3>Cells spared within two hours</h3><ul className="mt-3 space-y-3">{(Object.keys(PLANS) as Plan[]).map((k) => { const v = s120(k), max = Math.max(...(Object.keys(PLANS) as Plan[]).map((p) => s120(p).saved), 1); return <li key={k}><div className="flex justify-between"><span className={k === plan ? 'font-semibold' : ''}>{PLANS[k][0]}</span><span className="tabular-nums">{n0(v.saved)} of {n0(v.without)}</span></div><div className="mt-1 h-3 rounded bg-line/60"><div className="h-3 rounded" style={{ width: `${(v.saved / max) * 100}%`, background: { optimised: '#066c46', risk: '#7d5fb5', nearest: '#d9764f' }[k] }} /></div></li> })}</ul><p className="mt-3 text-[0.93rem] text-moss">{chosen.from_true_state ? 'Tested by continuing the real fire 400 ways. The plan was made without seeing it.' : 'Tested on 400 possible fires that the planner did not see.'}</p></div>
            <div>{chosen.missions.map((m) => <Details key={m.unit} summary={<span className="flex flex-wrap gap-x-4"><b>{m.unit} to {m.target}</b><span className="text-moss">{m.distance_km} km, arrives at {clock(m.arrives_minute)}, treats {m.cells.length} cells</span></span>}><div className="space-y-3"><p>{m.gain != null ? `Spares about ${n0(m.gain)} cells on average, given the missions chosen before it.` : 'Chosen by the rule above, without testing its effect.'} {pct(m.still_unaffected)} of its cells should still be unburned when it arrives, and {pct(m.burn_chance)} of them would otherwise burn within two hours of the checkpoint.</p><Bullets items={[`${m.speed} m per minute from ${m.from_cell}, leaving at ${clock(Math.round(m.departs_minute))}`, `Can treat ${m.capacity} cells per mission`, `Free again at ${clock(Math.round(m.ready_again_minute))}, after a ${m.cooldown} min cooldown`]} />{m.alternatives.length > 0 && <p className="text-moss">Also considered: {m.alternatives.map((a) => `${a.target} (${n0(a.gain)} cells)`).join(', ')}.</p>}</div></Details>)}{chosen.waiting.length > 0 && <p className="pt-3 text-moss">Not sent: {chosen.waiting.join(', ')}. No reachable target would help in time.</p>}</div>
          </div>
        </Panel>
      </>}
      {idx.data.evaluation.length > 0 && <Panel title="How accurate is it?" aside={<span className="text-moss">CAL01, mean of five checkpoints</span>}>
        <div className="overflow-x-auto"><table className="table min-w-[560px]"><thead><tr><th>Target</th>{METHODS.map((m) => <th key={m} className="num">{m}</th>)}</tr></thead><tbody>{[...new Set(idx.data.evaluation.map((e) => e.target))].map((t) => <tr key={t}><td>{idx.data!.evaluation.find((e) => e.target === t)!.label}</td>{METHODS.map((m, i) => { const e = idx.data!.evaluation.find((x) => x.target === t && x.method === m)!; return <td key={m} className="num"><span className={i ? '' : 'font-bold'}>{e.ap.toFixed(3)}</span><span className="block text-[0.87rem] text-moss">log loss {e.log_loss.toFixed(3)}</span></td> })}</tr>)}</tbody></table></div>
        <p className="mt-3 max-w-[85ch] text-moss">The large figure is average precision, where 1 is perfect. Latest reading believes the newest reading of each cell. No sensors runs the spread law from the ignition point. CAL01 also taught the system how the sensors behave, so expect slightly lower scores on the blind scenarios.</p></Panel>}
      <Panel title="Competition files"><div className="overflow-x-auto"><table className="table"><thead><tr><th>File</th><th>What it holds</th><th className="num">Rows</th></tr></thead><tbody>{idx.data.inputs.map((f) => <tr key={f.name}><td><a className="text-violet underline" href={downloadUrl(`/blackout/inputs/${f.name}`)}>{f.name}</a></td><td>{f.about}</td><td className="num">{f.rows == null ? '' : n0(f.rows)}</td></tr>)}</tbody></table></div></Panel>
      <Note tone="warn">A synthetic benchmark. Treatment is assumed to stop unburned cells from igniting, because the supplied files do not define what a unit does on arrival.</Note>
    </Page>
  )
}
