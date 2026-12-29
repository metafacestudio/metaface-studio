// MetaFace Studio site: the turning heads, the six-map viewer and the before/after wipe. No libraries.
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---- hero: real renders of finished heads, 17 angles each ---- */
const HEADS = [["kofi", "Kofi"], ["zara", "Zara"], ["leela", "Leela"], ["dante", "Dante"]];
const N = 17, REST = 2;
const turn = $("#turn"), pic = $("#turn-img"), src = $("#src-img"), label = $("#pager-text"), segs = $$("#views button");
let head = 0, want = 0, wantView = "color", view = "color", frame = REST, moving = 0, ticket = 0;
const url = (h, v, f) => `assets/heads/${HEADS[h][0]}/${v}_${String(f).padStart(2, "0")}.webp`;
const cache = new Map();
const load = (u) => {
  if (!cache.has(u)) cache.set(u, new Promise((ok, no) => {
    const i = new Image(); i.onload = () => ok(i); i.onerror = () => { cache.delete(u); no(new Error(u)); }; i.src = u;
  }));
  return cache.get(u);
};
const ready = new Set();
const show = (f) => {
  frame = Math.max(0, Math.min(N - 1, Math.round(f)));
  // an angle that has not arrived yet: use the nearest one that has
  let best = -1;
  for (let i = 0; i < N; i++) if (ready.has(url(head, view, i)) && (best < 0 || Math.abs(i - frame) < Math.abs(best - frame))) best = i;
  if (best >= 0) pic.src = url(head, view, best);
  const deg = -40 + 5 * frame;
  turn.setAttribute("aria-valuenow", deg);
  turn.setAttribute("aria-valuetext", deg === 0 ? "Facing you" : `Turned ${Math.abs(deg)} degrees to the ${deg < 0 ? "left" : "right"}`);
};
const get = (h, v, f) => load(url(h, v, f)).then(() => { ready.add(url(h, v, f)); if (h === head && v === view) show(frame); }).catch(() => {});
const all = (h, v) => Promise.all([...Array(N).keys()].sort((a, b) => Math.abs(a - REST) - Math.abs(b - REST)).map((f) => get(h, v, f)));

async function pick(h, v) {
  const mine = ++ticket;
  cancelAnimationFrame(moving);
  h = want = (h + HEADS.length) % HEADS.length; wantView = v;
  segs.forEach((b) => { b.setAttribute("aria-pressed", b.dataset.view === v); b.classList.toggle("busy", b.dataset.view === v); });
  const changed = h !== head;
  const photo = `assets/heads/${HEADS[h][0]}/photo.webp`;
  await Promise.all([load(url(h, v, changed ? REST : frame)), load(photo)]).catch(() => {});
  if (mine !== ticket) return;
  head = h; view = v;
  ready.add(url(h, v, changed ? REST : frame));
  segs.forEach((b) => b.classList.remove("busy"));
  src.src = photo;
  src.alt = `The source photo of ${HEADS[h][1]}`;
  turn.setAttribute("aria-label", `Turn ${HEADS[h][1]}'s head`);
  label.innerHTML = `${h + 1} / ${HEADS.length} <span class="nm">${HEADS[h][1]}</span>`;
  show(changed ? REST : frame);
  await all(h, v);
}
const glide = (from, to, ms) => {
  cancelAnimationFrame(moving);
  const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 4);
    show(from + (to - from) * e);
    if (k < 1) moving = requestAnimationFrame(step);
  };
  moving = requestAnimationFrame(step);
};
let grab = null;
turn.addEventListener("pointerdown", (e) => { cancelAnimationFrame(moving); grab = [e.clientX, frame]; turn.setPointerCapture(e.pointerId); });
turn.addEventListener("pointermove", (e) => { if (grab) show(grab[1] + (e.clientX - grab[0]) / (turn.clientWidth / 26)); });
for (const ev of ["pointerup", "pointercancel"]) turn.addEventListener(ev, () => { grab = null; });
turn.addEventListener("keydown", (e) => {
  const to = { ArrowLeft: frame - 1, ArrowDown: frame - 1, ArrowRight: frame + 1, ArrowUp: frame + 1, Home: 0, End: N - 1 }[e.key];
  if (to === undefined) return;
  e.preventDefault(); cancelAnimationFrame(moving); show(to);
});
$("#prev").addEventListener("click", () => pick(want - 1, wantView));
$("#next").addEventListener("click", () => pick(want + 1, wantView));
segs.forEach((b) => b.addEventListener("click", () => pick(want, b.dataset.view)));
// the one opening move: the head turns to face the visitor's side once every angle is here
ready.add(url(0, "color", REST));
addEventListener("load", () => pick(0, "color").then(() => {
  if (!calm && ticket === 1 && !grab && frame === REST && scrollY < 200) glide(11, REST, 1900);
}));

/* ---- the YouTube videos: nothing is loaded from YouTube until the visitor presses play ---- */
$$("a.yt").forEach((a) => a.addEventListener("click", (e) => {
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  const f = document.createElement("iframe");
  f.src = `https://www.youtube-nocookie.com/embed/${new URL(a.href).searchParams.get("v")}?autoplay=1&rel=0&playsinline=1`;
  f.title = a.dataset.title;
  f.allow = "autoplay; encrypted-media; fullscreen; picture-in-picture";
  f.referrerPolicy = "strict-origin-when-cross-origin";
  f.allowFullscreen = true;
  a.replaceWith(f);
  f.focus();
}));

/* ---- film and morph clip: play while on screen, until the visitor pauses them ---- */
const seen = new IntersectionObserver((es) => es.forEach(({ target: v, isIntersecting: on }) => {
  if (!on) v.pause(); else if (!v.hold) v.play().catch(() => {});
}), { threshold: 0.35 });
$$("video.auto").forEach((v) => {
  const b = $(".play", v.parentElement);
  v.hold = calm;                                              // reduced motion: only on request
  for (const ev of ["play", "pause"]) v.addEventListener(ev, () => {
    b.classList.toggle("on", !v.paused); b.setAttribute("aria-label", v.paused ? "Play the clip" : "Pause the clip");
  });
  b.addEventListener("click", () => { v.hold = !v.paused; if (v.hold) v.pause(); else v.play().catch(() => {}); });
  seen.observe(v);
});
/* the film's cast: a line fills under whoever is on screen; a click jumps to them */
const reel = $("#reel"), cast = $$("#cast button");
const part = () => {
  const t = reel.currentTime;
  cast.forEach((b) => {
    const a = +b.dataset.from, z = +b.dataset.to, on = t >= a && t < z;
    b.setAttribute("aria-current", on);
    $("i", b).style.transform = `scaleX(${on ? (t - a) / (z - a) : 0})`;
  });
  if (!reel.paused) requestAnimationFrame(part);
};
for (const ev of ["play", "seeked"]) reel.addEventListener(ev, part);
cast.forEach((b) => b.addEventListener("click", () => {
  reel.hold = false;
  const go = () => { reel.currentTime = +b.dataset.from + 0.02; reel.play().catch(() => {}); };
  if (reel.readyState) go(); else { reel.addEventListener("loadedmetadata", go, { once: true }); reel.load(); }
}));

/* ---- six maps on one face: equal slices, the chosen one opens ---- */
const slices = $("#slices"), layers = $$("img", slices), hits = $$("button", slices), rows = $$("#map-list li"), reset = $("#maps-reset");
const K = layers.length, lines = layers.slice(1).map(() => slices.appendChild(document.createElement("i")));
const L = 13, R = 87;                                         // the face fills this part of the picture's width (%)
function open(k) {
  const w = layers.map((_, i) => (k < 0 ? 1 : i === k ? 13 : 1)), sum = w.reduce((a, b) => a + b);
  let x = L;
  layers.forEach((im, i) => {
    const a = i ? x : 0; x += ((R - L) * w[i]) / sum;
    const b = i === K - 1 ? 100 : x;
    im.style.clipPath = `inset(0 ${(100 - b).toFixed(2)}% 0 ${a.toFixed(2)}%)`;
    hits[i].style.left = `${a}%`; hits[i].style.width = `${b - a}%`;
    if (i) lines[i - 1].style.left = `${a}%`;
  });
  rows.forEach((li, i) => { li.classList.toggle("on", i === k); $("button", li).setAttribute("aria-expanded", i === k); });
  reset.hidden = k < 0;
}
let chosen = -1;
const choose = (k) => { chosen = k === chosen ? -1 : k; open(chosen); };
hits.forEach((b, i) => b.addEventListener("click", () => choose(i)));
rows.forEach((li, i) => $("button", li).addEventListener("click", () => choose(i)));
reset.addEventListener("click", () => { chosen = -1; open(-1); rows[0].querySelector("button").focus({ preventScroll: true }); });
open(-1);

/* ---- before / after wipe ---- */
$$(".wipe input").forEach((r) => r.addEventListener("input", () => r.parentElement.style.setProperty("--x", `${r.value}%`)));

/* ---- the age slider: five Unreal renders, blended between the marks ---- */
const age = $("#age"), ages = $$("#age-pics img"), ageBtns = $$(".age-steps button"), AGES = ["Younger", "As in the photo", "A little older", "Older", "Much older"];
const showAge = () => {
  const v = Number(age.value), i = Math.min(3, Math.floor(v)), t = Math.min(1, Math.max(0, (v - i - 0.25) / 0.5)), k = t * t * (3 - 2 * t);
  ages.forEach((p, n) => { p.style.opacity = n === i ? 1 : n === i + 1 ? k : 0; });
  age.style.setProperty("--p", v * 25 + "%");
  age.setAttribute("aria-valuetext", AGES[Math.round(v)]);
  ageBtns.forEach((b, n) => n === Math.round(v) ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current"));
};
age.addEventListener("input", showAge);
age.addEventListener("keydown", (e) => {                       // one press = one step
  const d = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
  if (d) { e.preventDefault(); age.value = Math.round(Number(age.value)) + d; showAge(); }
});
let ageRun = 0;
const ageTo = (to) => {                                        // glide to an age; jump when less motion is wanted
  const from = Number(age.value), t0 = performance.now(), run = ++ageRun, ms = calm ? 0 : 350 + 200 * Math.abs(to - from);
  const step = (t) => {
    if (run !== ageRun) return;
    const p = ms ? Math.min(1, Math.max(0, (t - t0) / ms)) : 1;
    age.value = from + (to - from) * (1 - (1 - p) ** 3); showAge();
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
};
ageBtns.forEach((b, n) => b.addEventListener("click", () => ageTo(n)));
age.addEventListener("pointerdown", () => ageRun++);
showAge();

/* ---- copy the photo prompt; where the clipboard is blocked, select it so it can be copied by hand ---- */
let copyTimer;
$("#copy-prompt").addEventListener("click", async () => {
  const p = $("#prompt-text"), out = $("#copied");
  let ok = true;
  try { await navigator.clipboard.writeText(p.textContent.trim()); } catch { getSelection().selectAllChildren(p); ok = document.execCommand("copy"); }
  out.classList.toggle("manual", !ok);
  out.textContent = ok ? "Copied" : "Selected, now copy it";
  clearTimeout(copyTimer); copyTimer = setTimeout(() => { out.textContent = ""; }, 4000);
});

/* ---- header turns white once the sky is gone; links into the questions open them ---- */
const nav = $(".nav");
new IntersectionObserver(([e]) => nav.classList.toggle("off", !e.isIntersecting), { rootMargin: "-80px 0px 0px" }).observe($(".hero"));
const openHash = () => { const d = location.hash.length > 1 && document.getElementById(location.hash.slice(1)); if (d && d.tagName === "DETAILS") d.open = true; };
addEventListener("hashchange", openHash); openHash();
/* arriving by a direct link: jump straight there, and once more when the pictures are in, unless the visitor has scrolled */
const target = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
if (target) {
  let moved = false;
  ["wheel", "touchstart", "keydown", "pointerdown"].forEach((e) => addEventListener(e, () => { moved = true; }, { once: true, passive: true }));
  const jump = () => { if (!moved) target.scrollIntoView({ behavior: "instant" }); };
  jump(); addEventListener("load", () => setTimeout(jump, 60));
}
