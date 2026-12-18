/**
 * Risk movers: names whose reporting turned riskier or calmer, week on week.
 *
 * The pipeline writes risk_movers.json (backend/app/services/analytics.py,
 * risk_movers): for each company, person or agency with at least two
 * published articles in the last seven days, the mean risk score of those
 * articles against the mean for the seven days before. A company's own risk
 * level only ever goes up, so this is the one place the site can show risk
 * easing as well as rising.
 */

export interface MoverRow {
  key?: string;
  label?: string;
  recent_avg?: number | null;
  previous_avg?: number | null;
  delta?: number | null;
  recent_mentions?: number;
  previous_mentions?: number;
}

export interface MoversPayload {
  movers?: MoverRow[];
  window_days?: number;
  generated?: string;
}

export interface Mover {
  label: string;
  /** Mean article risk (0 to 100), last window. */
  now: number;
  /** Mean article risk, the window before. */
  before: number;
  /** now - before, one decimal. */
  delta: number;
  mentions: number;
}

export interface Movers {
  rising: Mover[];
  easing: Mover[];
  windowDays: number;
  /** YYYY-MM-DD the pipeline computed this, or "" when the export does not say. */
  asOf: string;
  /** The largest |delta| shown, for scaling bars; at least 1. */
  scale: number;
}

/** Smaller moves are noise in a 0-100 score averaged over a handful of articles. */
export const MIN_DELTA = 5;
/** An export older than this describes a week that is no longer "this week". */
export const MAX_AGE_DAYS = 10;

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/**
 * The movers worth showing, split by direction and strongest first. Rows
 * without a previous week (new names) are left out: with nothing to compare
 * against they have not moved. `keep` drops rows the site must not publish
 * (unpublished names). Returns null when there is nothing to show, or the
 * export is stale against `now`.
 */
export function riskMovers(
  payload: MoversPayload | null | undefined,
  now: Date,
  keep: (rows: MoverRow[]) => MoverRow[] = (rows) => rows,
  perSide = 5,
): Movers | null {
  const rows = Array.isArray(payload?.movers) ? payload.movers : [];
  const asOf = typeof payload?.generated === "string" ? payload.generated.slice(0, 10) : "";
  if (asOf) {
    const age = (now.getTime() - Date.parse(`${asOf}T12:00:00Z`)) / 864e5;
    if (Number.isNaN(age) || age > MAX_AGE_DAYS) return null;
  }
  const movers: Mover[] = [];
  for (const row of keep(rows)) {
    const label = String(row?.label ?? "").trim();
    const nowAvg = num(row?.recent_avg);
    const before = num(row?.previous_avg);
    const delta = num(row?.delta);
    if (!label || nowAvg === null || before === null || delta === null) continue;
    if (Math.abs(delta) < MIN_DELTA) continue;
    movers.push({ label, now: nowAvg, before, delta, mentions: Math.max(0, Math.trunc(num(row?.recent_mentions) ?? 0)) });
  }
  const strongest = (a: Mover, b: Mover) => Math.abs(b.delta) - Math.abs(a.delta) || b.mentions - a.mentions || a.label.localeCompare(b.label);
  const rising = movers.filter((m) => m.delta > 0).sort(strongest).slice(0, perSide);
  const easing = movers.filter((m) => m.delta < 0).sort(strongest).slice(0, perSide);
  if (!rising.length && !easing.length) return null;
  const scale = Math.max(1, ...[...rising, ...easing].map((m) => Math.abs(m.delta)));
  const windowDays = Math.max(1, Math.trunc(num(payload?.window_days) ?? 7));
  return { rising, easing, windowDays, asOf, scale };
}

/** "+14.2" / "−21.6" with a true minus sign, for reading and for screen readers. */
export function signed(delta: number): string {
  const v = Math.abs(delta).toFixed(1).replace(/\.0$/, "");
  return delta > 0 ? `+${v}` : delta < 0 ? `\u2212${v}` : "0";
}
