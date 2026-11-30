/* 出海罗盘 · 演示模式（零配置体验 + 手动切换）
   - 模式来源：后端 .env 自动判定 / 前端 localStorage 强制（强制优先）
   - 强制演示时在脚本顶层劫持 window.fetch，给同源 /api/ 请求加 X-Force-Mode: demo
   - 顶部切换按钮由本脚本动态注入，不改 index.html */

var FORCE_KEY = "sailcompass_force_demo";
var DEMO_BANNER_KEY = "sailcompass_demo_banner_dismissed";
var LLM_CONFIG_KEY = "sailcompass_llm_config";   // 与 settings.js 共用同一个键
var originalFetch = window.fetch.bind(window);   // 保存原始 fetch：包装层与切换探测都用它
window.demoMode = false;                          // 当前是否为演示模式（含强制）
window.demoModeSource = "auto";                   // forced / auto

// ---------- fetch 劫持：只包同源 /api/，保留原 headers / body / Request 语义 ----------
function isApiUrl(input) {
  var raw = typeof input === "string" ? input
    : (input instanceof Request ? input.url : String(input));
  try {
    var url = new URL(raw, location.href);
    return url.origin === location.origin && url.pathname.indexOf("/api/") === 0;
  } catch (e) {
    return false;
  }
}

function installApiHeaderFetch() {
  if (window.__apiHeaderFetchInstalled) { return; }
  window.__apiHeaderFetchInstalled = true;
  window.fetch = function (input, init) {
    if (!isApiUrl(input)) { return originalFetch(input, init); }
    if (input instanceof Request) {
      var reqHeaders = buildApiHeaders(input.headers);
      return originalFetch(new Request(input, { headers: reqHeaders }));
    }
    var nextInit = Object.assign({}, init || {});
    nextInit.headers = buildApiHeaders(nextInit.headers);
    return originalFetch(input, nextInit);
  };
}

// 每次请求实时读 localStorage：保存/清除配置后立即生效，无需重装包装
function buildApiHeaders(baseHeaders) {
  var headers = new Headers(baseHeaders || {});
  if (readForceDemo()) { headers.set("X-Force-Mode", "demo"); }
  var cfg = readLlmConfig();
  if (cfg) {
    headers.set("X-LLM-Base-Url", cfg.base_url);
    headers.set("X-LLM-Key", cfg.api_key);
    headers.set("X-LLM-Model", cfg.text_model);
    if (cfg.vision_model) { headers.set("X-Vision-Model", cfg.vision_model); }
    if (cfg.image_model) { headers.set("X-Image-Model", cfg.image_model); }
  }
  return headers;
}

// 顶层同步安装：有本地配置或强制演示时都要包装，且必须早于 scene_image.js 的 health 请求
if (readForceDemo() || readLlmConfig()) { installApiHeaderFetch(); }

// ---------- 初始化：health 判定当前模式 → 注入按钮 / 显示提示条 ----------
function setupDemoMode() {
  removeLegacyBadge();
  requestHealth().then(function (health) {
    applyModeState(health);
    injectModeToggle();
    onRouteChange();
  }).catch(function () {
    // 服务连不上时不注入按钮，避免误导；具体错误由生成/问答流程提示
  });
}

function requestHealth() {
  return window.fetch("/api/health").then(function (resp) { return resp.json(); });
}

function requestHealthRaw() {
  // 切换探测用原始 fetch：避免强制头影响自动判定的读取
  return originalFetch("/api/health").then(function (resp) { return resp.json(); });
}

function applyModeState(health) {
  window.demoMode = !!health.demo_mode;
  window.demoModeSource = health.mode_source || "auto";
  if (window.demoMode) { showDemoBanner(); }
  syncAskDemoBanner();
  document.dispatchEvent(new CustomEvent("demo-mode-change", { detail: { demo: window.demoMode } }));
}

// 聆听您的声音：演示模式下显示同款黄色提示条，正常模式自动隐藏
function syncAskDemoBanner() {
  var banner = document.getElementById("ask-demo-banner");
  if (banner) { banner.classList.toggle("hidden", !window.demoMode); }
}

// ---------- 删除旧的独立徽章：切换按钮成为唯一模式标识 ----------
function removeLegacyBadge() {
  var badge = document.getElementById("demo-badge");
  if (badge) { badge.remove(); }
}

// ---------- 切换按钮：插在产品名之后，28px 胶囊 ----------
function injectModeToggle() {
  var brand = document.querySelector(".topbar-brand");
  if (!brand || document.getElementById("mode-toggle")) { return; }
  var btn = document.createElement("button");
  btn.id = "mode-toggle";
  btn.type = "button";
  btn.className = "mode-toggle";
  btn.title = "点击切换模式";
  btn.addEventListener("click", onToggleMode);
  var links = document.querySelector(".topbar-links");
  if (links) {
    links.insertBefore(btn, links.firstChild);
  } else {
    brand.insertAdjacentElement("afterend", btn);
  }
  renderModeToggle();
}

function renderModeToggle() {
  var btn = document.getElementById("mode-toggle");
  if (!btn) { return; }
  var demo = window.demoMode;
  btn.classList.toggle("is-demo", demo);
  btn.classList.toggle("is-normal", !demo);
  btn.innerHTML = demo
    ? '<span class="mode-toggle-emoji">🧪</span><span class="mode-toggle-text">演示模式</span><span class="mode-toggle-icon">⇄</span>'
    : '<span class="mode-toggle-emoji">🟢</span><span class="mode-toggle-text">正常模式</span><span class="mode-toggle-icon">⇄</span>';
}

// ---------- 切换：演示 → 正常需先确认已配置；正常 → 演示直接写标记 ----------
function onToggleMode() {
  if (window.demoMode) { switchToNormal(); }
  else { switchToDemo(); }
}

function switchToDemo() {
  try {
    localStorage.setItem(FORCE_KEY, "1");
    localStorage.removeItem(DEMO_BANNER_KEY);   // 切过去先让提示条出现
  } catch (e) {
    toast("浏览器存储不可用，无法保持演示模式");
    return;
  }
  location.reload();
}

function switchToNormal() {
  // 本地已有模型配置：直接允许切正常，不再要求 .env 的 text_configured
  if (readLlmConfig()) {
    try {
      localStorage.removeItem(FORCE_KEY);
    } catch (e) {
      toast("浏览器存储不可用，无法切回正常模式");
      return;
    }
    location.reload();
    return;
  }
  requestHealthRaw().then(function (health) {
    if (!health.text_configured) {
      toast("请先配置模型服务；未配置时将保持演示模式");
      location.hash = "#/settings";
      showSettingsDemoTip();
      return;
    }
    try {
      localStorage.removeItem(FORCE_KEY);
    } catch (e) {
      toast("浏览器存储不可用，无法切回正常模式");
      return;
    }
    location.reload();
  }).catch(function () {
    toast("无法检测模型配置，请稍后重试");
  });
}

// ---------- 首页浅黄提示条：只在真正演示模式时显示 ----------
function showDemoBanner() {
  if (readDemoBannerDismissed()) { return; }
  var banner = document.getElementById("demo-banner");
  if (banner) { banner.classList.remove("hidden"); }
}

function dismissDemoBanner() {
  writeDemoBannerDismissed();
  var banner = document.getElementById("demo-banner");
  if (banner) { banner.classList.add("hidden"); }
}

function readDemoBannerDismissed() {
  try { return localStorage.getItem(DEMO_BANNER_KEY) === "1"; }
  catch (e) { return false; }   // 隐私模式读失败：本次仍显示提示条
}

function writeDemoBannerDismissed() {
  try { localStorage.setItem(DEMO_BANNER_KEY, "1"); }
  catch (e) { /* 存储不可用：关闭仅对当前页面有效 */ }
}

function readForceDemo() {
  try { return localStorage.getItem(FORCE_KEY) === "1"; }
  catch (e) { return false; }
}

function readLlmConfig() {
  try {
    var raw = localStorage.getItem(LLM_CONFIG_KEY);
    if (!raw) { return null; }
    var cfg = JSON.parse(raw);
    if (!cfg || !cfg.base_url || !cfg.api_key || !cfg.text_model) { return null; }
    return cfg;
  } catch (e) {
    return null;
  }
}

// ---------- 设置页橙色提示条：切正常失败或直接访问设置页时显示 ----------
function showSettingsDemoTip() {
  var view = document.getElementById("view-settings");
  if (!view || document.getElementById("settings-demo-tip")) { return; }
  var tip = document.createElement("div");
  tip.id = "settings-demo-tip";
  tip.className = "settings-demo-tip";
  tip.innerHTML =
    "<p>当前未检测到模型服务配置，请按下面的步骤填写后重启服务。在此之前，产品将以演示模式运行。</p>" +
    '<p class="settings-demo-tip-hint">当前可在项目根目录 <code>.env</code> 填写 ' +
    "<code>API_BASE_URL</code> / <code>API_KEY</code> / <code>MODEL</code> 后重启服务；" +
    "配置完成后点顶部开关切回正常模式。</p>";
  var wrap = view.querySelector(".home-wrap") || view;
  wrap.insertBefore(tip, wrap.firstChild);
}

function onRouteChange() {
  if (location.hash === "#/settings" && window.demoMode) { showSettingsDemoTip(); }
  syncAskDemoBanner();
}

function toast(msg) {
  if (typeof showToast === "function") { showToast(msg); }
  else { console.warn(msg); }
}

document.addEventListener("DOMContentLoaded", setupDemoMode);
window.addEventListener("hashchange", onRouteChange);