/**
 * Build-time access to the pipeline's exports.
 *
 * Pages read the JSON at build time, so every number is already in the HTML:
 * nothing renders as "0" while a fetch is in flight, and no section stays
 * hidden because a request failed. Each pipeline run commits new data, and
 * that commit triggers a rebuild.
 */
import { readFileSync, existsSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import type { Article } from "./stories.ts";
import type { CompanyRow, PersonMove } from "./entities.ts";
import type { ProcurementRow } from "./procurement.ts";
import { publicRecords, type PscRecord } from "./psc.ts";
import { readCorrections } from "./corrections.ts";
import type { Cooccurrence } from "./comentions.ts";
import type { AgencyRow } from "./agencies.ts";
import { hiddenNames, namesHidden, scrubDigest, withoutHidden, withoutHiddenLines } from "./suppressed.ts";
import type { MoversPayload } from "./movers.ts";
import { isFindingFile, publishableFindings, type Finding } from "./findings.ts";

const DATA_DIR = process.env.AURA_DATA_DIR
  ? resolve(process.env.AURA_DATA_DIR)
  : resolve(process.cwd(), "../backend/app/static/data");

const cache = new Map<string, unknown>();

export function readJson<T>(name: string, fallback: T): T {
  if (cache.has(name)) return cache.get(name) as T;
  const path = resolve(DATA_DIR, name);
  let value: T = fallback;
  if (existsSync(path)) {
    try {
      value = JSON.parse(readFileSync(path, "utf-8")) as T;
    } catch (err) {
      console.warn(`[aura] could not parse ${name}: ${(err as Error).message}`);
    }
  } else {
    console.warn(`[aura] missing data file ${name}`);
  }
  cache.set(name, value);
  return value;
}

export function readText(name: string): string {
  const path = resolve(DATA_DIR, name);
  return existsSync(path) ? readFileSync(path, "utf-8") : "";
}

/**
 * Every file in digests/ (sent Morning Brief editions), parsed, without the
 * items that name an unpublished entity (as emailDigest below); lib/morning.ts
 * decides which are editions.
 */
export function sentDigests(): unknown[] {
  const dir = resolve(DATA_DIR, "digests");
  if (!existsSync(dir)) return [];
  const names = hidden();
  return readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => {
    const raw = readJson<unknown>(`digests/${f}`, null);
    return raw && typeof raw === "object" && !Array.isArray(raw) ? scrubDigest(raw as Record<string, unknown>, names) : raw;
  });
}

/**
 * Names the owner has unpublished (scripts/unpublish.py). Every loader
 * below that returns rows about people or companies leaves them out, so
 * pages, search, the sitemap and the email never read them.
 */
export const hidden = () => hiddenNames(readJson<unknown>("suppressed.json", []));

export const articles = () => withoutHidden(readJson<Article[]>("latest.json", []), hidden());
/** Register rows the site may publish. Every page reads the register through this. */
export const psc = () => publicRecords(withoutHidden(readJson<PscRecord[]>("significant_control.json", []), hidden()));
export const companies = () => withoutHidden(readJson<CompanyRow[]>("companies.json", []), hidden());
export const people = () => withoutHidden(readJson<PersonMove[]>("people.json", []), hidden());
/** agencies.json: public bodies and what the news reported them doing. */
export const agencies = () => withoutHidden(readJson<AgencyRow[]>("agencies.json", []), hidden());
export const procurement = () => withoutHidden(readJson<ProcurementRow[]>("procurement.json", []), hidden());
/** The owner's corrections log. An entry naming an unpublished entity is left out too. */
export const corrections = () => withoutHidden(readCorrections(readJson<unknown>("corrections.json", [])), hidden());
/** The pipeline's Morning Brief edition (email_digest.json), or null. */
export const emailDigest = () => {
  const raw = readJson<Record<string, unknown> | null>("email_digest.json", null);
  return raw && typeof raw === "object" ? scrubDigest(raw, hidden()) : raw;
};

export interface GateSummary {
  checked?: number;
  published?: number;
  unsourced?: number;
  implausible?: number;
  /** Claims naming a person on headline-only reporting, held for the owner's review. */
  needs_review?: number;
}
/** Counts (never names) of register rows the validation gate kept off the site. */
export const registerQuality = () => readJson<GateSummary>("register_quality.json", {});
export const briefMarkdown = () => withoutHiddenLines(readText("report_latest.md"), hidden());

export interface FxPayload {
  generated?: string;
  latest?: Record<string, number>;
  history?: Record<string, number | string>[];
}
export const fx = () => readJson<FxPayload>("fx.json", {});
export const markets = () => readJson<FxPayload>("markets.json", {});

export interface AlertsPayload {
  generated?: string;
  window_days?: number;
  alerts?: {
    date?: string;
    title?: string;
    url?: string;
    source?: string;
    risk_score?: number;
    risk_level?: string;
    category?: string;
    summary?: string;
  }[];
}
export const alerts = (): AlertsPayload => {
  const payload = readJson<AlertsPayload>("alerts.json", {});
  return payload.alerts ? { ...payload, alerts: withoutHidden(payload.alerts, hidden()) } : payload;
};

export interface ReportRow {
  Date?: string;
  Generated?: string;
  "Total Articles"?: number;
  "High Risk"?: number;
  "Archive File"?: string;
  [key: string]: unknown;
}
export const reports = () => readJson<ReportRow[]>("reports.json", []);

export interface HistoryPayload {
  generated?: string;
  days?: { date: string; runs: number; articles: number; high_risk: number }[];
}
export const history = () => readJson<HistoryPayload>("history.json", {});

/**
 * cooccurrence.json without the names the publishing gate withheld, and
 * without every edge that touched one.
 */
export const cooccurrence = (): Cooccurrence => {
  const payload = readJson<Cooccurrence>("cooccurrence.json", {});
  const nodes = withoutHidden(payload.nodes ?? [], hidden());
  const kept = new Set(nodes.map((n) => n.key));
  const edges = (payload.edges ?? []).filter((e) => kept.has(e.a) && kept.has(e.b));
  return { ...payload, nodes, edges };
};

/** risk_movers.json, without the rows that name an unpublished entity. */
export const movers = (): MoversPayload => {
  const payload = readJson<MoversPayload>("risk_movers.json", {});
  return Array.isArray(payload.movers) ? { ...payload, movers: withoutHidden(payload.movers, hidden()) } : payload;
};

export interface WeatherPayload {
  cities?: { name: string; temp_c: number; description: string }[];
}
export const weather = () => readJson<WeatherPayload>("weather.json", {});

/** One headline from a category feed (backend/app/services/headlines.py). */
export interface Headline {
  title: string;
  url: string;
  source: string;
  published: string;
}
export interface CategoryNews {
  generated?: string;
  sections?: Record<string, { nigeria?: Headline[]; global?: Headline[] }>;
}
/** Technology and politics headlines, Nigeria and Global editions. */
export const categoryNews = (): CategoryNews => {
  const news = readJson<CategoryNews>("category_news.json", {});
  const names = hidden();
  if (!names.length || !news.sections) return news;
  // These pages are emailed too (send-brief fetches /brief/email/section/*).
  const sections = Object.fromEntries(
    Object.entries(news.sections).map(([key, s]) => [
      key,
      { ...s, nigeria: withoutHidden(s.nigeria ?? [], names), global: withoutHidden(s.global ?? [], names) },
    ]),
  );
  return { ...news, sections };
};

/** The Sunday weekly wrap (backend/app/services/weekly.py). */
export interface WeeklyWrap {
  week_start?: string;
  week_end?: string;
  generated?: string;
  markdown?: string;
}
export const weeklyWrap = (): WeeklyWrap => {
  const wrap = readJson<WeeklyWrap>("weekly_wrap.json", {});
  return wrap.markdown ? { ...wrap, markdown: withoutHiddenLines(wrap.markdown, hidden()) } : wrap;
};

/**
 * Merged weekly findings, rechecked against today's register, stories,
 * appointments and companies (see findings.ts).
 * A finding that names an unpublished entity anywhere (headline, note,
 * bullets or share drafts) is left out whole, as the other loaders leave out
 * such rows. Its register bullets are checked against the rows the site still
 * shows; the withheld rows stay, as they drive the withheld-name check.
 */
export function findings(): Finding[] {
  const dir = resolve(DATA_DIR, "findings");
  const files = existsSync(dir) ? readdirSync(dir).filter(isFindingFile) : [];
  const names = hidden();
  return publishableFindings(
    files.map((name) => readJson<Finding>(`findings/${name}`, null as unknown as Finding)),
    withoutHidden(readJson<PscRecord[]>("significant_control.json", []), names),
    // Whom today's stories and appointments name: the export holds no withheld rows.
    { articles: articles(), people: people(), companies: companies() },
  ).filter((f) => !namesHidden(f, names));
}
