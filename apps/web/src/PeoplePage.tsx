import { useEffect, useState } from 'react'
import { api } from './api/client'
import type { components } from './api/schema'
import { shortAmountRange, TimelineReadout } from './TimelineReadout'

type Member = components['schemas']['MemberProfile']
type SearchItem = components['schemas']['MemberSearchItem']
type Page = components['schemas']['TradeEventPage']
type Summary = components['schemas']['TradeEventSummary']
type Series = components['schemas']['TradeEventTimeseries']
type SearchView =
  | { kind: 'idle' }
  | { kind: 'loading' }
  | { kind: 'ready'; items: SearchItem[] }
  | { kind: 'error' }
type ProfileView =
  | { kind: 'idle' }
  | { kind: 'loading' }
  | { kind: 'ready'; member: Member; page: Page; summary: Summary; series: Series }
  | { kind: 'error' }

const number = (value: number) => new Intl.NumberFormat('en-US').format(value)
const day = (value: string | null) => value?.slice(0, 10) ?? 'Unknown'
const money = (value: string | null) => value === null ? '?' : '$' + number(Number(value))
const range = (low: string | null, high: string | null) => money(low) + '–' + money(high)

function MemberTimeline({ series, granularity, setGranularity }: {
  series: Series
  granularity: 'year' | 'month'
  setGranularity: (value: 'year' | 'month') => void
}) {
  const [activePeriod, setActivePeriod] = useState<string | null>(null)
  const activePoint = series.points.find(point => point.period === activePeriod) ?? series.points[series.points.length - 1]
  const countMaximum = Math.max(1, ...series.points.map(point => point.total))
  const amountMaximum = Math.max(1, ...series.points.map(point => Number(point.amount_high_total ?? 0)))
  return <section className="timeline-panel person-activity">
    <div className="timeline-head"><div><p className="eyebrow">ACTIVITY / PUBLIC AVAILABILITY</p><h3>Disclosure timeline</h3><p>Current known event versions, grouped by the date they became available.</p></div><div className="timeline-controls"><span>GROUP BY</span><button className={granularity === 'year' ? 'selected' : ''} onClick={() => setGranularity('year')}>YEAR</button><button className={granularity === 'month' ? 'selected' : ''} onClick={() => setGranularity('month')}>MONTH</button></div></div>
    <div className="timeline-scale"><span>COUNT PEAK <b>{number(Math.max(0, ...series.points.map(point => point.total)))}</b></span><span>AMOUNT UPPER PEAK <b>{series.points.some(point => point.amount_high_total !== null) ? money(String(amountMaximum)) : '—'}</b></span></div>
    <TimelineReadout point={activePoint} />
    <div className="timeline-viewport">{series.points.length === 0 ? <div className="timeline-empty">No activity in this snapshot.</div> : <div className={'timeline-bars ' + granularity} style={{ minWidth: Math.max(680, series.points.length * (granularity === 'year' ? 48 : 32)) }}>{series.points.map((point, index) => {
      const amountLow = Number(point.amount_low_total ?? 0)
      const amountHigh = Number(point.amount_high_total ?? 0)
      return <div className="timeline-column with-amount" key={point.period} role="img" tabIndex={0} onPointerEnter={() => setActivePeriod(point.period)} onFocus={() => setActivePeriod(point.period)} aria-label={point.period + ': ' + number(point.total) + ' events, reported range ' + shortAmountRange(point)}>
        <span className="timeline-bar" style={{ height: (point.total / countMaximum * 100) + '%' }} aria-hidden="true"><i className="timeline-other" style={{ height: ((point.total - point.purchases - point.sales) / Math.max(1, point.total) * 100) + '%' }} /><i className="timeline-sale" style={{ height: (point.sales / Math.max(1, point.total) * 100) + '%' }} /><i className="timeline-purchase" style={{ height: (point.purchases / Math.max(1, point.total) * 100) + '%' }} /></span>
        {amountHigh > 0 && <span className="timeline-amount" style={{ height: (amountHigh / amountMaximum * 100) + '%' }} aria-hidden="true"><i className="timeline-amount-upper" style={{ height: ((amountHigh - amountLow) / amountHigh * 100) + '%' }} /><i className="timeline-amount-lower" style={{ height: (amountLow / amountHigh * 100) + '%' }} /></span>}
        <span className="timeline-label" aria-hidden="true">{granularity === 'year' ? point.period : index % 3 === 0 ? point.period.slice(2) : ''}</span>
      </div>
    })}</div>}</div>
    <div className="timeline-legend"><span><i className="purchase-key" />Purchases</span><span><i className="sale-key" />Sales</span><span><i className="other-key" />Other actions</span><span><i className="amount-key" />Reported amount range</span></div>
    <p className="timeline-note">Grey bars use a separate dollar scale. Solid grey is the sum of reported lower bounds; light grey extends to upper bounds. Events without a complete range are excluded from the dollar total.</p>
  </section>
}

export function PeoplePage({ memberId, navigate }: {
  memberId: string | null
  navigate: (path: string) => void
}) {
  const [search, setSearch] = useState('')
  const [matches, setMatches] = useState<SearchView>({ kind: 'idle' })
  const [profile, setProfile] = useState<ProfileView>({ kind: 'idle' })
  const [granularity, setGranularity] = useState<'year' | 'month'>('year')

  useEffect(() => {
    const query = search.trim()
    if (query.length < 2) {
      setMatches({ kind: 'idle' })
      return
    }
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      setMatches({ kind: 'loading' })
      api.GET('/api/members', { params: { query: { q: query, limit: 10 } }, signal: controller.signal })
        .then(({ data }) => {
          if (data === undefined) throw new Error('Search failed')
          setMatches({ kind: 'ready', items: data.items })
        })
        .catch(() => { if (!controller.signal.aborted) setMatches({ kind: 'error' }) })
    }, 250)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [search])

  useEffect(() => {
    if (memberId === null) {
      setProfile({ kind: 'idle' })
      return
    }
    const controller = new AbortController()
    setProfile({ kind: 'loading' })
    const asOf = new Date().toISOString()
    Promise.all([
      api.GET('/api/members/{member_id}', { params: { path: { member_id: memberId } }, signal: controller.signal }),
      api.GET('/api/trade-events', { params: { query: { member_id: memberId, as_of: asOf, limit: 12 } }, signal: controller.signal }),
      api.GET('/api/trade-events/summary', { params: { query: { member_id: memberId, as_of: asOf } }, signal: controller.signal }),
      api.GET('/api/trade-events/timeseries', { params: { query: { member_id: memberId, as_of: asOf, granularity } }, signal: controller.signal }),
    ]).then(([member, page, summary, series]) => {
      if (member.data === undefined || page.data === undefined || summary.data === undefined || series.data === undefined) throw new Error('Profile unavailable')
      setProfile({ kind: 'ready', member: member.data, page: page.data, summary: summary.data, series: series.data })
    }).catch(() => { if (!controller.signal.aborted) setProfile({ kind: 'error' }) })
    return () => controller.abort()
  }, [memberId, granularity])

  function openMember(id: string) {
    setSearch('')
    navigate('/people/' + id)
  }

  function detail() {
    switch (profile.kind) {
      case 'idle': return <div className="people-empty"><span className="people-empty-mark" aria-hidden="true"><i className="people-icon" /></span><h2>Find a member</h2><p>Search a name or Bioguide ID to see their disclosure history, ownership categories, ticker activity, and original filings.</p></div>
      case 'loading': return <div className="status">Loading member research profile…</div>
      case 'error': return <div className="status error">Member profile unavailable. Check the ID and API connection.</div>
      case 'ready': {
        const { member, page, summary, series } = profile
        const ownerMax = Math.max(1, ...member.owner_counts.map(item => item.count))
        const tickerMax = Math.max(1, ...summary.tickers.map(item => item.count))
        return <>
          <section className="person-hero">
            <div><p className="eyebrow">PERSONNEL FILE / {member.member_id}</p><h2>{member.display_name}</h2><div className="person-badges"><span>{member.chamber.toUpperCase()}</span><span>BIOGUIDE ID: {member.member_id}</span><span>DISCLOSURE RECORD</span></div><p>Records are attributed to this member's disclosed household. Owner categories below show who was reported as holding the asset.</p></div>
            <div className="person-identity"><span>IDENTITY KEY</span><strong>{member.member_id}</strong><small>Use this Bioguide ID for exact lookup across the research view.</small></div>
          </section>
          <div className="metrics person-metrics">
            {([['EVENTS', member.event_count], ['FILINGS', member.filing_count], ['PURCHASES', member.purchase_count], ['SALES', member.sale_count], ['TICKERS', member.distinct_tickers]] as const).map(([label, value]) => <div key={label}><small>{label}</small><strong>{number(value)}</strong></div>)}
          </div>
          <div className="person-grid">
            <section className="card"><h3>Ownership reported <span>ALL EVENTS</span></h3>{member.owner_counts.map(item => <div className="rank" key={item.owner}><span className="rank-label">{item.owner.replaceAll('_', ' ')}</span><span className="rank-track"><span style={{ width: (item.count / ownerMax * 100) + '%' }} /></span><b>{number(item.count)}</b></div>)}<p className="card-note">Ownership follows the disclosure's reported category.</p></section>
            <section className="card"><h3>Most disclosed tickers <span>TOP 10</span></h3>{summary.tickers.map(item => <div className="rank" key={item.ticker}><span className="rank-label">{item.ticker}</span><span className="rank-track"><span style={{ width: (item.count / tickerMax * 100) + '%' }} /></span><b>{number(item.count)}</b></div>)}</section>
            <section className="card person-dates"><h3>Record coverage <span>LOCAL SNAPSHOT</span></h3><dl><div><dt>First trade date</dt><dd>{day(member.first_transaction_date)}</dd></div><div><dt>Last trade date</dt><dd>{day(member.last_transaction_date)}</dd></div><div><dt>First public availability</dt><dd>{day(member.first_available_at)}</dd></div><div><dt>Latest public availability</dt><dd>{day(member.last_available_at)}</dd></div></dl><p className="card-note">Availability is reconstructed from source data.</p></section>
          </div>
          <MemberTimeline series={series} granularity={granularity} setGranularity={setGranularity} />
          <div className="person-lists">
            <section className="person-list"><h3>Recent source filings <span>{number(member.filing_count)} TOTAL</span></h3>{member.recent_filings.length === 0 ? <p className="card-note">No filing references available.</p> : member.recent_filings.map(filing => <a className="filing-row" key={filing.doc_id} href={filing.source_url} target="_blank" rel="noreferrer"><span><b>#{filing.doc_id}</b><small>Filed {day(filing.filing_date)} · Available {day(filing.available_at)}</small></span><span>OPEN ↗</span></a>)}</section>
            <section className="person-list"><h3>Recent disclosed events <span>LAST 12</span></h3>{page.items.map(event => <a className="filing-row" key={event.event_id + ':' + event.version} href={event.source_url} target="_blank" rel="noreferrer"><span><b>{event.ticker ?? event.asset_description ?? 'Unresolved asset'}</b><small>{event.action.toUpperCase()} · {event.owner?.replaceAll('_', ' ') ?? 'owner unknown'} · {range(event.amount_low, event.amount_high)}</small></span><span>{day(event.available_at)} ↗</span></a>)}</section>
          </div>
        </>
      }
      default: { const unreachable: never = profile; return unreachable }
    }
  }

  return <main className="app-shell people-page">
    <aside className="command-rail" aria-label="Primary navigation">
      <div className="rail-sigil" aria-hidden="true">S<span /></div>
      <span className="rail-caption">SC / 02</span>
      <button className="rail-link" onClick={() => navigate('/')}><span className="rail-icon feed-icon" aria-hidden="true" /><small>FEED</small></button>
      <button className="rail-link active" aria-current="page" onClick={() => navigate('/people')}><span className="rail-icon people-icon" aria-hidden="true" /><small>PEOPLE</small></button>
      <div className="rail-spacer" />
      <span className="rail-vertical">PUBLIC INTELLIGENCE / RESEARCH TERMINAL</span>
      <span className="rail-bottom">02</span>
    </aside>
    <header><button className="brand brand-button" onClick={() => navigate('/')}><span className="mark">SC</span> STATECRAFT <span className="brand-version">/ COMMAND DESK</span></button><span className="header-center">NODE 02 <b aria-hidden="true" /> PERSONNEL INDEX</span><button className="header-nav" onClick={() => navigate('/')}>OPEN DISCLOSURE FEED ↗</button></header>
    <section className="people-intro"><p className="eyebrow">SYSTEM://PERSONNEL_INDEX <span className="hero-sequence">[ 002 / HOUSEHOLD RECORDS ]</span></p><h1>Map the players.<br /><em>Trace every filing.</em></h1><p>Search the members represented in the disclosure event dataset. A name resolves to the Bioguide ID used throughout Statecraft.</p></section>
    <section className="workspace people-workspace">
      <div className="command-path" aria-label="Current workspace"><span className="path-segment path-primary"><i className="terminal-icon" aria-hidden="true" /> SC://ROOT</span><span className="path-segment path-secondary">PERSONNEL INDEX</span><span className="path-segment path-tertiary">{memberId ?? 'SEARCH DIRECTORY'}</span><span className="path-tail">PUBLIC RECORDS <i className="public-icon" aria-hidden="true" /></span></div>
      <div className="people-search-box"><label htmlFor="person-search">SEARCH NAME OR BIOGUIDE ID</label><div className="people-search-input"><span className="search-icon" aria-hidden="true" /><input id="person-search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Nancy Pelosi or P000197" autoComplete="off" /><button onClick={() => setSearch('')} disabled={search === ''}>CLEAR</button></div>
        {(() => { switch (matches.kind) {
          case 'idle': return null
          case 'loading': return <div className="people-search-results"><p>Searching member records…</p></div>
          case 'error': return <div className="people-search-results"><p>Search unavailable.</p></div>
          case 'ready': return <div className="people-search-results">{matches.items.length === 0 ? <p>No members found. Try a shorter name or Bioguide ID.</p> : matches.items.map(item => <button key={item.member_id} onClick={() => openMember(item.member_id)}><span><b>{item.display_name}</b><small>{item.chamber.toUpperCase()} · {number(item.event_count)} events</small></span><strong>{item.member_id} ↗</strong></button>)}</div>
          default: { const unreachable: never = matches; return unreachable }
        } })()}
      </div>
      {detail()}
    </section>
    <footer>STATECRAFT · Household disclosures and source evidence. A research profile does not imply misconduct or investment performance.</footer>
  </main>
}
