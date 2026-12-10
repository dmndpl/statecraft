import type { components } from './api/schema'

type Point = components['schemas']['TradeEventTimeBucket']

const number = (value: number) => new Intl.NumberFormat('en-US').format(value)
const compact = (value: string) => '$' + new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 }).format(Number(value))

export function shortAmountRange(point: Point): string {
  return point.amount_low_total === null || point.amount_high_total === null
    ? '—'
    : compact(point.amount_low_total) + '–' + compact(point.amount_high_total)
}

export function TimelineReadout({ point }: { point: Point | undefined }) {
  return <div className="timeline-readout" aria-label="Selected chart period">
    <span>PERIOD <b>{point?.period ?? '—'}</b></span>
    <span>EVENTS <b>{point === undefined ? '—' : number(point.total)}</b></span>
    <span>BUY / SELL <b>{point === undefined ? '—' : number(point.purchases) + ' / ' + number(point.sales)}</b></span>
    <span>REPORTED RANGE <b>{point === undefined ? '—' : shortAmountRange(point)}</b></span>
    <span>RANGED <b>{point === undefined ? '—' : number(point.amount_events) + '/' + number(point.total)}</b></span>
  </div>
}
