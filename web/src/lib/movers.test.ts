import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { riskMovers, signed, MIN_DELTA, type MoversPayload } from "./movers.ts";

const now = new Date("2026-12-04T12:00:00Z");
const row = (label: string, recent: number, previous: number | null, mentions = 3) => ({
  key: label.toLowerCase(),
  label,
  recent_avg: recent,
  previous_avg: previous,
  delta: previous === null ? null : Math.round((recent - previous) * 10) / 10,
  recent_mentions: mentions,
  previous_mentions: previous === null ? 0 : 2,
});
const payload: MoversPayload = {
  generated: "2026-12-02 14:30:33",
  window_days: 7,
  movers: [
    row("NNPC Limited", 33.4, 55),
    row("Securities and Exchange Commission", 49.2, 35),
    row("FCCPC", 44.2, 35),
    row("Small Move Co", 40, 38),
    row("Brand New Co", 70, null),
  ],
};

describe("risk movers", () => {
  test("splits by direction, strongest first, and scales to the largest move", () => {
    const m = riskMovers(payload, now)!;
    assert.deepEqual(m.rising.map((r) => r.label), ["Securities and Exchange Commission", "FCCPC"]);
    assert.deepEqual(m.easing.map((r) => r.label), ["NNPC Limited"]);
    assert.equal(m.scale, 21.6);
    assert.equal(m.asOf, "2026-12-02");
    assert.equal(m.windowDays, 7);
  });

  test("leaves out new names (nothing to compare) and moves below the noise floor", () => {
    const labels = (() => { const m = riskMovers(payload, now)!; return [...m.rising, ...m.easing].map((r) => r.label); })();
    assert.ok(!labels.includes("Brand New Co"));
    assert.ok(!labels.includes("Small Move Co"));
    assert.equal(MIN_DELTA, 5);
  });

  test("drops what the caller says it may not publish", () => {
    const m = riskMovers(payload, now, (rows) => rows.filter((r) => r.label !== "NNPC Limited"))!;
    assert.equal(m.easing.length, 0);
    assert.equal(m.rising.length, 2);
  });

  test("a stale export, an empty one or a malformed one shows nothing", () => {
    assert.equal(riskMovers(payload, new Date("2026-12-20T12:00:00Z")), null);
    assert.equal(riskMovers({ movers: [] }, now), null);
    assert.equal(riskMovers(null, now), null);
    assert.equal(riskMovers({ movers: [{ label: "x", delta: "big" as unknown as number }] }, now), null);
  });

  test("caps each side", () => {
    const many = { generated: "2026-12-03", movers: Array.from({ length: 9 }, (_, i) => row(`Co ${i}`, 60 + i, 40)) };
    assert.equal(riskMovers(many, now, undefined, 4)!.rising.length, 4);
  });

  test("signed uses a true minus and trims .0", () => {
    assert.equal(signed(14.2), "+14.2");
    assert.equal(signed(-21.6), "\u221221.6");
    assert.equal(signed(10), "+10");
    assert.equal(signed(0), "0");
  });
});
