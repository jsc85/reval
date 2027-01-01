(() => {
  const D = JSON.parse(document.getElementById('d').textContent);
  const P = JSON.parse(document.getElementById('p').textContent);
  const S = D.summary;
  const $ = (id) => document.getElementById(id);
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const pct = (v, d = 1) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v * 100).toFixed(d) + '%';
  const usd = (v) => v == null ? '–' : '$' + Math.round(v).toLocaleString('en-US');
  const big = (v) => v >= 1e9 ? '$' + (v / 1e9).toFixed(1) + 'B' : v >= 1e6 ? '$' + (v / 1e6).toFixed(1) + 'M' : usd(v);
  const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const GS = JSON.parse(document.getElementById('g').textContent);
  let mode = 'all', sel = null, view = 'parcel', wardsOn = false, hsel = null, pilotsOn = true, measure = 'gap';
  // price growth since 2019-20 (price_index.py): homes only, from recorded market sales
  const PG = JSON.parse(document.getElementById('pg').textContent);
  // Dec 8, 2026: 'Smoothed' switches to the random-walk index (price_index_rw.py), PG.rw
  let smooth = false;
  const SRC = () => (smooth && PG.rw ? PG.rw : PG);
  const gseg = () => (mode === 'com' ? null : 'all');
  // after inflation (Nov 1): growth divided by the change in CPI-U less shelter, NY-NJ, over the same July-June years
  let real = false;
  const A = (x) => (x == null ? x : real ? (1 + x) / PG.deflator - 1 : x);
  const adjE = (e) => (e && e.g != null ? { ...e, g: A(e.g), lo: A(e.lo), hi: A(e.hi) } : e);
  const gstat = (name, kind) => { const s = gseg(); const e = s && (kind === 'ward' ? SRC().wards : SRC().hoods)[name]; return e && e[s] && e[s].g != null ? adjE(e[s]) : null; };
  const gcity = () => A(SRC().city.all.g);
  const rel = (g) => (1 + g) / (1 + gcity()) - 1;

  // ---- summary
  $('s-ratio').textContent = (S.state_ratio * 100).toFixed(2) + '%';
  $('s-mkt').textContent = big(S.tot_mkt);
  const mg = $('m-growth'); if (mg) mg.textContent = (S.growth * 100).toFixed(1) + '%';
  const sw = D.areas.find((a) => a.name.startsWith('South')), dt = D.areas.find((a) => a.name.startsWith('Downtown'));
  if (sw && sw.mb) { $('s-sw').innerHTML = `<span class="${sw.hchg > 0 ? 'up' : 'dn'}">${pct(sw.hchg, 0)}</span>`; $('s-sw-l').textContent = `Typical home bill south of Communipaw and west of Garfield: ${usd(sw.mb)} → ${usd(sw.mb2)}`; }
  if (dt && dt.mb) { $('s-dt').innerHTML = `<span class="${dt.hchg > 0 ? 'up' : 'dn'}">${pct(dt.hchg, 0)}</span>`; $('s-dt-l').textContent = `Typical home bill downtown: ${usd(dt.mb)} → ${usd(dt.mb2)}`; }

  // ---- parcels: decode once into world coordinates (metres)
  const K = Math.cos(40.72 * Math.PI / 180), SC = P.scale, O = P.origin;
  const MX = 111320 * K / SC, MY = 110540 / SC;
  const L = P.lots.map((f) => {
    const paths = new Path2D(); let x0 = 1e12, y0 = 1e12, x1 = -1e12, y1 = -1e12;
    for (const r of f[0]) {
      let X = 0, Y = 0;
      for (let i = 0; i < r.length; i += 2) {
        X += r[i]; Y += r[i + 1]; const wx = X * MX, wy = Y * MY;
        i ? paths.lineTo(wx, wy) : paths.moveTo(wx, wy);
        if (wx < x0) x0 = wx; if (wx > x1) x1 = wx; if (wy < y0) y0 = wy; if (wy > y1) y1 = wy;
      }
      paths.closePath();
    }
    if (f[1] === 'P') return { p: paths, b: [x0, y0, x1, y1], pilot: true, key: f[2], addr: f[3], hood: f[4], bill: f[5], cls: f[6], net: f[7], why: f[8], desc: f[9] };
    return f.length > 1
      ? { p: paths, b: [x0, y0, x1, y1], chg: f[1], cls: f[2], key: f[3], addr: f[4], hood: f[5], net: f[6], mkt: f[7], bill: f[8], sold: f[9], price: f[10], deed: f[11], common: f[12], mixed: f[13], ru: f[14], sf: f[15] || 0 }
      : { p: paths, b: [x0, y0, x1, y1] };
  });
  let BX0 = 1e12, BY0 = 1e12, BX1 = -1e12, BY1 = -1e12;
  for (const l of L) { BX0 = Math.min(BX0, l.b[0]); BY0 = Math.min(BY0, l.b[1]); BX1 = Math.max(BX1, l.b[2]); BY1 = Math.max(BY1, l.b[3]); }
  // spatial grid for hit testing
  const G = 150, grid = new Map();
  L.forEach((l, i) => { for (let gx = Math.floor(l.b[0] / G); gx <= Math.floor(l.b[2] / G); gx++) for (let gy = Math.floor(l.b[1] / G); gy <= Math.floor(l.b[3] / G); gy++) { const k = gx + ',' + gy; (grid.get(k) || grid.set(k, []).get(k)).push(i); } });

  // ---- neighborhood and ward outlines (absolute parcel units)
  const shape = (rings) => {
    const p = new Path2D(); let x0 = 1e12, y0 = 1e12, x1 = -1e12, y1 = -1e12;
    for (const r of rings) {
      for (let i = 0; i < r.length; i += 2) {
        const wx = r[i] * MX, wy = r[i + 1] * MY; i ? p.lineTo(wx, wy) : p.moveTo(wx, wy);
        x0 = Math.min(x0, wx); x1 = Math.max(x1, wx); y0 = Math.min(y0, wy); y1 = Math.max(y1, wy);
      }
      p.closePath();
    }
    return { p, b: [x0, y0, x1, y1] };
  };
  const HS = Object.fromEntries(D.hoods.map((h) => [h.name, h])), WS = Object.fromEntries((D.wards || []).map((w) => [w.name, w]));
  const HO = GS.hoods.map((h) => ({ ...shape(h.rings), name: h.name, lx: h.lx * MX, ly: h.ly * MY, st: HS[h.name] || null }));
  const WD = GS.wards.map((w) => ({ ...shape(w.rings), name: w.name, lx: w.lx * MX, ly: w.ly * MY, st: WS[w.name] || null }));
  const areas = () => (view === 'ward' ? WD : HO);
  const land = new Path2D(); for (const h of HO) land.addPath(h.p);
  // Dec 8, 2026: OpenStreetMap street centerlines (parcel units), major always, minor once zoomed in
  const STJ = (() => { try { return JSON.parse(document.getElementById('st').textContent); } catch (e) { return {}; } })();
  const stPath = (ls) => { const p = new Path2D(); for (const r of ls || []) for (let i = 0; i < r.length; i += 2) { const wx = r[i] * MX, wy = r[i + 1] * MY; i ? p.lineTo(wx, wy) : p.moveTo(wx, wy); } return p; };
  const ST_MAJ = stPath(STJ.major), ST_MIN = stPath(STJ.minor);
  function drawStreets() {
    ctx.save(); ctx.clip(land); ctx.strokeStyle = css('--street'); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    if (scale > fitScale * 1.3) { ctx.lineWidth = 0.7 / scale * dpr; ctx.stroke(ST_MIN); }
    ctx.lineWidth = 1.3 / scale * dpr; ctx.stroke(ST_MAJ);
    ctx.restore();
  }
  const hval = (h) => {
    if (measure === 'growth') { const e = gstat(h.name, view === 'ward' ? 'ward' : 'hood'); return e ? e.g : null; }
    return h.st ? h.st[mode === 'res' ? 'rchg' : mode === 'com' ? 'cchg' : 'chg'] ?? null : null;
  };
  const MODE_NAME = { all: 'All property', res: 'Residential', com: 'Commercial & industrial' };
  // PILOT hatch, kept the same size on screen at any zoom
  const hatchTile = (() => { const c = document.createElement('canvas'); c.width = c.height = 8; return c; })();
  // Dec 8, 2026: thin hatch over neighborhoods whose growth figure rests on a few sales
  const uncTile = (() => { const c = document.createElement('canvas'); c.width = c.height = 9; return c; })();
  function uncHatch() {
    const g = uncTile.getContext('2d'); g.clearRect(0, 0, 9, 9);
    g.strokeStyle = css('--ink'); g.globalAlpha = 0.55; g.lineWidth = 1.3;
    g.beginPath(); g.moveTo(-1, -1); g.lineTo(10, 10); g.moveTo(-1, 8); g.lineTo(1, 10); g.moveTo(8, -1); g.lineTo(10, 1); g.stroke();
    const pt = ctx.createPattern(uncTile, 'repeat');
    pt.setTransform(new DOMMatrix([dpr / scale, 0, 0, -dpr / scale, -tx / scale, ty / scale]));
    return pt;
  }
  const gweak = (name, kind) => { const e = (kind === 'ward' ? SRC().wards : SRC().hoods)[name]; const s = gseg(); return s && e && e[s] && e[s].weak ? e[s].weak : null; };
  function hatch() {
    const g = hatchTile.getContext('2d'); g.clearRect(0, 0, 8, 8);
    g.fillStyle = css('--pilotbg'); g.fillRect(0, 0, 8, 8);
    g.strokeStyle = css('--pilot'); g.lineWidth = 2.2;
    g.beginPath(); g.moveTo(-2, 10); g.lineTo(10, -2); g.moveTo(-2, 2); g.lineTo(2, -2); g.moveTo(6, 10); g.lineTo(10, 6); g.stroke();
    const pt = ctx.createPattern(hatchTile, 'repeat');
    pt.setTransform(new DOMMatrix([dpr / scale, 0, 0, -dpr / scale, -tx / scale, ty / scale]));
    return pt;
  }

  // ---- classification: 5-point steps of bill change up to +30%, then 30-40, 40-50 and 50+; green (falls) to deep plum (rises most)
  // symmetric steps: 5 points out to ±30%, then ±30–40, ±40–50 and beyond ±50
  // a yellow band from −2.5% to +2.5% marks the city average, so a change of a point or two reads as "about the same"
  const EDGES = [-0.50, -0.40, -0.30, -0.25, -0.20, -0.15, -0.10, -0.05, -0.025, 0.025, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50];
  const NB = EDGES.length + 1;
  // palettes: standard green→yellow→red→plum, and a color-blind-safe blue→orange→brown; each with a dark-mode set
  // whose extremes get lighter rather than darker so they stay visible on the dark background
  const PAL = {
    std: {
      light: ['#0a2e22', '#0f3f2c', '#145137', '#19623f', '#1f7446', '#2e8350', '#4c9a5f', '#75b072', '#b0cf8f', '#efdc83',
              '#f0cc6d', '#f2bd57', '#e8913f', '#d9652f', '#c23d29', '#a82c25', '#8a1f22', '#6a1830', '#4a1240'],
      dark: ['#7fdcd2', '#5ccabf', '#3fb5a6', '#2ea08c', '#288c74', '#2e8350', '#4c9a5f', '#75b072', '#b0cf8f', '#efdc83',
              '#f0cc6d', '#f2bd57', '#e8913f', '#d9652f', '#cf4a33', '#c1324a', '#b02f72', '#c25aa6', '#d98bd0'] },
    cb: {
      light: ['#0b2a5b', '#123d7a', '#1a5196', '#2766ad', '#3a7bbf', '#5491cc', '#75a9d8', '#9dc3e4', '#c9dcee', '#f7e1bd',
              '#f6d4a6', '#f6c88e', '#f2ab61', '#e88d3c', '#d8711f', '#bf5a10', '#9e450c', '#7c340a', '#5a2408'],
      dark: ['#c0ddfb', '#a2cbf5', '#88b8ee', '#70a4e3', '#5b90d6', '#4a7cc4', '#3e6aae', '#365b95', '#34507a', '#6a5434',
              '#7a5b33', '#8a6232', '#ad7331', '#cf8431', '#e9963a', '#f3aa55', '#f7bf77', '#fad49c', '#fde6c2'] } };
  let palName = 'std';
  try { if (localStorage.getItem('reval-pal') === 'cb') palName = 'cb'; } catch (e) {}
  const isDark = () => { const t = document.documentElement.getAttribute('data-theme'); return t ? t === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches; };
  const col = (k) => PAL[palName][isDark() ? 'dark' : 'light'][k];
  const inkOn = (k) => { const h = col(k), r = parseInt(h.slice(1, 3), 16), g = parseInt(h.slice(3, 5), 16), b = parseInt(h.slice(5, 7), 16);
    return 0.299 * r + 0.587 * g + 0.114 * b < 140 ? '#fff' : '#18212b'; };
  const inMode = (cls, ru) => mode === 'all' || (mode === 'res' ? cls === '2' || cls === '4C' || !!ru : (cls === '4A' || cls === '4B') && !ru);
  const lotG = (l) => (l.cls === '2' && l.hood ? gstat(l.hood, 'hood') : null);
  const shown = (l) => (measure === 'growth' ? l.chg != null && lotG(l) != null : l.chg != null && inMode(l.cls, l.ru));
  const lval = (l) => (measure === 'growth' ? lotG(l).g : l.chg);
  const step = (v) => { let i = 0; while (i < EDGES.length && v > EDGES[i]) i++; return i; };
  // price growth view: colored by the index's own change since 2019-20 (not against the city), on the warm half of the palette
  const GE_NOM = [0, 0.10, 0.20, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60], GI_NOM = [7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18];
  // after inflation some areas fall: 5-point steps from −15% to +30%, greens below zero
  const GE_REAL = [-0.15, -0.10, -0.05, 0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30], GI_REAL = [4, 5, 6, 8, 9, 11, 13, 14, 15, 16, 18];
  const gE = () => (real ? GE_REAL : GE_NOM), gI = () => (real ? GI_REAL : GI_NOM);
  const gstep = (v) => { const E = gE(); let i = 0; while (i < E.length && v > E[i]) i++; return gI()[i]; };
  const stepM = (v) => (measure === 'growth' ? gstep(v) : step(v));
  const gband = (v) => (real ? (v >= 0.2 ? 'red' : v >= 0.1 ? 'amb' : v >= 0 ? 'neu' : 'grn') : (v >= 0.5 ? 'red' : v >= 0.35 ? 'amb' : v >= 0.2 ? 'neu' : 'grn'));
  const band = (v) => (v > 0.10 ? 'red' : v > 0.025 ? 'amb' : v >= -0.025 ? 'neu' : 'grn');
  const LABEL_GAP = { red: 'Most under-assessed', amb: 'Somewhat under-assessed', neu: 'About the city average', grn: 'Assessed above the city average' };
  const LABEL_NOM = { red: 'Home prices up 50% or more', amb: 'Home prices up 35–50%', neu: 'Home prices up 20–35%', grn: 'Home prices up less than 20%' };
  const LABEL_REAL = { red: 'Up 20% or more after inflation', amb: 'Up 10–20% after inflation', neu: 'Up 0–10% after inflation', grn: 'Down after inflation' };
  const LABEL_GROWTH = new Proxy({}, { get: (_, k) => (real ? LABEL_REAL : LABEL_NOM)[k] });
  const label = new Proxy({}, { get: (_, k) => (measure === 'growth' ? LABEL_GROWTH : LABEL_GAP)[k] });

  // ---- view
  const cv = $('map'), ctx = cv.getContext('2d');
  let dpr = 1, W = 0, Hh = 0, scale = 1, tx = 0, ty = 0; let fitScale = 1;   // screen = (world - origin) * scale; y flipped
  function fit() {
    const m = 20 * dpr;
    scale = Math.min((W - 2 * m) / (BX1 - BX0), (Hh - 2 * m) / (BY1 - BY0));
    tx = (W - (BX1 - BX0) * scale) / 2 - BX0 * scale; ty = (Hh - (BY1 - BY0) * scale) / 2 + BY1 * scale;
    fitScale = scale;
  }
  function resize(first) {
    dpr = window.devicePixelRatio || 1; const r = cv.getBoundingClientRect();
    W = Math.round(r.width * dpr); Hh = Math.round(r.height * dpr); cv.width = W; cv.height = Hh;
    if (first) fit(); draw();
  }
  const toWorld = (sx, sy) => [(sx - tx) / scale, (ty - sy) / scale];
  let pending = false;
  function draw() {
    if (pending) return; pending = true;
    requestAnimationFrame(() => {
      pending = false;
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, W, Hh);
      ctx.setTransform(scale, 0, 0, -scale, tx, ty);
      const [vx0, vy1] = toWorld(0, 0), [vx1, vy0] = toWorld(W, Hh);
      const grey = css('--parcel');
      if (view !== 'parcel') { drawHoods(grey); drawWards(); return; }
      const groups = Array.from({ length: NB + 1 }, () => []);   // 0..NB-1 color steps, NB = not shown
      for (const l of L) {
        if (l.b[2] < vx0 || l.b[0] > vx1 || l.b[3] < vy0 || l.b[1] > vy1) continue;
        if (l.pilot && pilotsOn) continue;
        groups[shown(l) ? stepM(lval(l)) : NB].push(l);
      }
      drawStreets();   // streets under the lots: they show in the gaps between parcels
      ctx.fillStyle = grey; for (const l of groups[NB]) ctx.fill(l.p);
      for (let k = 0; k < NB; k++) { ctx.fillStyle = col(k); for (const l of groups[k]) ctx.fill(l.p); }
      const pil = !pilotsOn ? [] : L.filter((l) => l.pilot && !(l.b[2] < vx0 || l.b[0] > vx1 || l.b[3] < vy0 || l.b[1] > vy1));
      if (pil.length) { ctx.fillStyle = hatch(); for (const l of pil) ctx.fill(l.p); groups[NB].push(...pil); }
      if (pilotsOn) {   // lots that also hold a PILOT building: thin hatch over their color
        const mx = L.filter((l) => l.mixed && shown(l) && !(l.b[2] < vx0 || l.b[0] > vx1 || l.b[3] < vy0 || l.b[1] > vy1));
        if (mx.length) { ctx.save(); ctx.globalAlpha = 0.45; ctx.fillStyle = hatch(); for (const l of mx) ctx.fill(l.p); ctx.restore(); }
      }
      if (scale * dpr > 0.6) {   // parcel edges once zoomed in
        ctx.lineWidth = 0.6 / scale * dpr; ctx.strokeStyle = css('--water');
        for (const g of Object.values(groups)) for (const l of g) ctx.stroke(l.p);
      }
      if (sel != null) { ctx.lineWidth = 2.5 / scale * dpr; ctx.strokeStyle = css('--ink'); ctx.stroke(L[sel].p); }
      drawWards();
    });
  }
  function drawHoods(grey) {
    const A = areas();
    for (const h of A) { const v = hval(h); ctx.fillStyle = v == null ? grey : col(stepM(v)); ctx.fill(h.p); }
    if (measure === 'growth') { const U = A.filter((h) => hval(h) != null && gweak(h.name, view === 'ward' ? 'ward' : 'hood')); if (U.length) { ctx.fillStyle = uncHatch(); for (const h of U) ctx.fill(h.p); } }
    drawStreets();   // fills, then streets, then boundary lines
    ctx.lineWidth = 1.2 / scale * dpr; ctx.strokeStyle = css('--hoodedge'); for (const h of A) ctx.stroke(h.p);
    if (hsel != null) { ctx.lineWidth = 3 / scale * dpr; ctx.strokeStyle = css('--ink'); ctx.stroke(A[hsel].p); }
    // names, where the neighborhood is wide enough on screen
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    const fs = 11 * dpr; ctx.font = `600 ${fs}px ${css('--sans') || 'sans-serif'}`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    const taken = wardsOn && view === 'hood' ? WD.map((w) => [w.lx * scale + tx, ty - w.ly * scale, 40 * dpr, 12 * dpr]) : [];
    for (const h of A) {
      const w = ctx.measureText(h.name).width, sw = (h.b[2] - h.b[0]) * scale;
      if (sw < w * 1.1 || (h.b[3] - h.b[1]) * scale < fs * 2) continue;
      const hv = hval(h), sx = h.lx * scale + tx, sy = ty - h.ly * scale, k = hv == null ? -1 : stepM(hv);
      if (taken.some(([cx, cy, hw, hh]) => Math.abs(cx - sx) < hw + w / 2 && Math.abs(cy - sy) < hh + fs / 2)) continue;
      ctx.fillStyle = k < 0 ? css('--ink') : inkOn(k); ctx.fillText(h.name, sx, sy);
    }
    ctx.setTransform(scale, 0, 0, -scale, tx, ty);
  }
  function drawWards() {
    if (!wardsOn) return;
    const labels = view !== 'ward';
    ctx.save(); ctx.clip(land);
    ctx.lineWidth = 2.5 / scale * dpr; ctx.strokeStyle = css('--ward'); ctx.setLineDash([6 / scale * dpr, 4 / scale * dpr]);
    for (const w of WD) ctx.stroke(w.p);
    ctx.restore(); ctx.setLineDash([]);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    const fs = 13 * dpr; ctx.font = `700 ${fs}px ${css('--sans') || 'sans-serif'}`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round'; ctx.lineWidth = 3.5 * dpr; ctx.strokeStyle = css('--panel'); ctx.fillStyle = css('--ward');
    if (labels) for (const w of WD) { const sx = w.lx * scale + tx, sy = ty - w.ly * scale; ctx.strokeText(w.name, sx, sy); ctx.fillText(w.name, sx, sy); }
    ctx.setTransform(scale, 0, 0, -scale, tx, ty);
  }
  function hit(sx, sy) {
    const [wx, wy] = toWorld(sx, sy), c = grid.get(Math.floor(wx / G) + ',' + Math.floor(wy / G)) || [];
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    for (const i of c) { const l = L[i]; if (wx >= l.b[0] && wx <= l.b[2] && wy >= l.b[1] && wy <= l.b[3] && ctx.isPointInPath(l.p, wx, wy)) return i; }
    return null;
  }
  function hitHood(sx, sy) {
    const [wx, wy] = toWorld(sx, sy); ctx.setTransform(1, 0, 0, 1, 0, 0);
    const A = areas();
    for (let i = 0; i < A.length; i++) { const h = A[i]; if (wx >= h.b[0] && wx <= h.b[2] && wy >= h.b[1] && wy <= h.b[3] && ctx.isPointInPath(h.p, wx, wy)) return i; }
    return null;
  }
  // pan / zoom
  const pts = new Map(); let moved = false, last = null, pinch = null;
  function zoomAt(sx, sy, f) { const ns = Math.min(Math.max(scale * f, 0.02), 40); f = ns / scale; tx = sx - (sx - tx) * f; ty = sy - (sy - ty) * f; scale = ns; draw(); }
  cv.addEventListener('wheel', (e) => { e.preventDefault(); const r = cv.getBoundingClientRect(); zoomAt((e.clientX - r.left) * dpr, (e.clientY - r.top) * dpr, Math.exp(-e.deltaY * 0.0015)); }, { passive: false });
  cv.addEventListener('pointerdown', (e) => { cv.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]); moved = false; last = [e.clientX, e.clientY]; if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); } cv.classList.add('drag'); });
  cv.addEventListener('pointermove', (e) => {
    const r = cv.getBoundingClientRect();
    if (pts.has(e.pointerId)) {
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (pts.size === 2) {
        const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (pinch) zoomAt(((a[0] + b[0]) / 2 - r.left) * dpr, ((a[1] + b[1]) / 2 - r.top) * dpr, d / pinch); pinch = d; moved = true; return;
      }
      const dx = e.clientX - last[0], dy = e.clientY - last[1];
      if (Math.abs(dx) + Math.abs(dy) > 2) moved = true;
      tx += dx * dpr; ty += dy * dpr; last = [e.clientX, e.clientY]; draw(); $('tip').hidden = true; return;
    }
    if (e.pointerType === 'mouse' && view !== 'parcel') {
      const i = hitHood((e.clientX - r.left) * dpr, (e.clientY - r.top) * dpr), tip = $('tip');
      if (i == null) { tip.hidden = true; return; }
      const h = areas()[i], v = hval(h); tip.hidden = false;
      if (measure === 'growth') { const e = gstat(h.name, view === 'ward' ? 'ward' : 'hood');
        const wk = mode !== 'com' && e ? gweak(h.name, view === 'ward' ? 'ward' : 'hood') : null;
        tip.innerHTML = `<b>${esc(h.name)}</b><br>${mode === 'com' ? 'No price index for commercial property' : e ? 'Home prices ' + pct(e.g, 0) + ' since 2019–20' + (real ? ' after inflation' : '') + ' (city ' + pct(gcity(), 0) + ')' : 'Too few home sales for a price index'}${wk ? '<br><i>Less certain: ' + esc(wk.join('; ')) + '</i>' : ''}`; }
      else tip.innerHTML = `<b>${esc(h.name)}</b><br>${v == null ? 'Not rated for ' + MODE_NAME[mode].toLowerCase() : MODE_NAME[mode] + ' · bills ' + pct(v)}`;
      const x = e.clientX - r.left + 14, y = e.clientY - r.top + 14;
      tip.style.left = Math.min(x, r.width - 200) + 'px'; tip.style.top = Math.min(y, r.height - 50) + 'px'; return;
    }
    if (e.pointerType === 'mouse') {
      const i = hit((e.clientX - r.left) * dpr, (e.clientY - r.top) * dpr), tip = $('tip');
      if (i == null || (L[i].chg == null && !(L[i].pilot && pilotsOn))) { tip.hidden = true; return; }
      const l = L[i]; tip.hidden = false;
      const lg = measure === 'growth' && !l.pilot ? lotG(l) : null;
      tip.innerHTML = `<b>${esc(l.addr || l.key)}</b><br>${esc(l.hood)} · ${l.pilot ? 'PILOT or tax abatement' : measure === 'growth' ? (lg ?  'neighborhood home prices ' + pct(lg.g, 0) + (real ? ' after inflation' : '') + ' since 2019–20' + (gweak(l.hood, 'hood') ? ' (less certain)' : '') : 'no price index for this lot') : 'bill ' + pct(l.chg)}`;
      const x = e.clientX - r.left + 14, y = e.clientY - r.top + 14;
      tip.style.left = Math.min(x, r.width - 200) + 'px'; tip.style.top = Math.min(y, r.height - 50) + 'px';
    }
  });
  const up = (e) => {
    pts.delete(e.pointerId); if (pts.size < 2) pinch = null; cv.classList.remove('drag');
    if (!moved && e.type === 'pointerup' && view !== 'parcel') { const r = cv.getBoundingClientRect(); hsel = hitHood((e.clientX - r.left) * dpr, (e.clientY - r.top) * dpr); hoodCard(hsel); draw(); return; }
    if (!moved && e.type === 'pointerup') { const r = cv.getBoundingClientRect(); const i = hit((e.clientX - r.left) * dpr, (e.clientY - r.top) * dpr); sel = i != null && (L[i].chg != null || (L[i].pilot && pilotsOn)) ? i : null; card(sel); draw(); }
  };
  cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
  cv.addEventListener('pointerleave', () => { $('tip').hidden = true; });
  $('z-in').addEventListener('click', () => zoomAt(W / 2, Hh / 2, 1.6));
  $('z-out').addEventListener('click', () => zoomAt(W / 2, Hh / 2, 1 / 1.6));
  $('z-fit').addEventListener('click', () => { fit(); draw(); });

  // ---- side card
  const typeName = { '1': 'Vacant land', '2': 'Home or condo building', '4A': 'Commercial', '4B': 'Industrial', '4C': 'Apartment building' };
  function card(i) {
    const el = $('card');
    if (i == null) {
      el.innerHTML = `<h2>Reading the map</h2>
        ${measure === 'growth' ? `<p class="note">Colors show how much comparable home prices rose from ${esc(PG.period[0])} to ${esc(PG.period[1])}, ${real ? 'after inflation (divided by the rise in consumer prices other than housing, +' + Math.round((PG.deflator - 1) * 100) + '%), in 5-point steps, green where prices fell in real terms' : 'in steps of 10 points to +30% and 5 points above, darker where they rose more'}. The city as a whole: ${pct(gcity(), 0)}. Grey areas have too few home sales for an index${mode === 'com' ? '; commercial property has no price index' : ''}. On parcels, each house and condo lot takes its neighborhood's figure.</p>` : ''}
        <p class="note" ${measure === 'growth' ? 'hidden' : ''}>${palName === 'cb' ? 'Colors run from blue, where bills would fall after a revaluation, through pale tones near the city average, to orange and dark brown, where assessments lag the market most.' : 'Colors run from green, where bills would fall after a revaluation, through yellow near the city average, through red to deep plum, where assessments lag the market most.'} Changes within 2.5 points of zero are yellow, the city average; beyond that, steps are 5 points out to ±30%, then ±30–40%, ±40–50% and beyond ±50%. Grey parcels are tax-exempt or not shown in this view; hatched ones pay under a PILOT or tax abatement.</p>
        <dl class="kv"><dt>Citywide ratio</dt><dd>${(S.state_ratio * 100).toFixed(1)}%</dd>
        <dt>Sales used</dt><dd>${S.n_sales.toLocaleString()}</dd><dt>Taxable parcels</dt><dd>${S.n_lots.toLocaleString()}</dd></dl>
        <p class="note">${view === 'hood' ? 'Click a neighborhood for its totals.' : view === 'ward' ? 'Click a ward for its totals.' : 'Click any parcel for its estimate.'}</p>`;
      return;
    }
    if (L[i].pilot) { pilotCard(L[i]); return; }
    const l = L[i], lg = lotG(l), useG = measure === 'growth' && lg, b = useG ? gband(lg.g) : band(l.chg), ratio = l.net / l.mkt;
    const k = useG ? gstep(lg.g) : step(l.chg);
    const dd = l.deed && l.deed.length === 6 ? l.deed.slice(0, 2) + '/' + (Number(l.deed.slice(4)) + 2000) : '';
    el.innerHTML = `<div><span class="tag" style="background:${col(k)};color:${inkOn(k)}">${(useG ? LABEL_GROWTH : LABEL_GAP)[b]}</span></div>
      <h2>${esc(l.addr || 'Block ' + l.key)}</h2>
      <p class="note">${esc(l.hood)} · ${l.common ? 'Condo building (one lot)' : (l.ru ? 'Apartment or mixed-use building' : typeName[l.cls]) || ''} · block-lot ${esc(l.key)}</p>
      <dl class="kv">
        <dt>2026 assessment${l.sf & 8 ? ' (part-built)' : ''}</dt><dd>${big(l.net)}</dd>
        <dt>Estimated market value</dt><dd>${big(l.mkt)}</dd>
        ${l.sf & 8 ? '' : `<dt>Assessed ÷ market</dt><dd>${(ratio * 100).toFixed(1)}%</dd>
        <dt>2025 tax bill</dt><dd>${usd(l.bill)}</dd>
        <dt>After revaluation</dt><dd>${usd(l.bill * (1 + l.chg))}</dd>`}
        <dt>Change${l.sf & 8 ? ' from a revaluation' : ''}</dt><dd class="${l.chg > 0 ? 'up' : 'dn'}">${pct(l.chg)}</dd>
        ${lg ? `<dt>Neighborhood home prices since 2019–20${real ? ' (after inflation)' : ''}</dt><dd>${pct(lg.g, 0)} <span class="note">(90%: ${pct(lg.lo, 0)} to ${pct(lg.hi, 0)}; city ${pct(gcity(), 0)})</span></dd>` : ''}
        ${l.sold ? `<dt>Last sale</dt><dd>${l.sf & 1 ? 'about ' : ''}${usd(l.price)}${dd ? ' · ' + dd : ''}${l.sf & 2 ? ' <span class="note">(one price for several lots)</span>' : ''}</dd>` : ''}
      </dl>
      <p class="note">${l.sf & 8 ? 'Finished in 2025–26, after its 2026 assessment was set, and valued here as finished. The change shown assumes it has already been assessed as finished, at the citywide ratio. Its bill will rise when that happens, with or without a revaluation.' : l.sf & 4 ? 'Estimate rests on this parcel\'s own recent sale.' : l.sold ? 'Estimate blends this parcel\'s own recent sale with nearby comparables.' : 'No recent sale here; estimate comes from nearby comparable sales.'}${l.mixed ? ' This lot also holds a PILOT or tax-abated building; only its regularly taxed part is shown.' : ''}${l.sf & 16 ? ' Part of its assessment is exempt for up to five years under a city abatement. The assessment and value shown are for the whole property; the bill covers only the taxed part.' : ''}</p>`;
  }

  const WHY = { listed: 'On the city\'s PILOT list.', statute: 'Filed on the tax list under the long-term PILOT law (N.J.S.A. 40A:20).',
    land: 'A PILOT tower the tax list records as land only.', short: 'Filed on the tax list as exempt under the five-year abatement law (N.J.S.A. 40A:21), which phases taxes in on new or rebuilt buildings.', afford: 'Affordable or subsidized housing filed as exempt under the limited-dividend or state housing-finance laws (N.J.S.A. 55:16 or 55:14K), which pays a negotiated charge.', abated: 'A newer building whose tax bill is far below its neighborhood\'s rate, so very likely tax-abated.' };
  function pilotCard(l) {
    $('card').innerHTML = `<div><span class="tag hatch" style="color:#fff">PILOT or tax abatement</span></div>
      <h2>${esc(l.addr || 'Block ' + l.key)}</h2>
      <p class="note">${esc(l.hood)} · ${esc(typeName[l.cls] || l.desc || '')} · block-lot ${esc(l.key)}</p>
      <dl class="kv"><dt>2026 assessment</dt><dd>${big(l.net)}</dd><dt>Last regular tax bill</dt><dd>${l.bill ? usd(l.bill) : '–'}</dd></dl>
      <p class="note">${WHY[l.why] || ''} It pays a negotiated charge or a phased-in abatement instead of regular taxes, so a revaluation wouldn't change what it pays, and it's left out of the ratios and the levy shift. The bill shown is only the regular-tax part (often land only).</p>`;
  }
  function gtxt(name, kind) {
    const e0 = (kind === 'ward' ? SRC().wards : SRC().hoods)[name] || {}, e = { all: adjE(e0.all), house: adjE(e0.house), condo: adjE(e0.condo) };
    const row = (t, x) => `<dt>${t}</dt><dd>${x && x.g != null ? pct(x.g, 0) + ` <span class="note">(${pct(x.lo, 0)} to ${pct(x.hi, 0)})</span>` : '–'}</dd>`;
    const sfx = real ? ' (after inflation)' : '';
    const wk = e0.all && e0.all.weak;
    return row('Home prices since 2019–20' + sfx, e.all) + row('House prices since 2019–20' + sfx, e.house) + row('Condo prices since 2019–20' + sfx, e.condo)
      + (wk ? `<dt>Less certain</dt><dd class="note">${esc(wk.join('; '))}. Its color could change with a few more or fewer sales.</dd>` : '');
  }
  function hoodCard(i) {
    if (i == null) { card(null); return; }
    const h = areas()[i], t = h.st, el = $('card'), kind = view === 'ward' ? 'ward' : 'neighborhood';
    if (!t && measure === 'growth' && gstat(h.name, kind === 'ward' ? 'ward' : 'hood')) { el.innerHTML = `<h2>${esc(h.name)}</h2><dl class="kv">${gtxt(h.name, kind === 'ward' ? 'ward' : 'hood')}</dl>`; return; }
    if (!t) { el.innerHTML = `<h2>${esc(h.name)}</h2><p class="note">Too little taxable property to rate as a ${kind} (under 40 taxable lots, 200 homes and $100M of assessments), or mostly exempt or PILOT land. Switch to parcels to see its lots.</p>`; return; }
    const v = hval(h), k = v == null ? null : stepM(v);
    const cell = (x) => `<dd class="${(x ?? 0) > 0 ? 'up' : 'dn'}">${x == null ? '–' : pct(x)}</dd>`;
    el.innerHTML = `${k == null ? '' : `<div><span class="tag" style="background:${col(k)};color:${inkOn(k)}">${label[measure === 'growth' ? gband(v) : band(v)]}</span></div>`}
      <h2>${esc(h.name)}</h2>
      <p class="note">${kind === 'ward' ? 'Ward' : 'Neighborhood'} totals across its taxable lots; color shows ${measure === 'growth' ? 'home price growth since 2019–20 (city ' + pct(gcity(), 0) + '; 90% intervals in brackets)' : MODE_NAME[mode].toLowerCase()}${v == null ? (measure === 'growth' ? ' (no price index here)' : ' (too few lots to rate)') : ''}.</p>
      <dl class="kv">
        <dt>Assessed ÷ market</dt><dd>${(t.ratio * 100).toFixed(1)}%</dd>
        <dt>Bills, all property</dt>${cell(t.chg)}
        <dt>Bills, residential</dt>${cell(t.rchg)}
        <dt>Bills, homes (houses &amp; condos)</dt>${cell(t.hchg)}
        <dt>Bills, commercial &amp; industrial</dt>${cell(t.cchg)}
        ${gtxt(h.name, kind === 'ward' ? 'ward' : 'hood')}
        <dt>Typical home bill now</dt><dd>${usd(t.mb)}</dd>
        <dt>After revaluation</dt><dd>${usd(t.mb2)}</dd>
        <dt>Taxable lots</dt><dd>${t.n.toLocaleString()}</dd>
        <dt>Sales used</dt><dd>${t.s.toLocaleString()}</dd>
        <dt>2026 assessments</dt><dd>${big(t.net)}</dd>
        <dt>Estimated market value</dt><dd>${big(t.mkt)}</dd>
      </dl>`;
  }

  // ---- legend
  function legend() {
    const ticks = EDGES.map((e) => (e > 0 ? '+' : e < 0 ? '−' : '') + Math.abs(Math.round(e * 1000) / 10));
    const G = measure === 'growth';
    const gt = gE().map((e) => (e > 0 ? '+' : e < 0 ? '−' : '') + Math.abs(Math.round(e * 100))), GIDX = gI();
    $('legend').innerHTML = (G
      ? `<div class="ramp" aria-label="Home price growth since 2019–20">
        <div class="ends"><span>Less growth</span><span>Home price growth since 2019–20${real ? ', after inflation' : ''}${smooth ? ', smoothed' : ''}, %</span><span>More growth</span></div>
        <div class="cells" style="grid-template-columns:repeat(${GIDX.length},1fr)">${GIDX.map((k) => `<i style="background:${col(k)}"></i>`).join('')}</div>
        <div class="ticks" style="grid-template-columns:repeat(${GIDX.length},1fr)">${gt.map((t) => `<span>${t}</span>`).join('')}<span></span></div>
      </div>`
      : `<div class="ramp" aria-label="Change in tax bill after a revaluation">
        <div class="ends"><span>Bills fall</span><span>Change in tax bill, %</span><span>Bills rise most</span></div>
        <div class="cells">${Array.from({ length: NB }, (_, k) => `<i style="background:${col(k)}"></i>`).join('')}</div>
        <div class="ticks">${ticks.map((t) => `<span>${t}</span>`).join('')}<span></span></div>
      </div>`) + `
      <span><i class="sw" style="background:var(--parcel)"></i>${G ? (view !== 'parcel' ? 'Too few home sales for an index' : 'Not a house or condo lot, or no index') : view !== 'parcel' ? 'Not rated (too little taxable property)' : 'Exempt or not shown'}</span>${G && view === 'hood' && mode !== 'com' ? '<span><i class="sw unc"></i>Less certain: a few sales drive the figure</span>' : ''}${view === 'parcel' && pilotsOn ? '<span><i class="sw hatch"></i>PILOT or tax abatement</span><span><i class="sw hatch" style="opacity:.45"></i>Lot also holds a PILOT building</span>' : ''}${wardsOn ? '<span><i class="wl"></i>Ward boundary</span>' : ''}`;
  }

  // ---- tables
  function bar(v) { const w = Math.min(60, Math.abs(v) * 200); return `<i class="bar" style="width:${w}px;background:${col(v > 0 ? 13 : 4)}"></i>`; }
  const cols = [['name', 'Neighborhood'], ['ratio', 'Ratio'], ['chg', 'Bill change'], ['hchg', 'Homes'], ['pg', 'Home prices since 2019–20'], ['mb', 'Home bill now'], ['mb2', 'After'], ['s', 'Sales']];

  let sortK = 'chg', sortD = -1;
  function hoodTable() {
    for (const h of D.hoods) { const e = (SRC().hoods[h.name] || {}).all; h.pg = e && e.g != null ? A(e.g) : null; h.pgw = !!(e && e.weak); }
    const pgc = cols.find((c) => c[0] === 'pg'); pgc[1] = real ? 'Home prices since 2019–20, after inflation' : 'Home prices since 2019–20';
    const rows = [...D.hoods].sort((a, b) => { const x = a[sortK] ?? -1e9, y = b[sortK] ?? -1e9; return typeof x === 'string' ? sortD * x.localeCompare(y) : sortD * (x - y); });
    $('t-hood').innerHTML = `<thead><tr>${cols.map(([k, t]) => `<th class="th" tabindex="0" data-k="${k}" aria-sort="${sortK === k ? (sortD < 0 ? 'descending' : 'ascending') : 'none'}">${t}${sortK === k ? (sortD < 0 ? ' ↓' : ' ↑') : ''}</th>`).join('')}</tr></thead><tbody>` +
      rows.map((r) => `<tr><td>${esc(r.name)}</td><td class="num">${(r.ratio * 100).toFixed(1)}%</td><td class="num ${r.chg > 0 ? 'up' : 'dn'}">${pct(r.chg)}${bar(r.chg)}</td>
        <td class="num">${r.hchg == null ? '–' : pct(r.hchg)}</td><td class="num">${r.pg == null ? '–' : pct(r.pg, 0) + (r.pgw ? '<sup title="Less certain: a few sales drive the figure">*</sup>' : '')}</td><td class="num">${usd(r.mb)}</td><td class="num">${usd(r.mb2)}</td><td class="num">${r.s}</td></tr>`).join('') + '</tbody>';
    $('t-hood').querySelectorAll('.th').forEach((th) => {
      const go = () => { const k = th.dataset.k; if (sortK === k) sortD = -sortD; else { sortK = k; sortD = k === 'name' ? 1 : -1; } hoodTable(); };
      th.addEventListener('click', go); th.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    });
  }
  function typeTable() {
    const tot = D.types.reduce((a, t) => a + t.nb, 0), totm = D.types.reduce((a, t) => a + t.mkt, 0);
    $('t-type').innerHTML = `<thead><tr><th>Type</th><th>Ratio</th><th>Bill change</th><th>Share of levy before → after</th></tr></thead><tbody>` +
      D.types.map((t) => `<tr><td>${esc(t.name)}</td><td class="num">${(t.ratio * 100).toFixed(1)}%</td><td class="num ${t.chg > 0 ? 'up' : 'dn'}">${pct(t.chg)}</td>
        <td class="num">${(100 * t.nb / tot).toFixed(1)}% → ${(100 * t.mkt / totm).toFixed(1)}%</td></tr>`).join('') + '</tbody>';
    // residential only (houses, condo buildings, apartment buildings), as in the map's Residential view
    $('t-area').innerHTML = `<thead><tr><th>Area</th><th>Residential ratio</th><th>Residential bills</th><th>Typical home</th></tr></thead><tbody>` +
      D.areas.map((a) => `<tr><td>${esc(a.name)}</td><td class="num">${a.rratio != null ? (a.rratio * 100).toFixed(1) + '%' : '—'}</td><td class="num ${a.rchg > 0 ? 'up' : 'dn'}">${a.rchg != null ? pct(a.rchg) : '—'}</td>
        <td class="num">${usd(a.mb)} → ${usd(a.mb2)}</td></tr>`).join('') + '</tbody>';
  }

  function setMode(m) {
    mode = m; for (const [id, k] of [['v-all', 'all'], ['v-res', 'res'], ['v-com', 'com']]) $(id).setAttribute('aria-pressed', m === k);
    if (view !== 'parcel' && hsel != null) hoodCard(hsel); else if (sel != null && L[sel].chg != null && !shown(L[sel])) { sel = null; card(null); } else if (sel == null && view === 'parcel') card(null);
    legend(); draw();
  }
  function setView(v) {
    view = v; for (const [id, k] of [['m-parcel', 'parcel'], ['m-hood', 'hood'], ['m-ward', 'ward']]) $(id).setAttribute('aria-pressed', v === k);
    sel = null; hsel = null; card(null); legend(); $('tip').hidden = true; draw();
  }
  function setMeasure(m) {
    measure = m; $('x-gap').setAttribute('aria-pressed', m === 'gap'); $('x-growth').setAttribute('aria-pressed', m === 'growth');
    $('infl').hidden = m !== 'growth'; $('smth').hidden = m !== 'growth';
    if (sel != null && !L[sel].pilot && !shown(L[sel])) sel = null;
    legend(); if (view !== 'parcel') hoodCard(hsel); else card(sel); $('tip').hidden = true; draw();
  }
  function setReal(r) {
    real = r; $('i-nom').setAttribute('aria-pressed', !r); $('i-real').setAttribute('aria-pressed', r);
    legend(); hoodTable(); if (view !== 'parcel') hoodCard(hsel); else card(sel); $('tip').hidden = true; draw();
  }
  function setSmooth(v) {
    smooth = v; $('s-own').setAttribute('aria-pressed', !v); $('s-rw').setAttribute('aria-pressed', v);
    legend(); hoodTable(); if (view !== 'parcel') hoodCard(hsel); else card(sel); $('tip').hidden = true; draw();
  }
  $('s-own').addEventListener('click', () => setSmooth(false)); $('s-rw').addEventListener('click', () => setSmooth(true));
  $('i-nom').addEventListener('click', () => setReal(false)); $('i-real').addEventListener('click', () => setReal(true));
  $('x-gap').addEventListener('click', () => setMeasure('gap')); $('x-growth').addEventListener('click', () => setMeasure('growth'));
  $('m-parcel').addEventListener('click', () => setView('parcel')); $('m-hood').addEventListener('click', () => setView('hood')); $('m-ward').addEventListener('click', () => setView('ward'));
  $('w-lines').addEventListener('click', () => { wardsOn = !wardsOn; $('w-lines').setAttribute('aria-pressed', wardsOn); legend(); draw(); });
  $('v-all').addEventListener('click', () => setMode('all')); $('v-res').addEventListener('click', () => setMode('res')); $('v-com').addEventListener('click', () => setMode('com'));
  const repaint = () => { document.documentElement.classList.toggle('cb', palName === 'cb'); legend(); hoodTable(); if (view !== 'parcel') hoodCard(hsel); else card(sel); draw(); };
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', repaint);
  new MutationObserver(repaint).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  $('pal').setAttribute('aria-pressed', palName === 'cb'); document.documentElement.classList.toggle('cb', palName === 'cb');
  $('pil').addEventListener('click', () => {
    pilotsOn = !pilotsOn; $('pil').setAttribute('aria-pressed', !pilotsOn);
    if (!pilotsOn && sel != null && L[sel].pilot) { sel = null; card(null); }
    legend(); draw();
  });
  $('pal').addEventListener('click', () => {
    palName = palName === 'cb' ? 'std' : 'cb'; $('pal').setAttribute('aria-pressed', palName === 'cb');
    try { localStorage.setItem('reval-pal', palName); } catch (e) {}
    repaint();
  });
  window.addEventListener('resize', () => resize(false));
  legend(); card(null); hoodTable(); typeTable(); resize(true);
})();
