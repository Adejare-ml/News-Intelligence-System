/**
 * Seasonal decoration: when it is on, and in which flavour.
 *
 * The festive season runs from 1 December to 6 January (Epiphany), in the
 * reader's own calendar. Outside it nothing seasonal renders, so the
 * decoration switches itself off without a deploy. New Year's Eve and New
 * Year's Day add gold glitter to the snow.
 *
 * A reader can turn it off (remembered in localStorage) and anyone can
 * preview it with ?season=on, ?season=new-year or ?season=off.
 */

export type SeasonId = "festive" | "new-year";

export interface Season {
  id: SeasonId;
  /** Gold glitter falls with the snow. */
  glitter: boolean;
}

/** localStorage key holding "off" for a reader who turned the snow off. */
export const SEASON_STORAGE_KEY = "aura-season";

/** Inclusive month/day windows (months are 1-based). */
const FESTIVE = { from: { m: 12, d: 1 }, to: { m: 1, d: 6 } };
const NEW_YEAR = { from: { m: 12, d: 31 }, to: { m: 1, d: 1 } };

type MonthDay = { m: number; d: number };

/** Ordinal for comparing month/day pairs. */
function ord({ m, d }: MonthDay): number {
  return m * 100 + d;
}

/** True when the date falls in a window that may wrap over the new year. */
function inWindow(date: Date, from: MonthDay, to: MonthDay): boolean {
  const today = ord({ m: date.getMonth() + 1, d: date.getDate() });
  const a = ord(from);
  const b = ord(to);
  return a <= b ? today >= a && today <= b : today >= a || today <= b;
}

/** The season on this date, or null when nothing seasonal should show. */
export function seasonOn(date: Date): Season | null {
  if (!inWindow(date, FESTIVE.from, FESTIVE.to)) return null;
  const glitter = inWindow(date, NEW_YEAR.from, NEW_YEAR.to);
  return { id: glitter ? "new-year" : "festive", glitter };
}

export interface SeasonState {
  /** The season in play (today's, or a previewed one), or null. */
  season: Season | null;
  /** Whether the decoration should render right now. */
  enabled: boolean;
}

/**
 * Today's season after the reader's choice and any ?season= preview.
 * A preview wins over a stored opt-out so the decoration can be checked
 * on any device, in or out of season.
 */
export function resolveSeason(
  date: Date,
  opts: { override?: string | null; optedOut?: boolean } = {},
): SeasonState {
  const override = (opts.override ?? "").trim().toLowerCase();
  if (override === "off") return { season: seasonOn(date), enabled: false };
  if (override === "on") {
    const season = seasonOn(date) ?? { id: "festive", glitter: false };
    return { season, enabled: true };
  }
  if (override === "new-year") return { season: { id: "new-year", glitter: true }, enabled: true };

  const season = seasonOn(date);
  return { season, enabled: season !== null && !opts.optedOut };
}
