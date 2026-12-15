/* The landing page's 3D layer view (front.py chip_band). Data: docs/media/chip3d/ (tools/chip3d_prep.py, from the
   signed-off GDS). three.js is vendored (vendor/three-chip.min.js) and loaded only when the view is near the screen.
   The still in the HTML stays when motion is reduced, Save-Data is on, WebGL2 is missing, or the first frames are slow.
   Two looks share every asset: data-look="normal" (smooth, lit metal) and "pixel" (low-resolution buffer about 420 px across, site palette, dither,
   nearest-neighbour upscale). Normal is the default. The Look buttons switch live; ?chip=pixel or ?chip=normal picks one
   on load. Reset view puts back the angle, zoom, lift and selection.
   Draws only when something changes. */
(function () {
  "use strict";
  var fig = document.getElementById("chip3d");
  if (!fig) return;
  var q = new URLSearchParams(location.search).get("chip");
  var look = q === "pixel" || q === "normal" ? q : fig.getAttribute("data-look") || "normal";
  fig.setAttribute("data-look", look);
  fig.classList.add("js");
  var stage = fig.querySelector(".chip3d-stage"), still = fig.querySelector(".chip3d-still");
  if (look === "pixel" && still.getAttribute("data-pixel")) still.src = still.getAttribute("data-pixel");
  var hint = fig.querySelector(".chip3d-hint"), slider = fig.querySelector(".chip3d-lift input");
  var reset = fig.querySelector(".chip3d-reset"), LIFT0 = slider ? slider.value : null;
  var picks = [].slice.call(fig.querySelectorAll("[data-pick]"));
  var SHEETS = {active: ["NWell", "Activ"], poly: ["GatPoly"], contacts: ["Cont", "Via1", "Via2", "Via3"],
                m1: ["Metal1"], m2: ["Metal2"], m3: ["Metal3"], m4: ["Metal4"]};
  var REGIONS = {engines: 1, memories: 1, pins: 1};
  var picked = null, view = null, data = null, built = 0;
  var looks = [].slice.call(fig.querySelectorAll("[data-look-pick]"));
  function showLook() {
    fig.setAttribute("data-look", look);
    looks.forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-look-pick") === look)); });
  }
  showLook();
  looks.forEach(function (b) {
    b.addEventListener("click", function () {
      var l = b.getAttribute("data-look-pick");
      if (l === look) return;
      look = l;
      showLook();
      if (data && view) {            // rebuild the scene in the other look from the images already loaded
        view.dispose(); view = null;
        var c = stage.querySelector("canvas");
        if (c) c.remove();
        view = data.build();
        if (view) view.highlight(picked);
      }
    });
  });

  function choose(p) {
    picked = picked === p ? null : p;
    picks.forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-pick") === picked)); });
    [].forEach.call(fig.querySelectorAll(".chip3d-card"), function (c) { c.hidden = c.getAttribute("data-card") !== picked; });
    if (hint) hint.hidden = !!picked;
    if (view) view.highlight(picked);
  }
  picks.forEach(function (b) { b.addEventListener("click", function () { choose(b.getAttribute("data-pick")); }); });
  if (reset) reset.addEventListener("click", function () {
    if (slider) slider.value = LIFT0;
    if (picked) choose(picked);       // choosing the picked one again clears it
    if (view) view.reset();
  });

  function allowed() {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
    var c = navigator.connection;
    if (c && (c.saveData || /(^|-)2g$/.test(c.effectiveType || ""))) return false;
    try { if (!document.createElement("canvas").getContext("webgl2")) return false; } catch (e) { return false; }
    return true;
  }
  if (!allowed()) { fig.setAttribute("data-state", "still"); return; }

  function start() {
    fig.setAttribute("data-state", "loading");
    performance.mark("chip3d-start");
    var src = fig.getAttribute("data-src");
    var three = new Promise(function (ok, no) {
      if (window.THREE) return ok();
      var s = document.createElement("script");
      s.src = fig.getAttribute("data-three"); s.onload = ok; s.onerror = no;
      document.head.appendChild(s);
    });
    var json = function (n) { return fetch(src + n).then(function (r) { if (!r.ok) throw r.status; return r.json(); }); };
    Promise.all([three, json("chip3d.json"), json("regions.json")]).then(function (r) {
      var meta = r[1], regions = r[2];
      return Promise.all(meta.layers.map(function (L) { return image(src + L.files[String(meta.sheet.widths[0])]); }))
        .then(function (imgs) {
          data = {build: function () { return build(meta, regions, imgs, src); }};
          view = data.build();
          if (view) view.highlight(picked);
        });
    }).catch(function () { giveUp(); });
  }

  function image(url) {
    return new Promise(function (ok, no) {
      var im = new Image();
      im.decoding = "async"; im.onload = function () { ok(im); }; im.onerror = no; im.src = url;
    });
  }

  function giveUp() {
    fig.setAttribute("data-state", "still");
    fig.classList.remove("live");
    var c = stage.querySelector("canvas");
    if (c) c.remove();
    if (view) { view.dispose(); view = null; }
  }

  // ------------------------------------------------------------------------------------------------ the scene
  function build(meta, regions, imgs, src) {
    var T = window.THREE;
    var MM = 0.001, W = meta.die_um[0] * MM, H = meta.die_um[1] * MM;
    var CLOSED = meta.height.closed_scale, GAP = meta.height.lifted_gap_um * MM * 2.4;   // lifted further apart than the manifest's gap, so each sheet shows
    var pixel = look === "pixel";
    var canvas = document.createElement("canvas");
    canvas.className = "chip3d-canvas";
    canvas.tabIndex = 0;
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", fig.getAttribute("data-canvas-label"));
    stage.appendChild(canvas);
    var renderer;
    try {
      renderer = new T.WebGLRenderer({canvas: canvas, antialias: !pixel, alpha: false, powerPreference: "high-performance"});
    } catch (e) { giveUp(); return null; }
    renderer.outputColorSpace = T.LinearSRGBColorSpace;   // every colour here is a site hex value, passed through unconverted
    var BG = hex(getComputedStyle(fig).getPropertyValue("--bg") || "#100D12");
    renderer.setClearColor(new T.Color().setRGB(BG[0], BG[1], BG[2], T.NoColorSpace), 1);
    var ratio = pixel ? 1 : Math.min(window.devicePixelRatio || 1, 2);
    var aniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    var scene = new T.Scene(), camera = new T.PerspectiveCamera(26, 1.6, 0.01, 20);

    function hex(h) { h = h.trim().replace("#", ""); return [0, 2, 4].map(function (i) { return parseInt(h.substr(i, 2), 16) / 255; }); }
    function flat(colour, opacity) {
      return new T.ShaderMaterial({
        uniforms: {color: {value: new T.Vector3().fromArray(hex(colour))}, opacity: {value: opacity}},
        vertexShader: "void main(){gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}",
        fragmentShader: "uniform vec3 color;uniform float opacity;void main(){gl_FragColor=vec4(color,opacity);}",
        transparent: opacity < 1, depthWrite: opacity >= 1
      });
    }

    // The base: drawn, not data.
    var slab = new T.Mesh(new T.BoxGeometry(W * 1.02, 0.024, H * 1.04), new T.ShaderMaterial({
      uniforms: {color: {value: new T.Vector3().fromArray(hex("#1C1920"))}},
      vertexShader: "varying float l;void main(){l=0.55+0.45*max(normal.y,0.0)+0.15*max(normal.z,0.0);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}",
      fragmentShader: "uniform vec3 color;varying float l;void main(){gl_FragColor=vec4(color*l,1.0);}"
    }));
    slab.position.y = -0.0125;
    scene.add(slab);
    var slabEdge = new T.LineSegments(new T.EdgesGeometry(slab.geometry), flat("#4A4452", 1));
    slab.add(slabEdge);

    // One sheet per layer: the layer's colour, its coverage as alpha. Bottom to top, drawn in that order.
    // Display only (the data are untouched): each sheet's coverage is stretched between its own low and high values
    // (about the 10th and 95th percentile of the covered pixels), so dense and sparse areas differ instead of every
    // sheet being one even tint. Metal sheets are lit as brushed metal: the coverage's slope tilts the normal, a soft
    // key light gives a sheen, and a fixed two-tone sky (dark above the horizon, the site's pink-lavender below) is
    // reflected, fading in at grazing angles. Every sheet also lays down a faint dark film, so the sheets below
    // read as further away. Cost: 5 texture reads per pixel per sheet, no extra pass.
    var COLOURS = {};
    (fig.getAttribute("data-colours") || "").split(/\s+/).forEach(function (kv) { kv = kv.split(":"); if (kv[1]) COLOURS[kv[0]] = kv[1]; });
    var STRETCH = {NWell: [0, 1, 0.3], Activ: [0.18, 0.78, 0.85], GatPoly: [0.15, 0.85, 0.85], Cont: [0, 0.14, 1],
                   Metal1: [0.3, 1, 0.8], Via1: [0, 0.09, 1], Metal2: [0.1, 0.8, 0.85], Via2: [0, 0.07, 1],
                   Metal3: [0.18, 1, 0.85], Via3: [0, 0.1, 1], Metal4: [0.1, 0.9, 0.92]};
    var plane = new T.PlaneGeometry(W, H);
    plane.rotateX(-Math.PI / 2);
    var SHEET_VS = "varying vec2 u;varying vec3 wp;void main(){u=uv;vec4 p=modelMatrix*vec4(position,1.0);wp=p.xyz;gl_Position=projectionMatrix*viewMatrix*p;}";
    var SHEET_FS = "uniform sampler2D map;uniform vec3 color,bg;uniform float opacity,lo,hi,gain,metal,film;uniform vec2 texel;varying vec2 u;varying vec3 wp;" +
      "float cov(vec2 p){return texture2D(map,p).r;}" +
      "void main(){float c=cov(u);float a=clamp(smoothstep(lo,hi,c)*gain,0.0,1.0);" +
      "vec3 col=color;" +
      "if(metal>0.0){float dx=cov(u+vec2(texel.x,0.0))-cov(u-vec2(texel.x,0.0)),dy=cov(u+vec2(0.0,texel.y))-cov(u-vec2(0.0,texel.y));" +
      "vec3 n=normalize(vec3(-dx*2.5,1.0,dy*2.5)),v=normalize(cameraPosition-wp),L=normalize(vec3(-0.45,0.8,0.4));" +
      "vec3 r=reflect(-v,n);float ndl=max(dot(n,L),0.0);" +
      "vec3 sky=mix(vec3(1.0,0.62,0.86),vec3(0.07,0.05,0.10),smoothstep(-0.05,0.55,r.y));" +
      "float f=0.12+0.88*pow(1.0-max(dot(n,v),0.0),3.0);" +
      "float sp=pow(max(dot(r,L),0.0),36.0);" +
      "col=color*(0.6+0.4*ndl)+metal*(sky*color*f*0.45+sp*mix(color,vec3(1.0),0.45)*0.7);}" +
      "float k=a*opacity,al=max(k,film*opacity);if(al<0.003)discard;" +
      "gl_FragColor=vec4(mix(bg,col,k/al),al);}";
    var sheets = meta.layers.map(function (L, i) {
      var tex = texture(imgs[i]), col = COLOURS[L.name] || L.color, st = STRETCH[L.name] || [0, 1, 0.8];
      var isMetal = /^Metal/.test(L.name);
      var m = new T.ShaderMaterial({
        uniforms: {map: {value: tex}, color: {value: new T.Vector3().fromArray(hex(col))}, bg: {value: new T.Vector3().fromArray(BG)},
                   opacity: {value: 1}, lo: {value: st[0]}, hi: {value: st[1]}, gain: {value: st[2]},
                   metal: {value: isMetal ? 1 : 0}, film: {value: L.name === "NWell" || /^Via|Cont/.test(L.name) ? 0 : 0.14},
                   texel: {value: new T.Vector2(1 / imgs[i].width, 1 / imgs[i].height)}},
        vertexShader: SHEET_VS, fragmentShader: SHEET_FS,
        transparent: true, depthWrite: false, side: T.DoubleSide
      });
      var mesh = new T.Mesh(plane, m), frame = null;
      mesh.renderOrder = i + 1;
      scene.add(mesh);
      if (L.name !== "NWell") {                // a thin frame in the layer's colour, so each sheet reads as a sheet
        var post = /^Via|Cont/.test(L.name), fo = post ? 0.3 : pixel ? 1 : 0.7;   // the posts' sheets are mostly empty: quieter frames
        var fm = flat(col, fo);
        fm.transparent = true; fm.depthWrite = false;
        frame = new T.LineSegments(new T.EdgesGeometry(plane), fm);
        frame.renderOrder = i + 1;
        mesh.add(frame);
      }
      return {L: L, mesh: mesh, frame: frame, frameOn: frame ? fo : 0, tex: tex, cpu: cpuMap(imgs[i]), closed: L.z * CLOSED * MM, lifted: i * GAP};
    });
    function texture(img) {
      var t = new T.Texture(img);
      t.anisotropy = aniso;
      t.minFilter = T.LinearMipmapLinearFilter;
      t.needsUpdate = true;
      return t;
    }
    function cpuMap(img) {                    // a small copy of the sheet for picking
      var c = document.createElement("canvas"), w = 256, h = Math.round(256 * img.height / img.width);
      c.width = w; c.height = h;
      var g = c.getContext("2d", {willReadFrequently: true});
      g.drawImage(img, 0, 0, w, h);
      return {w: w, h: h, d: g.getImageData(0, 0, w, h).data};
    }

    // Region outlines, in um from the die's lower left. Engines and memories outline every sheet; pins only Metal4.
    function seg(list) {
      var a = [];
      list.forEach(function (s) {
        a.push(s[0] * MM - W / 2, 0, H / 2 - s[1] * MM, s[2] * MM - W / 2, 0, H / 2 - s[3] * MM);
      });
      var g = new T.BufferGeometry();
      g.setAttribute("position", new T.Float32BufferAttribute(a, 3));
      return g;
    }
    function box(b) { return [[b[0], b[1], b[2], b[1]], [b[2], b[1], b[2], b[3]], [b[2], b[3], b[0], b[3]], [b[0], b[3], b[0], b[1]]]; }
    var engineSegs = [];
    Object.keys(regions.engines).forEach(function (k) { engineSegs = engineSegs.concat(regions.engines[k]); });
    var memSegs = [];
    regions.memories.forEach(function (m) { memSegs = memSegs.concat(box(m.box)); });
    var pinSegs = [], px0 = Infinity, px1 = -Infinity, top = meta.die_um[1];
    regions.pins.forEach(function (p) {
      var x = (p.box[0] + p.box[2]) / 2;
      px0 = Math.min(px0, x); px1 = Math.max(px1, x);
      pinSegs.push([x, top - 14, x, top]);
    });
    pinSegs = pinSegs.concat(box([px0 - 6, top - 20, px1 + 6, top - 0.5]));
    var lineMat = flat("#FFFFFF", 1);
    lineMat.depthTest = false;
    var outlines = {engines: seg(engineSegs), memories: seg(memSegs), pins: seg(pinSegs)};
    var lines = [];
    Object.keys(outlines).forEach(function (k) {
      sheets.forEach(function (s, i) {
        if (k === "pins" && s.L.name !== "Metal4") return;
        if (k !== "pins" && s.L.name === "NWell") return;
        var l = new T.LineSegments(outlines[k], lineMat);
        l.renderOrder = 100;
        l.visible = false;
        l.userData = {region: k, sheet: i};
        scene.add(l);
        lines.push(l);
      });
    });

    // Pixel look: draw into a small buffer, snap to the site palette with an ordered dither, upscale nearest-neighbour.
    var target = null, post = null, postScene = null, postCam = null;
    if (pixel) {
      target = new T.WebGLRenderTarget(4, 4, {minFilter: T.NearestFilter, magFilter: T.NearestFilter, depthBuffer: true});
      var pal = (fig.getAttribute("data-palette") || "").split(/\s+/).filter(Boolean).map(hex);
      var palSrc = pal.map(function (c) { return "vec3(" + c.map(function (v) { return v.toFixed(4); }).join(",") + ")"; });
      post = new T.ShaderMaterial({
        uniforms: {src: {value: target.texture}},
        vertexShader: "varying vec2 u;void main(){u=uv;gl_Position=vec4(position.xy,0.0,1.0);}",
        fragmentShader: "uniform sampler2D src;varying vec2 u;const vec3 P[" + pal.length + "]=vec3[](" + palSrc.join(",") + ");" +
          "float bayer(vec2 p){int x=int(mod(p.x,4.0)),y=int(mod(p.y,4.0));int m[16]=int[](0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5);return float(m[y*4+x])/16.0-0.47;}" +
          "void main(){vec3 s=texture2D(src,u).rgb;vec3 c=s+bayer(gl_FragCoord.xy)*(dot(s-P[0],s-P[0])<0.004?0.0:0.09);vec3 b=P[0];float d=9.0;" +
          "for(int i=0;i<" + pal.length + ";i++){vec3 e=c-P[i];float k=dot(e,e*vec3(0.9,1.2,0.7));if(k<d){d=k;b=P[i];}}gl_FragColor=vec4(b,1.0);}"
      });
      postScene = new T.Scene();
      postCam = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1);
      postScene.add(new T.Mesh(new T.PlaneGeometry(2, 2), post));
    }

    // ------------------------------------------------------------------------------------------ state and camera
    var AZ = -18, EL = 24, az = AZ, el = EL, zoom = 1, lift = slider ? slider.value / 100 : 0.55, size = [0, 0], pixScale = 4;
    var intro = null, pending = false, samples = [], lastT = 0, firstFrame = true, hiLoaded = false;
    function ease(t) { return t * t * (3 - 2 * t); }
    function stackTop(l) { var s = sheets[sheets.length - 1]; return s.closed + (s.lifted - s.closed) * ease(l); }

    function resize() {
      var r = stage.getBoundingClientRect(), w = Math.max(1, Math.round(r.width)), h = Math.max(1, Math.round(r.height));
      if (pixel) {
        // Pixel size follows the canvas: about 420 pixels across whatever its width (owner, 12 Dec: the 4 px pixels hid
        // the layout), never under 2 screen pixels so each one still reads as a pixel, in whole device pixels so the
        // upscale stays crisp.
        var dpr = window.devicePixelRatio || 1, dev = Math.round(w * dpr);
        var k = Math.max(2, Math.round(dev / 420));
        var lw = Math.floor(dev / k), lh = Math.floor(h * dpr / k);
        pixScale = k / dpr;
        renderer.setPixelRatio(1);
        renderer.setSize(lw, lh, false);
        target.setSize(lw, lh);
        canvas.style.width = lw * pixScale + "px"; canvas.style.height = lh * pixScale + "px";
        canvas.style.left = Math.round((w - lw * pixScale) / 2 * dpr) / dpr + "px"; canvas.style.top = Math.round((h - lh * pixScale) / 2 * dpr) / dpr + "px";
      } else {
        renderer.setPixelRatio(ratio);
        renderer.setSize(w, h, false);
      }
      size = [w, h];
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      invalidate();
    }

    function place() {
      var l = intro ? intro.lift : lift, k = ease(l);
      sheets.forEach(function (s) { s.mesh.position.y = s.closed + (s.lifted - s.closed) * k; });
      lines.forEach(function (ln) { ln.position.y = sheets[ln.userData.sheet].mesh.position.y + 0.0004; });
      var top = stackTop(l), R = 0.5 * Math.sqrt(W * W + H * H + top * top);
      var half = Math.PI / 180 * camera.fov / 2, hh = Math.atan(Math.tan(half) * camera.aspect);
      var dist = R / Math.sin(Math.min(half, hh)) * 0.86 / zoom;
      var a = az * Math.PI / 180, e = el * Math.PI / 180, cy = top * 0.4;
      camera.position.set(dist * Math.cos(e) * Math.sin(a), cy + dist * Math.sin(e), dist * Math.cos(e) * Math.cos(a));
      camera.lookAt(0, cy, 0);
    }

    function invalidate() { if (!pending) { pending = true; requestAnimationFrame(frame); } }
    function frame(now) {
      pending = false;
      if (intro) {
        var t = Math.min(1, (now - intro.t0) / intro.ms);
        intro.lift = intro.from * (1 - Math.sin(Math.PI * ease(t)));
        if (t >= 1) intro = null; else invalidate();
        if (lastT) samples.push(now - lastT);
        lastT = now;
        if (samples.length === 60) judge();
      }
      place();
      if (pixel) {
        renderer.setRenderTarget(target); renderer.render(scene, camera);
        renderer.setRenderTarget(null); renderer.render(postScene, postCam);
      } else renderer.render(scene, camera);
      if (firstFrame) {
        firstFrame = false;
        performance.mark("chip3d-first-frame");
        var m = performance.measure("chip3d-load", "chip3d-start", "chip3d-first-frame");
        fig.setAttribute("data-first-frame-ms", Math.round(m.duration));
        fig.setAttribute("data-state", "live");
        fig.classList.add("live");
      }
    }
    // Slow first frames: drop the pixel ratio once, then fall back to the still. The bar is 40 ms, under 25 frames a
    // second: a screen held at 30 Hz (low-power mode, some phones) paces frames at 33 ms however light the scene is,
    // and must not count as slow (12 Dec: at 25 ms such a screen always lost the pixel look to the still).
    function judge() {
      var s = samples.slice().sort(function (a, b) { return a - b; }), med = s[s.length >> 1];
      fig.setAttribute("data-median-frame-ms", med.toFixed(1));
      samples = []; lastT = 0;
      if (med <= 40) return;
      if (!pixel && ratio > 1) { ratio = 1; resize(); return; }
      giveUp();
    }

    function highlight(p) {
      var on = p && SHEETS[p];
      sheets.forEach(function (s) {           // the picked layer stays; the others fade to a ghost, frames included
        var mine = !on || on.indexOf(s.L.name) >= 0;
        s.mesh.material.uniforms.opacity.value = mine ? 1 : 0.08;
        if (s.frame) s.frame.material.uniforms.opacity.value = mine ? (on ? 1 : s.frameOn) : 0.12;
      });
      lines.forEach(function (l) { l.visible = !!(p && REGIONS[p] && l.userData.region === p); });
      invalidate();
    }

    // Hi-resolution sheets for the five densest layers: desktop only, on the first zoom.
    function sharpen() {
      if (hiLoaded || !matchMedia("(pointer: fine)").matches || innerWidth < 900) return;
      hiLoaded = true;
      sheets.forEach(function (s) {
        var f = s.L.files[String(meta.sheet.widths[1])];
        if (!f) return;
        image(src + f).then(function (im) {
          var old = s.tex; s.tex = texture(im);
          s.mesh.material.uniforms.map.value = s.tex; old.dispose(); invalidate();
        });
      });
    }

    // ------------------------------------------------------------------------------------------ input
    var drag = null;
    canvas.addEventListener("pointerdown", function (e) {
      drag = {x: e.clientX, y: e.clientY, az: az, el: el, moved: false, id: e.pointerId};
      canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener("pointermove", function (e) {
      if (!drag) return;
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
      if (!drag.moved) return;
      intro = null;
      az = drag.az - dx * 0.35;
      if (e.pointerType !== "touch") el = Math.max(16, Math.min(82, drag.el + dy * 0.3));
      invalidate();
    });
    function end(e) {
      if (drag && !drag.moved && e.type === "pointerup") pick(e);
      drag = null;
    }
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
    canvas.addEventListener("wheel", function (e) {          // pinch on a trackpad arrives as ctrl + wheel; a plain wheel scrolls the page
      if (!e.ctrlKey) return;
      e.preventDefault();
      setZoom(zoom * Math.exp(-e.deltaY * 0.01));
    }, {passive: false});
    canvas.addEventListener("keydown", function (e) {
      var k = e.key, used = true;
      if (k === "ArrowLeft") az -= 6; else if (k === "ArrowRight") az += 6;
      else if (k === "ArrowUp") el = Math.min(82, el + 5); else if (k === "ArrowDown") el = Math.max(16, el - 5);
      else if (k === "+" || k === "=") setZoom(zoom * 1.2); else if (k === "-" || k === "_") setZoom(zoom / 1.2);
      else if (k === "0") { az = AZ; el = EL; zoom = 1; } else used = false;
      if (used) { e.preventDefault(); intro = null; invalidate(); }
    });
    function setZoom(z) { zoom = Math.max(1, Math.min(3, z)); if (zoom > 1.25) sharpen(); invalidate(); }
    if (slider) slider.addEventListener("input", function () { intro = null; lift = slider.value / 100; invalidate(); });

    var ray = new T.Raycaster(), ndc = new T.Vector2();
    function pick(e) {
      var r = canvas.getBoundingClientRect();
      ndc.set((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1);
      ray.setFromCamera(ndc, camera);
      var o = ray.ray.origin, d = ray.ray.direction;
      for (var i = sheets.length - 1; i >= 0; i--) {
        var s = sheets[i];
        if (s.L.name === "NWell" || s.mesh.material.uniforms.opacity.value < 0.5) continue;
        var t = (s.mesh.position.y - o.y) / d.y;
        if (!(t > 0)) continue;
        var x = (o.x + d.x * t + W / 2) / W, z = (o.z + d.z * t + H / 2) / H;
        if (x < 0 || x > 1 || z < 0 || z > 1) continue;
        var c = s.cpu, v = c.d[(Math.min(c.h - 1, Math.floor(z * c.h)) * c.w + Math.min(c.w - 1, Math.floor(x * c.w))) * 4];
        if (v > 40) {
          for (var p in SHEETS) if (SHEETS[p].indexOf(s.L.name) >= 0) { if (picked !== p) choose(p); return; }
        }
      }
    }

    var ro = window.ResizeObserver ? new ResizeObserver(resize) : null;
    if (ro) ro.observe(stage); else addEventListener("resize", resize);
    resize();
    if (!built++) intro = {t0: performance.now(), ms: 2600, from: lift, lift: lift};   // the opening move plays once
    invalidate();
    return {
      highlight: highlight,
      reset: function () { intro = null; az = AZ; el = EL; zoom = 1; lift = slider ? slider.value / 100 : 0.55; invalidate(); },
      dispose: function () {
        if (ro) ro.disconnect(); else removeEventListener("resize", resize);
        sheets.forEach(function (s) { s.tex.dispose(); s.mesh.material.dispose(); });
        renderer.dispose();
        if (renderer.forceContextLoss) renderer.forceContextLoss();
      }
    };
  }

  // Load when the view is near the screen and the browser is idle. The still is the first paint.
  var go = function () { (window.requestIdleCallback || function (f) { setTimeout(f, 200); })(start, {timeout: 1500}); };
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) {
      if (es.some(function (e) { return e.isIntersecting; })) { io.disconnect(); go(); }
    }, {rootMargin: "400px"});
    io.observe(fig);
  } else go();
})();
