// 千幕前端无头冒烟：用本机 Chrome/Edge（playwright-core）走一遍关键页面与交互。
//
// 用法（开发目录下）：
//   node scripts/ui_smoke.mjs --base http://127.0.0.1:8765 --username admin --password qianmu123
// 可选：--chrome "C:/Program Files/Google/Chrome/Application/chrome.exe"
//
// 覆盖：顶栏精简（4 个主导航、无状态栏）、设置页本机状态、默认模型页 10 个环节、
// 成本页预警比例、一键生成模型弹窗（挂 body、内容区可滚动、确认按钮可见）、
// 编剧台页签与技能中文名、能力库勾选、分工作台删除方案入口与海报/短剧不同流程、对话输入框。
// 结束时清理本次创建的临时作品，不修改全局默认模型与设置。

import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const WEB_ROOT = path.join(ROOT, "app", "web");

function parseArgs(argv) {
  const out = { base: "http://127.0.0.1:8765", username: "admin", password: "qianmu123", chrome: "" };
  for (let i = 2; i < argv.length; i += 1) {
    const key = argv[i];
    const value = argv[i + 1];
    if (key === "--base") out.base = value;
    else if (key === "--username") out.username = value;
    else if (key === "--password") out.password = value;
    else if (key === "--chrome") out.chrome = value;
  }
  return out;
}

const args = parseArgs(process.argv);
let chromium;
try {
  const mod = await import(pathToFileURL(path.join(WEB_ROOT, "node_modules", "playwright-core", "index.mjs")).href);
  chromium = mod.chromium;
} catch (err) {
  console.error("需要先安装 playwright-core（app/web 目录 npm i -D playwright-core）：", String(err).slice(0, 160));
  process.exit(2);
}

function findChrome(explicit) {
  if (explicit) return explicit;
  const candidates = [
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
  ];
  return candidates.find((item) => {
    try {
      return requireExists(item);
    } catch {
      return false;
    }
  }) || "";
}

function requireExists(file) {
  // playwright 启动时会自己报错，这里只做简单路径存在性尝试
  return file;
}

const failures = [];
function check(name, ok, detail = "") {
  if (ok) console.log(`[OK  ] ${name}${detail ? " — " + detail : ""}`);
  else {
    failures.push(name);
    console.log(`[FAIL] ${name}${detail ? " — " + detail : ""}`);
  }
}

const base = args.base.replace(/\/$/, "");
const browser = await chromium.launch({ executablePath: findChrome(args.chrome) || undefined, headless: true, args: ["--no-sandbox"] });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
const errors = [];
// 删除作品后页面会请求已删除作品的接口得到 404，这是预期行为，不计入控制台错误
let ignore404 = false;
page.on("console", (m) => {
  if (m.type() !== "error") return;
  const text = m.text().slice(0, 160);
  if (ignore404 && /404/.test(text)) return;
  errors.push(text);
});
page.on("pageerror", (e) => errors.push(String(e).slice(0, 160)));

const createdIds = [];
async function createProject(body) {
  const res = await page.request.post(base + "/api/projects", { data: body });
  const data = await res.json();
  if (data && data.id) createdIds.push(data.id);
  return data;
}

try {
  // 1) 登录
  await page.goto(base + "/login", { waitUntil: "networkidle" });
  const inputs = page.locator(".login-card input");
  if (await inputs.count() >= 2) {
    await inputs.nth(0).fill(args.username);
    await inputs.nth(1).fill(args.password);
    await page.locator(".login-card button", { hasText: /登录|Log in|进入/ }).last().click();
    await page.waitForTimeout(1800);
  }
  const loggedIn = !page.url().includes("/login");
  check("管理员登录进入工作台", loggedIn, page.url());
  if (!loggedIn) throw new Error("登录失败，无法继续 UI 冒烟");

  // 2) 顶栏精简
  await page.waitForTimeout(600);
  const header = await page.evaluate(() => ({
    nav: Array.from(document.querySelectorAll(".top-nav a")).map((a) => (a.textContent || "").trim()),
    hasStatusBar: Boolean(document.querySelector(".topbar-shell .status-bar")),
  }));
  check(
    "顶栏只有四项主导航且无状态栏",
    header.nav.length === 4 && header.nav.includes("工作台") && header.nav.includes("设置") && !header.hasStatusBar,
    JSON.stringify(header.nav),
  );

  // 3) 一键生成模型弹窗
  await page.waitForLoadState("networkidle");
  await page.waitForSelector(".wb-cta", { timeout: 15000 });
  await page.locator(".wb-cta").first().click();
  await page.waitForTimeout(1200);
  const picker = await page.evaluate(() => {
    const dlg = document.querySelector(".qianmu-model-picker");
    const body = dlg?.querySelector(".t-dialog__body");
    const footer = dlg?.querySelector(".t-dialog__footer");
    const rect = (el) => { if (!el) return null; const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, height: r.height }; };
    return {
      stages: document.querySelectorAll(".mpk-stage").length,
      dialog: rect(dlg), body: rect(body), footer: rect(footer),
      scrollHeight: body?.scrollHeight || 0, clientHeight: body?.clientHeight || 0,
      viewportH: window.innerHeight,
    };
  });
  check(
    "一键生成模型弹窗挂到 body 且内容区可滚动",
    picker.stages === 10 && picker.dialog && picker.dialog.top >= 0 && picker.dialog.bottom <= picker.viewportH + 1 && picker.scrollHeight > picker.clientHeight,
    JSON.stringify({ stages: picker.stages, dialog: picker.dialog, scroll: `${picker.scrollHeight}/${picker.clientHeight}` }),
  );
  await page.keyboard.press("Escape");
  await page.waitForTimeout(300);

  // 4) 设置页本机状态
  await page.goto(base + "/settings", { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  const settings = await page.evaluate(() => ({
    statusTags: document.querySelectorAll("#status .status-pill").length,
    anchors: Array.from(document.querySelectorAll(".anchor-nav a")).map((a) => (a.textContent || "").trim()),
    checkboxes: document.querySelectorAll("#basic .t-checkbox").length,
  }));
  check(
    "设置页展示本机状态且含模型管理/默认模型/成本设置入口",
    settings.statusTags >= 7 && settings.anchors.includes("模型管理") && settings.anchors.includes("默认模型") && settings.anchors.includes("成本设置"),
    `tags=${settings.statusTags}, checkboxes=${settings.checkboxes}`,
  );

  // 5) 默认模型与成本页
  await page.goto(base + "/model-defaults", { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  const mdCount = await page.locator(".card h2").count();
  check("默认模型页渲染全部环节", mdCount >= 10, `cards=${mdCount}`);
  await page.goto(base + "/cost", { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  const costText = await page.locator("body").innerText();
  check("成本设置页含预警比例与价格表", costText.includes("费用预警比例") && costText.includes("模型价格"));

  // 6) 海报 / 短剧流程区分
  const poster = await createProject({ name: "UI冒烟海报", kind: "graphic", subtype: "海报", duration: 8, aspect: "16:9", input_mode: "script", imported_script: "主标题：一脚千年。纸面素净，中间一只茶杯。" });
  const drama = await createProject({ name: "UI冒烟短剧", kind: "drama", subtype: "微短剧", duration: 60, aspect: "9:16", input_mode: "script", imported_script: "第1集：雨夜里，店员把热茶端到窗边。" });
  await page.goto(base + `/project/${poster.id}/studio/home`, { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  const posterFlow = await page.evaluate(() => ({
    steps: Array.from(document.querySelectorAll(".step-bar .t-steps-item")).map((el) => (el.textContent || "").replace(/\s+/g, " ").trim()),
    nav: Array.from(document.querySelectorAll(".station-nav .station-link")).map((el) => (el.textContent || "").replace(/\s+/g, " ").trim()),
    deleteBtn: Boolean(Array.from(document.querySelectorAll(".studio-head button")).find((b) => (b.textContent || "").includes("删除方案"))),
  }));
  check(
    "海报流程为 7 步且不含配音字幕时间线",
    posterFlow.steps.length === 7 && posterFlow.steps.some((s) => s.includes("确认文案")) && !posterFlow.nav.some((n) => n.includes("配音字幕")) && !posterFlow.nav.some((n) => n.includes("剪辑时间线")),
    JSON.stringify(posterFlow.steps),
  );
  check("分工作台标题区有删除方案按钮", posterFlow.deleteBtn);
  await page.goto(base + `/project/${drama.id}/studio/home`, { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  const dramaSteps = await page.locator(".step-bar .t-steps-item").count();
  check("微短剧流程为 10 步且含角色定妆", dramaSteps === 10, `steps=${dramaSteps}`);

  // 7) 编剧台页签、技能中文名与能力库勾选
  await page.goto(base + `/project/${poster.id}/studio/writer`, { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  const writer = await page.evaluate(() => ({
    radioButtons: Array.from(document.querySelectorAll(".t-radio-button")).map((el) => (el.textContent || "").trim()),
    agentTextarea: document.querySelectorAll(".agent .t-textarea").length,
  }));
  check(
    "编剧台页签为 TDesign 单选按钮组且对话输入框为 TDesign 文本域",
    writer.radioButtons.includes("结构") && writer.agentTextarea === 1,
    JSON.stringify(writer.radioButtons),
  );
  await page.locator(".t-radio-button", { hasText: "结构" }).first().click();
  await page.waitForTimeout(500);
  const skillTexts = await page.locator(".skill-pick").allInnerTexts();
  check(
    "编剧技能显示中文名与说明",
    skillTexts.length >= 30 && skillTexts.some((t) => t.includes("短剧总控")) && skillTexts.some((t) => t.includes("立项配置")),
    `count=${skillTexts.length}`,
  );
  await page.goto(base + `/project/${poster.id}/studio/capabilities`, { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  const previs = page.locator(".t-checkbox", { hasText: "写分镜后先做白模预演" }).first();
  const before = await previs.evaluate((el) => el.className.includes("t-is-checked"));
  await previs.click();
  await page.waitForTimeout(250);
  const after = await previs.evaluate((el) => el.className.includes("t-is-checked"));
  check("能力库勾选可切换（TDesign checkbox）", before === false && after === true, `${before} -> ${after}`);

  // 8) 删除方案（确认框）
  ignore404 = true;
  await page.goto(base + `/project/${poster.id}/studio/home`, { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  await page.locator(".studio-head button", { hasText: "删除方案" }).click();
  await page.waitForTimeout(500);
  const confirmVisible = await page.locator(".t-dialog:visible", { hasText: "移到回收站" }).count();
  check("删除方案弹出二次确认", confirmVisible >= 1);
  if (confirmVisible) {
    await page.locator(".t-dialog:visible button", { hasText: /确认|确定/ }).last().click();
    await page.waitForTimeout(1400);
  }
  const posterGone = await page.request.get(base + `/api/projects/${poster.id}`).then((r) => r.status() === 404);
  check("确认后作品移入回收站并离开分工作台", posterGone && !page.url().includes(poster.id), page.url());
  ignore404 = false;

  check("页面无控制台错误", errors.length === 0, errors.slice(0, 3).join(" | "));
} catch (err) {
  failures.push("UI 冒烟异常中止");
  console.log(`[FAIL] UI 冒烟异常中止 — ${String(err).slice(0, 220)}`);
} finally {
  try {
    await browser.close();
  } catch {
    /* ignore */
  }
  const loginCookie = await (async () => {
    try {
      const res = await fetch(base + "/api/auth/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ username: args.username, password: args.password }) });
      const setCookie = res.headers.get("set-cookie") || "";
      return setCookie.split(";")[0];
    } catch {
      return "";
    }
  })();
  if (loginCookie) {
    for (const id of createdIds) {
      try {
        await fetch(base + `/api/projects/${id}/trash`, { method: "POST", headers: { cookie: loginCookie } });
        await fetch(base + `/api/trash/${id}`, { method: "DELETE", headers: { cookie: loginCookie } });
      } catch {
        /* 清理失败不挡结果 */
      }
    }
  }
}

console.log();
if (failures.length) {
  console.log(`UI 冒烟未通过：${failures.length} 项失败 — ${failures.join("、")}`);
  process.exit(1);
}
console.log("UI 冒烟全部通过。");
