// Saraf live-decisions page: renders the recorded run (docs/evidence/live.json) and reads the pool and model state
// from Base Sepolia with read-only eth_call. Addresses, RPCs, fee tiers and explorers come from the repo's config and
// deployment files (paths in reads.json); every word comes from text.json. No keys, no writes, no build step.
"use strict";

const S = { lang: "en", text: null, reads: null, cfg: null, dep: null, live: null, now: null };

const $ = (id) => document.getElementById(id);
const fill = (s, vars) => s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));
const t = (key, vars = {}) => fill((S.text && S.text[S.lang][key]) || key, vars);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") n.textContent = v;
    else if (k === "class") n.className = v;
    else n.setAttribute(k, v);
  }
  for (const c of kids) n.append(c);
  return n;
};

async function getJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

function pickLang() {
  const saved = localStorage.getItem("saraf-lang");
  if (saved && S.text[saved]) return saved;
  return (navigator.language || "").toLowerCase().startsWith("ms") ? "ms" : "en";
}

function tiers() { return S.cfg.fees.tiers; }
function tierName(i) { return t(`tier_${tiers()[i].name}`); }
function txUrl(chain, tx) { return S.cfg.chains[chain].explorer_tx + tx; }
function addrUrl(chain, a) { return S.cfg.chains[chain].explorer_address + a; }
function link(href, text) { return el("a", { href, text, rel: "noopener" }); }
function fmtDate(iso) { return iso.replace(" UTC", "") + " UTC"; }

function modelVersion(hash) {
  const m = S.live.models.find((x) => x.sha256 === hash);
  return m ? m.version : null;
}

function chip(tier) { return el("span", { class: "chip", "data-tier": String(tier), text: tierName(tier) }); }

function logitsCell(logits) {
  const scale = 2 ** S.cfg.model.frac_bits;
  const best = logits.indexOf(Math.max(...logits));
  const td = el("td", { class: "logits opt" });
  logits.forEach((v, i) => {
    td.append(el("span", { class: i === best ? "top" : "", title: String(v), text: (v / scale).toFixed(2) }));
    if (i < logits.length - 1) td.append(" ");
  });
  return td;
}

function feeLoops() {
  const byOrigin = new Map();
  for (const lp of S.live.loops) if (lp.kind === "fee") byOrigin.set(lp.origin_tx, lp);
  return byOrigin;
}

function renderStrip(decisions, loops) {
  const strip = $("strip");
  strip.replaceChildren();
  let i = 0;
  for (const r of S.live.records) {
    if (r.kind === "model") { strip.append(el("span", { class: "switch", "aria-hidden": "true" })); continue; }
    const d = r.rvm;
    const fee = loops.get(r.origin.tx);
    const label = `#${d.swap}: ${tierName(d.tier)}` + (fee ? `, ${t("link_fee", { bps: fee.fee_bps })}` : "");
    const a = el("a", { href: `#d-${d.swap}`, "data-tier": String(d.tier), "aria-label": label, title: label });
    if (fee) a.classList.add("fee");
    a.style.setProperty("--i", String(i++));
    strip.append(a);
  }
  $("strip-h").textContent = t("strip_heading", { n: decisions.length });
  const legend = $("legend");
  legend.replaceChildren(...tiers().map((tier, k) => {
    const sw = el("i", { "aria-hidden": "true" });
    sw.style.background = `var(--${tier.name})`;
    return el("li", {}, sw, t(`legend_${tier.name}`, { bps: tier.fee_bps }));
  }));
}

function decisionRow(r, loops) {
  const d = r.rvm;
  const fee = loops.get(r.origin.tx);
  const feeCell = el("td");
  if (fee) feeCell.append(link(txUrl("base-sepolia", fee.callback_tx), t("link_fee", { bps: fee.fee_bps })));
  const v = modelVersion(d.model);
  return el("tr", { class: "decision", id: `d-${d.swap}` },
    el("td", { class: "num", text: `#${d.swap}` }),
    el("td", { class: "phase opt", text: t(`phase_${r.phase}`) }),
    el("td", {}, chip(d.tier)),
    logitsCell(d.logits),
    el("td", { class: "opt", title: d.model, text: v ? `v${v}` : d.model.slice(0, 10) }),
    feeCell,
    el("td", { class: "links" },
      link(txUrl("base-sepolia", r.origin.tx), t("link_swap")),
      link(txUrl("lasna", d.tx), t("link_decision"))));
}

function switchRow(r) {
  const td = el("td", { colspan: "7" }, t("switch_row", { version: r.version }), " ");
  td.append(link(txUrl("base-sepolia", r.origin.tx), t("link_publish")), " · ",
    link(txUrl("lasna", r.rvm.tx), t("link_switch")), " · ",
    link(txUrl("base-sepolia", r.callback.tx), t("link_confirm")));
  return el("tr", { class: "switch" }, td);
}

function renderLedger() {
  const loops = feeLoops();
  const decisions = S.live.records.filter((r) => r.kind === "swap");
  renderStrip(decisions, loops);
  $("rows").replaceChildren(...S.live.records.map((r) => (r.kind === "model" ? switchRow(r) : decisionRow(r, loops))));
  $("table-note").textContent = t("table_note", { bits: S.cfg.model.frac_bits });
  $("recorded").textContent = t("recorded", { date: fmtDate(S.live.generated_at) });
}

// ---- live reads (Base Sepolia, read-only) ----

async function rpc(url, method, params) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), S.reads.timeout_ms);
  try {
    const r = await fetch(url, {
      method: "POST", signal: ctl.signal, headers: { "content-type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const j = await r.json();
    if (j.error) throw new Error(j.error.message || "rpc error");
    return j.result;
  } finally { clearTimeout(timer); }
}

async function readChain() {
  const chain = S.cfg.chains[S.reads.chain];
  const urls = [chain.rpc, ...(chain.rpc_fallback || [])];
  let last;
  for (const url of urls) {
    try {
      const block = await rpc(url, "eth_blockNumber", []);
      const out = { block: parseInt(block, 16) };
      for (const c of S.reads.calls) {
        const to = S.dep.contracts[c.contract].address;
        out[c.key] = await rpc(url, "eth_call", [{ to, data: c.selector }, block]);
      }
      return out;
    } catch (e) { last = e; }
  }
  throw last || new Error("no rpc");
}

function recordedState() {
  const fees = S.live.loops.filter((lp) => lp.kind === "fee");
  const lastFee = fees[fees.length - 1];
  const sw = S.live.records.filter((r) => r.kind === "model").pop();
  return { tier: lastFee.tier, fee: lastFee.fee_bps, decision: lastFee.decision, version: sw.version, hash: sw.sha256 };
}

function renderNow() {
  const n = S.now;
  if (!n) return;
  $("now-tier").replaceChildren(chip(n.tier));
  $("now-fee").textContent = `${n.fee} bps`;
  const dec = $("now-decision");
  dec.replaceChildren(document.getElementById(`d-${n.decision}`) ? link(`#d-${n.decision}`, `#${n.decision}`) : `#${n.decision}`);
  const reg = S.dep.contracts.registry.address;
  $("now-model").replaceChildren(link(addrUrl("base-sepolia", reg), `v${n.version}`),
    el("span", { class: "hash", title: n.hash, text: `${n.hash.slice(0, 10)}…${n.hash.slice(-6)}` }));
  const st = $("now-status");
  st.dataset.state = n.live ? "live" : "failed";
  st.textContent = n.live ? t("now_live", { block: n.block.toLocaleString("en") })
    : t("now_failed", { error: n.error, date: fmtDate(S.live.generated_at) });
}

async function loadNow() {
  try {
    const r = await readChain();
    S.now = { live: true, block: r.block, tier: Number(BigInt(r.tier)), fee: Number(BigInt(r.fee)),
      decision: Number(BigInt(r.decision)), version: Number(BigInt(r.version)), hash: r.hash };
  } catch (e) {
    S.now = { live: false, error: e.name === "AbortError" ? "timeout" : e.message, ...recordedState() };
  }
  renderNow();
}

// ---- language ----

function applyText() {
  document.documentElement.lang = S.lang;
  document.title = t("title");
  for (const n of document.querySelectorAll("[data-t]")) n.textContent = t(n.dataset.t);
  if (S.live) renderLedger();
  renderNow();
}

async function main() {
  S.reads = await getJSON("reads.json");
  S.text = await getJSON(S.reads.sources.text);
  S.lang = pickLang();
  applyText();
  $("lang").addEventListener("click", () => {
    S.lang = S.lang === "en" ? "ms" : "en";
    localStorage.setItem("saraf-lang", S.lang);
    applyText();
  });
  try {
    [S.cfg, S.dep, S.live] = await Promise.all(["config", "deployment", "live"].map((k) => getJSON(S.reads.sources[k])));
  } catch (e) {
    const st = $("load-status");
    st.removeAttribute("data-t");
    $("now-status").removeAttribute("data-t");
    st.dataset.state = "failed";
    st.textContent = t("load_failed", { error: e.message });
    $("now-status").textContent = "";
    return;
  }
  $("load-status").textContent = "";
  $("load-status").removeAttribute("data-t");
  $("repo-link").href = S.cfg.submission.repo_url;
  renderLedger();
  await loadNow();
}

main();
