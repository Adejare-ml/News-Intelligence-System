/**
 * Seasonal decoration, loaded on every page.
 *
 * In the festive season (src/lib/season.ts) the page gets:
 *  - snow falling over the page, drifting with a slow wind, parting around
 *    the pointer and shifting with scroll (gold glitter joins it at New Year)
 *  - snow settling on the search button and box, the Morning Brief and
 *    "Read today's brief" buttons, the subscribe field and the tab bar
 *    ([data-snowcap], styled in season.css), with frost on the two inputs
 *  - a string of lights under the header and a drift on the footer
 *
 * The falling snow is skipped for readers who ask for reduced motion or
 * less data; the static caps and lights stay. The footer button turns the
 * whole thing off and remembers it.
 */
import { resolveSeason, SEASON_STORAGE_KEY, type Season } from "../lib/season.ts";

const root = document.documentElement;
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

function optedOut(): boolean {
  try {
    return localStorage.getItem(SEASON_STORAGE_KEY) === "off";
  } catch {
    return false;
  }
}

function remember(off: boolean) {
  try {
    if (off) localStorage.setItem(SEASON_STORAGE_KEY, "off");
    else localStorage.removeItem(SEASON_STORAGE_KEY);
  } catch {
    /* private mode: the choice lasts for this page only */
  }
}

function saveData(): boolean {
  const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
  return conn?.saveData === true;
}

/* ---------- Falling snow ---------- */

interface Flake {
  x: number;
  y: number;
  r: number;
  /** 0 (far) to 1 (near): speed, size and scroll parallax all follow it. */
  depth: number;
  vy: number;
  /** Extra sideways speed from the pointer, decaying back to zero. */
  push: number;
  phase: number;
  sway: number;
  alpha: number;
  /** Gold glitter instead of snow: a spinning flake of foil. */
  glitter: boolean;
  spin: number;
}

const GLITTER = ["#d4a84a", "#e8c46d", "#a9842f"];

class Snowfall {
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D;
  private flakes: Flake[] = [];
  private w = 0;
  private h = 0;
  private dpr = 1;
  private raf = 0;
  private last = 0;
  private t = 0;
  private scrollY = window.scrollY;
  private pointer = { x: -1e4, y: -1e4 };
  private snow = "237, 240, 248";
  /** One soft flake, drawn once and stamped at every size. */
  private sprite = document.createElement("canvas");

  constructor(private season: Season) {
    this.canvas = document.createElement("canvas");
    this.canvas.className = "season-snow";
    this.canvas.setAttribute("aria-hidden", "true");
    this.ctx = this.canvas.getContext("2d")!;
    document.body.append(this.canvas);
    this.setColour();
    this.resize();
    this.seed();
    window.addEventListener("resize", this.onResize, { passive: true });
    window.addEventListener("scroll", this.onScroll, { passive: true });
    window.addEventListener("pointermove", this.onPointer, { passive: true });
    window.addEventListener("aura:theme", this.setColour);
    document.addEventListener("visibilitychange", this.onVisibility);
    // Fade in on the next frame so the first paint is never a wall of flakes.
    requestAnimationFrame(() => this.canvas.classList.add("is-on"));
    this.start();
  }

  private setColour = () => {
    // White on the dark theme; a cold blue-grey that still reads on paper.
    this.snow = root.getAttribute("data-theme") === "light" ? "122, 140, 176" : "237, 240, 248";
    const size = 32;
    this.sprite.width = this.sprite.height = size;
    const g = this.sprite.getContext("2d")!;
    const fill = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    fill.addColorStop(0, `rgba(${this.snow}, 1)`);
    fill.addColorStop(0.38, `rgba(${this.snow}, 0.85)`);
    fill.addColorStop(1, `rgba(${this.snow}, 0)`);
    g.clearRect(0, 0, size, size);
    g.fillStyle = fill;
    g.fillRect(0, 0, size, size);
  };

  private count(): number {
    const fine = window.matchMedia("(pointer: fine)").matches;
    const n = Math.round((this.w * this.h) / (fine ? 11000 : 14000));
    return Math.max(24, Math.min(fine ? 150 : 80, n));
  }

  private make(y?: number): Flake {
    const depth = Math.random() ** 1.6;
    const glitter = this.season.glitter && Math.random() < 0.35;
    return {
      x: Math.random() * this.w,
      y: y ?? Math.random() * this.h,
      depth,
      r: glitter ? 1.8 + depth * 2.2 : 0.8 + depth * 2.4,
      vy: 16 + depth * 52 + Math.random() * 10,
      push: 0,
      phase: Math.random() * Math.PI * 2,
      sway: 6 + Math.random() * 18,
      alpha: 0.35 + depth * 0.55,
      glitter,
      spin: (Math.random() - 0.5) * 6,
    };
  }

  private seed() {
    const want = this.count();
    while (this.flakes.length < want) this.flakes.push(this.make());
    this.flakes.length = want;
  }

  private resize() {
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.w = window.innerWidth;
    this.h = window.innerHeight;
    this.canvas.width = Math.round(this.w * this.dpr);
    this.canvas.height = Math.round(this.h * this.dpr);
    this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
  }

  private resizeQueued = false;
  private onResize = () => {
    if (this.resizeQueued) return;
    this.resizeQueued = true;
    requestAnimationFrame(() => {
      this.resizeQueued = false;
      this.resize();
      this.seed();
    });
  };

  private onScroll = () => {
    const y = window.scrollY;
    const dy = y - this.scrollY;
    this.scrollY = y;
    // Near flakes slide with the page more than far ones: a little depth.
    for (const f of this.flakes) f.y -= dy * (0.08 + f.depth * 0.32);
  };

  private onPointer = (e: PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    this.pointer.x = e.clientX;
    this.pointer.y = e.clientY;
  };

  private onVisibility = () => {
    if (document.hidden) this.stop();
    else this.start();
  };

  private start() {
    if (this.raf) return;
    this.last = performance.now();
    this.raf = requestAnimationFrame(this.frame);
  }

  private stop() {
    cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  private frame = (now: number) => {
    const dt = Math.min((now - this.last) / 1000, 0.05);
    this.last = now;
    this.t += dt;
    this.step(dt);
    this.draw();
    this.raf = requestAnimationFrame(this.frame);
  };

  private step(dt: number) {
    const { w, h, t, pointer } = this;
    // A slow breeze that changes its mind every half minute or so.
    const wind = Math.sin(t * 0.11) * 10 + Math.sin(t * 0.37 + 1.3) * 4;
    for (const f of this.flakes) {
      const dx = f.x - pointer.x;
      const dy = f.y - pointer.y;
      const d2 = dx * dx + dy * dy;
      if (d2 < 8100) {
        const d = Math.sqrt(d2) || 1;
        f.push += (dx / d) * (1 - d / 90) * 320 * dt;
        f.y += (dy / d) * (1 - d / 90) * 40 * dt;
      }
      f.push *= 1 - Math.min(1, dt * 2.2);
      f.x += (wind * (0.4 + f.depth) + Math.sin(t * 0.9 + f.phase) * f.sway + f.push) * dt;
      f.y += f.vy * (f.glitter ? 0.75 : 1) * dt;
      f.phase += f.glitter ? f.spin * dt : 0;

      if (f.y > h + 6) Object.assign(f, this.make(-6));
      else if (f.y < -12) Object.assign(f, this.make(h + 4));
      if (f.x > w + 8) f.x = -8;
      else if (f.x < -8) f.x = w + 8;
    }
  }

  private draw() {
    const { ctx } = this;
    ctx.clearRect(0, 0, this.w, this.h);
    for (const f of this.flakes) {
      if (f.glitter) continue;
      // The sprite fades from its centre, so stamp it wider than the flake.
      const s = f.r * 3;
      ctx.globalAlpha = f.alpha;
      ctx.drawImage(this.sprite, f.x - s / 2, f.y - s / 2, s, s);
    }
    if (this.season.glitter) {
      for (const f of this.flakes) {
        if (!f.glitter) continue;
        // Foil turning in the air: its height follows the spin, and it
        // catches the light when it faces the reader.
        const face = Math.cos(f.phase);
        ctx.globalAlpha = 0.45 + Math.abs(face) * 0.5;
        ctx.fillStyle = GLITTER[Math.floor(f.depth * GLITTER.length) % GLITTER.length];
        ctx.save();
        ctx.translate(f.x, f.y);
        ctx.rotate(f.phase * 0.5);
        ctx.fillRect(-f.r, (-f.r * Math.abs(face)) / 1.6, f.r * 2, (f.r * 2 * Math.abs(face)) / 1.6 + 0.4);
        ctx.restore();
      }
    }
    ctx.globalAlpha = 1;
  }

  destroy() {
    this.stop();
    window.removeEventListener("resize", this.onResize);
    window.removeEventListener("scroll", this.onScroll);
    window.removeEventListener("pointermove", this.onPointer);
    window.removeEventListener("aura:theme", this.setColour);
    document.removeEventListener("visibilitychange", this.onVisibility);
    const canvas = this.canvas;
    canvas.classList.remove("is-on");
    // Let it fade out rather than vanish.
    window.setTimeout(() => canvas.remove(), reduceMotion.matches ? 0 : 600);
  }
}

/* ---------- Wiring ---------- */

const params = new URLSearchParams(window.location.search);
const override = params.get("season");
let state = resolveSeason(new Date(), { override, optedOut: optedOut() });
let snowfall: Snowfall | null = null;

function syncToggle() {
  document.querySelectorAll<HTMLButtonElement>("[data-season-toggle]").forEach((btn) => {
    btn.hidden = state.season === null && !state.enabled;
    btn.textContent = state.enabled ? "Stop the snow" : "Let it snow";
    btn.setAttribute("aria-pressed", String(state.enabled));
  });
}

function apply() {
  const on = state.enabled && state.season !== null;
  root.classList.toggle("season-on", on);
  root.classList.toggle("season-new-year", on && state.season?.id === "new-year");

  const wantsSnow = on && !reduceMotion.matches && !saveData();
  if (wantsSnow && !snowfall) snowfall = new Snowfall(state.season!);
  else if (!wantsSnow && snowfall) {
    snowfall.destroy();
    snowfall = null;
  }
  syncToggle();
}

// Each cap starts its tile at a different place and settles a beat apart,
// so no two look stamped from the same sheet.
document.querySelectorAll<HTMLElement>("[data-snowcap]").forEach((el, i) => {
  el.style.setProperty("--cap-shift", `${Math.round(Math.random() * 120)}px`);
  el.style.setProperty("--cap-delay", `${200 + i * 140}ms`);
});

document.addEventListener("click", (event) => {
  if (!(event.target as Element | null)?.closest("[data-season-toggle]")) return;
  const turnOn = !state.enabled;
  remember(!turnOn);
  state = { season: state.season ?? { id: "festive", glitter: false }, enabled: turnOn };
  apply();
});

reduceMotion.addEventListener("change", apply);
apply();
