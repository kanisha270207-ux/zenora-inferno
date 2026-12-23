import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import Plot from '../charts/Plot'
import { strategyName } from '../components/domain'
import { Empty, ErrorState, Origin, Page, Panel, Skeleton } from '../components/ui'
import { useGet, useMe } from '../hooks'
import BlazeMap from '../maps/BlazeMap'
import { FLAME, RISK, RISK_NAMES } from '../maps/palette'
import { clock, day, n0, when } from '../services/format'
import type { Dashboard } from '../types'
import type { BlazeIndex, Checkpoint } from '../types/blazewatch'

function Watch() {
  const idx = useGet<BlazeIndex>('/blazewatch').data,
    d = useGet<Checkpoint>(
      idx?.scenarios.some((s) => s.id === 'BLIND01' && s.checkpoints.includes(54)) ? '/blazewatch/BLIND01/54' : null,
    ).data
  if (idx && !idx.scenarios.some((s) => s.checkpoints.length)) return null
  if (!idx || !d) return <Skeleton className="h-64 rounded-panel!" />
  const saved = d.plans.optimised.score['120'],
    big = 'text-[2.1rem] leading-none font-semibold tabular-nums'
  return (
    <section
      className="grid overflow-hidden rounded-panel bg-pine text-cream md:grid-cols-[minmax(0,1fr)_300px]"
      aria-label="Blazewatch"
    >
      <div className="flex flex-col justify-between gap-8 p-7">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-[1.8rem]!">BLAZEWATCH</h2>
            <p className="mt-1 flex items-center gap-2.5 text-sage">
              Fire 1, 9 h <Origin kind="predicted" />
            </p>
          </div>
          <Link to="/blazewatch" className="btn bg-peach text-pine hover:bg-cream">
            Open
          </Link>
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-6 lg:grid-cols-4">
          {(
            [
              ['Affected', `${n0(d.area.affected[1])} ha`],
              ['Burning now', `${n0(d.area.burning_expected)} ha`],
              ['Next 60 min', `+${n0(d.area.new_6[1])} ha`],
              ['Can be spared in 2 h', `${n0(saved.saved)} ha`],
            ] as const
          ).map(([k, v]) => (
            <div key={k}>
              <dt className="mb-1.5 text-sage">{k}</dt>
              <dd className={big}>{v}</dd>
            </div>
          ))}
        </dl>
      </div>
      <Link to="/blazewatch" aria-label="Open the Blazewatch map" className="hidden md:block">
        <BlazeMap d={d} terrain={idx.terrain} layer="burning_now" dispatches={[]} picked={null} plain />
      </Link>
    </section>
  )
}

export default function Overview() {
  const me = useMe().data!,
    q = useGet<Dashboard>('/dashboard'),
    d = q.data
  const chart = useMemo(
    () =>
      d && [
        {
          type: 'bar',
          x: d.recorded_fires.by_year.map((y) => y.year),
          y: d.recorded_fires.by_year.map((y) => y.area_ha),
          customdata: d.recorded_fires.by_year.map((y) => y.count),
          marker: { color: FLAME, cornerradius: 4 },
          hovertemplate: '%{x}: %{y:,.0f} ha<br>%{customdata} fires<extra></extra>',
        },
      ],
    [d],
  )
  const layout = useMemo(() => ({ yaxis: { title: 'Hectares' }, xaxis: { showgrid: false, dtick: 4 } }), [])
  const pred = d?.latest_prediction,
    total = pred?.summary.places ?? 0,
    link = 'font-medium text-violet hover:underline'
  return (
    <Page
      title={`Hello, ${me.full_name.split(' ')[0]}`}
      actions={
        <>
          <Link to="/map" className="btn btn-secondary">
            Fire map
          </Link>
          <Link to="/engine" className="btn btn-primary">
            Run a simulation
          </Link>
        </>
      }
    >
      <Watch />
      {q.error ? (
        <ErrorState error={q.error} retry={() => q.refetch()} />
      ) : !d ? (
        <Skeleton className="h-80" />
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-5 border-y border-line-strong py-5 md:grid-cols-3 xl:grid-cols-6">
            {(
              [
                ['Recorded fires', d.recorded_fires.count],
                ['Simulations', d.counts.simulations],
                ['Experiments', d.counts.experiments],
                ['Predictions', d.counts.predictions],
                ['Datasets', d.counts.datasets],
                ['Risk models', d.counts.models],
              ] as const
            ).map(([k, v]) => (
              <div key={k}>
                <dt className="text-moss">{k}</dt>
                <dd className="mt-0.5 text-[1.6rem] leading-tight font-semibold tabular-nums">{n0(v)}</dd>
              </div>
            ))}
          </dl>
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
            <Panel title="Burned area by year" aside={<Origin kind="observed" />}>
              {d.recorded_fires.by_year.length ? (
                <Plot data={chart!} layout={layout} label="Recorded burned area for each year" height={300} />
              ) : (
                <Empty
                  title="No fires loaded"
                  action={
                    <Link to="/datasets" className="btn btn-secondary">
                      Add a dataset
                    </Link>
                  }
                />
              )}
            </Panel>
            <Panel title="Fire risk" aside={pred && <Origin kind="predicted" />}>
              {pred ? (
                <>
                  <p className="text-[2.2rem] leading-none font-semibold tabular-nums">
                    {n0(pred.summary.categories['High'] + pred.summary.categories['Very high'])}
                    <span className="ml-2 text-base font-normal text-moss">of {n0(total)} places at high risk</span>
                  </p>
                  <div className="mt-6 flex h-6 gap-0.5 overflow-hidden rounded-md">
                    {RISK_NAMES.map(
                      (n, i) =>
                        pred.summary.categories[n] > 0 && (
                          <div
                            key={n}
                            title={`${n}: ${n0(pred.summary.categories[n])}`}
                            style={{ width: `${(pred.summary.categories[n] / total) * 100}%`, background: RISK[i] }}
                          />
                        ),
                    )}
                  </div>
                  <ul className="mt-4 space-y-1.5">
                    {RISK_NAMES.map((n, i) => (
                      <li key={n} className="flex items-center gap-2">
                        <span className="size-3 rounded-[3px] border border-ink/20" style={{ background: RISK[i] }} />
                        {n}
                        <span className="ml-auto tabular-nums">{n0(pred.summary.categories[n])}</span>
                      </li>
                    ))}
                  </ul>
                  <Link to={`/predictions?open=${pred.id}`} className={`mt-5 inline-block ${link}`}>
                    {day(pred.summary.date)}
                  </Link>
                </>
              ) : (
                <Empty
                  title="No predictions yet"
                  action={
                    <Link to="/predictions" className="btn btn-secondary">
                      Predict risk
                    </Link>
                  }
                />
              )}
            </Panel>
          </div>
          <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
            <Panel
              title="Recent simulations"
              aside={
                <Link to="/history" className={link}>
                  View all
                </Link>
              }
            >
              {d.simulations.length ? (
                <div className="overflow-x-auto">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Strategy</th>
                        <th className="num">Burned</th>
                        <th>Outcome</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.simulations.map((s) => (
                        <tr key={s.id}>
                          <td>
                            <Link to={`/engine?run=${s.id}`} className={link}>
                              {s.name}
                            </Link>
                            <span className="block text-[0.87rem] text-moss">{when(s.created_at)}</span>
                          </td>
                          <td>{strategyName(s.strategy)}</td>
                          <td className="num">{n0(s.metrics.burned_area_ha)} ha</td>
                          <td>
                            {s.metrics.contained
                              ? `Out after ${clock(s.metrics.containment_minutes!)}`
                              : 'Still burning'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty
                  title="No simulations yet"
                  action={
                    <Link to="/engine" className="btn btn-secondary">
                      Run one
                    </Link>
                  }
                />
              )}
            </Panel>
            <Panel title="Risk models">
              <ul className="divide-y divide-line">
                {d.models.map((m) => (
                  <li
                    key={m.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-3 first:pt-0 last:pb-0"
                  >
                    <Link to={`/models?open=${m.id}`} className={link}>
                      {m.name}
                    </Link>
                    <Origin kind={m.data_provenance} />
                  </li>
                ))}
              </ul>
            </Panel>
          </div>
        </>
      )}
    </Page>
  )
}
