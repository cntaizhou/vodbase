// 千幕代码动画无头渲染器：用本机 Chrome/Edge（playwright-core）逐帧渲染 Canvas / Three.js / WebGL2 画面。
// 只渲染千幕自写的动画脚本，不拷贝任何外部仓库源码；输出 PNG 帧序列，由 Python 侧 ffmpeg 编码成 MP4。
// 用法：node code_anim_render.mjs <配置.json>
// 配置：{ engine, frames_dir, width, height, fps, frames, duration, params, chrome_path }

import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(__dirname, "..");
const cfgPath = process.argv[2];
if (!cfgPath) {
  console.error("缺少配置文件路径");
  process.exit(2);
}
const cfg = JSON.parse(fs.readFileSync(cfgPath, "utf-8"));
const { chromium } = await import(path.join(webRoot, "node_modules", "playwright-core", "index.mjs")).catch(async () => {
  return await import("playwright-core");
});

const width = Number(cfg.width || 1280);
const height = Number(cfg.height || 720);
const fps = Math.max(1, Number(cfg.fps || 24));
const frames = Math.max(2, Number(cfg.frames || 24));
const startFrame = Math.max(0, Number(cfg.start_frame || 0));
const totalFrames = Math.max(frames, Number(cfg.total_frames || frames));
const duration = Math.max(0.5, Number(cfg.duration || totalFrames / fps));
const params = cfg.params || {};
const engine = String(cfg.engine || "");

function htmlFor(engineId) {
  const data = JSON.stringify({ width, height, fps, frames: totalFrames, totalFrames, duration, params, engine: engineId }).replace(/</g, "\\u003c");
  if (engineId === "threejs") {
    return `<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#111;overflow:hidden}canvas{display:block;width:${width}px;height:${height}px}</style></head>
<body><canvas id="c" width="${width}" height="${height}"></canvas>
<script type="module">
import * as THREE from '/three/three.module.js';
const CFG = ${data};
const P = CFG.params || {};
function hex(v, fallback) { const s = String(v || fallback || '').trim(); return /^#[0-9a-fA-F]{6}$/.test(s) ? s : fallback; }
const accent = new THREE.Color(hex(P.palette, '#1f4d3a'));
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setSize(CFG.width, CFG.height, false);
renderer.setPixelRatio(1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
scene.background = new THREE.Color('#0f1c17');
scene.fog = new THREE.Fog('#0f1c17', 6, 16);
const camera = new THREE.PerspectiveCamera(42, CFG.width / CFG.height, 0.1, 60);
camera.position.set(0, 1.8, 6.2);
camera.lookAt(0, 0.4, 0);
scene.add(new THREE.AmbientLight(0xffffff, 0.55));
const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(4, 6, 5); scene.add(key);
const rim = new THREE.PointLight(accent.getHex(), 9, 16); rim.position.set(-3.5, 2.6, -2.5); scene.add(rim);
const fill = new THREE.PointLight(0xf2e8cf, 5, 14); fill.position.set(3, 1.2, 3); scene.add(fill);
const group = new THREE.Group(); scene.add(group);
const mainMat = new THREE.MeshStandardMaterial({ color: accent.getHex(), metalness: 0.35, roughness: 0.28 });
const knot = new THREE.Mesh(new THREE.TorusKnotGeometry(1.15, 0.36, 180, 24), mainMat);
knot.position.y = 0.9; group.add(knot);
const ringMat = new THREE.MeshStandardMaterial({ color: 0xd9b36c, metalness: 0.7, roughness: 0.25 });
const ring = new THREE.Mesh(new THREE.TorusGeometry(1.9, 0.06, 24, 120), ringMat);
ring.rotation.x = Math.PI / 2; ring.position.y = 0.05; group.add(ring);
const core = new THREE.Mesh(new THREE.IcosahedronGeometry(0.42, 1), new THREE.MeshStandardMaterial({ color: 0xf4f1ea, metalness: 0.2, roughness: 0.4 }));
core.position.set(0, 0.9, 0); group.add(core);
const count = 420;
const pos = new Float32Array(count * 3);
for (let i = 0; i < count; i++) {
  const r = 2.6 + (i % 17) * 0.22; const a = i * 2.39996; const y = ((i * 7) % 50) / 50 * 3.6 - 0.6;
  pos[i*3] = Math.cos(a) * r; pos[i*3+1] = y; pos[i*3+2] = Math.sin(a) * r;
}
const pointGeo = new THREE.BufferGeometry(); pointGeo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
const points = new THREE.Points(pointGeo, new THREE.PointsMaterial({ color: 0xf2e8cf, size: 0.035, transparent: true, opacity: 0.75 }));
scene.add(points);
const orbit = Number(P.camera_orbit || 360) * Math.PI / 180;
function renderFrame(frame) {
  const t = frame / CFG.fps;
  const p = Math.min(1, t / CFG.duration);
  const ang = orbit * p;
  group.rotation.y = ang * 0.9;
  knot.rotation.x = 0.25 + Math.sin(t * 0.9) * 0.18;
  core.scale.setScalar(0.85 + Math.sin(t * 2.2) * 0.12);
  points.rotation.y = -t * 0.25;
  const camAng = Math.sin(ang * 0.5) * 0.6;
  camera.position.set(Math.sin(camAng) * 4.6, 1.85 + Math.sin(t * 0.6) * 0.25, Math.cos(camAng) * 5.4);
  camera.lookAt(0, 0.75, 0);
  renderer.render(scene, camera);
  return canvas.toDataURL('image/png');
}
window.renderFrame = renderFrame;
renderFrame(0);
window.__ready = true;
</script></body></html>`;
  }
  return `<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#111;overflow:hidden}canvas{display:block;width:${width}px;height:${height}px}</style></head>
<body><canvas id="c" width="${width}" height="${height}"></canvas>
<script>
const CFG = ${data};
const P = CFG.params || {};
const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');
const W = CFG.width, H = CFG.height;
function hex(v, f){const s=String(v||'').trim();return /^#[0-9a-fA-F]{6}$/.test(s)?s:f;}
function hexRgb(h){const s=hex(h,'#1f4d3a');return [parseInt(s.slice(1,3),16),parseInt(s.slice(3,5),16),parseInt(s.slice(5,7),16)];}
function rgba(rgb,a){return 'rgba('+rgb[0]+','+rgb[1]+','+rgb[2]+','+a+')';}
function ease(x){return 1-Math.pow(1-Math.max(0,Math.min(1,x)),3);}
function clamp01(x){return Math.max(0,Math.min(1,x));}
const bg = '#f4f1ea';
const ink = '#1a2a24';
const accent = hexRgb(P.palette || '#1f4d3a');
const gold = [201,164,92];
const teal = [58,124,165];

function drawMotionCanvas(frame){
  const t = frame / CFG.fps;
  const p = clamp01(t / CFG.duration);
  ctx.fillStyle = bg; ctx.fillRect(0,0,W,H);
  // 纸张底纹：细网格与右上角大色块
  ctx.save(); ctx.globalAlpha = 0.08; ctx.strokeStyle = '#1f4d3a'; ctx.lineWidth = 1;
  for (let x = 0; x < W; x += 64) { ctx.beginPath(); ctx.moveTo(x,0); ctx.lineTo(x,H); ctx.stroke(); }
  for (let y = 0; y < H; y += 64) { ctx.beginPath(); ctx.moveTo(0,y); ctx.lineTo(W,y); ctx.stroke(); }
  ctx.restore();
  const circleA = ease(p) * Math.PI * 1.2;
  ctx.fillStyle = rgba(accent, 0.10);
  ctx.beginPath(); ctx.arc(W*0.84, H*0.16, Math.min(W,H)*0.28*(0.7+0.3*ease(p)), 0, circleA*2); ctx.fill();
  // 标题入场
  const title = String(P.scene || '数据故事');
  const a1 = ease(t / Math.max(0.4, CFG.duration*0.22));
  ctx.save(); ctx.globalAlpha = a1; ctx.fillStyle = ink;
  ctx.font = '700 ' + Math.round(H*0.082) + 'px "Microsoft YaHei","PingFang SC",sans-serif';
  ctx.fillText(title, W*0.075, H*0.19 + (1-a1)*26);
  ctx.restore();
  const a2 = ease((t - CFG.duration*0.18) / Math.max(0.4, CFG.duration*0.2));
  ctx.save(); ctx.globalAlpha = a2; ctx.fillStyle = rgba(accent, 0.9);
  ctx.fillRect(W*0.075, H*0.235, Math.max(2, W*0.075*a2), Math.max(3, H*0.008));
  ctx.fillStyle = 'rgba(26,42,36,0.62)';
  ctx.font = Math.round(H*0.032) + 'px "Microsoft YaHei","PingFang SC",sans-serif';
  ctx.fillText('千幕 · 代码动画 · 字幕与图表', W*0.075, H*0.30);
  ctx.restore();
  // 进度条
  const barX = W*0.075, barY = H*0.86, barW = W*0.85, barH = Math.max(4, H*0.012);
  ctx.fillStyle = 'rgba(26,42,36,0.10)'; ctx.beginPath(); ctx.roundRect(barX, barY, barW, barH, barH/2); ctx.fill();
  ctx.fillStyle = rgba(accent, 0.95); ctx.beginPath(); ctx.roundRect(barX, barY, barW*Math.max(0.02,p), barH, barH/2); ctx.fill();
  // 数据柱状图
  const values = [0.42, 0.68, 0.55, 0.86, 0.73, 0.94];
  const labels = ['01','02','03','04','05','06'];
  const chartX = W*0.42, chartY = H*0.20, chartW = W*0.50, chartH = H*0.54;
  ctx.strokeStyle = 'rgba(26,42,36,0.18)'; ctx.lineWidth = 1.5;
  for (let i = 0; i <= 4; i++) { const y = chartY + chartH*i/4; ctx.beginPath(); ctx.moveTo(chartX, y); ctx.lineTo(chartX+chartW, y); ctx.stroke(); }
  const bw = chartW / values.length * 0.56; const gap = chartW / values.length;
  values.forEach((v, i) => {
    const local = ease((t - CFG.duration*0.22 - i*CFG.duration*0.06) / Math.max(0.35, CFG.duration*0.35));
    const h = chartH * v * local;
    const x = chartX + gap*i + (gap-bw)/2; const y = chartY + chartH - h;
    const grad = ctx.createLinearGradient(0, y, 0, chartY+chartH);
    grad.addColorStop(0, rgba(accent, 0.95)); grad.addColorStop(1, rgba(teal, 0.65));
    ctx.fillStyle = grad; ctx.beginPath(); ctx.roundRect(x, y, bw, h, Math.min(10, bw*0.12)); ctx.fill();
    ctx.fillStyle = 'rgba(26,42,36,0.55)'; ctx.font = Math.round(H*0.024) + 'px "Microsoft YaHei",sans-serif';
    ctx.textAlign = 'center'; ctx.fillText(labels[i], x + bw/2, chartY + chartH + H*0.045); ctx.textAlign = 'left';
  });
  // 环形指标
  const cx = W*0.22, cy = H*0.55, r = Math.min(W,H)*0.115;
  ctx.lineWidth = Math.max(8, r*0.16); ctx.strokeStyle = 'rgba(26,42,36,0.10)';
  ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI*2); ctx.stroke();
  ctx.strokeStyle = rgba(accent, 0.95); ctx.lineCap = 'round';
  ctx.beginPath(); ctx.arc(cx, cy, r, -Math.PI/2, -Math.PI/2 + Math.PI*2*0.78*ease(p)); ctx.stroke();
  const pct = Math.round(78*ease(p));
  ctx.fillStyle = ink; ctx.textAlign = 'center';
  ctx.font = '700 ' + Math.round(H*0.062) + 'px "Microsoft YaHei",sans-serif';
  ctx.fillText(pct + '%', cx, cy + H*0.022);
  ctx.textAlign = 'left';
  // 金色装饰点
  for (let i = 0; i < 5; i++) {
    const a = ease((t - i*0.08) / 0.5);
    ctx.fillStyle = rgba(gold, 0.75*a);
    ctx.beginPath(); ctx.arc(W*0.09 + i*W*0.028, H*0.70, Math.max(2, H*0.009), 0, Math.PI*2); ctx.fill();
  }
}

function drawWgpuShaders(frame){
  const t = frame / CFG.fps;
  const p = clamp01(t / CFG.duration);
  // 程序化流体光影：多层径向光斑 + 旋转色带（Canvas 2D 兼容实现，结果可复现）
  ctx.fillStyle = '#0b1512'; ctx.fillRect(0,0,W,H);
  ctx.save();
  ctx.globalCompositeOperation = 'lighter';
  const blobs = [
    {x:0.30, y:0.42, r:0.42, c:accent, s:0.9, ox:0.16, oy:0.20, ph:0.0},
    {x:0.68, y:0.55, r:0.38, c:gold, s:1.15, ox:0.18, oy:0.16, ph:1.7},
    {x:0.52, y:0.34, r:0.34, c:teal, s:0.75, ox:0.20, oy:0.14, ph:3.1},
    {x:0.42, y:0.70, r:0.30, c:[120,160,120], s:1.4, ox:0.14, oy:0.18, ph:4.4},
  ];
  blobs.forEach((b, idx) => {
    const bx = (b.x + Math.sin(t*b.s + b.ph)*b.ox) * W;
    const by = (b.y + Math.cos(t*b.s*0.8 + b.ph)*b.oy) * H;
    const radius = b.r * Math.min(W,H) * (0.86 + 0.14*Math.sin(t*1.3 + idx));
    const g = ctx.createRadialGradient(bx, by, 0, bx, by, radius);
    g.addColorStop(0, rgba(b.c, 0.62));
    g.addColorStop(0.35, rgba(b.c, 0.26));
    g.addColorStop(1, rgba(b.c, 0));
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(bx, by, radius, 0, Math.PI*2); ctx.fill();
  });
  // 流动曲线
  for (let k = 0; k < 6; k++) {
    ctx.beginPath();
    const baseY = H * (0.22 + k*0.115);
    const col = k % 2 === 0 ? accent : gold;
    ctx.strokeStyle = rgba(col, 0.22 + 0.10*Math.sin(t*1.1 + k));
    ctx.lineWidth = Math.max(1.5, H*0.004);
    for (let x = 0; x <= W; x += Math.max(4, Math.round(W/220))) {
      const u = x / W;
      const y = baseY + Math.sin(u*6.2 + t*1.6 + k*0.8) * H*0.055 * (0.6 + 0.4*Math.sin(t*0.7+k))
        + Math.sin(u*13.0 - t*2.1 + k) * H*0.022;
      if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }
  ctx.restore();
  ctx.fillStyle = 'rgba(244,241,234,0.92)';
  ctx.font = '600 ' + Math.round(H*0.034) + 'px "Microsoft YaHei",sans-serif';
  ctx.fillText(String(P.effect || '流体光影') + ' · WebGL/Canvas 程序化视觉', W*0.055, H*0.93);
  const barX = W*0.055, barY = H*0.955, barW = W*0.89, barH = Math.max(3, H*0.008);
  ctx.fillStyle = 'rgba(244,241,234,0.16)'; ctx.fillRect(barX, barY, barW, barH);
  ctx.fillStyle = rgba(accent, 0.95); ctx.fillRect(barX, barY, barW*p, barH);
}

function drawGeneric(frame){
  const t = frame / CFG.fps;
  const p = clamp01(t / CFG.duration);
  ctx.fillStyle = bg; ctx.fillRect(0,0,W,H);
  ctx.fillStyle = rgba(accent, 0.9); ctx.fillRect(W*0.08, H*0.16, W*0.84*ease(p), H*0.06);
  ctx.fillStyle = ink; ctx.font = '700 ' + Math.round(H*0.08) + 'px "Microsoft YaHei",sans-serif';
  ctx.fillText(String(P.topic || P.scene || '代码动画'), W*0.08, H*0.36);
}

window.renderFrame = function(frame) {
  if (CFG.engine === 'wgpu-shaders') drawWgpuShaders(frame);
  else if (CFG.engine === 'motion-canvas') drawMotionCanvas(frame);
  else drawGeneric(frame);
  return canvas.toDataURL('image/png');
};
window.renderFrame(0);
window.__ready = true;
</script></body></html>`;
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  if (url.pathname.startsWith("/three/") && url.pathname.endsWith(".js")) {
    const name = path.basename(url.pathname);
    const file = path.join(webRoot, "node_modules", "three", "build", name);
    if (!fs.existsSync(file)) { res.writeHead(404); res.end("missing"); return; }
    res.writeHead(200, { "Content-Type": "application/javascript" });
    fs.createReadStream(file).pipe(res);
    return;
  }
  if (url.pathname === "/") {
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(htmlFor(engine));
    return;
  }
  res.writeHead(404); res.end("not found");
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const port = server.address().port;

const framesDir = String(cfg.frames_dir || "");
fs.mkdirSync(framesDir, { recursive: true });
for (const name of fs.readdirSync(framesDir)) {
  if (/^frame-\d+\.png$/.test(name)) fs.unlinkSync(path.join(framesDir, name));
}
const chromePath = String(cfg.chrome_path || "");
let browser;
try {
  browser = await chromium.launch({
    executablePath: chromePath || undefined,
    headless: true,
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--disable-gpu-sandbox", "--no-sandbox"],
  });
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  const logs = [];
  page.on("pageerror", (err) => logs.push(String(err)));
  page.on("console", (msg) => { if (msg.type() === "error") logs.push(msg.text()); });
  page.on("console", (msg) => { if (msg.type() === "error" || msg.type() === "warning") console.error("console:", msg.text().slice(0, 200)); });
  await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: "load", timeout: 30000 });
  try {
    await page.waitForFunction("window.__ready === true", { timeout: 20000 });
  } catch (err) {
    console.error("页面错误:", logs.slice(0, 5).join(" | "));
    throw err;
  }
  for (let i = 0; i < frames; i += 1) {
    const globalFrame = startFrame + i;
    const dataUrl = await page.evaluate((f) => window.renderFrame(f), globalFrame);
    const comma = dataUrl.indexOf(",");
    const buf = Buffer.from(dataUrl.slice(comma + 1), "base64");
    fs.writeFileSync(path.join(framesDir, `frame-${String(i + 1).padStart(4, "0")}.png`), buf);
  }
  if (logs.length) console.error("页面错误:", logs.slice(0, 3).join(" | "));
  console.log(JSON.stringify({ ok: true, frames, start_frame: startFrame, total_frames: totalFrames, width, height, fps }));
} finally {
  if (browser) await browser.close().catch(() => {});
  server.close();
}
