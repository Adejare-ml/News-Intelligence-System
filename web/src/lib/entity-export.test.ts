import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { entitySummary, entityMarkdown, mdText } from "./entity-export.ts";
import { buildEntities } from "./entities.ts";
import { groupHoldings } from "./psc.ts";

const records = [
  { "Person Name": "Ada Obi", Company: "Obi Holdings Ltd", Percentage: "12%", "Nature of Control": "Ownership of shares",
    Date: "2026-10-01", Confidence: "Full article", "Source URL": "https://punchng.com/a", "Source Title": "Obi buys stake", Publisher: "The Punch" },
];
const [company] = buildEntities({
  holdings: groupHoldings(records),
  companies: [{ Company: "Obi Holdings Ltd", "Mention Count": 7, "Last Seen": "2026-10-03", Industry: "Finance" }],
  people: [{ Name: "Chidi Eze", Position: "CEO", Organization: "Obi Holdings Ltd", Event: "appointment", Date: "2026-09-30" }],
  articles: [{ Time: "2026-10-02T08:00:00Z", Title: "Obi Holdings expands - The Punch", Source: "The Punch", URL: "https://punchng.com/b", Entities: "Obi Holdings Ltd" }],
  contracts: [],
}).filter((e) => e.kind === "company");

describe("entity Markdown export", () => {
  test("the summary line matches the page's lede", () => {
    assert.equal(entitySummary(company), "1 reported holder with significant control.");
  });

  test("it carries the page's facts and links back to the page", () => {
    const md = entityMarkdown(company, { pageUrl: "https://aura.test/entity/obi-holdings-ltd/", entityUrl: (s) => `https://aura.test/entity/${s}/` });
    assert.match(md, /^# Obi Holdings Ltd\n/);
    assert.match(md, /Company or body · Finance/);
    assert.match(md, /- Mentions tracked: 7/);
    assert.match(md, /- Last seen: 3 Oct 2026/);
    // A person's page is the holder at this company (holderSlug), never the name alone.
    assert.match(md, /\[Ada Obi\]\(https:\/\/aura\.test\/entity\/ada-obi-at-obi-holdings-ltd\/\) owns 12% of Obi Holdings Ltd/);
    assert.match(md, /Reported by \[The Punch\]\(https:\/\/punchng\.com\/a\)/);
    assert.match(md, /\[Obi Holdings expands\]\(https:\/\/punchng\.com\/b\) · The Punch · 2 Oct 2026/);
    assert.match(md, /\*\*Chidi Eze\*\*, CEO/);
    assert.match(md, /Not a CAC filing/);
    assert.match(md, /Source page: https:\/\/aura\.test\/entity\/obi-holdings-ltd\//);
  });

  test("each holding carries its Confidence tier first, as the page's badge does", () => {
    const md = entityMarkdown(company, { pageUrl: "p", entityUrl: (s) => s });
    assert.match(md, /^- \[Ada Obi\]\(ada-obi-at-obi-holdings-ltd\) owns 12% of Obi Holdings Ltd · Full article( · |$)/m);
    const [headline] = buildEntities({
      holdings: groupHoldings([{ "Person Name": "Eze Mills Ltd", Company: "Kola Foods Ltd", Percentage: "60%", "Nature of Control": "Ownership of shares",
        Date: "2026-10-04", Confidence: "Headline only", "Source URL": "https://punchng.com/e", Publisher: "The Punch" }]),
      companies: [], people: [], articles: [], contracts: [],
    }).filter((e) => e.slug === "kola-foods-ltd");
    assert.match(entityMarkdown(headline, { pageUrl: "p", entityUrl: (s) => s }), /owns 60% of Kola Foods Ltd · Headline only/);
  });

  test("Markdown control characters in names are escaped", () => {
    assert.equal(mdText("[click](javascript:x) *bold*"), "\\[click\\](javascript:x) \\*bold\\*");
  });

  test("link targets with brackets or spaces stay one link", () => {
    const e = { ...company, articles: [{ Title: "A", Source: "S", URL: "https://x.test/a (b)" }] };
    const md = entityMarkdown(e, { pageUrl: "p", entityUrl: (s) => s });
    assert.match(md, /\[A\]\(https:\/\/x\.test\/a%20%28b%29\)/);
  });

  test("lists who it is often named with, linking only entities with a page", () => {
    const md = entityMarkdown(company, {
      pageUrl: "p",
      entityUrl: (s) => `/entity/${s}/`,
      namedWith: [
        { slug: "serap", name: "SERAP", together: 3 },
        { slug: null, name: "Afreximbank", together: 1 },
      ],
      windowDays: 90,
    });
    assert.match(md, /## Often named with\n\n- \[SERAP\]\(\/entity\/serap\/\): 3 stories\n- Afreximbank: 1 story/);
    assert.match(md, /last 90 days/);
    assert.doesNotMatch(entityMarkdown(company, { pageUrl: "p", entityUrl: (s) => s }), /Often named with/);
  });
});
