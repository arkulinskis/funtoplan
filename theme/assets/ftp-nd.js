/* ftp-nd.js: Fun To Plan's fridge door in 3D (three.js through nd-stage.js). One object, two places:
   the landing page (an example a guest can play with) and Today (the board's real notes).
     FTPDoor.mount(el, json, fns)  json = {people: [{id, name, avatar, color}], notes: [{id, title, kind, who, done, pts}], jar: 0..1, demo}
                                   fns = {give(id, personId), tick(id), open(id)}   -> {update(json), give(id, pid), tick(id), dispose()}
   Pull a note off, stick it on a person, press its tick box: it turns mint and brownies fly into the jar.
   Everything here can also be done with the plain buttons beside it. Reduced motion: things jump instead of fly. */
(function () {
  'use strict';
  var PAPER = { task: '#ffe877', event: '#cfe4ff', want: '#ffd2dc', done: '#bfe6cf' }, INK = '#26252d';
  var MAG = ['#e5484d', '#3a7be0', '#2fa36b', '#f07c2a', '#8a5cd6', '#f2b51d'];

  function noteFace(T, n, tex) {
    var c = tex ? tex.image : document.createElement('canvas'); c.width = c.height = 320;
    var x = c.getContext('2d'), g = x.createLinearGradient(0, 0, 40, 320);
    x.fillStyle = n.done ? PAPER.done : PAPER[n.kind] || PAPER.task; x.fillRect(0, 0, 320, 320);
    g.addColorStop(0, 'rgba(255,255,255,.35)'); g.addColorStop(.5, 'rgba(255,255,255,0)'); g.addColorStop(1, 'rgba(90,60,10,.08)'); x.fillStyle = g; x.fillRect(0, 0, 320, 320);
    x.fillStyle = INK; x.font = '700 60px Caveat, "Segoe Print", cursive'; x.textBaseline = 'top';
    var words = String(n.title || '').split(/\s+/), lines = [], l = '';
    words.forEach(function (w) { if (l && x.measureText(l + ' ' + w).width > 270) { lines.push(l); l = w; } else l = l ? l + ' ' + w : w; }); lines.push(l);
    if (lines.length > 4) { lines = lines.slice(0, 4); lines[3] += '…'; }
    var top = 46; lines.forEach(function (s, i) { x.fillText(s, 26, top + i * 50, 276); });
    if (n.done) { x.strokeStyle = '#cf3b42'; x.lineWidth = 5; x.lineCap = 'round'; lines.forEach(function (s, i) { x.beginPath(); x.moveTo(24, top + 32 + i * 50); x.lineTo(30 + Math.min(270, x.measureText(s).width), top + 29 + i * 50); x.stroke(); }); }
    if (n.kind !== 'event') {   // the tick box
      x.lineWidth = 6; x.strokeStyle = INK; x.fillStyle = 'rgba(255,255,255,.75)'; x.beginPath(); if (x.roundRect) x.roundRect(238, 242, 54, 54, 10); else x.rect(238, 242, 54, 54); x.fill(); x.stroke();
      if (n.done) { x.strokeStyle = '#1f7f55'; x.lineWidth = 11; x.lineCap = 'round'; x.lineJoin = 'round'; x.beginPath(); x.moveTo(249, 268); x.lineTo(263, 283); x.lineTo(296, 236); x.stroke(); }
    }
    x.font = '700 25px Figtree, sans-serif'; x.fillStyle = 'rgba(38,37,45,.78)';
    var sub = n.kind === 'event' ? (n.at || '') : (n.pts ? '+' + n.pts : ''); x.fillText(sub, 26, 262);
    if (!tex) { tex = new T.CanvasTexture(c); tex.colorSpace = T.SRGBColorSpace; tex.anisotropy = 4; } tex.needsUpdate = true; return tex;
  }
  function badge(T, p) {
    var c = document.createElement('canvas'), x; c.width = c.height = 160; x = c.getContext('2d');
    x.fillStyle = '#fffdf7'; x.fillRect(0, 0, 160, 160); x.textAlign = 'center'; x.textBaseline = 'middle'; x.font = '92px "Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji",sans-serif'; x.fillText(p.avatar || '?', 80, 88);
    var t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; return t;
  }
  function tape(T, s, plain) {
    var c = document.createElement('canvas'), x = c.getContext('2d'), f = plain ? '700 46px Caveat, cursive' : '700 34px Figtree, sans-serif'; x.font = f;
    var w = Math.ceil(Math.min(420, x.measureText(s).width) + 36); c.width = w; c.height = 58; x = c.getContext('2d');
    if (!plain) { x.fillStyle = '#2b2a33'; if (x.roundRect) { x.beginPath(); x.roundRect(0, 4, w, 50, 8); x.fill(); } else x.fillRect(0, 4, w, 50); }
    x.font = f; x.fillStyle = plain ? plain : '#f4f1ea'; x.textBaseline = 'middle'; x.fillText(s, 18, 31, w - 36);
    var t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; return { map: t, r: w / 58 };
  }
  function mount(el, json, fns) {
    var data = JSON.parse(json), S = null, handle, calls = fns || {};
    function call(name) { var f = calls[name], a = Array.prototype.slice.call(arguments, 1); if (f) f.apply(null, a); }
    function build(ctx) {
      var T = ctx.THREE, scene = ctx.scene, cam = ctx.camera, R = ctx.renderer, still = !!ctx.still, port = false, mid = false;
      R.outputColorSpace = T.SRGBColorSpace; R.toneMapping = T.NoToneMapping;
      // a small room of soft lamps, only for reflections on enamel, magnets and glass
      var room = new T.Scene(), pm = new T.PMREMGenerator(R); room.background = new T.Color('#8d8a86');
      [[-5, 5, 6, 4, 3, 12], [6, 3, 5, 2, 5, 7], [0, -6, 4, 10, 1, 1.2]].forEach(function (b) { var m = new T.Mesh(new T.BoxGeometry(b[3], b[4], .2), new T.MeshBasicMaterial({ color: new T.Color(1, .97, .92).multiplyScalar(b[5]) })); m.position.set(b[0], b[1], b[2]); m.lookAt(0, 0, 0); room.add(m); });
      var env = pm.fromScene(room, .04).texture; scene.environment = env; pm.dispose(); room.traverse(function (o) { if (o.geometry) { o.geometry.dispose(); o.material.dispose(); } });
      var key = new T.DirectionalLight('#fffaf2', 1.85), fill = new T.DirectionalLight('#dfe9ff', .55), rim = new T.DirectionalLight('#ffd9b0', .5); key.position.set(-4, 6, 8); fill.position.set(6, 1, 6); rim.position.set(3, -5, 3); scene.add(key, fill, rim);
      function dark() { return document.documentElement.classList.contains('ui-dark'); }
      var enamel = new T.MeshPhysicalMaterial({ color: '#f1ede4', roughness: .34, metalness: 0, clearcoat: .5, clearcoatRoughness: .25, envMapIntensity: .55 }),
        chrome = new T.MeshStandardMaterial({ color: '#d9d8d4', roughness: .22, metalness: .95 }), seam = new T.MeshStandardMaterial({ color: '#4a4640', roughness: .9 });
      function rr(w, h, r) { var s = new T.Shape(), a = -w / 2, b = -h / 2; s.moveTo(a + r, b); s.lineTo(a + w - r, b); s.quadraticCurveTo(a + w, b, a + w, b + r); s.lineTo(a + w, b + h - r); s.quadraticCurveTo(a + w, b + h, a + w - r, b + h); s.lineTo(a + r, b + h); s.quadraticCurveTo(a, b + h, a, b + h - r); s.lineTo(a, b + r); s.quadraticCurveTo(a, b, a + r, b); return s; }
      function slab(w, h, r, d, bevel, mat) { var g = new T.ExtrudeGeometry(rr(w - bevel * 2, h - bevel * 2, r), { depth: d, bevelEnabled: true, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 5, curveSegments: 10 }); return new T.Mesh(g, mat); }
      var shadowTex = (function () { var c = document.createElement('canvas'); c.width = c.height = 64; var x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 6, 32, 32, 32); g.addColorStop(0, 'rgba(18,11,4,.5)'); g.addColorStop(.55, 'rgba(18,11,4,.24)'); g.addColorStop(1, 'rgba(18,11,4,0)'); x.fillStyle = g; x.fillRect(0, 0, 64, 64); return new T.CanvasTexture(c); })();
      function shadow(w, h) { var m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, toneMapped: false })); m.renderOrder = 1; return m; }
      var door = new T.Group(), hold = new T.Group(); scene.add(door); scene.add(hold);

      /* one note: bent paper, magnet, soft shadow on the door */
      var paperGeo = new T.PlaneGeometry(1, 1, 12, 12), pos = paperGeo.attributes.position;
      for (var i = 0; i < pos.count; i++) { var px = pos.getX(i), py = pos.getY(i), dn = Math.max(0, .5 - py); pos.setZ(i, .015 + dn * dn * .13 + Math.pow(Math.max(0, px + .5 - py - .55), 2) * .16); }
      paperGeo.computeVertexNormals();
      var domeGeo = new T.SphereGeometry(.085, 20, 12), domes = MAG.map(function (c) { return new T.MeshPhysicalMaterial({ color: c, roughness: .25, clearcoat: 1, clearcoatRoughness: .15 }); });
      var notes = {}, people = {}, loose, order = [], jar = new T.Group(), brown = [], flying = [], target = 0, size = 1.3, fallen = [];
      function makeNote(n, i) {
        var g = new T.Group(), tex = noteFace(T, n), paper = new T.Mesh(paperGeo, new T.MeshStandardMaterial({ map: tex, roughness: .92, side: T.DoubleSide, envMapIntensity: .42 })), m = new T.Mesh(domeGeo, domes[i % 6]), sh = shadow(1.24, 1.24);
        m.scale.set(1, 1, .62); m.position.set(0, .43, .06); sh.position.set(.03, -.06, .004); g.add(sh, paper, m); g.userData = { id: n.id, n: n, paper: paper, sh: sh, mag: m, tilt: ((i * 37) % 7 - 3) * .016, p: new T.Vector3(), z: 0, vz: 0, rx: 0, rz: 0 };
        paper.userData.note = g; hold.add(g); return g;
      }
      function makePerson(p) {
        var g = new T.Group(), rimM = new T.MeshPhysicalMaterial({ color: p.color || '#9aa8b6', roughness: .3, clearcoat: 1, clearcoatRoughness: .2 }), pts = [[0, 0], [.36, 0], [.4, .03], [.4, .1], [.36, .14], [.315, .14], [.3, .12], [0, .12]].map(function (a) { return new T.Vector2(a[0], a[1]); }),
          body = new T.Mesh(new T.LatheGeometry(pts, 40), rimM), face = new T.Mesh(new T.CircleGeometry(.305, 36), new T.MeshStandardMaterial({ map: badge(T, p), roughness: .5 })), sh = shadow(1.05, 1.05);
        body.rotation.x = Math.PI / 2; face.position.z = .125; sh.position.set(.03, -.05, .004); g.add(sh, body, face);
        if (p.name) { var t = tape(T, p.name), lab = new T.Mesh(new T.PlaneGeometry(.2 * t.r, .2), new T.MeshBasicMaterial({ map: t.map, transparent: true, toneMapped: false })); lab.position.set(0, -.5, .02); g.add(lab); g.userData.lab = lab; }
        g.userData.p = p; hold.add(g); return g;
      }
      /* the jar on its little shelf */
      var glass = new T.MeshPhysicalMaterial({ color: '#ffffff', roughness: .06, metalness: 0, transparent: true, opacity: .2, clearcoat: 1, side: T.DoubleSide, depthWrite: false, envMapIntensity: 1.6 }), lid = new T.MeshPhysicalMaterial({ color: '#e5484d', roughness: .35, clearcoat: .8 }), wood = new T.MeshStandardMaterial({ color: '#b98559', roughness: .7 }), choc = new T.MeshStandardMaterial({ color: '#5b3a26', roughness: .75 });
      (function () {
        var prof = [[0, 0], [.5, 0], [.58, .05], [.6, .14], [.6, 1.02], [.55, 1.14], [.47, 1.2], [.47, 1.3]].map(function (a) { return new T.Vector2(a[0], a[1]); }), g = new T.Mesh(new T.LatheGeometry(prof, 40), glass); g.position.set(0, .1, .72); g.renderOrder = 3;
        var l = new T.Mesh(new T.CylinderGeometry(.53, .53, .14, 36), lid); l.position.set(0, 1.44, .72); var sh = slab(1.7, 1.45, .12, .05, .03, wood); sh.rotation.x = -Math.PI / 2; sh.position.set(0, 0, .72); var bk = shadow(1.55, 1.5); bk.material.opacity = .4; bk.position.set(.06, .55, .006);
        var t = tape(T, 'brownies'), lab = new T.Mesh(new T.PlaneGeometry(.19 * t.r, .19), new T.MeshBasicMaterial({ map: t.map, transparent: true, toneMapped: false })); lab.position.set(0, .66, 1.34); jar.add(bk, sh, l, lab, g); jar.userData.lid = l; hold.add(jar);
      })();
      var cube = slab(.27, .27, .05, .1, .03, choc).geometry; cube.center();
      var SPOTS = []; (function () { for (var k = 0; k < 24; k++) { var ly = Math.floor(k / 5), a = k * 1.2566 + ly * .6, r = k % 5 === 4 ? 0 : .33; SPOTS.push([Math.cos(a) * r, .22 + ly * .19, .72 + Math.sin(a) * r, a]); } })();
      function addBrownie(from) {
        var k = brown.length; if (k >= SPOTS.length) return; var m = new T.Mesh(cube, choc), s = SPOTS[k]; m.rotation.set(Math.PI / 2 + ((k * 7) % 5 - 2) * .12, 0, s[3]); jar.add(m); brown.push(m); m.userData.to = new T.Vector3(s[0], s[1], s[2]);
        if (from && !still) { m.userData.from = jar.worldToLocal(from.clone()); m.userData.t = -k % 5 * .12; m.position.copy(m.userData.from); flying.push(m); } else m.position.copy(m.userData.to);
      }
      function fillJar(v, from) { target = Math.max(0, Math.min(SPOTS.length, Math.round(v * SPOTS.length))); while (brown.length < target) addBrownie(from); while (brown.length > target) jar.remove(brown.pop()); }

      function tint() { var d = dark(); enamel.color.set(d ? '#3a4150' : '#f1efea'); key.intensity = d ? 1.75 : 1.9; seam.color.set(d ? '#14161a' : '#4a4640'); }
      var doorMesh = null, W = 9, H = 5;
      function frame0(w, h) {
        port = w / h < .95; mid = !port && w / h < 1.4; W = port ? 5 : mid ? 6.9 : Math.max(7.6, Math.min(11.5, 5.4 * w / h)); H = port ? Math.min(9.4, Math.max(6.2, 5.0 * h / w)) : mid ? Math.max(5.2, 6.9 * h / w) : 5.4;
        door.traverse(function (o) { if (o.geometry) o.geometry.dispose(); }); door.clear();
        var top = port ? .55 : .5, body = slab(W, H - top - .07, .28, .5, .1, enamel), freezer = slab(W, 2.4, .28, .5, .1, enamel), gap = new T.Mesh(new T.PlaneGeometry(W * .97, .7), seam);
        body.position.set(0, -(top + .07) / 2, -.6); freezer.position.set(0, H / 2 - top + 1.2, -.6); gap.position.set(0, H / 2 - top - .03, -.3); door.add(gap, body, freezer);
        var hx = W / 2 - .3, hh = port ? 1.7 : 2.3, bar = new T.Mesh(new T.CapsuleGeometry(.085, hh, 8, 20), chrome); bar.position.set(hx, port ? H / 2 - top - 1.35 : .55, .34); door.add(bar);
        [-1, 1].forEach(function (s) { var p = new T.Mesh(new T.CylinderGeometry(.06, .08, .34, 18), chrome); p.rotation.x = Math.PI / 2; p.position.set(hx, bar.position.y + s * hh * .42, .17); door.add(p); }); var hs = shadow(.5, hh + .7); hs.position.set(hx + .08, bar.position.y - .05, .004); door.add(hs);
        doorMesh = body; tint();
        var fov = cam.fov * Math.PI / 180, need = Math.max(H / 2 / Math.tan(fov / 2), W / 2 / Math.tan(fov / 2) / (w / h)); base = need * (port ? 1.02 : 1.0) + .35; cam.position.set(0, 0, base); layout(true);
      }
      var base = 9;
      /* who has what: a person's magnet with their notes beside it. Wide: columns. Phone: rows. */
      function layout(jump) {
        var ps = [{ id: '', name: 'Anyone', avatar: '✋', color: '#9aa8b6' }].concat(data.people.slice(0, 6)), by = {}, n = ps.length; ps.forEach(function (p) { by[p.id] = []; });
        order.forEach(function (id) { var g = notes[id]; if (g && !g.userData.gone) (by[g.userData.n.who || ''] || by['']).push(g); });
        var top = H / 2 - (port ? .55 : .5);
        ps.forEach(function (p, c) {
          var g = people[p.id], list = by[p.id], u = g.userData, vis = port || mid ? 2 : 3;
          if (port) {
            var rh = (H - .75 - 1.75) / n; size = Math.min(1.32, rh * .94); u.x = -W / 2 + .62; u.y = top - .1 - rh * (c + .5) + .12; g.scale.setScalar(Math.min(1, rh * .72)); u.zone = [-W / 2, W / 2 - .7, u.y - rh / 2, u.y + rh / 2];
            list.forEach(function (q, k) { place(q, -W / 2 + 1.25 + size * .55 + Math.min(k, vis - 1) * (size + .16) + (k >= vis ? .07 * (k - vis + 1) : 0), u.y - .02 - (k >= vis ? .05 : 0), k, jump); });
          } else {
            var room = W - (mid ? .85 : 3.3), cw = room / n; size = Math.min(1.36, cw * .86, (H - 2.1) / 2.35); u.x = -W / 2 + .25 + cw * (c + .5); u.y = top - .62; g.scale.setScalar(.92); u.zone = [u.x - cw / 2, u.x + cw / 2, -H / 2, top];
            list.forEach(function (q, k) { place(q, u.x + (k % 2 ? .05 : -.04), u.y - .72 - size * .5 - (k < vis - 1 ? k * (size * .93) : (vis - 1) * size * .93 * (list.length > 2 ? .92 : 1) - (k - vis + 1) * .06), k, jump); });
          }
          g.position.set(u.x, u.y, .01);
        });
        if (port) { jar.position.set(.55, -H / 2 + .38, 0); jar.scale.setScalar(.88); } else { jar.position.set(W / 2 - (mid ? 1.5 : 1.85), -H / 2 + (mid ? .42 : .72), 0); jar.scale.setScalar(mid ? .92 : 1.18); }
      }
      function place(g, x, y, k, jump) { var u = g.userData; u.p.set(x, y, .012 + k * .035); g.scale.setScalar(size); u.k = k; if (jump || still) { g.position.copy(u.p); g.rotation.set(0, 0, u.tilt); u.z = 0; } }
      function update(first) {
        var keep = {}; order = [];
        data.notes.slice(0, 14).forEach(function (n, i) {
          keep[n.id] = 1; order.push(n.id); var g = notes[n.id];
          if (!g) { g = notes[n.id] = makeNote(n, i); if (!first && !still) { g.position.set(0, H, 1); } }
          else if (JSON.stringify(g.userData.n) !== JSON.stringify(n)) { noteFace(T, n, g.userData.paper.material.map); }
          g.userData.n = n;
        });
        Object.keys(notes).forEach(function (id) { if (!keep[id]) drop(notes[id]); });
        var want = {}; [{ id: '', name: data.anyone || 'Anyone', avatar: '✋', color: '#9aa8b6' }].concat(data.people.slice(0, 6)).forEach(function (p) { want[p.id] = 1; var old = people[p.id]; if (old && JSON.stringify(old.userData.p) !== JSON.stringify(p)) { hold.remove(old); old = null; } if (!old) people[p.id] = makePerson(p); });
        Object.keys(people).forEach(function (id) { if (!want[id]) { hold.remove(people[id]); delete people[id]; } });
        layout(first);
      }
      function drop(g) { delete notes[g.userData.id]; if (still) { hold.remove(g); return; } g.userData.gone = true; g.userData.vy = 1.2; fallen.push(g); }

      /* hands */
      var ray = new T.Raycaster(), v2 = new T.Vector2(), plane = new T.Plane(new T.Vector3(0, 0, 1), -.7), hitP = new T.Vector3(), drag = null, hover = null;
      function aim(e) { var b = R.domElement.getBoundingClientRect(); v2.set((e.clientX - b.left) / b.width * 2 - 1, -(e.clientY - b.top) / b.height * 2 + 1); ray.setFromCamera(v2, cam); }
      function hitNote(e) { aim(e); var l = Object.keys(notes).map(function (k) { return notes[k].userData.paper; }), h = ray.intersectObjects(l, false)[0]; return h ? { g: h.object.userData.note, uv: h.uv } : null; }
      function zoneAt(x, y) { var best = null; Object.keys(people).forEach(function (id) { var z = people[id].userData.zone; if (z && x >= z[0] && x <= z[1] && y >= z[2] && y <= z[3]) best = id; }); return best; }
      function down(e) { if (e.button || e.target.closest('a,button,input,select')) return; var h = hitNote(e); if (!h) return; drag = { g: h.g, uv: h.uv, x: e.clientX, y: e.clientY, moved: false, id: e.pointerId }; try { el.setPointerCapture(e.pointerId); } catch (x) {} if (e.pointerType !== 'mouse') return; e.preventDefault(); }
      function move(e) {
        if (!drag) { if (e.pointerType === 'mouse') { var h = hitNote(e); hover = h && h.g; el.style.cursor = h ? 'grab' : ''; mx = v2.x; my = v2.y; } return; }
        if (!drag.moved && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 7) return; drag.moved = true; el.style.cursor = 'grabbing'; aim(e);
        if (ray.ray.intersectPlane(plane, hitP)) { drag.px = hitP.x; drag.py = hitP.y; if (still) { drag.g.position.set(hitP.x, hitP.y - size * .35, .6); redraw(); } }
      }
      function up(e) {
        if (!drag) return; var d = drag; drag = null; el.style.cursor = ''; var u = d.g.userData;
        if (d.moved) { var z = zoneAt(d.px, d.py); if (z !== null && z !== (u.n.who || '') && u.n.kind === 'task' && !u.n.done) give(u.id, z, true); layout(false); redraw(); return; }
        if (e.type === 'pointercancel') return;
        if ((data.demo || (d.uv && d.uv.x > .66 && d.uv.y < .34)) && u.n.kind !== 'event') tick(u.id, true); else call('open', u.id);
      }
      function touch(e) { var t = e.touches[0]; if (t && e.touches.length === 1 && hitNote(t)) e.preventDefault(); }   // pulling a note must not scroll the page; everywhere else scrolling works
      el.addEventListener('pointerdown', down); el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up); el.addEventListener('touchstart', touch, { passive: false });
      function redraw() { if (still && handle) handle.redraw(); }
      function find(id) { return data.notes.filter(function (n) { return n.id === id; })[0]; }
      function give(id, pid, byHand) { var n = find(id); if (!n || n.done) return; n.who = pid; if (notes[id]) notes[id].userData.n = n; layout(false); if (!byHand && notes[id]) notes[id].userData.vz = 5; redraw(); call('give', id, pid); }
      function tick(id) {
        var n = find(id), g = notes[id]; if (!n || n.done) return;
        if (data.demo && !n.who) { if (g) g.userData.vz = 3; call('hint', id); return; }
        if (!data.demo) { call('tick', id); return; }
        n.done = true; if (g) { noteFace(T, n, g.userData.paper.material.map); g.userData.vz = 4; }
        cheer(id, n.pts); call('tick', id); redraw();
      }
      function cheer(id, pts) { var g = notes[id], from = new T.Vector3(); if (g) g.getWorldPosition(from); from.z += .3; data.jar = Math.min(1, (data.jar || 0) + Math.max(1, Math.min(6, Math.round((pts || 5) / 5))) / SPOTS.length); fillJar(data.jar, from); jar.userData.open = 1.4; redraw(); }
      var mo = new MutationObserver(function () { tint(); redraw(); }); mo.observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'data-theme'] });
      if (document.fonts && document.fonts.load) Promise.all([document.fonts.load('700 52px Caveat'), document.fonts.load('700 34px Figtree')]).then(function () { Object.keys(notes).forEach(function (k) { noteFace(T, notes[k].userData.n, notes[k].userData.paper.material.map); }); redraw(); }).catch(function () {});

      var mx = 0, my = 0, cx = 0, cy = 0, hintT = 0;
      update(true); fillJar(data.jar || 0); S = { update: function () { update(false); fillJar(data.jar || 0); redraw(); }, give: give, tick: tick, cheer: cheer };
      function spring(a, b, k) { return a + (b - a) * k; }
      return {
        resize: frame0,
        frame: function (t, dt) {
          var k = 1 - Math.pow(.0009, dt); cx = spring(cx, mx * .38, 1 - Math.pow(.1, dt)); cy = spring(cy, my * .2, 1 - Math.pow(.1, dt)); cam.position.x = cx; cam.position.y = cy; cam.position.z = base; cam.lookAt(0, 0, 0);
          Object.keys(notes).forEach(function (id, i) {
            var g = notes[id], u = g.userData, dr = drag && drag.moved && drag.g === g, ox = g.position.x;
            if (dr) { g.position.x = spring(g.position.x, drag.px, 1 - Math.pow(.00001, dt)); g.position.y = spring(g.position.y, drag.py - size * .35, 1 - Math.pow(.00001, dt)); u.z = spring(u.z, .75, k); }
            else { g.position.x = spring(g.position.x, u.p.x, k); g.position.y = spring(g.position.y, u.p.y, k); u.vz += ((hover === g ? .1 : 0) - u.z) * 90 * dt - u.vz * 9 * dt; u.z = Math.max(0, u.z + u.vz * dt); }
            g.position.z = u.p.z + u.z; var vx = (g.position.x - ox) / Math.max(dt, .008);
            u.rz = spring(u.rz, u.tilt - Math.max(-.35, Math.min(.35, vx * .035)), k); u.rx = spring(u.rx, dr ? -.22 : (hover === g ? -.1 : Math.sin(t * .9 + i * 1.7) * .012), k); g.rotation.set(u.rx, 0, u.rz);
            u.sh.position.set(.03 + u.z * .1, -.06 - u.z * .22, .004 - u.z / Math.max(.4, size) * .98); u.sh.material.opacity = 1 / (1 + u.z * 1.7); u.mag.visible = !dr;
          });
          for (var f = fallen.length - 1; f >= 0; f--) { var q = fallen[f]; q.userData.vy -= 9 * dt; q.position.y += q.userData.vy * dt; q.position.z += .5 * dt; q.rotation.z += 1.1 * dt; q.rotation.x += 1.4 * dt; q.userData.sh.visible = false; if (q.position.y < -H) { hold.remove(q); q.userData.paper.material.map.dispose(); q.userData.paper.material.dispose(); fallen.splice(f, 1); } }
          for (f = flying.length - 1; f >= 0; f--) { var m = flying[f], d = m.userData; d.t += dt * 1.15; var s = Math.max(0, Math.min(1, d.t)), e = s * s * (3 - 2 * s); m.position.lerpVectors(d.from, d.to, e); m.position.y += Math.sin(s * Math.PI) * 1.5 + (s > .8 ? 0 : 0); m.rotation.z += dt * 6 * (1 - s); if (s >= 1) { m.position.copy(d.to); flying.splice(f, 1); } }
          var o = jar.userData.open || 0, ld = jar.userData.lid; jar.userData.open = Math.max(0, o - dt); ld.position.y = spring(ld.position.y, o > .2 ? 2.0 : 1.44, k); ld.rotation.z = spring(ld.rotation.z, o > .2 ? -.5 : 0, k); ld.position.x = spring(ld.position.x, o > .2 ? .35 : 0, k);
        },
        dispose: function () { mo.disconnect(); env.dispose(); shadowTex.dispose(); domes.concat([enamel, chrome, seam, glass, lid, wood, choc]).forEach(function (m) { m.dispose(); }); el.removeEventListener('pointerdown', down); el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); el.removeEventListener('touchstart', touch); S = null; }
      };
    }
    handle = window.ND ? window.ND.stage(el, { fov: 30, camera: [0, 0, 10], look: [0, 0, 0], build: build }) : null;
    return {
      update: function (j) { data = JSON.parse(j); if (S) S.update(); },
      give: function (id, pid) { if (S) S.give(id, pid); else { var n = data.notes.filter(function (x) { return x.id === id; })[0]; if (n && !n.done) { n.who = pid; call('give', id, pid); } } },
      tick: function (id) { if (S) S.tick(id); else { var n = data.notes.filter(function (x) { return x.id === id; })[0]; if (n && !n.done && n.who) { n.done = true; call('tick', id); } else if (n) call('hint', id); } },
      cheer: function (id, pts) { if (S) S.cheer(id, pts); },
      dispose: function () { if (handle) handle.dispose(); }
    };
  }
  window.FTPDoor = { mount: mount };
})();
