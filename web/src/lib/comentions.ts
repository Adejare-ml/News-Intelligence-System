/**
 * "Often named with": the entities a story most often names alongside this
 * one, from cooccurrence.json (the pipeline's co-mention counts over a
 * rolling window). Read it through data.cooccurrence(), which drops the
 * names the publishing gate withheld.
 */
import { slugify } from "./entity-key.ts";

export interface Cooccurrence {
  window_days?: number;
  nodes?: { key?: string; label?: string }[];
  edges?: { a?: string; b?: string; weight?: number }[];
}

export interface CoMention {
  /** The entity's page, or null when the site builds none for it. */
  slug: string | null;
  name: string;
  /** Stories in the window that named both. */
  together: number;
}

export const MAX_COMENTIONS = 6;

/**
 * Who `slug` is most often named with. `pages` maps every entity slug the
 * site builds to its display name: those are linked and named as on their
 * page; anyone else keeps the label the stories used.
 */
export function namedWith(
  graph: Cooccurrence | null | undefined,
  slug: string,
  pages: ReadonlyMap<string, string>,
  limit = MAX_COMENTIONS,
): CoMention[] {
  if (!slug || !graph) return [];
  const slugOf = new Map<string, string>();
  const labelOf = new Map<string, string>();
  for (const n of graph.nodes ?? []) {
    const s = slugify(n?.label);
    if (n?.key && s) {
      slugOf.set(n.key, s);
      labelOf.set(s, String(n.label).trim());
    }
  }
  const together = new Map<string, number>();
  for (const e of graph.edges ?? []) {
    const a = slugOf.get(String(e?.a ?? ""));
    const b = slugOf.get(String(e?.b ?? ""));
    const w = Math.trunc(Number(e?.weight) || 0);
    if (!a || !b || a === b || w <= 0) continue;
    const other = a === slug ? b : b === slug ? a : "";
    if (!other) continue;
    // Two pipeline keys can fold to one page (a name with and without
    // "Nigeria"): keep the stronger count rather than double it.
    together.set(other, Math.max(together.get(other) ?? 0, w));
  }
  return [...together.entries()]
    .map(([s, n]) => ({ slug: pages.has(s) ? s : null, name: pages.get(s) ?? (labelOf.get(s) as string), together: n }))
    .sort((x, y) => y.together - x.together || x.name.localeCompare(y.name))
    .slice(0, limit);
}
