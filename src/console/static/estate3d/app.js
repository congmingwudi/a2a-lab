// A2A Interop Lab — the estate in 3D. Ported from the operator's dcunited-dc1 systems view
// (lab/systems3d/ in that sibling repo). Loaded by template.html with THREE, the estate facts
// (estate.js) and the world atlas as blob modules. This file holds NO estate facts.
export function start(THREE, E, WORLD) {
  const { PRODUCTS, LINKS_KINDS, ENVS, PLATFORMS, LINKS, FLOWS, REGIONS = [], SITES = [], HOPS = [] } = E;
  const V3 = THREE.Vector3;
  const $ = (s) => document.querySelector(s);
  // tiny DOM builder: h('div', {class:'x', style:{...}}, 'text', child, ...)
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === 'style') for (const [sk, sv] of Object.entries(v)) el.style.setProperty(sk, sv);
      else if (k === 'on') for (const [ev, fn] of Object.entries(v)) el.addEventListener(ev, fn);
      else el.setAttribute(k, v);
    }
    for (const c of kids.flat()) if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
    return el;
  }

  // ---------------------------------------------------------------- renderer / scene
  const host = $('#stage');
  // no WebGL (old laptop, locked-down browser): say so plainly and point at the levels
  const probe = document.createElement('canvas');
  if (!(probe.getContext('webgl2') || probe.getContext('webgl'))) { $('#nogl').style.display = 'flex'; window.__estate = { nogl: true }; return; }
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  host.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#040716');
  scene.fog = new THREE.FogExp2('#040716', 0.00045);
  const camera = new THREE.PerspectiveCamera(42, 1, 1, 9000);
  scene.add(new THREE.HemisphereLight('#9fb8ff', '#120a2a', 1.1));
  const sun = new THREE.DirectionalLight('#ffffff', 1.2); sun.position.set(300, 600, 400); scene.add(sun);

  {
    const n = 2600, pos = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const u = Math.random() * 2 - 1, th = Math.random() * Math.PI * 2, rr = 2600 + Math.random() * 2600, s = Math.sqrt(1 - u * u);
      pos.set([rr * s * Math.cos(th), rr * u, rr * s * Math.sin(th)], i * 3);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    scene.add(new THREE.Points(g, new THREE.PointsMaterial({ color: '#b9c6ff', size: 1.6, sizeAttenuation: false, fog: false })));
  }
  const grid = new THREE.GridHelper(4000, 80, '#1d2b6b', '#111a45');
  grid.position.y = -230; grid.material.transparent = true; grid.material.opacity = 0.3; scene.add(grid);
  const dot = (() => {
    const c = document.createElement('canvas'); c.width = c.height = 64; const x = c.getContext('2d');
    const g = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.35, 'rgba(255,255,255,.6)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    x.fillStyle = g; x.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c);
  })();

  // ---------------------------------------------------------------- registry
  const nodes = {};
  const pickables = [];
  const labelsEl = $('#labels');
  function addLabel(n, cls, ...content) {
    const el = h('div', { class: 'lbl ' + cls }, ...content);
    el.addEventListener('click', (e) => { e.stopPropagation(); select(n.id, true); });
    labelsEl.appendChild(el); n.label = el;
  }
  const edgeMat = (color, op) => new THREE.LineBasicMaterial({ color, transparent: true, opacity: op });
  const edges = (geo, mat) => new THREE.LineSegments(new THREE.EdgesGeometry(geo), mat);
  const isGhostPl = (pl) => pl && (pl.role === 'onhold' || pl.status === 'planned' || pl.status === 'onhold');

  // ---------------------------------------------------------------- layout
  const CELL_X = 17, CELL_Z = 14, ROOM_W = 14, ROOM_D = 10, ROOM_H = 7, FLOOR_H = 12, PAD = 5, GAP = 8;
  const Y = { salesforce: 0, cloud: -30, vendor: -15, onhold: -30 };
  const ROLE_COL = { salesforce: '#00a1e0', cloud: '#ffb020', vendor: '#d97757', onhold: '#5c6a90' };
  const colOf = (pl) => pl.color || ROLE_COL[pl.role];

  function blockDims(b) {
    if (b.floors) {
      const cols = Math.max(...b.floors.map((f) => f.rooms.length));
      return { w: cols * CELL_X + 6, d: CELL_Z + 6, h: b.floors.length * FLOOR_H + 3, cols };
    }
    const cols = b.cols || Math.min(b.rooms.length, 3), rowsZ = Math.ceil(b.rooms.length / cols);
    return { w: cols * CELL_X + 6, d: rowsZ * CELL_Z + 6, h: FLOOR_H + 3, cols };
  }
  function packPlatform(pl) {
    const maxW = pl.maxW || 175;
    const rows = []; let row = { items: [], w: 0, d: 0 };
    for (const b of pl.blocks) {
      b.dim = blockDims(b);
      if (row.items.length && row.w + GAP + b.dim.w > maxW) { rows.push(row); row = { items: [], w: 0, d: 0 }; }
      row.w += (row.items.length ? GAP : 0) + b.dim.w; row.d = Math.max(row.d, b.dim.d); row.items.push(b);
    }
    if (row.items.length) rows.push(row);
    pl.W = Math.max(110, ...rows.map((r) => r.w)) + PAD * 2 + 8;
    pl.D = Math.max(46, rows.reduce((s, r) => s + r.d, 0) + GAP * Math.max(0, rows.length - 1)) + PAD * 2 + 8;
    let z = -pl.D / 2 + PAD + 4;
    for (const r of rows) {
      let x = -r.w / 2;
      for (const b of r.items) { b.lx = x + b.dim.w / 2; b.lz = z + r.d / 2; x += b.dim.w + GAP; }
      z += r.d + GAP;
    }
  }
  PLATFORMS.forEach((pl) => { if (pl.blocks?.length) packPlatform(pl); else { pl.W = 120; pl.D = 46; pl.blocks = []; } });
  // estate.js places each platform (x, z); height comes from its role
  for (const pl of PLATFORMS) { pl.x = pl.x || 0; pl.z = pl.z || 0; pl.y = pl.y ?? Y[pl.role] ?? 0; }
  // each district's title floats above the platforms in it
  for (const env of ENVS) {
    const ps = PLATFORMS.filter((p) => p.env === env.id);
    env.x = ps.reduce((s, p) => s + p.x, 0) / Math.max(1, ps.length);
    env.z = Math.min(...ps.map((p) => p.z - p.D / 2)) - 6;
    env.y = Math.max(...ps.map((p) => p.y)) + 14;
  }

  // ---------------------------------------------------------------- meshes
  const statusOf = (o) => o.s || o.status || 'live';
  const world = new THREE.Group(); scene.add(world);
  const ROLE_TXT = { salesforce: 'SALESFORCE', cloud: 'CLOUD', vendor: 'VENDOR-HOSTED', onhold: 'ON HOLD' };
  for (const pl of PLATFORMS) {
    const g = new THREE.Group(); g.position.set(pl.x, pl.y, pl.z); world.add(g);
    const ghost = isGhostPl(pl);
    const col = new THREE.Color(colOf(pl));
    const geo = new THREE.BoxGeometry(pl.W, 2.4, pl.D);
    const mat = new THREE.MeshStandardMaterial({ color: '#0c1338', metalness: 0.4, roughness: 0.5,
      transparent: true, opacity: ghost ? 0.25 : 0.9, emissive: col, emissiveIntensity: ghost ? 0.03 : 0.12 });
    const slab = new THREE.Mesh(geo, mat); g.add(slab);
    let eMat;
    const e = edges(geo, null);
    if (ghost) { eMat = new THREE.LineDashedMaterial({ color: col, dashSize: 3, gapSize: 3, transparent: true, opacity: 0.7 }); e.material = eMat; e.computeLineDistances(); }
    else { eMat = edgeMat(col, 1); e.material = eMat; }
    g.add(e);
    const glow = new THREE.Mesh(new THREE.PlaneGeometry(pl.W * 1.7, pl.D * 2.2), new THREE.MeshBasicMaterial({ map: dot, color: col, transparent: true, opacity: ghost ? 0.06 : 0.35, blending: THREE.AdditiveBlending, depthWrite: false }));
    glow.rotation.x = -Math.PI / 2; glow.position.y = -5; g.add(glow);
    const n = nodes[pl.id] = { id: pl.id, kind: 'platform', name: pl.name, obj: g, mats: [mat, eMat, glow.material], base: [mat.opacity, eMat.opacity, glow.material.opacity],
      pos: new V3(pl.x, pl.y, pl.z), lpos: new V3(pl.x, pl.y - 2, pl.z + pl.D / 2), platform: pl, info: pl, env: pl.env };
    slab.userData.id = pl.id; pickables.push(slab);
    addLabel(n, 'plat ' + pl.role, h('b', null, pl.tag || ROLE_TXT[pl.role]), pl.name); n.label.style.setProperty('--pc', colOf(pl));

    for (const b of pl.blocks) {
      const pc = new THREE.Color(PRODUCTS[b.p].color);
      const bg = new THREE.Group(); bg.position.set(b.lx, 1.2, b.lz); g.add(bg);
      const bgeo = new THREE.BoxGeometry(b.dim.w, b.dim.h, b.dim.d); bgeo.translate(0, b.dim.h / 2, 0);
      const bmat = new THREE.MeshStandardMaterial({ color: pc, transparent: true, opacity: 0.08, depthWrite: false, side: THREE.DoubleSide, emissive: pc, emissiveIntensity: 0.2 });
      const bm = new THREE.Mesh(bgeo, bmat); bg.add(bm);
      const bem = edgeMat(pc, 0.9); bg.add(edges(bgeo, bem));
      const base = new V3(pl.x + b.lx, pl.y + 1.2, pl.z + b.lz);
      const bn = nodes[b.id] = { id: b.id, kind: 'block', name: b.name, obj: bg, mats: [bmat, bem], base: [bmat.opacity, bem.opacity],
        pos: base.clone().add(new V3(0, b.dim.h / 2, 0)), lpos: base.clone().add(new V3(0, b.dim.h + 2, 0)), anchor: base.clone().add(new V3(0, b.dim.h, 0)),
        platform: pl, block: b, info: b, env: pl.env, product: b.p };
      bm.userData.id = b.id; pickables.push(bm);
      addLabel(bn, 'block', b.name); bn.label.style.setProperty('--c', PRODUCTS[b.p].color);
      const floors = b.floors || [{ rooms: b.rooms }];
      floors.forEach((f, fi) => {
        const fy = fi * FLOOR_H;
        if (b.floors) {
          const sgeo = new THREE.BoxGeometry(b.dim.w - 1, 0.6, b.dim.d - 1);
          const smat = new THREE.MeshStandardMaterial({ color: pc, transparent: true, opacity: 0.25, emissive: pc, emissiveIntensity: 0.45, depthWrite: false });
          const sl = new THREE.Mesh(sgeo, smat); sl.position.y = fy + 0.4; bg.add(sl);
          const fid = b.id + '#' + f.name;
          const fn = nodes[fid] = { id: fid, kind: 'floor', name: f.name, mats: [smat], base: [smat.opacity],
            pos: base.clone().add(new V3(0, fy + 5, 0)), lpos: base.clone().add(new V3(-b.dim.w / 2 - 1, fy + 6, b.dim.d / 2)), platform: pl, block: b, floor: f.name, env: pl.env, product: b.p,
            info: { name: f.name, note: f.note } };
          addLabel(fn, 'floor', f.name);
        }
        f.rooms.forEach((rm, ri) => {
          const cx = b.floors ? ri : ri % b.dim.cols, cz = b.floors ? 0 : Math.floor(ri / b.dim.cols);
          const lx = -b.dim.w / 2 + 3 + CELL_X * cx + CELL_X / 2, lz = -b.dim.d / 2 + 3 + CELL_Z * cz + CELL_Z / 2;
          const st = statusOf(rm), bld = st !== 'live';
          const rgeo = new THREE.BoxGeometry(ROOM_W, ROOM_H, ROOM_D);
          const rmat = new THREE.MeshStandardMaterial({ color: pc, emissive: pc, emissiveIntensity: bld ? 0.35 : 0.55, transparent: true, opacity: bld ? 0.4 : 0.85, roughness: 0.4, metalness: 0.2 });
          const rmesh = new THREE.Mesh(rgeo, rmat); rmesh.position.set(lx, fy + 1 + ROOM_H / 2, lz); bg.add(rmesh);
          const re = edges(rgeo, null);
          if (bld) { re.material = new THREE.LineDashedMaterial({ color: '#ffffff', dashSize: 1.2, gapSize: 1, transparent: true, opacity: 0.85 }); re.computeLineDistances(); }
          else re.material = edgeMat('#ffffff', 0.4);
          re.position.copy(rmesh.position); bg.add(re);
          const wp = new V3(pl.x + b.lx + lx, pl.y + 1.2 + fy + 1 + ROOM_H / 2, pl.z + b.lz + lz);
          const rn = nodes[rm.id] = { id: rm.id, kind: 'room', name: rm.name, mesh: rmesh, mats: [rmat, re.material], base: [rmat.opacity, re.material.opacity],
            pos: wp, lpos: wp.clone().add(new V3(0, ROOM_H / 2 + 0.5, 0)), platform: pl, block: b, floor: b.floors ? f.name : null, info: rm, env: pl.env, product: b.p, status: st };
          rmesh.userData.id = rm.id; pickables.push(rmesh);
          addLabel(rn, 'room', rm.name);
        });
      });
    }
  }
  for (const env of ENVS) {
    const p = new V3(env.x, env.y, env.z);
    nodes['env:' + env.id] = { id: 'env:' + env.id, kind: 'env', name: env.title, pos: p, lpos: p, env: env.id, mats: [], base: [] };
    addLabel(nodes['env:' + env.id], 'env', env.title, h('small', null, env.sub));
  }


  // ---------------------------------------------------------------- regions view (world map)
  // a second scene graph, shown instead of the estate: the world (equirectangular, lat -60..80) with each
  // region, the orgs and AWS pieces in it, and the numbered hops that cross between regions
  let mode = 'estate';
  const mapG = new THREE.Group(); mapG.visible = false; scene.add(mapG);
  const MK = 1600 / 360, LAT0 = 10;
  const ll = (lon, lat) => new V3(lon * MK, 0, -(lat - LAT0) * MK);
  const HOP_COL = { out: '#ff5d2d', back: '#0b3d91', stay: '#2e844a' };
  const HOP_TXT = { out: 'Crosses regions', back: 'Comes back', stay: 'Stays in region' };
  const regById = Object.fromEntries(REGIONS.map((g) => [g.id, g]));
  const siteById = Object.fromEntries(SITES.map((x) => [x.id, x]));
  const hopObjs = [];
  if (WORLD && REGIONS.length) {
    const hiCountries = new Set(REGIONS.flatMap((g) => g.countries || []));
    const cw = 4096, ch = Math.round(cw * 140 / 360), cv = document.createElement('canvas'); cv.width = cw; cv.height = ch;
    const x = cv.getContext('2d');
    const px = (lon) => (lon + 180) / 360 * cw, py = (lat) => (80 - lat) / 140 * ch;
    x.fillStyle = '#e4ecf7'; x.fillRect(0, 0, cw, ch);
    x.strokeStyle = 'rgba(120,140,175,.25)'; x.lineWidth = 2;
    for (let lon = -180; lon <= 180; lon += 30) { x.beginPath(); x.moveTo(px(lon), 0); x.lineTo(px(lon), ch); x.stroke(); }
    for (let lat = -60; lat <= 80; lat += 30) { x.beginPath(); x.moveTo(0, py(lat)); x.lineTo(cw, py(lat)); x.stroke(); }
    // TopoJSON: quantised, delta-encoded arcs; a negative index (~i) means arc i reversed
    const tf = WORLD.transform;
    const arcs = WORLD.arcs.map((a) => { let ax = 0, ay = 0; return a.map(([dx, dy]) => { ax += dx; ay += dy; return [ax * tf.scale[0] + tf.translate[0], ay * tf.scale[1] + tf.translate[1]]; }); });
    const ring = (r) => r.flatMap((i, k) => { const a = i >= 0 ? arcs[i] : arcs[~i].slice().reverse(); return k ? a.slice(1) : a; });
    for (const g of WORLD.objects.countries.geometries) {
      const polys = g.type === 'Polygon' ? [g.arcs] : g.type === 'MultiPolygon' ? g.arcs : [];
      const hi = hiCountries.has(g.properties?.name);
      for (const poly of polys) for (const shift of [-360, 0, 360]) {
        x.beginPath();
        for (const rr of poly) {
          let prev = null;
          ring(rr).forEach(([lon, lat], k) => {
            // unwrap across the antimeridian so Russia / Fiji don't smear across the map
            if (prev != null) while (lon - prev > 180) lon -= 360; while (prev != null && prev - lon > 180) lon += 360;
            prev = lon;
            k ? x.lineTo(px(lon + shift), py(lat)) : x.moveTo(px(lon + shift), py(lat));
          });
          x.closePath();
        }
        x.fillStyle = hi ? '#a9cdf2' : '#c3cddc'; x.fill('evenodd');
        x.strokeStyle = '#f7f9fc'; x.lineWidth = 2.2; x.stroke();
      }
    }
    const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(360 * MK, 140 * MK), new THREE.MeshBasicMaterial({ map: tex, fog: false }));
    plane.rotation.x = -Math.PI / 2; mapG.add(plane);
    const frame = new THREE.Mesh(new THREE.PlaneGeometry(360 * MK + 24, 140 * MK + 24), new THREE.MeshBasicMaterial({ color: '#0b1338', fog: false }));
    frame.rotation.x = -Math.PI / 2; frame.position.y = -1; mapG.add(frame);

    for (const g of REGIONS) {
      const c = ll(g.lon, g.lat), col = new THREE.Color(g.color);
      const disc = new THREE.Mesh(new THREE.CircleGeometry(g.radius, 64), new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.16, depthWrite: false, fog: false }));
      disc.rotation.x = -Math.PI / 2; disc.position.copy(c).setY(0.4); mapG.add(disc);
      const rim = new THREE.Mesh(new THREE.RingGeometry(g.radius - 1.2, g.radius, 96), new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.9, fog: false }));
      rim.rotation.x = -Math.PI / 2; rim.position.copy(c).setY(0.5); mapG.add(rim);
      disc.userData.id = g.id; pickables.push(disc);
      const lp = c.clone().add(g.lab ? new V3(g.lab[0], 2, g.lab[1]) : new V3(0, 2, g.radius + 26));  // under the disc unless estate.js nudges it clear of a neighbour
      const n = nodes[g.id] = { id: g.id, kind: 'region', view: 'regions', name: g.code + ' · ' + g.name, pos: c, lpos: lp, mats: [], base: [], region: g,
        info: { note: g.note, facts: g.lines, doc: g.doc } };
      addLabel(n, 'region', h('b', null, g.code), g.name, h('small', null, g.cloud)); n.label.style.setProperty('--c', g.color);
    }
    for (const st of SITES) {
      const g = regById[st.rg], c = ll(g.lon, g.lat).add(new V3(st.at[0], 0, st.at[1])), planned = st.s === 'planned';
      const grp = new THREE.Group(); grp.position.copy(c); mapG.add(grp);
      let top = 0; const meshes = [];
      if (st.slab) {
        const col = new THREE.Color(PRODUCTS[st.c].color), geo = new THREE.BoxGeometry(st.slab[0], 3, st.slab[1]); geo.translate(0, 1.5, 0);
        const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.35, transparent: true, opacity: 0.55 }));
        grp.add(m, edges(geo, edgeMat(col, 1))); meshes.push(m); top = 3;
      }
      (st.bars || []).forEach((b, i, all) => {
        const col = new THREE.Color(PRODUCTS[b.c]?.color || ROLE_COL[b.c] || '#8fa2ff'), geo = new THREE.BoxGeometry(6, b.h, 6); geo.translate((i - (all.length - 1) / 2) * 8, b.h / 2, 0);
        const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: planned ? 0.05 : 0.45, transparent: true, opacity: planned ? 0.25 : 0.92 }));
        const e = edges(geo, null);
        if (planned) { e.material = new THREE.LineDashedMaterial({ color: col, dashSize: 2, gapSize: 2 }); e.computeLineDistances(); } else e.material = edgeMat('#ffffff', 0.5);
        grp.add(m, e); meshes.push(m); top = Math.max(top, b.h);
      });
      meshes.forEach((m) => { m.userData.id = st.id; pickables.push(m); });
      st.top = c.clone().setY(top + 0.5);
      const refs = (st.refs || []).map((id) => PLATFORMS.find((p) => p.id === id) || null).filter(Boolean);
      const n = nodes[st.id] = { id: st.id, kind: 'site', view: 'regions', name: st.name, pos: c.clone().setY(top / 2), lpos: c.clone().setY(top + 1), mats: [], base: [], region: g, site: st,
        info: { d: st.d, facts: st.facts, doc: st.doc }, status: planned ? 'planned' : 'live', refs: st.refs || [] };
      addLabel(n, 'site' + (planned ? ' ghost' : ''), st.label || st.env || st.name); n.label.style.setProperty('--c', g.color);
      void refs;
    }
    for (const hp of HOPS) {
      const A = siteById[hp.a], B = siteById[hp.b]; if (!A || !B) { console.warn('hop missing site', hp.a, hp.b); continue; }
      const p0 = A.top.clone(), p1 = B.top.clone(), dist = p0.distanceTo(p1);
      const side = new V3().subVectors(p1, p0).setY(0).normalize(); side.set(-side.z, 0, side.x);
      // out and back between the same pair bow to opposite sides, so both stay readable
      const bow = hp.kind === 'back' ? -1 : 1;
      const m = p0.clone().lerp(p1, 0.5).addScaledVector(side, bow * Math.min(26, 6 + dist * 0.08)); m.y = Math.max(p0.y, p1.y) + 18 + dist * 0.32;
      const curve = new THREE.QuadraticBezierCurve3(p0, m, p1), col = new THREE.Color(HOP_COL[hp.kind]);
      const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 64, 0.7, 6, false), new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.35, depthWrite: false, fog: false }));
      const dl = new THREE.Line(new THREE.BufferGeometry().setFromPoints(curve.getPoints(96)), new THREE.LineDashedMaterial({ color: col, dashSize: 5, gapSize: 3.5, fog: false }));
      dl.computeLineDistances(); mapG.add(tube, dl);
      const np = Math.max(3, Math.min(10, Math.round(dist / 22))), pg = new THREE.BufferGeometry(); pg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(np * 3), 3));
      const pts = new THREE.Points(pg, new THREE.PointsMaterial({ map: dot, color: col, size: 9, transparent: true, depthWrite: false, fog: false })); mapG.add(pts);
      const mid = curve.getPoint(0.5), id = 'hop:' + hp.n;
      const n = nodes[id] = { id, kind: 'hop', view: 'regions', name: hp.n + ' · ' + hp.name, pos: mid, lpos: mid.clone().add(new V3(0, 5, 0)), mats: [], base: [], hop: hp,
        info: { d: hp.d } };
      addLabel(n, 'hop', h('span', { class: 'hw' }, h('i', null, String(hp.n)), h('span', { class: 'nm' }, hp.name))); n.label.style.setProperty('--c', HOP_COL[hp.kind]);
      hopObjs.push({ hp, curve, pts, np, tube, dl, off: Math.random(), speed: 0.1 * (120 / Math.max(60, dist)) + 0.03 });
    }
  }
  function setMode(m) {
    if (m === mode) return;
    mode = m; world.visible = m === 'estate'; grid.visible = m === 'estate'; mapG.visible = m === 'regions';
    $('#rkey')?.classList.toggle('open', m === 'regions');
    if (m === 'regions' && flow) endFlow();
  }

  // ---------------------------------------------------------------- links
  const links = [];
  const anchorOf = (n) => n.kind === 'platform' ? n.pos.clone().add(new V3(0, 1.5, 0)) : n.kind === 'block' ? n.anchor.clone() : n.pos.clone();
  for (const [a, b, kind, label] of LINKS) {
    const A = nodes[a], B = nodes[b];
    if (!A || !B) { console.warn('link missing node', a, b); continue; }
    const K = LINKS_KINDS[kind];
    const p0 = anchorOf(A), p1 = anchorOf(B), dist = p0.distanceTo(p1);
    const sameBlock = A.block && A.block === B.block;
    const m = p0.clone().lerp(p1, 0.5);
    if (sameBlock) m.y += Math.min(7, 3 + dist * 0.12);
    else m.y = Math.max(p0.y, p1.y) + (kind === 'dcone' ? 28 : Math.min(120, 14 + dist * 0.28));
    const curve = new THREE.QuadraticBezierCurve3(p0, m, p1);
    const col = new THREE.Color(K.color);
    let line, mat;
    if (K.dashed) {
      const g = new THREE.BufferGeometry().setFromPoints(curve.getPoints(Math.max(24, Math.round(dist / 3))));
      mat = new THREE.LineDashedMaterial({ color: col, dashSize: 4, gapSize: 3, transparent: true, opacity: kind === 'data' ? 0.95 : 0.5 });
      line = new THREE.Line(g, mat); line.computeLineDistances();
    } else {
      const g = new THREE.TubeGeometry(curve, Math.max(16, Math.round(dist / 4)), K.w * (sameBlock ? 0.7 : 1), 6, false);
      mat = new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: kind === 'dcone' ? 0.4 : 0.45, depthWrite: false });
      line = new THREE.Mesh(g, mat);
    }
    world.add(line);
    const np = kind === 'lineage' || kind === 'planned' ? 0 : Math.max(2, Math.min(18, Math.round(dist / 14)));
    let pts = null;
    if (np) {
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(np * 3), 3));
      pts = new THREE.Points(g, new THREE.PointsMaterial({ map: dot, color: col, size: kind === 'dcone' ? 8 : 5, transparent: true, opacity: 0.95, depthWrite: false, blending: THREE.AdditiveBlending }));
      world.add(pts);
    }
    const L = { a, b, kind, label, curve, line, mat, pts, np, base: mat.opacity, off: Math.random(),
      speed: (kind === 'dcone' ? 0.05 : 0.12) * (60 / Math.max(40, dist)) + 0.02 };
    if (label) {
      const mid = curve.getPoint(0.5), ln = { id: 'link:' + a + '>' + b, kind: 'link', pos: mid, lpos: mid, mats: [], base: [], L };
      nodes[ln.id] = ln; addLabel(ln, 'linklbl', label); ln.label.style.setProperty('--c', K.color);
    }
    links.push(L);
  }
  const linkKey = (a, b) => a + '>' + b;
  const linkByKey = Object.fromEntries(links.map((l) => [linkKey(l.a, l.b), l]));

  // ---------------------------------------------------------------- camera
  const ctl = { target: new V3(0, -30, 20), r: 1430, theta: 0, phi: 1.0 };
  const VIEWS = {
    overview: { target: new V3(0, -40, -40), r: 1500, theta: 0, phi: 0.9 },
    // the US and Europe in one frame: every region the lab uses is in it
    regions: { target: ll(-38, 38), r: 760, theta: 0, phi: 0.6 },
  };
  for (const env of ENVS) {
    const ps = PLATFORMS.filter((p) => p.env === env.id), cz = ps.reduce((s, p) => s + p.z, 0) / Math.max(1, ps.length);
    const span = Math.max(...ps.map((p) => Math.max(p.W, p.D))) + (ps.length > 1 ? Math.abs(ps[0].z - ps[ps.length - 1].z) : 0);
    VIEWS[env.id] = { target: new V3(env.x, -10, cz), r: Math.max(320, span * 1.6), theta: 0.3, phi: 0.92 };
  }
  function fitView(id) {
    const v = VIEWS[id], a = camera.aspect;
    if (a >= 1.3) return v;
    if (id === 'regions') return { target: v.target.clone(), r: v.r * 1.25 / Math.max(0.45, a), theta: 0, phi: 0.62 };
    // portrait / narrow: pull back and turn so the row of environments runs into depth
    if (id === 'overview') return { target: new V3(-40, -40, 80), r: 1560 / Math.max(0.5, a) * 0.6, theta: Math.PI / 2, phi: 0.5 };
    return { target: v.target.clone(), r: v.r * 0.75 / Math.max(0.5, a), theta: Math.PI / 2, phi: 0.75 };
  }
  function applyCam() {
    ctl.phi = Math.max(0.12, Math.min(1.52, ctl.phi)); ctl.r = Math.max(50, Math.min(2600, ctl.r));
    camera.position.setFromSpherical(new THREE.Spherical(ctl.r, ctl.phi, ctl.theta)).add(ctl.target); camera.lookAt(ctl.target);
  }
  let fly = null;
  function flyTo(v, ms = 1100) {
    let dth = v.theta - ctl.theta; dth = Math.atan2(Math.sin(dth), Math.cos(dth));
    fly = { t0: performance.now(), ms, from: { target: ctl.target.clone(), r: ctl.r, theta: ctl.theta, phi: ctl.phi }, to: { target: v.target.clone(), r: v.r, theta: ctl.theta + dth, phi: v.phi } };
  }
  function stepFly(now) {
    if (!fly) return;
    const k = Math.min(1, (now - fly.t0) / fly.ms), e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    ctl.target.lerpVectors(fly.from.target, fly.to.target, e);
    ctl.r = fly.from.r + (fly.to.r - fly.from.r) * e; ctl.theta = fly.from.theta + (fly.to.theta - fly.from.theta) * e; ctl.phi = fly.from.phi + (fly.to.phi - fly.from.phi) * e;
    if (k >= 1) fly = null;
  }
  const cvs = renderer.domElement;
  let drag = null, moved = 0; const touches = new Map();
  cvs.addEventListener('contextmenu', (e) => e.preventDefault());
  cvs.addEventListener('pointerdown', (e) => {
    cvs.setPointerCapture(e.pointerId); touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
    drag = { x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey || e.ctrlKey || e.metaKey }; moved = 0; fly = null;
  });
  cvs.addEventListener('pointermove', (e) => {
    hoverAt(e.clientX, e.clientY);
    if (!drag) return;
    if (touches.has(e.pointerId)) touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (touches.size === 2) {
      const [p, q] = [...touches.values()], d = Math.hypot(p.x - q.x, p.y - q.y);
      if (drag.pinch) ctl.r *= drag.pinch / d; drag.pinch = d; moved += 10; applyCam(); return;
    }
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY; moved += Math.abs(dx) + Math.abs(dy);
    if (drag.pan) {
      const k = ctl.r / cvs.clientHeight * 1.1;
      const right = new V3().setFromMatrixColumn(camera.matrix, 0), fwd = new V3().subVectors(ctl.target, camera.position).setY(0).normalize();
      ctl.target.addScaledVector(right, -dx * k).addScaledVector(fwd, dy * k);
    } else { ctl.theta -= dx * 0.005; ctl.phi -= dy * 0.005; }
    applyCam();
  });
  const endPtr = (e) => {
    touches.delete(e.pointerId);
    if (drag && moved < 6 && e.type === 'pointerup') clickAt(e.clientX, e.clientY);
    if (touches.size === 0) drag = null; else if (drag) drag.pinch = null;
  };
  cvs.addEventListener('pointerup', endPtr); cvs.addEventListener('pointercancel', endPtr);
  cvs.addEventListener('wheel', (e) => { e.preventDefault(); fly = null; ctl.r *= Math.exp(e.deltaY * 0.0012); applyCam(); }, { passive: false });
  addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { if (flow) endFlow(); else closePanel(); }
    if (flow && e.key === 'ArrowRight') $('#tour .row .next').click();
    if (flow && e.key === 'ArrowLeft') $('#tour .row .prev').click();
  });

  // ---------------------------------------------------------------- picking
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  const ORDER = { room: 0, site: 0, block: 1, platform: 2, region: 3 };
  function pickAt(x, y) {
    const r = cvs.getBoundingClientRect(); ndc.set(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hits = ray.intersectObjects(pickables, false).filter((hh) => { let o = hh.object; while (o) { if (!o.visible) return false; o = o.parent; } return true; });
    hits.sort((p, q) => (ORDER[nodes[p.object.userData.id].kind] - ORDER[nodes[q.object.userData.id].kind]) || p.distance - q.distance);
    return hits.length ? nodes[hits[0].object.userData.id] : null;
  }
  let hovered = null;
  const tip = $('#tip');
  function hoverAt(x, y) {
    if (drag && moved > 6) return;
    const n = pickAt(x, y);
    if (n !== hovered) {
      if (hovered?.kind === 'room') hovered.mats[0].emissiveIntensity = hovered.status !== 'live' ? 0.35 : 0.55;
      hovered = n; cvs.style.cursor = n ? 'pointer' : 'grab';
      if (n?.kind === 'room') n.mats[0].emissiveIntensity = 1.2;
      tip.textContent = n ? n.name : ''; tip.style.display = n ? 'block' : 'none';
    }
    if (n) { tip.style.left = x + 14 + 'px'; tip.style.top = y + 12 + 'px'; }
  }
  function clickAt(x, y) { const n = pickAt(x, y); if (n) select(n.id, true); else if (!flow) closePanel(); }

  // ---------------------------------------------------------------- info panel
  const STATUS = { live: ['Live', 'Deployed and in use'], onhold: ['On hold', 'Deployed or built, not in use today'], planned: ['Planned', 'Not built yet'] };
  const ROLE_LONG = { salesforce: 'Salesforce', cloud: 'Hosted in a cloud the lab deploys to', vendor: 'Run by the vendor itself', onhold: 'On hold' };
  let selected = null;
  function select(id, flyIt) {
    const n = nodes[id]; if (!n) return;
    if (n.kind === 'link') { return select(n.L.a, flyIt); }
    if (n.kind === 'env') { goView(n.env); return; }
    setMode(n.view || 'estate');
    if (n.view !== 'regions' || !flow) document.querySelectorAll('#views button').forEach((b) => b.classList.toggle('on', n.view === 'regions' && b.dataset.view === 'regions'));
    selected = n; renderPanel(n);
    if (flyIt) {
      const r = n.kind === 'room' ? 140 : n.kind === 'block' || n.kind === 'floor' ? 200 : n.kind === 'site' ? 190 : n.kind === 'hop' ? 300 : n.kind === 'region' ? 330 : 320;
      flyTo({ target: n.pos.clone(), r, theta: ctl.theta, phi: Math.min(ctl.phi, 1.05) });
    }
    applyFocus();
  }
  function crumbs(n) {
    if (n.view === 'regions') return ['Regions', n.region?.code].filter(Boolean).join(' › ');
    const out = [];
    if (n.env) out.push(ENVS.find((e) => e.id === n.env)?.title || n.env);
    if (n.platform && n.kind !== 'platform') out.push(n.platform.name);
    if (n.block && n.kind !== 'block') out.push(n.block.name);
    if (n.floor && n.kind !== 'floor') out.push(n.floor);
    return out.join(' › ');
  }
  const goBtn = (id, color, ...txt) => h('button', { style: { '--c': color }, on: { click: () => select(id, true) } }, ...txt);
  function renderPanel(n) {
    const i = n.info || {}, st = n.kind === 'room' ? n.status : n.kind === 'platform' ? statusOf(n.platform) : null;
    const prod = n.product ? PRODUCTS[n.product] : null;
    const body = $('#panel .body'); body.replaceChildren();
    const add = (...els) => body.append(...els.filter(Boolean));
    add(h('div', { class: 'crumb' }, crumbs(n)), h('h2', null, n.kind === 'floor' ? i.name : n.name));
    add(h('div', { class: 'chips' },
      n.kind === 'platform' && h('span', { class: 'chip role' }, ROLE_LONG[n.platform.role]),
      prod && h('span', { class: 'chip', style: { '--c': prod.color } }, prod.name),
      n.region && h('span', { class: 'chip', style: { '--c': n.region.color } }, n.region.code + ' · ' + n.region.name),
      n.hop && h('span', { class: 'chip', style: { '--c': n.hop.kind === 'back' ? '#7aa7ff' : HOP_COL[n.hop.kind] } }, HOP_TXT[n.hop.kind]),
      st && STATUS[st] && h('span', { class: 'chip st ' + st, title: STATUS[st][1] }, STATUS[st][0])));
    // the viewer copy's ids are scrubbed to ‹…› tokens: show nothing rather than a placeholder
    if (n.kind === 'platform' && regById[n.platform.rg]) {
      const g = regById[n.platform.rg];
      add(h('div', { class: 'kv' }, h('span', null, 'Region'), g.code + ' · ' + g.name));
    }
    if (i.note) add(h('p', null, i.note));
    if (i.d) add(h('p', null, i.d));
    if (i.facts?.length) add(h('ul', null, i.facts.map((f) => h('li', null, f))));
    if (n.kind === 'platform' && n.platform.blocks.length) {
      add(h('div', { class: 'sub' }, 'What runs here'),
        h('div', { class: 'list' }, n.platform.blocks.map((b) => goBtn(b.id, PRODUCTS[b.p].color, b.name))));
    }
    if (n.kind === 'block' || n.kind === 'floor') {
      const fl = (n.block.floors || [{ rooms: n.block.rooms }]).filter((f) => n.kind === 'block' || f.name === n.floor);
      add(h('div', { class: 'sub' }, n.block.floors && n.kind === 'block' ? 'Rooms by data space' : 'Rooms'),
        h('div', { class: 'list' }, fl.flatMap((f) => f.rooms.map((r) => goBtn(r.id, PRODUCTS[n.block.p].color, f.name && n.kind === 'block' ? h('i', null, f.name + ' ') : null, r.name)))));
    }
    if (n.kind === 'platform' && regById[n.platform.rg]) {
      const st = SITES.find((x) => (x.refs || []).some((r) => r === n.id || (n.platform.blocks || []).some((b) => b.id === r)));
      add(h('div', { class: 'list' }, goBtn(st ? st.id : n.platform.rg, regById[n.platform.rg].color, '◎ Show on the Regions map')));
    }
    if (n.kind === 'site' && n.refs.length) add(h('div', { class: 'sub' }, 'In the estate view'), h('div', { class: 'list' }, n.refs.map((id) => nodes[id] && goBtn(id, nodes[id].platform ? colOf(nodes[id].platform) : '#8fa2ff', nodes[id].name)).filter(Boolean)));
    if (n.kind === 'region') add(h('div', { class: 'sub' }, 'Here'), h('div', { class: 'list' }, SITES.filter((x) => x.rg === n.id).map((x) => goBtn(x.id, n.region.color, x.name))));
    if (n.kind === 'hop') add(h('div', { class: 'sub' }, 'From → to'), h('div', { class: 'list' }, [n.hop.a, n.hop.b].map((id, k) => goBtn(id, regById[siteById[id].rg].color, (k ? '→ ' : '← ') + siteById[id].name + ' ', h('i', null, regById[siteById[id].rg].code)))));
    if (n.kind === 'site' || n.kind === 'region') {
      const hs = HOPS.filter((hp) => n.kind === 'site' ? hp.a === n.id || hp.b === n.id : siteById[hp.a]?.rg === n.id || siteById[hp.b]?.rg === n.id);
      if (hs.length) add(h('div', { class: 'sub' }, 'Hops'), h('div', { class: 'list' }, hs.map((hp) => goBtn('hop:' + hp.n, HOP_COL[hp.kind], hp.n + ' · ' + hp.name + ' ', h('i', null, siteById[hp.a].rg === siteById[hp.b].rg ? 'in region' : regById[siteById[hp.a].rg].code + ' → ' + regById[siteById[hp.b].rg].code)))));
    }
    const conns = links.filter((l) => (l.a === n.id || l.b === n.id) && l.vis !== false);
    if (conns.length) {
      add(h('div', { class: 'sub' }, 'Connections'), h('div', { class: 'list' }, conns.map((l) => {
        const other = nodes[l.a === n.id ? l.b : l.a], K = LINKS_KINDS[l.kind];
        return goBtn(other.id, K.color, (l.a === n.id ? '→ ' : '← ') + other.name + ' ', h('i', null, l.label || K.name));
      })));
    }
    const flowsHere = FLOWS.filter((f) => f.steps.some((s) => s.f === n.id || (s.l || []).some(([a, b]) => a === n.id || b === n.id)));
    if (flowsHere.length) add(h('div', { class: 'sub' }, 'Part of'), h('div', { class: 'list' }, flowsHere.map((f) => h('button', { class: 'flowbtn', on: { click: () => startFlow(f.id) } }, '▶ ' + f.name))));
    const d = i.doc || (n.kind !== 'platform' && n.platform?.doc);
    if (d) add(h('a', { class: 'doc', href: d, target: '_blank', rel: 'noopener' }, 'Where everything is deployed ↗'));
    $('#panel').classList.add('open');
  }
  function closePanel() { $('#panel').classList.remove('open'); selected = null; applyFocus(); }
  $('#panel .x').addEventListener('click', closePanel);

  // ---------------------------------------------------------------- focus / flows
  let flow = null, flowStep = 0;
  const tLineage = $('#tLineage'), tPlanned = $('#tPlanned'), tRooms = $('#tRooms');
  function applyFocus() {
    let litNodes = null, litLinks = null;
    if (flow) {
      litNodes = new Set(); litLinks = new Set();
      flow.steps.slice(0, Math.min(flowStep, flow.steps.length - 1) + 1).forEach((s) => { litNodes.add(s.f); (s.l || []).forEach(([a, b]) => { litLinks.add(linkKey(a, b)); litNodes.add(a); litNodes.add(b); }); });
    }
    const showLineage = tLineage.checked || (litLinks && [...litLinks].some((k) => linkByKey[k]?.kind === 'lineage'));
    const showPlanned = tPlanned.checked;
    const litList = litNodes ? [...litNodes].map((id) => nodes[id]).filter(Boolean) : null;
    for (const n of Object.values(nodes)) {
      if (!n.mats.length) continue;
      let k = 1;
      if (litList) {
        const on = litNodes.has(n.id) || litList.some((m) => (n.kind === 'platform' && m.platform === n.platform) || (n.kind === 'block' && m.block === n.block) || (n.kind === 'floor' && m.block === n.block && m.floor === n.floor) || (m.kind === 'block' && n.block === m.block) || (m.kind === 'platform' && n.platform === m.platform && n.kind !== 'room'));
        k = on ? 1 : 0.13;
      }
      if (isGhostPl(n.platform) && !showPlanned) k = 0;
      n.mats.forEach((m, j) => { m.opacity = n.base[j] * k; });
      n.k = k;
      if (n.obj) n.obj.visible = k > 0;
    }
    for (const L of links) {
      let vis = !(L.kind === 'lineage' && !showLineage);
      if ((isGhostPl(nodes[L.a].platform) || isGhostPl(nodes[L.b].platform)) && !showPlanned) vis = false;
      let k = 1;
      if (litLinks) k = litLinks.has(linkKey(L.a, L.b)) ? 2 : 0.07;
      else if (selected) {
        const touch = L.a === selected.id || L.b === selected.id || (selected.kind === 'platform' && (nodes[L.a].platform === selected.platform || nodes[L.b].platform === selected.platform)) ||
          (selected.kind === 'block' && (nodes[L.a].block === selected.block || nodes[L.b].block === selected.block));
        k = touch ? 1.8 : 0.45;
      }
      L.line.visible = vis; L.mat.opacity = Math.min(1, L.base * k);
      if (L.pts) L.pts.visible = vis && k > 0.2;
      L.lit = !!litLinks && litLinks.has(linkKey(L.a, L.b)); L.dim = k < 0.2; L.vis = vis;
    }
  }
  function startFlow(id) {
    setMode('estate');
    flow = FLOWS.find((f) => f.id === id); flowStep = 0;
    $('#panel').classList.remove('open'); selected = null;
    document.querySelectorAll('#flows button').forEach((b) => b.classList.toggle('on', b.dataset.flow === id));
    document.querySelectorAll('#views button').forEach((b) => b.classList.remove('on'));
    showStep();
  }
  // evidence chips: the same five words the console's presentation mode uses
  const CHIP = { verified: 'Verified', unverified: 'Unverified', waiting: 'Waiting for fix', limit: 'Known limit', next: 'Next build' };
  // the close card hands off to the real experiment (or architecture level) in the console
  const embedded = (() => { try { return window.parent !== window && typeof window.parent.openExperiment === 'function'; } catch { return false; } })();
  function handoff(f) {
    const hf = f.handoff || {};
    try {
      if (hf.scenario && embedded && typeof window.parent.consoleDeepLink === 'function') return window.parent.consoleDeepLink({ kind: 'scenario', name: hf.scenario });
      if (hf.scenario && embedded) return window.parent.openExperiment('scenario', hf.scenario);
      if (hf.level && embedded && typeof window.parent.archNav === 'function') return window.parent.archNav(null, hf.level);
    } catch (e) { console.warn('handoff failed', e); }
    // Not inside the console (the full-screen tab): the console is this page's own
    // origin, so deep-link the top window into it — /#open=… or /#arch=…
    if (/^https?:$/.test(location.protocol)) {
      const hash = hf.scenario ? '#open=' + encodeURIComponent('scenario:' + hf.scenario) : '#arch=' + encodeURIComponent(hf.level);
      try { window.top.location.href = '/' + hash; return; } catch (e) { window.location.href = '/' + hash; return; }
    }
    $('#tour p').textContent = 'Open this in the lab console: ' + (hf.scenario ? 'Experiments' : 'Architecture') + ' › ' + (hf.scenario || hf.level) + '.';
  }
  function showStep() {
    const closing = flowStep === flow.steps.length;
    const s = flow.steps[Math.min(flowStep, flow.steps.length - 1)], n = nodes[s.f];
    $('#tour').classList.add('open');
    $('#tour .n').textContent = closing ? `${flow.name} · try it live` : `${flow.name} · ${flowStep + 1} / ${flow.steps.length}`;
    const chip = $('#tour .ev'); chip.className = 'ev ' + (closing ? '' : s.chip || ''); chip.textContent = closing ? '' : CHIP[s.chip] || '';
    $('#tour h3').textContent = closing ? 'Now watch it really happen' : s.t;
    $('#tour p').textContent = closing ? (flow.close || '') : s.x;
    const handoffs = $('#tour .handoffs');
    handoffs.replaceChildren();
    handoffs.classList.toggle('open', closing && !!flow.handoffs?.length);
    if (closing && flow.handoffs?.length) {
      flow.handoffs.forEach((item) => {
        const button = document.createElement('button');
        button.textContent = item.label;
        button.addEventListener('click', () => handoff({ handoff: item }));
        handoffs.append(button);
      });
    }
    $('#tour .go').style.display = closing && !flow.handoffs?.length ? '' : 'none';
    $('#tour .go').textContent = flow.handoff?.scenario ? 'Run the experiment ›' : 'Open the architecture level ›';
    $('#tour .row .prev').disabled = flowStep === 0; $('#tour .row .next').textContent = closing ? 'Done' : 'Next ›';
    if (closing) { applyFocus(); return; }
    const pts = [n.pos, ...(s.l || []).flatMap(([a, b]) => [nodes[a].pos, nodes[b].pos])];
    const box = new THREE.Box3().setFromPoints(pts), c = box.getCenter(new V3()), size = box.getSize(new V3()).length();
    c.y -= size * 0.12;
    flyTo({ target: c, r: Math.max(n.kind === 'room' ? 170 : 290, size * 1.45), theta: ctl.theta, phi: Math.min(1.05, Math.max(0.75, ctl.phi)) }, 1300);
    applyFocus();
  }
  function endFlow() { flow = null; $('#tour').classList.remove('open'); document.querySelectorAll('#flows button').forEach((b) => b.classList.remove('on')); applyFocus(); }
  $('#tour .row .prev').addEventListener('click', () => { if (flowStep > 0) { flowStep--; showStep(); } });
  $('#tour .row .next').addEventListener('click', () => { if (flowStep < flow.steps.length) { flowStep++; showStep(); } else endFlow(); });
  $('#tour .go').addEventListener('click', () => handoff(flow));
  $('#tour .x').addEventListener('click', endFlow);
  $('#tour .info').addEventListener('click', () => select(flow.steps[Math.min(flowStep, flow.steps.length - 1)].f, false));

  // ---------------------------------------------------------------- chrome
  const views = $('#views');
  const mkView = (txt, id) => views.append(h('button', { 'data-view': id, on: { click: () => goView(id) } }, txt));
  mkView('Estate', 'overview'); ENVS.forEach((e) => mkView(e.short || e.title.split(' — ')[0], e.id));
  if (REGIONS.length && WORLD) mkView('Regions', 'regions');
  function goView(id) {
    if (flow) endFlow();
    setMode(id === 'regions' ? 'regions' : 'estate');
    if (selected && (selected.view || 'estate') !== mode) closePanel();
    flyTo(fitView(id)); document.querySelectorAll('#views button').forEach((b) => b.classList.toggle('on', b.dataset.view === id));
  }
  const fl = $('#flows');
  FLOWS.forEach((f) => fl.append(h('button', { 'data-flow': f.id, on: { click: () => (flow?.id === f.id ? endFlow() : startFlow(f.id)) } }, '▶ ' + f.name)));
  tLineage.addEventListener('change', applyFocus); tPlanned.addEventListener('change', applyFocus);
  const sw = (color, cls) => h('i', { class: cls || '', style: { '--c': color } });
  $('#legend').append(
    h('div', { class: 'h' }, 'Systems (blocks)'), ...Object.values(PRODUCTS).map((p) => h('div', null, sw(p.color, 'sq'), p.name)),
    h('div', { class: 'h' }, 'Flows (links)'), ...Object.values(LINKS_KINDS).map((k) => h('div', null, sw(k.color, k.dashed ? 'dash' : 'ln'), k.name)),
    h('div', { class: 'h' }, 'Platforms'),
    h('div', null, sw(ROLE_COL.salesforce, 'sq'), 'Salesforce'), h('div', null, sw(ROLE_COL.cloud, 'sq'), 'A cloud the lab deploys to'),
    h('div', null, sw(ROLE_COL.vendor, 'sq'), 'Run by the vendor'),
    h('div', null, sw('#8894b8', 'dash'), 'On hold platform'), h('div', null, sw('#ffffff', 'dash'), 'Dashed room = on hold or planned'));
  if (REGIONS.length && $('#rkey')) {
    const kk = (c, cls, txt) => h('span', { class: 'k' }, sw(c, cls), txt);
    $('#rkey').append(
      h('div', { class: 'row' }, ...REGIONS.map((g) => kk(g.color, 'dot', g.code + ' · ' + g.name)),
        kk(HOP_COL.out, 'dash', 'Crosses regions'), kk(HOP_COL.back, 'dash', 'Comes back'), kk(HOP_COL.stay, 'dash', 'Stays in region')),
      h('div', { class: 'row hops' }, ...HOPS.map((hp) => h('button', { style: { '--c': HOP_COL[hp.kind] }, on: { click: () => select('hop:' + hp.n, true) } }, h('i', null, String(hp.n)), hp.name))));
  }
  $('#legendBtn').addEventListener('click', () => $('#legend').classList.toggle('open'));

  // ---------------------------------------------------------------- labels
  const tmp = new V3();
  function updateLabels() {
    const w = cvs.clientWidth, hh = cvs.clientHeight, showRooms = tRooms.checked, showPlanned = tPlanned.checked;
    for (const n of Object.values(nodes)) {
      const el = n.label; if (!el) continue;
      tmp.copy(n.lpos).project(camera);
      const d = camera.position.distanceTo(n.lpos);
      let show = tmp.z < 1 && Math.abs(tmp.x) < 1.05 && Math.abs(tmp.y) < 1.05;
      if ((n.view || 'estate') !== mode) show = false;
      if (n.kind === 'hop') el.classList.toggle('on', selected === n || hovered?.id === n.id);
      if (isGhostPl(n.platform) && !showPlanned) show = false;
      if (n.kind === 'site' && n.status === 'planned' && !showPlanned) show = false;
      const lit = n.k === undefined || n.k >= 1;
      if (n.kind === 'room') show = show && showRooms && (d < 300 || (flow && lit && d < 700));
      else if (n.kind === 'floor') show = show && d < 480;
      else if (n.kind === 'block') show = show && (d < 850 || (flow && lit));
      else if (n.kind === 'link') show = show && n.L.vis && !n.L.dim && (d < 650 || n.L.lit);
      else if (n.kind === 'env') show = show && d > 300 && !flow;
      if (!show) { if (el.style.display !== 'none') el.style.display = 'none'; continue; }
      el.style.display = 'block'; el.style.opacity = flow && !lit ? 0.2 : 1;
      el.style.transform = `translate(${((tmp.x + 1) / 2) * w}px, ${((1 - tmp.y) / 2) * hh}px) translate(-50%, -100%)`;
      el.style.zIndex = String(5000 - Math.round(d));
    }
  }

  // ---------------------------------------------------------------- loop
  function resize() { const w = host.clientWidth, hh = host.clientHeight; renderer.setSize(w, hh, false); camera.aspect = w / hh; camera.updateProjectionMatrix(); }
  addEventListener('resize', resize); resize();
  applyCam(); applyFocus();
  // #view=regions (the console's Regions sub-tab) / #tour=<flow id> open straight onto that
  const hp = new URLSearchParams(location.hash.slice(1));
  goView(hp.get('view') === 'regions' && REGIONS.length ? 'regions' : 'overview');
  if (hp.get('tour') && FLOWS.some((f) => f.id === hp.get('tour'))) startFlow(hp.get('tour'));
  const clock = new THREE.Clock();
  function frame(now) {
    const t = clock.getElapsedTime();
    stepFly(now); applyCam();
    for (const L of links) {
      if (!L.pts || !L.pts.visible) continue;
      const arr = L.pts.geometry.attributes.position.array, sp = L.speed * (L.lit ? 1.6 : 1);
      for (let i = 0; i < L.np; i++) { const p = L.curve.getPointAt((t * sp + L.off + i / L.np) % 1); arr[i * 3] = p.x; arr[i * 3 + 1] = p.y; arr[i * 3 + 2] = p.z; }
      L.pts.geometry.attributes.position.needsUpdate = true;
      L.pts.material.opacity = L.dim ? 0.1 : 0.95;
    }
    if (mode === 'regions') for (const o of hopObjs) {
      const arr = o.pts.geometry.attributes.position.array, lit = selected?.hop === o.hp;
      for (let i = 0; i < o.np; i++) { const p = o.curve.getPointAt((t * o.speed * (lit ? 1.8 : 1) + o.off + i / o.np) % 1); arr[i * 3] = p.x; arr[i * 3 + 1] = p.y; arr[i * 3 + 2] = p.z; }
      o.pts.geometry.attributes.position.needsUpdate = true;
      const dim = selected && (selected.kind === 'hop' || selected.kind === 'site') && !(lit || selected.site && (o.hp.a === selected.id || o.hp.b === selected.id));
      o.tube.material.opacity = dim ? 0.08 : lit ? 0.7 : 0.35; o.dl.material.opacity = dim ? 0.15 : 1; o.dl.material.transparent = true; o.pts.material.opacity = dim ? 0.15 : 1;
    }
    for (const n of Object.values(nodes)) if (n.kind === 'room' && n.status !== 'live' && n !== hovered) n.mats[0].emissiveIntensity = 0.25 + 0.25 * (1 + Math.sin(t * 3));
    renderer.render(scene, camera); updateLabels();
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  window.__estate = { flows: FLOWS.map((f) => ({ id: f.id, steps: f.steps.length })), nodes, links, select, setMode, get mode() { return mode; }, startFlow, goView, ctl, applyCam, VIEWS, get flow() { return flow; }, get fly() { return fly; }, next: () => $('#tour .row .next').click() };
}
