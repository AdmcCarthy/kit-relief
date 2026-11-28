// Region examples: every region drawn in the house style (Terracotta in the light theme: classes of height and depth;
// Detuned in the dark theme: linear relief by climate zone, linear bathymetry; the sky shade on land and sea floor, no
// contours) from its 16-bit elevation WebP, the other styles by height on one region, plus the data plan per region.
import { createRenderer, loadImage } from "./relief.js";
import { DEFAULT_STYLE, STYLES, detunedStyle, heightStyle, houseStyle, regionBars, styleBars } from "./palette.js";
import { equalEarthRing, ringPath } from "./geo.js";

const ORDER = ["north_sea", "norwegian_sea", "barents_sea", "ne_europe", "atlantic", "world", "vestland"];
const getJSON = (url) => fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const dpr = Math.min(2, window.devicePixelRatio || 1);

// ---------------------------------------------------------------- theme
const root = document.documentElement;
let theme = (() => { try { return localStorage.getItem("relief:theme"); } catch { return null; } })()
  || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
const themeSeg = document.getElementById("theme");
function setTheme(t) {
  theme = t; root.dataset.theme = t;
  themeSeg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === t)));
  try { localStorage.setItem("relief:theme", t); } catch { /* private mode */ }
}
themeSeg.addEventListener("click", (e) => { if (e.target.dataset.v) { setTheme(e.target.dataset.v); drawAll(); } });
setTheme(theme);

const R = createRenderer();
if (!R) document.getElementById("nogl").style.display = "block";

// ---------------------------------------------------------------- data
const [regDoc, plan] = await Promise.all([getJSON("regions/regions.json"), getJSON("regions/sources.json")]);
const regions = regDoc ? ORDER.map((id) => regDoc.regions.find((r) => r.id === id)).filter(Boolean) : [];
const cardsEl = document.getElementById("cards");
const cards = regions.map((reg) => {
  const el = document.createElement("article");
  el.className = "card";
  el.innerHTML = `<canvas aria-label="${esc(reg.name)}"></canvas><div class="ph">Not built yet. Run <code>python scripts/render_region.py ${esc(reg.id)}</code>.</div>
    <div class="txt"><h3>${esc(reg.name)}</h3><p>${esc(reg.description)}</p>
    <div class="tags"><span class="tag">${esc(reg.crs.name)}</span><span class="tag">${reg.size_km[0].toLocaleString("en-GB")} × ${reg.size_km[1].toLocaleString("en-GB")} km</span></div>
    <div class="bars"></div><div class="data"></div><div class="links"></div></div>`;
  cardsEl.append(el);
  return { reg, el, canvas: el.querySelector("canvas"), bars: el.querySelector(".bars"), data: el.querySelector(".data"), links: el.querySelector(".links"), meta: null, src: null };
});

async function loadCard(c) {
  const base = `data/${c.reg.id}/demo/`;
  const meta = await getJSON(base + "meta.json");
  if (!meta) { c.el.classList.add("missing"); return; }
  const card = meta.card || null;  // a smaller texture for the card when the full one is wide (render_region.py); the zoom page has the detail
  c.meta = meta;
  c.drawnAt = card ? card.cell : meta.cell;
  c.canvas.style.aspectRatio = `${meta.size[0]} / ${meta.size[1]}`;  // reserve the card's height now, so cards that are not drawn yet do not all look visible
  c.texture = async () => {  // fetched when the card nears the viewport, not before
    const sv = meta.skyview;  // the baked sky-view factor (scripts/sky_view.py), at the card's size when there is a card; older releases have none
    const [elev, zones, sky] = await Promise.all([loadImage(base + (card ? card.file : "elev.webp")), loadImage(base + "zones.png"),
      sv ? loadImage(base + (card && sv.card ? sv.card : sv.file)).catch(() => null) : null]);
    return { key: c.reg.id, elev, ice: null, zones, sky, size: card ? card.size : meta.size, cell: c.drawnAt, base: meta.encoding.base, step: meta.encoding.step };
  };
  drawBars(c);
  const d = meta.data;
  if (d) {
    const names = d.sources.map((s) => `${esc(s.name)} (${s.res_m >= 1000 ? s.res_m / 1000 + " km" : s.res_m + " m"})`).join(", ");
    c.data.innerHTML = `<b>Drawn at ${c.drawnAt.toLocaleString("en-GB")} m</b> · ${d.kind === "hires" ? "high-resolution build" : "first-pass data"}<br>${names}`;
  } else {
    c.data.innerHTML = `<b>Drawn at ${c.drawnAt.toLocaleString("en-GB")} m</b> · Copernicus GLO-90, EMODnet 2024, Kartverket 50 m`;
  }
  const tiles = await getJSON(`data/${c.reg.id}/tiles/tiles.json`);
  const fine = tiles ? tiles.levels.at(-1).cell : null;
  c.fine = fine;
  c.links.innerHTML = (tiles ? `<a href="explore.html?area=${esc(c.reg.id)}">Zoom in: ${fine.toLocaleString("en-GB")} m tiles</a> · ` : "") + `<a href="vector.html?area=${esc(c.reg.id)}">Vector layers</a>`;
}

// Equal Earth is not a rectangle: clip the world to its outline.
function equalEarthOutline(bounds, W, H) {
  const [x0, y0, x1, y1] = bounds;
  return ringPath(equalEarthRing(), (x, y) => [((x - x0) / (x1 - x0)) * W, ((y1 - y) / (y1 - y0)) * H]);
}

// The key of the house style: Terracotta's classes within the frame's range in the light theme, Detuned's gradients in the dark.
const houseBars = (bathymetry, range, share) => (theme === "dark" ? regionBars(detunedStyle(theme, bathymetry), share) : styleBars(DEFAULT_STYLE, range, share));
function drawBars(c) {
  if (c.meta) c.bars.innerHTML = houseBars(c.reg.bathymetry, c.meta, c.meta.zones.share_of_land);
}

// Region `c` on `canvas` in the style `styleOf` returns for the metres one canvas pixel covers.
function paint(canvas, c, styleOf) {
  const W = Math.round((canvas.clientWidth || 600) * dpr), H = Math.round(W * (c.meta.size[1] / c.meta.size[0]));
  const st = styleOf((c.meta.bounds[2] - c.meta.bounds[0]) / W);
  canvas.width = W; canvas.height = H;
  if (c.reg.id === "world") {
    const tmp = document.createElement("canvas"); tmp.width = W; tmp.height = H;
    R.draw(tmp, c.src, st);
    const ctx = canvas.getContext("2d"), outline = equalEarthOutline(c.meta.bounds, W, H);
    ctx.save(); ctx.clip(outline); ctx.drawImage(tmp, 0, 0); ctx.restore();
    ctx.strokeStyle = theme === "dark" ? "#2c3a45" : "#ccd6dd"; ctx.lineWidth = dpr; ctx.stroke(outline);
  } else {
    R.draw(canvas, c.src, st);
  }
}

function drawCard(c) {
  if (!c.src || !R) return;
  paint(c.canvas, c, (mpp) => houseStyle(theme, c.reg.bathymetry, mpp));
}

function drawLegend() {
  document.getElementById("legend").innerHTML = houseBars("shelf", null, theme === "dark" ? { arid: 0 } : null);
}

// ---------------------------------------------------------------- the other styles by height, on one region
// Each is a ground of its own (scripts/base_tint.py STYLES), the same in the light and the dark theme.
const STYLE_NOTES = {
  seabed: ["Land is one quiet tone and all the colour is at sea, most of it in the first 200 m of water. The shade is strongest on the sea floor.", "Data that lie offshore. The atlases draw their seismic survey and live coverage sheets on it."],
  night: ["Dark water and charcoal land that lightens with height. The shade is coloured: slopes facing the light warm towards sand, slopes facing away sink towards black.", "Covers and title pages. The atlases draw their cover on it."],
  shell: ["A shelf in shell pink that deepens to plum, under land from sage to slate with snow above 1,900 m.", "Data in teal or grey, which a blue sea would swallow. The atlases draw their megasequence boundary maps on it."],
  air: ["Hazy lowland rising to cream heights, over a sea from mist to indigo. The shade is coloured: violet away from the light, pale yellow towards it.", "Maps where the terrain itself is the subject. No atlas sheet uses it yet."],
};
const stylesEl = document.getElementById("styles"), areaSeg = document.getElementById("stylearea");
let styleArea = "north_sea";
let stylesWanted = false;  // set when the section nears the viewport: it is drawn, and its region's texture fetched, from then on, as a card is
const styleCards = Object.keys(STYLES).filter((k) => k !== DEFAULT_STYLE).map((k) => {
  const el = document.createElement("article"), [text, best] = STYLE_NOTES[k] ?? ["", ""];
  el.className = "card";
  el.innerHTML = `<canvas aria-label="${esc(STYLES[k].name)}"></canvas>
    <div class="txt"><h3>${esc(STYLES[k].name)}</h3><p>${esc(text)}</p>
    <div class="tags"><span class="tag">${k}</span><span class="tag">${STYLES[k].stepped ? "classes" : "linear"}</span><span class="tag">${STYLES[k].shade.tint ? "coloured shade" : "soft-light shade"}</span></div>
    <div class="bars"></div>${best ? `<p><b>Best for:</b> ${esc(best)}</p>` : ""}</div>`;
  stylesEl.append(el);
  return { k, el, canvas: el.querySelector("canvas"), bars: el.querySelector(".bars") };
});
const styleRegion = () => cards.find((c) => c.reg.id === styleArea && c.texture) || cards.find((c) => c.texture);
function drawStyles() {
  const c = styleRegion();
  if (!c) return;
  areaSeg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === c.reg.id)));
  styleCards.forEach((s) => {
    s.canvas.style.aspectRatio = `${c.meta.size[0]} / ${c.meta.size[1]}`;
    s.bars.innerHTML = styleBars(s.k, c.meta, c.meta.zones.share_of_land);
    s.drawn = !!(c.src && R && stylesWanted);
    if (s.drawn) paint(s.canvas, c, (mpp) => heightStyle(s.k, mpp));
  });
}
function showStyles() {
  const c = styleRegion();
  if (!c || !stylesWanted) return;
  drawStyles();
  if (!c.src) { showCard(c); c.job.then(drawStyles); }
}
areaSeg.addEventListener("click", (e) => { if (e.target.dataset.v) { styleArea = e.target.dataset.v; showStyles(); } });

// ---------------------------------------------------------------- what each region is made of
function drawPlan() {
  const el = document.getElementById("plan");
  const res = (m) => (m >= 1000 ? `${m / 1000} km` : `${m} m`);
  el.innerHTML = `<thead><tr><th>Region</th><th>Example texture</th><th>Finest tiles</th><th>Sources</th><th>What improved</th></tr></thead><tbody>` +
    cards.map((c) => {
      const p = plan && plan.regions[c.reg.id], d = c.meta && c.meta.data;
      const srcs = d ? d.sources.map((s) => `${esc(s.name)} (${res(s.res_m)})`).join("; ") : "Copernicus GLO-90; EMODnet 2024; Kartverket 50 m";
      return `<tr><td class="n"><b>${esc(c.reg.name.split(" (")[0])}</b></td><td class="n">${c.meta ? res(c.drawnAt) : "–"}</td>
        <td class="n">${c.fine ? "<b>" + res(c.fine) + "</b>" : "none"}</td><td>${srcs}</td><td>${p ? esc(p.gain) : ""}</td></tr>`;
    }).join("") + "</tbody>";
}

function drawCredits() {
  const set = new Set(["Beck et al. (2023) Köppen-Geiger climate classification 1991–2020, CC BY 4.0"]);
  cards.forEach((c) => c.meta && c.meta.data && c.meta.data.attribution.forEach((a) => set.add(a)));
  document.getElementById("credits").innerHTML = "Sources: " + [...set].map(esc).join("; ") + ". Not for navigation. Code: MIT.";
}

function drawAll() { cards.forEach((c) => { drawBars(c); if (c.src) drawCard(c); }); drawLegend(); drawStyles(); }

// A card's texture is fetched and drawn when it nears the viewport (a full gallery drawn at once cost minutes and gigabytes in a
// software-GL browser, and 10 MB of downloads for cards nobody scrolled to).
const byEl = new Map(cards.map((c) => [c.el, c]));
const pending = new Set();
function showCard(c) {
  if (!c.texture || c.job) return;
  const job = c.job = c.texture().then((src) => { c.src = src; drawCard(c); }).catch(() => c.el.classList.add("missing")).finally(() => pending.delete(job));
  pending.add(job);
}
const lazy = "IntersectionObserver" in window
  ? new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { lazy.unobserve(e.target); showCard(byEl.get(e.target)); } }), { rootMargin: "600px 0px" })
  : null;
let timer;
addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(drawAll, 200); });

await Promise.all(cards.map(loadCard));
areaSeg.innerHTML = cards.filter((c) => c.texture).map((c) => `<button data-v="${esc(c.reg.id)}">${esc(c.reg.name.split(" (")[0])}</button>`).join("");
drawAll(); drawPlan(); drawCredits();
cards.forEach((c) => { if (!c.texture) return; if (lazy) lazy.observe(c.el); else showCard(c); });
if (lazy) new IntersectionObserver((entries, o) => { if (entries.some((e) => e.isIntersecting)) { o.disconnect(); stylesWanted = true; showStyles(); } }, { rootMargin: "600px 0px" }).observe(stylesEl);
else { stylesWanted = true; showStyles(); }
await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));  // let the observer report the cards already in view
await Promise.all([...pending]);
window.__relief = { ready: true, drawn: () => cards.filter((c) => c.src).length, total: cards.length, loading: () => pending.size,
  styles: () => styleCards.filter((s) => s.drawn).length, styleArea: () => styleRegion()?.reg.id };
