/**
 * Sectors: where the companies AURA tracks sit, and how risky their
 * coverage has been.
 *
 * The pipeline writes sectors.json (backend/app/services/analytics.py,
 * sector_rollup) straight from each company's free-text Industry cell, so
 * one sector arrives under many spellings ("Fintech", "FinTech",
 * "Fintech / Payments"). This folds them into a short list of sectors a
 * reader recognises, drops what is not a business sector (parties, unions,
 * charities) and the unclassified "General" bucket, and counts companies by
 * the highest risk level any article about them has carried (a company's
 * level never goes down).
 */

export const LEVELS = ["Critical", "High", "Medium", "Low"] as const;
export type Level = (typeof LEVELS)[number];

export interface SectorRow {
  industry?: string;
  companies?: number;
  mentions?: number;
  risk?: Record<string, number>;
  /** How many of `companies` were "General" rows placed here from their name. */
  inferred?: number;
}

/**
 * What the pipeline made of the rows the extractor left as "General"
 * (backend/app/services/sector_classifier.py). Only the first is counted
 * in a sector; the rest are not businesses and leave the rollup.
 */
export interface Classified {
  inferred?: number;
  company_no_sector?: number;
  public?: number;
  civil?: number;
  not_entity?: number;
  unresolved?: number;
}

export interface SectorsPayload {
  sectors?: SectorRow[];
  classified?: Classified;
  generated?: string;
}

export interface Sector {
  name: string;
  companies: number;
  mentions: number;
  risk: Record<Level, number>;
  /** Share of companies at High or Critical, 0 to 1. */
  highShare: number;
  /** Companies placed here from their name rather than by the extractor. */
  inferred: number;
}

export interface Sectors {
  sectors: Sector[];
  /** Companies the pipeline has not yet given an industry. */
  unclassified: number;
  /** Rows filed as companies that turned out not to be businesses. */
  notBusinesses: { public: number; civil: number; notEntity: number };
  /** "General" rows given a sector from their name. */
  inferred: number;
  asOf: string;
}

/** Not business sectors: left out of the panel entirely. */
const NOT_A_SECTOR = /\b(general\b|politic|non-?profit|ngo\b|civil society|labou?r union|philanthrop|policy|association|advocacy|religious|sports|legal|arbitration|surveying)/i;

/** First match wins; order matters (fintech before banking, oil & gas before energy). */
const RULES: [RegExp, string][] = [
  [/fin-?tech|payments?|crypto|blockchain/i, "Fintech and payments"],
  [/oil|gas|petrol/i, "Oil and gas"],
  [/bank|financ|invest|capital|brokerage|equity|venture|registrar|credit rating|insurance/i, "Banking, finance and insurance"],
  [/telecom/i, "Telecoms"],
  [/aviation|aerospace|airline/i, "Aviation"],
  [/power|energy|electric/i, "Power and energy"],
  [/logistic|port|maritime|shipping|transport|mobility|automotive/i, "Transport and logistics"],
  [/tech|internet|computer|digital|data|\bai\b|bpo|media|publishing|entertainment|gaming|marketing/i, "Technology and media"],
  [/agri|food|nutrition|fertili[sz]er/i, "Agriculture and food"],
  [/health|pharma/i, "Health"],
  [/cement|steel|manufactur|beverage|tobacco|consumer|personal care|retail/i, "Manufacturing and consumer goods"],
  [/construct|real estate|engineering|infrastructure|industrial/i, "Construction and property"],
  [/mining|metal/i, "Mining"],
];

/** The reader-facing sector for a raw Industry cell, or null when it is not one. */
export function sectorOf(industry: unknown): string | null {
  const raw = String(industry ?? "").trim();
  if (!raw || NOT_A_SECTOR.test(raw)) return null;
  for (const [pattern, name] of RULES) if (pattern.test(raw)) return name;
  // Anything else keeps its own first segment ("Hospitality", "Education").
  const first = raw.split("/")[0].trim();
  return first ? first.charAt(0).toUpperCase() + first.slice(1).toLowerCase() : null;
}

const count = (v: unknown) => (typeof v === "number" && Number.isFinite(v) && v > 0 ? Math.trunc(v) : 0);

/**
 * The sectors worth showing: at least `minCompanies` companies after
 * folding, most companies first, at most `limit`. Null when none qualify.
 */
export function sectors(payload: SectorsPayload | null | undefined, minCompanies = 5, limit = 8): Sectors | null {
  const rows = Array.isArray(payload?.sectors) ? payload.sectors : [];
  const merged = new Map<string, Sector>();
  let unclassified = 0;
  for (const row of rows) {
    const raw = String(row?.industry ?? "").trim();
    if (!raw || /^general$/i.test(raw)) {
      unclassified += count(row?.companies);
      continue;
    }
    const name = sectorOf(raw);
    if (!name) continue;
    const s = merged.get(name) ?? {
      name, companies: 0, mentions: 0, risk: { Critical: 0, High: 0, Medium: 0, Low: 0 }, highShare: 0, inferred: 0,
    };
    s.companies += count(row?.companies);
    s.inferred += count(row?.inferred);
    s.mentions += count(row?.mentions);
    // A level the export does not name (e.g. "Unknown") reads as Low: no
    // article about the company was scored above it.
    for (const [level, n] of Object.entries(row?.risk ?? {})) {
      const key = (LEVELS as readonly string[]).includes(level) ? (level as Level) : "Low";
      s.risk[key] += count(n);
    }
    merged.set(name, s);
  }
  const list = [...merged.values()]
    .filter((s) => s.companies >= minCompanies)
    .map((s) => {
      const rated = LEVELS.reduce((sum, l) => sum + s.risk[l], 0) || 1;
      return { ...s, highShare: (s.risk.Critical + s.risk.High) / rated };
    })
    .sort((a, b) => b.companies - a.companies || b.mentions - a.mentions || a.name.localeCompare(b.name))
    .slice(0, limit);
  if (!list.length) return null;
  const asOf = typeof payload?.generated === "string" ? payload.generated.slice(0, 10) : "";
  const c = payload?.classified ?? {};
  return {
    sectors: list,
    unclassified,
    notBusinesses: { public: count(c.public), civil: count(c.civil), notEntity: count(c.not_entity) },
    inferred: count(c.inferred),
    asOf,
  };
}
