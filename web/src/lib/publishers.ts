/**
 * Who AURA reads: sources.json (every publisher the pipeline has screened,
 * with how many of its stories it kept) and source_health.json (whether each
 * feed and news API is answering), shaped for the sources page.
 *
 * The same publisher reaches the pipeline under many names, depending on
 * the feed that carried the story: "Punch Newspapers", "The Punch",
 * "punchng" and "punchng.com" are one outlet. Names are folded to one
 * outlet before counting.
 */

export interface SourceRow {
  source?: string;
  total?: number;
  published?: number;
  filtered?: number;
  avg_risk?: number;
  last_seen?: string;
}

export interface HealthEntry {
  last_count?: number;
  empty_runs?: number;
  last_ok?: string;
  last_error?: string;
}

export interface Outlet {
  name: string;
  /** Stories screened, all names together. */
  screened: number;
  /** Stories kept as relevant (published). */
  kept: number;
  /** kept / screened, 0 to 1. */
  keepRate: number;
  /** Mean risk score of the stories screened, weighted by count; null when unknown. */
  avgRisk: number | null;
  lastSeen: string;
  /** The names the feeds used, most frequent first. */
  aliases: string[];
}

export interface Feed {
  name: string;
  kind: "outlet" | "api" | "search";
  status: "ok" | "failing" | "quiet";
  lastCount: number;
  emptyRuns: number;
  lastOk: string;
  lastError: string;
}

/** A feed is failing after this many empty runs in a row (rows.STALE_SOURCE_RUNS). */
export const FAILING_AFTER = 3;

// Display names for outlets whose feeds disagree on what to call them.
const ALIASES: Record<string, string> = {
  punch: "Punch",
  punchng: "Punch",
  "punch newspapers": "Punch",
  vanguard: "Vanguard",
  vanguardngr: "Vanguard",
  "the guardian nigeria": "The Guardian Nigeria",
  "guardian nigeria": "The Guardian Nigeria",
  "guardian ng": "The Guardian Nigeria",
  // The Guardian's own API labels its stories "guardian": the UK paper.
  guardian: "The Guardian",
  "premium times": "Premium Times",
  "premium times nigeria": "Premium Times",
  premiumtimesng: "Premium Times",
  "eagle online": "The Eagle Online",
  theeagleonline: "The Eagle Online",
  sunnewsonline: "The Sun",
  "the sun nigeria": "The Sun",
  "daily sun": "The Sun",
  leadership: "Leadership",
  "leadership news": "Leadership",
  dailypost: "Daily Post",
  "daily post nigeria": "Daily Post",
  businessday: "BusinessDay",
  "business day": "BusinessDay",
  nairametrics: "Nairametrics",
  legit: "Legit.ng",
  independentng: "Independent",
  "independent newspaper nigeria": "Independent",
  tribuneonlineng: "Nigerian Tribune",
  "nigerian tribune": "Nigerian Tribune",
  thecable: "TheCable",
  "the cable": "TheCable",
  thisdaylive: "ThisDay",
  thisday: "ThisDay",
  blueprint: "Blueprint",
  "daily trust": "Daily Trust",
  dailytrust: "Daily Trust",
  "channels television": "Channels TV",
  channelstv: "Channels TV",
};

/** "punchng.com" -> "punchng"; "Vanguard News" -> "vanguard"; "The Punch" -> "punch". */
export function outletKey(name: unknown): string {
  return String(name ?? "")
    .toLowerCase()
    .replace(/^https?:\/\//, "")
    .replace(/^www\./, "")
    .replace(/\.(com|ng|co|net|org)(\.ng)?$/g, "")
    .replace(/\.(com|ng)$/g, "")
    .replace(/[^a-z0-9 ]+/g, " ")
    .replace(/\b(news|newspapers?|online|media|ltd|limited)\b/g, " ")
    .replace(/^the\s+/, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function outletName(name: unknown): string {
  const raw = String(name ?? "").trim();
  // The Nigerian Guardian by its domain; a bare "Guardian" may be the UK paper.
  if (/^(?:www\.)?guardian\.ng$/i.test(raw)) return "The Guardian Nigeria";
  const key = outletKey(raw);
  return ALIASES[key] ?? ALIASES[`the ${key}`] ?? raw;
}

const n = (v: unknown) => (typeof v === "number" && Number.isFinite(v) && v > 0 ? v : 0);

/** Publishers folded into outlets, most stories screened first. */
export function outlets(rows: SourceRow[] | null | undefined): Outlet[] {
  const merged = new Map<string, Outlet & { riskSum: number; riskWeight: number; aliasCounts: Map<string, number> }>();
  for (const row of Array.isArray(rows) ? rows : []) {
    const raw = String(row?.source ?? "").trim();
    if (!raw) continue;
    const name = outletName(raw);
    const key = name.toLowerCase();
    const o = merged.get(key) ?? {
      name, screened: 0, kept: 0, keepRate: 0, avgRisk: null, lastSeen: "", aliases: [],
      riskSum: 0, riskWeight: 0, aliasCounts: new Map<string, number>(),
    };
    const total = n(row.total);
    o.screened += total;
    o.kept += n(row.published);
    if (typeof row.avg_risk === "number" && Number.isFinite(row.avg_risk) && total) {
      o.riskSum += row.avg_risk * total;
      o.riskWeight += total;
    }
    const seen = String(row.last_seen ?? "").slice(0, 10);
    if (seen > o.lastSeen) o.lastSeen = seen;
    o.aliasCounts.set(raw, (o.aliasCounts.get(raw) ?? 0) + total);
    merged.set(key, o);
  }
  return [...merged.values()]
    .map(({ riskSum, riskWeight, aliasCounts, ...o }) => ({
      ...o,
      keepRate: o.screened ? o.kept / o.screened : 0,
      avgRisk: riskWeight ? Math.round((riskSum / riskWeight) * 10) / 10 : null,
      aliases: [...aliasCounts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([a]) => a),
    }))
    .sort((a, b) => b.screened - a.screened || a.name.localeCompare(b.name));
}

/** source_health.json's feeds, failing first, then by name. */
export function feeds(health: { sources?: Record<string, HealthEntry> } | null | undefined): Feed[] {
  const sources = health?.sources && typeof health.sources === "object" ? health.sources : {};
  const order = { failing: 0, quiet: 1, ok: 2 } as const;
  return Object.entries(sources)
    .map(([key, e]): Feed => {
      const emptyRuns = Math.trunc(n(e?.empty_runs));
      const lastCount = Math.trunc(n(e?.last_count));
      const outlet = key.startsWith("Outlet: ");
      return {
        name: outlet ? key.slice("Outlet: ".length) : key,
        kind: outlet ? "outlet" : key === "Google News RSS" ? "search" : "api",
        status: emptyRuns >= FAILING_AFTER ? "failing" : lastCount > 0 ? "ok" : "quiet",
        lastCount,
        emptyRuns,
        lastOk: String(e?.last_ok ?? "").slice(0, 10),
        lastError: String(e?.last_error ?? ""),
      };
    })
    .sort((a, b) => order[a.status] - order[b.status] || a.name.localeCompare(b.name));
}

/** What a failure reason means for a reader, in plain words. */
export function explainError(reason: string): string {
  const code = /^HTTP (\d{3})$/.exec(reason)?.[1];
  if (code === "401" || code === "403") return "refusing AURA's requests";
  if (code === "404") return "no longer at its address";
  if (code === "429") return "limiting how often AURA may ask";
  if (code && code.startsWith("5")) return "having server trouble";
  if (/timeout/i.test(reason)) return "not answering in time";
  if (/connection/i.test(reason)) return "unreachable";
  return reason ? "failing" : "";
}
