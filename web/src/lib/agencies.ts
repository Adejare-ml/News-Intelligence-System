/**
 * "Public bodies at work": which regulators, ministries, courts and
 * governments the news reported acting in the last few weeks, from
 * agencies.json (one row per article that named a public body and what it
 * did). The extractor writes the same body many ways ("EFCC", "The Economic
 * and Financial Crimes Commission", "Abuja The Economic and ..."), so names
 * are folded to one before counting.
 */

export interface AgencyRow {
  Agency?: string;
  Event?: string;
  Article?: string;
  Date?: string;
}

export type Action = "Investigation" | "Audit" | "Policy" | "Contract" | "Appointment" | "Other";

export const ACTIONS: Action[] = ["Investigation", "Audit", "Policy", "Contract", "Appointment", "Other"];

const ACTION_OF: Record<string, Action> = {
  corruption: "Investigation",
  audit: "Audit",
  policy: "Policy",
  procurement: "Contract",
  appointment: "Appointment",
};

export interface Body {
  name: string;
  total: number;
  actions: Record<Action, number>;
  latest: { headline: string; date: string; action: Action };
}

export interface PublicBodies {
  bodies: Body[];
  /** Distinct bodies seen in the window, before the cut to the top few. */
  count: number;
  windowDays: number;
  from: string;
  to: string;
}

export const WINDOW_DAYS = 30;
export const TOP_BODIES = 8;

// One display name per body, keyed by the folded spelling (see fold()).
const CANON: Record<string, string> = {
  efcc: "EFCC",
  "economic and financial crimes commission": "EFCC",
  icpc: "ICPC",
  "independent corrupt practices and other related offences commission": "ICPC",
  "related offences commission": "ICPC",
  cbn: "Central Bank of Nigeria",
  "central bank": "Central Bank of Nigeria",
  sec: "Securities and Exchange Commission",
  nnpc: "NNPC",
  "nnpc limited": "NNPC",
  "nigerian national petroleum company": "NNPC",
  "nigerian national petroleum company limited": "NNPC",
  "nigerian national petroleum corporation": "NNPC",
  inec: "INEC",
  "independent national electoral commission": "INEC",
  nafdac: "NAFDAC",
  "national agency for food and drug administration and control": "NAFDAC",
  nimc: "NIMC",
  "national identity management commission": "NIMC",
  ncdmb: "NCDMB",
  "nigerian content development and monitoring board": "NCDMB",
  nuprc: "NUPRC",
  "nigerian upstream petroleum regulatory commission": "NUPRC",
  nmdpra: "NMDPRA",
  "nigerian midstream and downstream petroleum regulatory authority": "NMDPRA",
  nimasa: "NIMASA",
  "nigerian maritime administration and safety agency": "NIMASA",
  pencom: "PenCom",
  "national pension commission": "PenCom",
  nsitf: "NSITF",
  "nigeria social insurance trust fund": "NSITF",
  "national social insurance trust fund": "NSITF",
  naddc: "NADDC",
  "national automotive design and development council": "NADDC",
  "nigerian automotive design and development council": "NADDC",
  customs: "Nigeria Customs Service",
  "nigeria customs service": "Nigeria Customs Service",
  "nigerian customs service": "Nigeria Customs Service",
  ngx: "Nigerian Exchange",
  "nigerian exchange": "Nigerian Exchange",
  senate: "Senate",
  "nigerian senate": "Senate",
  "senate of nigeria": "Senate",
  "federal government": "Federal Government",
  "federal governments": "Federal Government",
  "federal government of nigeria": "Federal Government",
  "government of nigeria": "Federal Government",
  "nigerian government": "Federal Government",
  fg: "Federal Government",
  "apapa port": "Apapa Port",
  "apapa ports": "Apapa Port",
  "nigerians in diaspora commission": "Nigerians in Diaspora Commission",
  "nigeria diaspora commission": "Nigerians in Diaspora Commission",
  "federal inland revenue service": "Nigeria Revenue Service",
  firs: "Nigeria Revenue Service",
};

// Not public bodies: parties, unions, campaigners, trade groups.
const NOT_PUBLIC =
  /\b(congress|party|union|association|forum|serap|accountability project|operators of|trade section|chartered institute|institute of chartered)\b/i;

// Places a story's dateline glues to the front of a name.
const DATELINE = /^(abuja|lagos|port harcourt|kano|ibadan)\s+(?=the\s)/i;

function fold(name: string): string {
  return name
    .normalize("NFKC")
    .replace(/[’`]/g, "'")
    .replace(DATELINE, "")
    .replace(/^the\s+/i, "")
    .replace(/\s+archives$/i, "")
    .replace(/'s$/i, "")
    .replace(/\s*\([^)]*\)\s*$/, "")
    .replace(/,.*$/, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

/** The display name a raw agency label folds to; "" for one to leave out. */
export function bodyName(raw: unknown): string {
  const text = String(raw ?? "").trim();
  if (!text || NOT_PUBLIC.test(text)) return "";
  // "Economic and Financial Crimes Commission (EFCC)": the acronym decides.
  const acronym = /\(([A-Za-z]{2,10})\)\s*$/.exec(text)?.[1].toLowerCase();
  if (acronym && CANON[acronym]) return CANON[acronym];
  const key = fold(text);
  if (CANON[key]) return CANON[key];
  if (key.length < 3) return "";
  // A lower-case start is a fragment of a sentence, not a name.
  const shown = text
    .replace(/[’`]/g, "'")
    .replace(DATELINE, "")
    .replace(/^the\s+/i, "")
    .replace(/\s+archives$/i, "")
    .replace(/'s$/i, "")
    .replace(/,.*$/, "")
    .trim();
  return /^[A-Z]/.test(shown) ? shown : "";
}

export function actionOf(event: unknown): Action {
  return ACTION_OF[String(event ?? "").trim().toLowerCase()] ?? "Other";
}

/**
 * The bodies named most often in the `windowDays` up to the newest row,
 * busiest first. Null when there is too little to show.
 */
export function publicBodies(
  rows: AgencyRow[] | null | undefined,
  { windowDays = WINDOW_DAYS, top = TOP_BODIES, minimum = 3 } = {},
): PublicBodies | null {
  const dated = (rows ?? []).filter((r) => /^\d{4}-\d{2}-\d{2}/.test(String(r?.Date ?? "")));
  if (!dated.length) return null;
  const to = dated.map((r) => String(r.Date).slice(0, 10)).sort().at(-1) as string;
  const from = new Date(Date.parse(`${to}T12:00:00Z`) - (windowDays - 1) * 864e5).toISOString().slice(0, 10);

  const byName = new Map<string, Body>();
  const seen = new Set<string>();
  for (const r of dated) {
    const date = String(r.Date).slice(0, 10);
    if (date < from) continue;
    const name = bodyName(r.Agency);
    if (!name) continue;
    const headline = String(r.Article ?? "").replace(/\s+-\s+[^-]+$/, "").trim();
    // Several rows for one story and one body count once.
    const once = `${name}|${headline || date}`;
    if (seen.has(once)) continue;
    seen.add(once);
    const action = actionOf(r.Event);
    let b = byName.get(name);
    if (!b) {
      b = { name, total: 0, actions: Object.fromEntries(ACTIONS.map((a) => [a, 0])) as Record<Action, number>, latest: { headline, date, action } };
      byName.set(name, b);
    }
    b.total += 1;
    b.actions[action] += 1;
    if (date > b.latest.date || (!b.latest.headline && headline)) b.latest = { headline, date, action };
  }

  const bodies = [...byName.values()]
    .filter((b) => b.total >= 2)
    .sort((a, b) => b.total - a.total || b.latest.date.localeCompare(a.latest.date) || a.name.localeCompare(b.name))
    .slice(0, top);
  return bodies.length >= minimum ? { bodies, count: byName.size, windowDays, from, to } : null;
}
