import { useEffect, useRef } from 'react'

/*
  Short intro played once right after a student / admin logs in (or signs up), on top of the home page
  that is already loading underneath. A glowing sphere of particles turns into the word QUIZEE, a ring
  pulses out and the overlay opens in a circle to show the home page.
  Tap / click / any key skips it. Skipped entirely with "reduce motion". ~3.2 s.
*/

const TITLE = 'QUIZEE'
const TL = { morph0: 700, morphDur: 1300, glitch0: 2250, glitch1: 2600, shock: 2550, reveal: 2650, end: 3500 }

const clamp = (v, a, b) => Math.min(Math.max(v, a), b)
const ease = k => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2)

const VS = 'attribute vec2 a; void main(){ gl_Position = vec4(a, 0.0, 1.0); }'
const FS = `
precision mediump float;
uniform vec2 uRes; uniform float uTime; uniform float uFlash;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0,0.0)), u.x), mix(hash(i + vec2(0.0,1.0)), hash(i + vec2(1.0,1.0)), u.x), u.y);
}
float fbm(vec2 p){ float v = 0.0, a = 0.5; for(int i = 0; i < 4; i++){ v += a * noise(p); p *= 2.02; a *= 0.5; } return v; }
void main(){
  vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
  float t = uTime * 0.12;
  vec2 q = vec2(fbm(p * 1.4 + t), fbm(p * 1.4 + vec2(5.2, 1.3) - t));
  float f = fbm(p + 2.0 * q + t * 0.5);
  vec3 col = mix(vec3(0.02, 0.02, 0.07), vec3(0.16, 0.14, 0.45), clamp(f * 1.6, 0.0, 1.0));
  col = mix(col, vec3(0.45, 0.25, 0.85), clamp(length(q) * 0.7, 0.0, 1.0) * 0.6);
  col *= smoothstep(1.2, 0.2, length(p));
  float h = hash(floor(gl_FragCoord.xy / 2.0));
  col += vec3(0.75, 0.8, 1.0) * step(0.998, h) * (0.5 + 0.5 * sin(uTime * (2.0 + h * 4.0) + h * 60.0));
  col += vec3(0.4, 0.45, 1.0) * uFlash;
  gl_FragColor = vec4(col, 1.0);
}`

function startGL(canvas) {
  const gl = canvas.getContext('webgl', { antialias: false, alpha: false })
  if (!gl) return null
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s }
  const prog = gl.createProgram()
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS))
  gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS))
  gl.linkProgram(prog)
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null
  gl.useProgram(prog)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  const loc = gl.getAttribLocation(prog, 'a')
  gl.enableVertexAttribArray(loc)
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0)
  return { gl, uRes: gl.getUniformLocation(prog, 'uRes'), uTime: gl.getUniformLocation(prog, 'uTime'), uFlash: gl.getUniformLocation(prog, 'uFlash') }
}

function titlePoints(W, H) {
  const c = document.createElement('canvas')
  c.width = W; c.height = H
  const o = c.getContext('2d')
  const size = Math.min(W * 0.14, 170)
  o.font = `800 ${size}px system-ui, -apple-system, "Segoe UI", sans-serif`
  o.textBaseline = 'middle'
  o.fillStyle = '#fff'
  const gap = size * 0.06
  const ws = [...TITLE].map(ch => o.measureText(ch).width)
  let x = W / 2 - (ws.reduce((a, b) => a + b, 0) + gap * (TITLE.length - 1)) / 2
  ;[...TITLE].forEach((ch, i) => { o.fillText(ch, x, H / 2); x += ws[i] + gap })
  const d = o.getImageData(0, 0, W, H).data
  const step = Math.max(3, Math.round(size / 28))
  const pts = []
  for (let y = 0; y < H; y += step)
    for (let px = 0; px < W; px += step)
      if (d[(y * W + px) * 4 + 3] > 128) pts.push([px, y])
  for (let i = pts.length - 1; i > 0; i--) { const j = (Math.random() * (i + 1)) | 0; [pts[i], pts[j]] = [pts[j], pts[i]] }
  return pts
}

export default function LoginIntro({ name, onDone }) {
  const rootRef = useRef(null)
  const glRef = useRef(null)
  const fxRef = useRef(null)
  const subRef = useRef(null)
  const fillRef = useRef(null)
  const doneRef = useRef(onDone)
  doneRef.current = onDone

  const first = (name || '').trim().split(/\s+/)[0]
  const SUB = first ? `WELCOME, ${first.toUpperCase()}` : 'PREPARING YOUR TESTS'

  useEffect(() => {
    let reduce = false
    try { reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches } catch { /* old browser */ }
    if (reduce) { doneRef.current?.(); return }

    const root = rootRef.current, glCv = glRef.current, fx = fxRef.current
    const fctx = fx.getContext('2d')
    if (!fctx) { doneRef.current?.(); return }
    const G = startGL(glCv)
    if (!G) glCv.style.display = 'none'

    let W, H, DPR, P = []
    const N = Math.min(window.innerWidth, window.innerHeight) < 600 ? 800 : 1200
    let start = performance.now(), raf = 0, finished = false, shockT = -1

    function layout() {
      DPR = Math.min(window.devicePixelRatio || 1, 1.5)
      W = window.innerWidth; H = window.innerHeight
      for (const c of [glCv, fx]) { c.width = W * DPR; c.height = H * DPR }
      if (G) G.gl.viewport(0, 0, W * DPR, H * DPR)
      fctx.setTransform(DPR, 0, 0, DPR, 0, 0)
      const pts = titlePoints(W, H)
      P = Array.from({ length: N }, (_, i) => {
        const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963
        const tg = pts.length ? pts[i % pts.length] : [W / 2, H / 2]
        return { sx: Math.cos(th) * r, sy: y, sz: Math.sin(th) * r, tx: tg[0], ty: tg[1],
          s: 0.8 + Math.random() * 1.3, hue: Math.random() * 30, rnd: Math.random() * 6.28, px: 0, py: 0, a: 0, r: 0, depth: 0 }
      })
    }
    layout()

    const finish = () => {
      if (finished) return
      finished = true
      cancelAnimationFrame(raf)
      doneRef.current?.()
    }

    function draw(t) {
      const R = Math.min(W, H) * 0.26 * (1 + Math.sin(t * 0.002) * 0.015)
      const cx = W / 2, cy = H / 2
      const spin = t * 0.0012, cs = Math.cos(spin), sn = Math.sin(spin), ct = Math.cos(0.35), st = Math.sin(0.35)
      const m = ease(clamp((t - TL.morph0) / TL.morphDur, 0, 1))
      const intro = ease(clamp(t / 600, 0, 1))
      const vis = (1 - m) * intro
      const glitch = t > TL.glitch0 && t < TL.glitch1 ? Math.sin(((t - TL.glitch0) / (TL.glitch1 - TL.glitch0)) * Math.PI) : 0

      fctx.globalCompositeOperation = 'destination-out'
      fctx.fillStyle = `rgba(0,0,0,${shockT >= 0 ? 0.6 : m > 0.5 ? 0.35 : 0.22})`
      fctx.fillRect(0, 0, W, H)
      fctx.globalCompositeOperation = 'lighter'

      if (vis > 0.01) {
        const g = fctx.createRadialGradient(cx, cy, 0, cx, cy, R * 1.6)
        g.addColorStop(0, `rgba(129,140,248,${0.22 * vis})`)
        g.addColorStop(0.45, `rgba(139,92,246,${0.10 * vis})`)
        g.addColorStop(1, 'rgba(0,0,0,0)')
        fctx.fillStyle = g
        fctx.beginPath(); fctx.arc(cx, cy, R * 1.6, 0, Math.PI * 2); fctx.fill()
        for (const o of [{ rx: 1.28, ry: 0.42, rot: 0.3, spd: 0.0003, col: '129,140,248', a: 0.25 },
                         { rx: 1.55, ry: 0.28, rot: -0.9, spd: -0.0002, col: '192,132,252', a: 0.15 }]) {
          fctx.save(); fctx.translate(cx, cy); fctx.rotate(o.rot + t * o.spd)
          fctx.strokeStyle = `rgba(${o.col},${o.a * vis})`; fctx.lineWidth = 1
          fctx.beginPath(); fctx.ellipse(0, 0, R * o.rx, R * o.ry, 0, 0, Math.PI * 2); fctx.stroke()
          fctx.restore()
        }
      }

      for (const p of P) {
        const x = p.sx * cs + p.sz * sn, z = -p.sx * sn + p.sz * cs
        const y2 = p.sy * ct - z * st, depth = (p.sy * st + z * ct + 1) / 2
        p.depth = depth
        const sx = cx + x * R * intro, sy = cy + y2 * R * intro
        p.px = sx + (p.tx - sx) * m + Math.sin(t * 0.002 + p.rnd) * (1 - m) * 2
        p.py = sy + (p.ty - sy) * m + Math.cos(t * 0.0021 + p.rnd) * (1 - m) * 2
        p.a = (1 - m) * (0.12 + 0.88 * depth * depth) * intro + m * 0.95
        p.r = p.s * ((1 - m) * (0.45 + 0.9 * depth) + m * 0.9)
      }
      if (vis > 0.01) P.sort((a, b) => a.depth - b.depth)

      if (glitch > 0) {
        for (const [col, dx] of [['rgba(56,189,248,1)', -glitch * 6], ['rgba(232,121,249,1)', glitch * 6]]) {
          fctx.fillStyle = col
          for (const p of P) { fctx.globalAlpha = p.a * 0.7; fctx.beginPath(); fctx.arc(p.px + dx, p.py, p.r, 0, 6.283); fctx.fill() }
        }
        fctx.globalAlpha = 1
      }
      for (const p of P) {
        const hue = (235 + (p.px / W) * 60 + p.hue) | 0
        fctx.fillStyle = `hsla(${hue},100%,75%,${p.a * 0.16})`
        fctx.beginPath(); fctx.arc(p.px, p.py, p.r * 2.8, 0, 6.283); fctx.fill()
        fctx.fillStyle = `hsla(${hue},100%,78%,${p.a})`
        fctx.beginPath(); fctx.arc(p.px, p.py, p.r, 0, 6.283); fctx.fill()
      }

      if (shockT >= 0) {
        const s = clamp((t - shockT) / 800, 0, 1), e = 1 - Math.pow(1 - s, 3)
        fctx.strokeStyle = `rgba(165,180,252,${(1 - s) * 0.8})`
        fctx.lineWidth = 2 + (1 - s) * 6
        fctx.beginPath(); fctx.arc(W / 2, H / 2, e * Math.max(W, H) * 0.9, 0, 6.283); fctx.stroke()
      }
      fctx.globalCompositeOperation = 'source-over'
    }

    function frame(now) {
      const t = now - start
      if (t >= TL.shock && shockT < 0) shockT = t
      const flash = shockT >= 0 ? Math.max(0, 0.3 * (1 - (t - shockT) / 600)) : 0
      if (G) {
        G.gl.uniform2f(G.uRes, W * DPR, H * DPR)
        G.gl.uniform1f(G.uTime, t / 1000)
        G.gl.uniform1f(G.uFlash, flash)
        G.gl.drawArrays(G.gl.TRIANGLES, 0, 3)
      }
      draw(t)
      if (subRef.current) subRef.current.textContent = SUB.slice(0, clamp(Math.floor((t - 300) / 40), 0, SUB.length))
      if (fillRef.current) fillRef.current.style.width = `${(ease(clamp((t - TL.morph0) / TL.morphDur, 0, 1)) * 100).toFixed(1)}%`
      // the overlay opens in a growing circle, showing the home page underneath
      if (t >= TL.reveal) {
        const k = ease(clamp((t - TL.reveal) / (TL.end - TL.reveal), 0, 1))
        const r = k * Math.hypot(W, H) * 0.6
        const mask = `radial-gradient(circle at 50% 50%, transparent ${r}px, #000 ${r + 40}px)`
        root.style.webkitMaskImage = mask
        root.style.maskImage = mask
        root.style.opacity = String(1 - Math.max(0, k - 0.6) / 0.4)
      }
      if (t >= TL.end) { finish(); return }
      raf = requestAnimationFrame(frame)
    }

    const skip = () => { if (!finished && performance.now() - start < TL.reveal) start = performance.now() - TL.reveal }
    root.addEventListener('pointerdown', skip)
    window.addEventListener('keydown', skip)
    window.addEventListener('resize', layout)
    raf = requestAnimationFrame(frame)
    // never block the app, even if the tab is hidden and frames stop
    const safety = setTimeout(finish, TL.end + 2500)

    return () => {
      finished = true
      cancelAnimationFrame(raf)
      clearTimeout(safety)
      root.removeEventListener('pointerdown', skip)
      window.removeEventListener('keydown', skip)
      window.removeEventListener('resize', layout)
      try { G?.gl.getExtension('WEBGL_lose_context')?.loseContext() } catch { /* fine */ }
    }
  }, [SUB])

  return (
    <div ref={rootRef} className="login-intro" role="presentation" aria-hidden="true" data-testid="login-intro">
      <canvas ref={glRef} className="login-intro-canvas" />
      <canvas ref={fxRef} className="login-intro-canvas" />
      <div className="login-intro-sub"><span ref={subRef} /><span className="login-intro-caret">▍</span></div>
      <div className="login-intro-bar"><div ref={fillRef} /></div>
      <div className="login-intro-hint">Tap to skip</div>
    </div>
  )
}
