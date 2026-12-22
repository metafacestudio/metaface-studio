// MetaFace Studio site: a short replay of what the app does with one portrait.
// The photo goes in, the 478 face markers the app found on it appear, the head builds as particles,
// and the finished head (rendered from the app's real result for this photo) turns.
// The particles are Google GNM's average head (Apache 2.0), never Epic's MetaHuman geometry.
// Plain WebGL, no libraries. Times are shortened: a real head takes 3-10 minutes.

// stage name, start, end (seconds into the loop)
const STAGES = [
  ["Image analysis", 0.7, 1.4],
  ["Facial landmark extraction", 1.4, 3.6],
  ["3D head reconstruction (Google GNM)", 3.6, 7.4],
  ["MetaHuman topology fitting", 7.4, 8.6],
  ["Likeness check (clay geometry)", 8.6, 9.1],
  ["Texture generation", 9.1, 9.9],
  ["Mesh validation", 9.9, 10.3],
  ["Export preparation", 10.3, 10.8],
];
const DONE = 10.8, LOOP = 16.5;
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const ease = (x) => 1 - Math.pow(1 - clamp01(x), 3);

const VERT = `
attribute vec3 aPos; attribute vec3 aNrm; attribute float aFace; attribute float aSeed; attribute vec3 aScatter;
uniform mat4 uProj, uMV; uniform mat3 uNM;
uniform float uTime, uIntro, uFill, uScan, uPixel, uHalf, uMotion;
varying float vGlow, vAlpha;
void main() {
  float t = uTime * uMotion;
  float k = smoothstep(aSeed * 0.5, aSeed * 0.5 + 0.5, uIntro);
  vec3 drift = vec3(sin(t * 0.9 + aSeed * 37.0), cos(t * 0.7 + aSeed * 53.0), sin(t * 0.8 + aSeed * 91.0)) * mix(1.6, 0.12, k);
  vec3 p = mix(aPos + aScatter, aPos, k) + drift;
  vec4 mv = uMV * vec4(p, 1.0);
  gl_Position = uProj * mv;
  float twinkle = 0.5 + 0.5 * sin(t * 2.6 + aSeed * 61.0);
  float scan = exp(-pow((aPos.y - uScan) / 1.1, 2.0));
  float fillY = mix(-uHalf, uHalf, uFill);
  float filled = smoothstep(fillY + 4.0, fillY - 4.0, aPos.y) * 0.6;
  vec3 n = normalize(uNM * aNrm);
  vec3 v = normalize(-mv.xyz);
  float nv = dot(n, v);
  float front = smoothstep(-0.25, 0.35, nv);                       // the far side of the head stays dim
  float rim = pow(1.0 - abs(nv), 2.0);
  float key = max(dot(n, normalize(vec3(-0.72, 0.5, 0.48))), 0.0); // raking light from the upper left: relief reads
  vGlow = 0.08 + 0.42 * rim + 1.0 * pow(key, 2.0) + 0.06 * aFace + 0.14 * twinkle * uMotion + 0.18 * filled + 0.6 * scan * k;
  vAlpha = mix(0.35, 1.0, k) * mix(0.1, 1.0, smoothstep(-uHalf * 0.98, -uHalf * 0.35, aPos.y)) * mix(0.22, 1.0, mix(1.0, front, k));
  gl_PointSize = uPixel * (1.1 + 0.5 * twinkle + 0.35 * filled + 1.1 * scan * k) * (85.0 / -mv.z);
}`;
const FRAG = `
precision mediump float;
varying float vGlow, vAlpha;
void main() {
  vec2 d = gl_PointCoord - 0.5;
  float r = dot(d, d) * 4.0;
  if (r > 1.0) discard;
  float a = (1.0 - r) * (1.0 - r);
  vec3 c = mix(vec3(0.486, 0.612, 1.0), vec3(0.93, 0.95, 1.0), clamp(vGlow, 0.0, 1.0));
  gl_FragColor = vec4(c * vGlow, a * vAlpha * 0.9);
}`;

// --- tiny matrix helpers (column-major) ---
const persp = (fovy, asp, n, f) => {
  const t = 1 / Math.tan(fovy / 2), nf = 1 / (n - f);
  return [t / asp, 0, 0, 0, 0, t, 0, 0, 0, 0, (f + n) * nf, -1, 0, 0, 2 * f * n * nf, 0];
};
const mul = (a, b) => {
  const o = new Array(16).fill(0);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
  return o;
};
const rotY = (a) => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]; };
const rotX = (a) => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]; };
const trans = (x, y, z) => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
const nm3 = (m) => [m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10]];

function shader(gl, type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src); gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}

export async function startHead(el) {
  const { canvas, stageList, caption, bar, stepText, ladderA, stateText, photo, thumb, markers, finalImg, scanEl, onFail } = el;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const gl = canvas.getContext("webgl", { alpha: true, antialias: false, premultipliedAlpha: false });
  let meta, buf, lm;
  try {
    [meta, buf, lm] = await Promise.all([
      fetch("assets/head.json").then((r) => r.json()),
      fetch("assets/head.bin").then((r) => r.arrayBuffer()),
      fetch("assets/landmarks.json").then((r) => r.json()),
    ]);
  } catch { onFail?.(); return; }

  // face markers: one dot per landmark, plus the outline of each region, drawn over the portrait
  const NS = "http://www.w3.org/2000/svg";
  markers.setAttribute("viewBox", `0 0 ${lm.aspect * 1000} 1000`);
  const P = lm.points.map(([x, y]) => [x * lm.aspect * 1000, y * 1000]);
  const lines = document.createElementNS(NS, "g"); lines.setAttribute("class", "lm-lines"); markers.appendChild(lines);
  for (const [name, ids] of Object.entries(lm.regions)) {
    if (name === "ear_proxies" || name === "forehead" || name === "cheekbones") continue;
    const pl = document.createElementNS(NS, "polyline");
    const closed = /eye|iris|mouth/.test(name);
    pl.setAttribute("points", [...ids, ...(closed ? [ids[0]] : [])].map((i) => P[i].join(",")).join(" "));
    pl.setAttribute("pathLength", "1");
    lines.appendChild(pl);
  }
  const dots = document.createElementNS(NS, "g"); dots.setAttribute("class", "lm-dots"); markers.appendChild(dots);
  const ys = P.map((p) => p[1]), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const dotEls = P.map(([x, y]) => {
    const c = document.createElementNS(NS, "circle");
    c.setAttribute("cx", x.toFixed(1)); c.setAttribute("cy", y.toFixed(1)); c.setAttribute("r", "3.2");
    dots.appendChild(c);
    return [c, (y - y0) / (y1 - y0)];
  });

  // rail stage list
  const items = STAGES.map(([label]) => {
    const li = document.createElement("li");
    li.innerHTML = `<span class="dot" aria-hidden="true"></span><span>${label}</span>`;
    stageList.appendChild(li);
    return li;
  });

  let draw = null;
  if (gl) {
    const n = meta.count, half = meta.half;
    const qp = new Int16Array(buf, 0, n * 3), qn = new Int8Array(buf, n * 6, n * 3), qf = new Uint8Array(buf, n * 9, n);
    const pos = new Float32Array(n * 3), nrm = new Float32Array(n * 3), face = new Float32Array(n);
    const seed = new Float32Array(n), scatter = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < 3; j++) { pos[i * 3 + j] = (qp[i * 3 + j] / 32767) * half; nrm[i * 3 + j] = qn[i * 3 + j] / 127; }
      face[i] = qf[i] / 255;
      seed[i] = Math.random();
      // particles start on a flat sheet where the photo was, then pull into the head's depth
      scatter[i * 3] = (Math.random() - 0.5) * 3;                     // offset from the head point to the sheet
      scatter[i * 3 + 1] = (Math.random() - 0.5) * 3;
      scatter[i * 3 + 2] = 10 - pos[i * 3 + 2] + (Math.random() - 0.5) * 2;
    }
    const prog = gl.createProgram();
    gl.attachShader(prog, shader(gl, gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, shader(gl, gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    gl.useProgram(prog);
    const attr = (name, data, size) => {
      const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      const loc = gl.getAttribLocation(prog, name); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
    };
    attr("aPos", pos, 3); attr("aNrm", nrm, 3); attr("aFace", face, 1); attr("aSeed", seed, 1); attr("aScatter", scatter, 3);
    const U = {};
    for (const k of ["uProj", "uMV", "uNM", "uTime", "uIntro", "uFill", "uScan", "uPixel", "uHalf", "uMotion"]) U[k] = gl.getUniformLocation(prog, k);
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE); gl.disable(gl.DEPTH_TEST); gl.clearColor(0, 0, 0, 0);
    const height = meta.size[1];
    gl.uniform1f(U.uHalf, height / 2);
    gl.uniform1f(U.uMotion, 1);
    let proj = persp(0.52, 1, 1, 1000);
    const resize = () => {
      const pr = Math.min(devicePixelRatio || 1, 2);
      const w = canvas.clientWidth || 1, h = canvas.clientHeight || 1;
      canvas.width = Math.round(w * pr); canvas.height = Math.round(h * pr);
      gl.viewport(0, 0, canvas.width, canvas.height);
      proj = persp(0.52, w / h, 1, 1000);
      gl.uniform1f(U.uPixel, 1.5 * pr);
    };
    new ResizeObserver(resize).observe(canvas);
    resize();
    draw = (t, intro, fill) => {
      const sway = Math.sin(t * 0.42) * 0.38 * ease(intro);
      const model = mul(trans(0, Math.sin(t * 0.8) * 0.25, 0), mul(rotY(sway), rotX(Math.sin(t * 0.31) * 0.05)));
      const asp = canvas.clientWidth / Math.max(1, canvas.clientHeight);
      const fit = (height * 0.62) / Math.tan(0.26);
      const mv = mul(trans(0, -height * 0.06, -Math.max(fit, (fit / asp) * 0.9)), model);
      gl.uniformMatrix4fv(U.uProj, false, proj);
      gl.uniformMatrix4fv(U.uMV, false, mv);
      gl.uniformMatrix3fv(U.uNM, false, nm3(mv));
      gl.uniform1f(U.uTime, t);
      gl.uniform1f(U.uIntro, intro);
      gl.uniform1f(U.uFill, fill);
      gl.uniform1f(U.uScan, height * 0.08 + Math.sin(t * 0.55) * height * 0.4);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.drawArrays(gl.POINTS, 0, n);
    };
  }

  let last = "";
  const show = (lt) => {
    const done = lt >= DONE;
    const s = done ? STAGES.length : Math.max(0, STAGES.findIndex(([, a, b]) => lt < b));
    const key = `${s}`;
    if (key !== last) {
      last = key;
      items.forEach((li, i) => li.className = i < s ? "done" : i === s && lt >= STAGES[0][1] ? "now" : "");
      caption.textContent = done ? "Head ready" : lt < STAGES[0][1] ? "Photo added" : STAGES[s][0] + "…";
      stepText.textContent = done ? "Quality A reached" : lt < STAGES[0][1] ? "Starting" : `Step ${s + 1} of ${STAGES.length}`;
      ladderA.classList.toggle("lit", done);
      stateText.textContent = done ? "Ready" : "Generating";
      stateText.classList.toggle("ready", done);
    }
    bar.style.transform = `scaleX(${clamp01((lt - STAGES[0][1]) / (DONE - STAGES[0][1]))})`;

    const out = clamp01((lt - (LOOP - 0.7)) / 0.7);                       // everything fades before the next run
    const photoIn = ease(lt / 0.6), photoOut = ease((lt - 3.6) / 0.9);
    photo.style.opacity = (photoIn * (1 - photoOut)).toFixed(3);
    photo.style.transform = `translate(-50%, -50%) scale(${(0.94 + 0.06 * photoIn + 0.05 * photoOut).toFixed(4)})`;
    photo.style.filter = `blur(${(photoOut * 6).toFixed(2)}px)`;
    thumb.style.opacity = (photoIn * (1 - out)).toFixed(3);
    scanEl.style.opacity = lt > 0.7 && lt < 1.5 ? "1" : "0";
    scanEl.style.top = `${clamp01((lt - 0.7) / 0.75) * 100}%`;

    const mk = clamp01((lt - 1.5) / 1.6);                                  // markers appear top to bottom
    for (const [c, y] of dotEls) c.style.opacity = mk > y ? "1" : "0";
    markers.style.setProperty("--draw", clamp01((lt - 2.4) / 1.0).toFixed(3));

    const intro = clamp01((lt - 3.7) / 2.4);
    const fill = clamp01((lt - 3.7) / (DONE - 3.7));
    const pOut = ease((lt - DONE) / 0.8);
    canvas.style.opacity = (clamp01((lt - 3.5) / 0.4) * (1 - pOut)).toFixed(3);
    const fin = ease((lt - DONE - 0.2) / 0.9) * (1 - out);
    finalImg.style.opacity = fin.toFixed(3);
    finalImg.style.transform = `translate(-50%, -50%) scale(${(0.97 + 0.03 * fin).toFixed(4)})`;
    return { intro, fill, particles: lt > 3.4 && lt < DONE + 1 };
  };

  if (reduce || !gl) {
    // still picture of the result, every step done
    show(DONE + 3);
    finalImg.src = "assets/head-poster.webp";
    finalImg.style.opacity = "1";
    canvas.style.opacity = "0";
    if (!gl && !reduce) onFail?.();
    return;
  }

  const t0 = performance.now();
  let visible = true;
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(canvas);
  const frame = () => {
    requestAnimationFrame(frame);
    if (!visible) return;
    const t = (performance.now() - t0) / 1000;
    const st = show(t % LOOP);
    if (st.particles) draw(t, st.intro, st.fill);
  };
  frame();
}
