import { useEffect, useState } from 'react'
import { api } from './api/client'
import type { components } from './api/schema'
import { PeoplePage } from './PeoplePage'
import { shortAmountRange, TimelineReadout } from './TimelineReadout'
import './style.css'

type Page = components['schemas']['TradeEventPage']
type Summary = components['schemas']['TradeEventSummary']
type Timeseries = components['schemas']['TradeEventTimeseries']
type Event = components['schemas']['TradeEventResponse']
type View = { kind: 'loading' } | { kind: 'error'; message: string } | { kind: 'ready'; page: Page; summary: Summary; series: Timeseries }
type Filters = { member: string; ticker: string; action: string; chamber: string; date: string; availableFrom: string; availableTo: string }
type SortKey = 'amount_low' | 'transaction_date' | 'available_at'
type SortOrder = 'asc' | 'desc'
type Granularity = 'year' | 'month'

const empty: Filters = { member: '', ticker: '', action: '', chamber: '', date: '', availableFrom: '', availableTo: '' }
const pageSize = 30
const number = (value: number) => new Intl.NumberFormat('en-US').format(value)
const day = (value: string | null) => value?.slice(0, 10) ?? 'Unknown'
const money = (value: string | null) => value === null ? '?' : '$' + number(Number(value))
const range = (low: string | null, high: string | null) => money(low) + '–' + money(high)

function Row({ event, onMember, onTicker }: { event: Event; onMember: (id: string) => void; onTicker: (ticker: string) => void }) {
  const memberId = event.member_id
  const ticker = event.ticker
  return <tr>
    <td><span className={'action ' + event.action}>{event.action}</span></td>
    <td>{memberId === null ? (event.display_name ?? 'Unknown') : <button className="link-button" onClick={() => onMember(memberId)}>{event.display_name ?? memberId}</button>}<small>{event.chamber} · {event.owner ?? 'owner unknown'}</small></td>
    <td>{ticker === null ? <span className="muted">Unresolved</span> : <button className="link-button ticker" onClick={() => onTicker(ticker)}>{ticker}</button>}<small title={event.asset_description ?? ''}>{event.asset_description ?? 'Asset not described'}</small></td>
    <td className="right">{range(event.amount_low, event.amount_high)}</td>
    <td>{day(event.transaction_date)}</td>
    <td>{day(event.available_at)}</td>
    <td><a className="evidence-link" href={event.source_url} target="_blank" rel="noreferrer"><span className="document-icon" aria-hidden="true" />Filing ↗</a></td>
  </tr>
}

function RankRow({ label, value, maximum, onClick }: {
  label: string
  value: number
  maximum: number
  onClick?: () => void
}) {
  const contents = <>
    <span className="rank-label">{label}</span>
    <span className="rank-track" aria-hidden="true"><span style={{ width: (value / maximum * 100) + '%' }} /></span>
    <b>{number(value)}</b>
  </>
  return onClick === undefined
    ? <div className="rank">{contents}</div>
    : <button className="rank" onClick={onClick}>{contents}</button>
}

function Timeline({ series, onSelect }: { series: Timeseries; onSelect: (period: string) => void }) {
  const [activePeriod, setActivePeriod] = useState<string | null>(null)
  const activePoint = series.points.find(point => point.period === activePeriod) ?? series.points[series.points.length - 1]
  const maximum = Math.max(1, ...series.points.map(point => point.total))
  const amountMaximum = Math.max(1, ...series.points.map(point => Number(point.amount_high_total ?? 0)))
  return <><TimelineReadout point={activePoint} /><div className="timeline-viewport">
    {series.points.length === 0 ? <div className="timeline-empty">No events in this period.</div> : <div className={'timeline-bars ' + series.granularity} style={{ minWidth: Math.max(680, series.points.length * (series.granularity === 'year' ? 48 : 32)) }}>
      {series.points.map((point, index) => {
        const other = point.total - point.purchases - point.sales
        const amountLow = Number(point.amount_low_total ?? 0)
        const amountHigh = Number(point.amount_high_total ?? 0)
        return <button className="timeline-column with-amount" key={point.period} onClick={() => onSelect(point.period)} onPointerEnter={() => setActivePeriod(point.period)} onFocus={() => setActivePeriod(point.period)} aria-label={'Filter to ' + point.period + ': ' + number(point.total) + ' events, reported range ' + shortAmountRange(point)}>
          <span className="timeline-value" style={{ bottom: 'calc(' + (point.total / maximum * 100) + '% + 3px)' }}>{point.total > 0 ? number(point.total) : ''}</span>
          <span className="timeline-bar" style={{ height: (point.total / maximum * 100) + '%' }}>
            {point.total > 0 && <>
              <i className="timeline-other" style={{ height: (other / point.total * 100) + '%' }} />
              <i className="timeline-sale" style={{ height: (point.sales / point.total * 100) + '%' }} />
              <i className="timeline-purchase" style={{ height: (point.purchases / point.total * 100) + '%' }} />
            </>}
          </span>
          {amountHigh > 0 && <span className="timeline-amount" style={{ height: (amountHigh / amountMaximum * 100) + '%' }} aria-hidden="true"><i className="timeline-amount-upper" style={{ height: ((amountHigh - amountLow) / amountHigh * 100) + '%' }} /><i className="timeline-amount-lower" style={{ height: (amountLow / amountHigh * 100) + '%' }} /></span>}
          <span className="timeline-label">{series.granularity === 'year' ? point.period : index % 3 === 0 ? point.period.slice(2) : ''}</span>
        </button>
      })}
    </div>}</div></>
}

export function App() {
  const [path, setPath] = useState(window.location.pathname)
  const [draft, setDraft] = useState<Filters>(empty)
  const [filters, setFilters] = useState<Filters>(empty)
  const [offset, setOffset] = useState(0)
  const [view, setView] = useState<View>({ kind: 'loading' })
  const [sortKey, setSortKey] = useState<SortKey>('available_at')
  const [sortOrder, setSortOrder] = useState<SortOrder>('desc')
  const [granularity, setGranularity] = useState<Granularity>('year')

  useEffect(() => {
    const onPopState = () => setPath(window.location.pathname)
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  useEffect(() => {
    if (path === '/people' || path.startsWith('/people/')) return
    const controller = new AbortController()
    const memberSearch = filters.member.trim()
    const query = {
      as_of: filters.date === '' ? new Date().toISOString() : filters.date + 'T23:59:59.999Z',
      ...(memberSearch ? (/^[A-Za-z][0-9]{6}$/.test(memberSearch)
        ? { member_id: memberSearch.toUpperCase() }
        : { member_name: memberSearch }) : {}),
      ...(filters.ticker ? { ticker: filters.ticker.toUpperCase() } : {}),
      ...(filters.action ? { action: filters.action } : {}),
      ...(filters.chamber ? { chamber: filters.chamber } : {}),
      ...(filters.availableFrom ? { available_from: filters.availableFrom } : {}),
      ...(filters.availableTo ? { available_to: filters.availableTo } : {}),
    }
    Promise.all([
      api.GET('/api/trade-events', { params: { query: { ...query, limit: pageSize, offset, sort_by: sortKey, sort_order: sortOrder } }, signal: controller.signal }),
      api.GET('/api/trade-events/summary', { params: { query }, signal: controller.signal }),
      api.GET('/api/trade-events/timeseries', { params: { query: { ...query, granularity } }, signal: controller.signal }),
    ]).then(([page, summary, series]) => {
      if (page.data === undefined || summary.data === undefined || series.data === undefined) throw new Error('Could not load disclosures')
      setView({ kind: 'ready', page: page.data, summary: summary.data, series: series.data })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setView({ kind: 'error', message: error instanceof Error ? error.message : 'Could not load disclosures' })
    })
    return () => controller.abort()
  }, [filters, offset, sortKey, sortOrder, granularity, path])

  function navigate(nextPath: string) {
    window.history.pushState({}, '', nextPath)
    setPath(nextPath)
    window.scrollTo(0, 0)
  }

  function apply(next: Filters) {
    setView({ kind: 'loading' })
    setOffset(0)
    setDraft(next)
    setFilters(next)
  }
  const onMember = (member: string) => navigate('/people/' + member)
  const onTicker = (ticker: string) => apply({ ...filters, ticker })
  function selectPeriod(period: string) {
    const availableFrom = granularity === 'year' ? period + '-01-01' : period + '-01'
    const availableTo = granularity === 'year'
      ? period + '-12-31'
      : new Date(Date.UTC(Number(period.slice(0, 4)), Number(period.slice(5, 7)), 0)).toISOString().slice(0, 10)
    apply({ ...filters, availableFrom, availableTo })
  }
  function changeSort(key: SortKey) {
    setView({ kind: 'loading' })
    setOffset(0)
    setSortOrder(key === sortKey && sortOrder === 'desc' ? 'asc' : 'desc')
    setSortKey(key)
  }
  function sortHeading(label: string, key: SortKey, right = false) {
    const active = sortKey === key
    return <th className={right ? 'right' : undefined} aria-sort={active ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'}>
      <button className={'sort-heading' + (active ? ' active' : '')} onClick={() => changeSort(key)} title={'Sort by ' + label}>
        {label}<span className={'sort-icon ' + (active ? sortOrder : 'both')} aria-hidden="true" />
      </button>
    </th>
  }

  function content() {
    switch (view.kind) {
      case 'loading': return <div className="status">Loading disclosure events…</div>
      case 'error': return <div className="status error">{view.message}. Check the API and imported snapshot.</div>
      case 'ready': {
        const { page, summary, series } = view
        const memberMax = Math.max(1, ...summary.members.map(item => item.count))
        const tickerMax = Math.max(1, ...summary.tickers.map(item => item.count))
        const amountMax = Math.max(1, ...summary.amounts.map(item => item.count))
        const amountPeak = Math.max(0, ...series.points.map(point => Number(point.amount_high_total ?? 0)))
        return <>
          <div className="metrics">
            {([['EVENTS', summary.total], ['PURCHASES', summary.purchases], ['SALES', summary.sales], ['MEMBERS', summary.distinct_members], ['TICKERS', summary.distinct_tickers]] as const).map(([label, value]) => <div key={label}><small>{label}</small><strong>{number(value)}</strong></div>)}
          </div>
          <section className="timeline-panel">
            <div className="timeline-head"><div><p className="eyebrow">02 / TIME SERIES</p><h3>Disclosure activity</h3><p>Current known event versions by public availability date. Select a bar to filter that period.</p></div><div className="timeline-controls"><span>GROUP BY</span><button className={granularity === 'year' ? 'selected' : ''} onClick={() => { setView({ kind: 'loading' }); setGranularity('year') }}>YEAR</button><button className={granularity === 'month' ? 'selected' : ''} onClick={() => { setView({ kind: 'loading' }); setGranularity('month') }}>MONTH</button></div></div>
            <div className="timeline-scale"><span>COUNT PEAK <b>{number(Math.max(0, ...series.points.map(point => point.total)))}</b></span><span>AMOUNT UPPER PEAK <b>{series.points.some(point => point.amount_high_total !== null) ? money(String(amountPeak)) : '—'}</b></span></div>
            <Timeline series={series} onSelect={selectPeriod} />
            <div className="timeline-legend"><span><i className="purchase-key" />Purchases</span><span><i className="sale-key" />Sales</span><span><i className="other-key" />Other actions</span><span><i className="amount-key" />Reported amount range</span></div>
            <p className="timeline-note">Grey bars use a separate dollar scale. Solid grey is the sum of reported lower bounds; light grey extends to upper bounds. Events without a complete range are excluded from the dollar total.</p>
          </section>
          <div className="summary-grid">
            <section className="card"><h3>Most active members <span>TOP 10</span></h3>{summary.members.map(item => <RankRow key={item.member_id} label={item.display_name} value={item.count} maximum={memberMax} onClick={() => onMember(item.member_id)} />)}<p className="card-note">Top 10 shown. Search any member by name or ID above.</p></section>
            <section className="card"><h3>Most disclosed tickers <span>TOP 10</span></h3>{summary.tickers.map(item => <RankRow key={item.ticker} label={item.ticker} value={item.count} maximum={tickerMax} onClick={() => onTicker(item.ticker)} />)}</section>
            <section className="card"><h3>Reported sizes <span>TOP 10 RANGES</span></h3>{summary.amounts.map((item, index) => <RankRow key={index} label={range(item.amount_low, item.amount_high)} value={item.count} maximum={amountMax} />)}</section>
          </div>
          <div className="table-title"><h3>Disclosure events</h3><span>{number(page.total)} matching · {page.total === 0 ? 0 : offset + 1}–{Math.min(offset + pageSize, page.total)} shown</span></div>
          <div className="table-wrap"><table><thead><tr><th>Action</th><th>Member / owner</th><th>Security / asset</th>{sortHeading('Reported range', 'amount_low', true)}{sortHeading('Traded', 'transaction_date')}{sortHeading('Available', 'available_at')}<th>Evidence</th></tr></thead><tbody>{page.items.map(event => <Row key={event.event_id + ':' + event.version} event={event} onMember={onMember} onTicker={onTicker} />)}</tbody></table>{page.items.length === 0 && <div className="status">No events match these filters.</div>}</div>
          <div className="pagination"><button disabled={offset === 0} onClick={() => { setView({ kind: 'loading' }); setOffset(offset - pageSize) }}><span className="chevron left" aria-hidden="true" />Previous</button><span>Page {Math.floor(offset / pageSize) + 1}</span><button disabled={offset + pageSize >= page.total} onClick={() => { setView({ kind: 'loading' }); setOffset(offset + pageSize) }}>Next<span className="chevron" aria-hidden="true" /></button></div>
        </>
      }
      default: { const unreachable: never = view; return unreachable }
    }
  }

  if (path === '/people' || path.startsWith('/people/')) {
    const match = /^\/people\/([A-Z][0-9]{6})\/?$/.exec(path)
    return <PeoplePage memberId={match?.[1] ?? null} navigate={navigate} />
  }

  return <main className="app-shell">
    <aside className="command-rail" aria-label="Primary navigation">
      <div className="rail-sigil" aria-hidden="true">S<span /></div>
      <span className="rail-caption">SC / 01</span>
      <button className="rail-link active" aria-current="page" onClick={() => navigate('/')}><span className="rail-icon feed-icon" aria-hidden="true" /><small>FEED</small></button>
      <button className="rail-link" onClick={() => navigate('/people')}><span className="rail-icon people-icon" aria-hidden="true" /><small>PEOPLE</small></button>
      <div className="rail-spacer" />
      <span className="rail-vertical">PUBLIC INTELLIGENCE / RESEARCH TERMINAL</span>
      <span className="rail-bottom">01</span>
    </aside>
    <header>
      <div className="brand"><span className="mark">SC</span> STATECRAFT <span className="brand-version">/ COMMAND DESK</span></div>
      <span className="header-center">NODE 01 <b aria-hidden="true" /> CONGRESSIONAL DISCLOSURES</span>
      <button className="header-nav" onClick={() => navigate('/people')}>OPEN PEOPLE INDEX ↗</button>
      <span className={'system-state ' + view.kind}><i aria-hidden="true" />{view.kind === 'ready' ? 'DATA LINK ACTIVE' : view.kind === 'loading' ? 'SYNCING DATA' : 'DATA LINK ERROR'}</span>
    </header>
    <section className="intro">
      <div className="hero-copy">
        <p className="eyebrow">SYSTEM://TRADE_INTELLIGENCE <span className="hero-sequence">[ 001 / LIVE ARCHIVE ]</span></p>
        <h1>Read the signal.<br /><em>Trace the source.</em></h1>
        <p>Explore reported House and Senate trades as they became publicly available. Amounts are disclosed ranges; patterns are research signals, not proof of misconduct or returns.</p>
        <div className="hero-tags"><span>HOUSE + SENATE</span><span>VERSIONED EVENTS</span><span>SOURCE LINKED</span></div>
      </div>
      <aside className="hero-console" aria-label="Research data status">
        <div className="console-top"><span>SC://SURVEILLANCE_GRID</span><span className="console-controls">● ● ●</span></div>
        <div className="radar" aria-hidden="true"><div className="radar-core">SC<span>01</span></div><span className="radar-label north">N / 00</span><span className="radar-label east">E / 90</span><span className="radar-label south">S / 180</span><span className="radar-label west">W / 270</span></div>
        <div className="console-data"><div><span>VISIBLE EVENTS</span><strong>{view.kind === 'ready' ? number(view.summary.total) : '—'}</strong></div><div><span>KNOWN BY</span><strong>{view.kind === 'ready' ? day(view.page.as_of) : '—'}</strong></div></div>
        <div className="console-foot">PUBLIC RECORDS <span aria-hidden="true" /> SOURCE VERIFIED</div>
      </aside>
    </section>
    <section className="workspace">
      <div className="command-path" aria-label="Current workspace"><span className="path-segment path-primary"><i className="terminal-icon" aria-hidden="true" /> SC://ROOT</span><span className="path-segment path-secondary">TRADE EVENTS</span><span className="path-segment path-tertiary">{view.kind === 'ready' ? 'AS OF ' + day(view.page.as_of) : 'AWAITING DATA'}</span><span className="path-tail">READ ONLY <i className="status-lock" aria-hidden="true" /></span></div>
      <div className="heading"><div><p className="eyebrow">01 / QUERY TERMINAL</p><h2>Trade disclosure view</h2></div><span>Latest known versions · click table headings to sort</span></div>
      <div className="filter-caption"><span>QUERY://TRADE_EVENTS</span><span>SET PARAMETERS BELOW <b>↘</b></span></div>
      <form className="filters" onSubmit={event => { event.preventDefault(); apply(draft) }}>
        <label>Member name or ID<input value={draft.member} onChange={event => setDraft({ ...draft, member: event.target.value })} placeholder="Nancy Pelosi or P000197" /></label>
        <label>Ticker<input value={draft.ticker} onChange={event => setDraft({ ...draft, ticker: event.target.value.toUpperCase() })} placeholder="e.g. MSFT" /></label>
        <label>Action<select value={draft.action} onChange={event => setDraft({ ...draft, action: event.target.value })}><option value="">All actions</option><option value="purchase">Purchase</option><option value="sale">Sale</option><option value="exchange">Exchange</option><option value="unmarked">Unmarked</option></select></label>
        <label>Chamber<select value={draft.chamber} onChange={event => setDraft({ ...draft, chamber: event.target.value })}><option value="">Both chambers</option><option value="house">House</option><option value="senate">Senate</option></select></label>
        <label>Known by date<input type="date" value={draft.date} onChange={event => setDraft({ ...draft, date: event.target.value })} /></label>
        <label>Available from<input type="date" value={draft.availableFrom} max={draft.availableTo || undefined} onChange={event => setDraft({ ...draft, availableFrom: event.target.value })} /></label>
        <label>Available through<input type="date" value={draft.availableTo} min={draft.availableFrom || undefined} onChange={event => setDraft({ ...draft, availableTo: event.target.value })} /></label>
        <button className="primary" type="submit">Apply filters</button><button className="clear" type="button" onClick={() => apply(empty)}>Clear</button>
      </form>
      {content()}
    </section>
    <footer>STATECRAFT · Source linked research. Availability dates are reconstructed, not live collector observations.</footer>
  </main>
}
