import { test } from "node:test";
import assert from "node:assert/strict";
import { namedWith, type Cooccurrence } from "./comentions.ts";

const graph: Cooccurrence = {
  window_days: 90,
  nodes: [
    { key: "central bank of", label: "Central Bank of Nigeria" },
    { key: "olayemi cardoso", label: "Olayemi Cardoso" },
    { key: "serap", label: "SERAP" },
    { key: "hidden holder", label: "Hidden Holder" },
    { key: "cbn", label: "central bank of nigeria" },
  ],
  edges: [
    { a: "central bank of", b: "olayemi cardoso", weight: 7 },
    { a: "central bank of", b: "serap", weight: 6 },
    { a: "central bank of", b: "hidden holder", weight: 9 },
    { a: "cbn", b: "olayemi cardoso", weight: 3 },
    { a: "central bank of", b: "cbn", weight: 4 },
  ],
};
const pages = new Map([
  ["central-bank-of-nigeria", "Central Bank of Nigeria"],
  ["olayemi-cardoso", "Olayemi Cardoso"],
  ["serap", "SERAP"],
]);

test("lists co-mentioned entities, strongest first, linking those with a page", () => {
  assert.deepEqual(namedWith(graph, "central-bank-of-nigeria", pages), [
    { slug: null, name: "Hidden Holder", together: 9 },
    { slug: "olayemi-cardoso", name: "Olayemi Cardoso", together: 7 },
    { slug: "serap", name: "SERAP", together: 6 },
  ]);
});

test("works from either end of an edge and folds keys that share a page", () => {
  assert.deepEqual(namedWith(graph, "olayemi-cardoso", pages), [
    { slug: "central-bank-of-nigeria", name: "Central Bank of Nigeria", together: 7 },
  ]);
});

test("empty and missing inputs give nothing", () => {
  assert.deepEqual(namedWith(null, "serap", pages), []);
  assert.deepEqual(namedWith(graph, "", pages), []);
  assert.deepEqual(namedWith(graph, "nobody", pages), []);
  assert.deepEqual(namedWith(graph, "central-bank-of-nigeria", pages, 1).length, 1);
});

test("the hidden-name filter data.cooccurrence() uses drops a withheld node", async () => {
  const { withoutHidden } = await import("./suppressed.ts");
  const nodes = withoutHidden(graph.nodes ?? [], ["Hidden Holder"]);
  assert.ok(!nodes.some((n) => n.label === "Hidden Holder"));
  assert.equal(nodes.length, (graph.nodes ?? []).length - 1);
});
