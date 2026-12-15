/* DealDesk — Interactive Buy-Box Explorer, SBA 7(a) Modeler & Optional AES-GCM Decryption */

const state = {
  payload: null,
  filtered: [],
  pageSize: 30,
  visibleCount: 30,
  activeView: "explorer",
  activeAsset: "all",
  activeSourceTier: "all",
  selectedDeal: null,
  encryptedEnvelope: null,
};

const ASSET_LABELS = {
  main_street: "Main Street",
  ecommerce: "eCommerce",
  amazon_fba: "Amazon FBA",
  saas: "SaaS",
  content_media: "Content & Media",
  cre_business: "Real Estate + Biz",
  route: "Distribution Route",
  franchise_resale: "Franchise Resale",
  lower_middle_market: "Lower Middle Market",
};

const TIER_LABELS = {
  strong_buy: "Strong",
  promising: "Good",
  watchlist: "Watch",
  pass: "Pass",
  incomplete: "Partial",
};

function fmtCurrency(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  const n = Number(val);
  if (Math.abs(n) >= 1_000_000) return `$${(n / 1_000_000).toFixed(2)}M`;
  if (Math.abs(n) >= 1_000) return `$${Math.round(n / 1_000).toLocaleString()}K`;
  return `$${Math.round(n).toLocaleString()}`;
}

function fmtExactCurrency(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  return "$" + Math.round(Number(val)).toLocaleString();
}

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function b64ToBytes(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function decryptEnvelope(env, passphrase) {
  const enc = new TextEncoder();
  const baseKey = await crypto.subtle.importKey(
    "raw",
    enc.encode(passphrase),
    "PBKDF2",
    false,
    ["deriveKey"]
  );
  const aesKey = await crypto.subtle.deriveKey(
    {
      name: "PBKDF2",
      salt: b64ToBytes(env.salt),
      iterations: env.iterations || 250000,
      hash: "SHA-256",
    },
    baseKey,
    { name: "AES-GCM", length: 256 },
    false,
    ["decrypt"]
  );
  const plainBuf = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: b64ToBytes(env.iv) },
    aesKey,
    b64ToBytes(env.ciphertext)
  );
  return JSON.parse(new TextDecoder().decode(plainBuf));
}

async function loadData() {
  // Support inline preloaded data for self-contained HTML artifact mode
  if (window.__PRELOADED_DEALS__) {
    initApp(window.__PRELOADED_DEALS__);
    return;
  }

  // First try plaintext deals.json; if absent, fall back to encrypted deals.enc.json
  try {
    const res = await fetch("data/deals.json", { cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      initApp(data);
      return;
    }
  } catch (_) {
    // Fall through to encrypted check
  }

  try {
    const encRes = await fetch("data/deals.enc.json", { cache: "no-store" });
    if (encRes.ok) {
      state.encryptedEnvelope = await encRes.json();
      document.getElementById("unlock-overlay").classList.remove("hidden");
      document.getElementById("unlock-input").focus();
      return;
    }
  } catch (_) {
    // Fall through to error
  }

  document.getElementById("deal-list").innerHTML =
    `<div class="empty-state">No dataset found in <code>site/data/deals.json</code>. Run <code>python3 -m aggregator.cli sync</code> to populate live listings.</div>`;
}

function initApp(payload) {
  state.payload = payload;

  // Header sync time
  const syncedDate = payload.generated_at ? new Date(payload.generated_at) : null;
  document.getElementById("last-synced").textContent = syncedDate
    ? syncedDate.toLocaleString(undefined, { month: "short", day: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" })
    : "—";

  // KPIs
  const stats = payload.stats || {};
  document.getElementById("kpi-total").textContent = (stats.total_listings ?? 0).toLocaleString();
  const liveConns = (payload.connectors || []).filter((c) => c.status === "live");
  document.getElementById("kpi-sources-summary").textContent =
    `${liveConns.length} live API${liveConns.length === 1 ? "" : "s"} · ${stats.duplicates_merged || 0} dups merged`;
  document.getElementById("kpi-recommended").textContent = (stats.recommended_count ?? 0).toLocaleString();
  document.getElementById("kpi-strong-buy").textContent = `${stats.strong_buy_count ?? 0} strong buy (78+)`;
  document.getElementById("kpi-sba").textContent = (stats.sba_feasible_count ?? 0).toLocaleString();
  document.getElementById("kpi-multiple").textContent = stats.median_multiple ? `${stats.median_multiple}×` : "—";
  document.getElementById("kpi-median-price").textContent = `Median asking: ${fmtCurrency(stats.median_asking_price)}`;
  document.getElementById("kpi-drops").textContent = (stats.price_cuts_count ?? 0).toLocaleString();
  document.getElementById("nav-drops-count").textContent = stats.price_cuts_count ?? 0;

  // Populate state dropdown dynamically
  const stateSelect = document.getElementById("filter-state");
  const states = new Set();
  for (const l of payload.listings || []) {
    if (l.state && l.state.length === 2) states.add(l.state.toUpperCase());
  }
  [...states].sort().forEach((st) => {
    const opt = document.createElement("option");
    opt.value = st;
    opt.textContent = st;
    stateSelect.appendChild(opt);
  });

  applyFilters();
  renderPriceDropsView();
  renderBenchmarksView();
  renderSourcesView();
}

function applyFilters() {
  if (!state.payload) return;
  const q = document.getElementById("filter-search").value.trim().toLowerCase();
  const src = document.getElementById("filter-source").value;
  const loc = document.getElementById("filter-state").value;
  const minPrice = Number(document.getElementById("filter-min-price").value) || 0;
  const maxPrice = Number(document.getElementById("filter-max-price").value) || Infinity;
  const minCf = Number(document.getElementById("filter-min-cf").value) || 0;
  const maxMult = Number(document.getElementById("filter-max-mult").value) || Infinity;
  const minDscr = Number(document.getElementById("filter-min-dscr").value) || 0;
  const onlyRec = document.getElementById("toggle-recommended").checked;
  const onlySba = document.getElementById("toggle-sba").checked;
  const onlyDrops = document.getElementById("toggle-drops").checked;
  const onlyVerified = document.getElementById("toggle-verified").checked;
  const sortBy = document.getElementById("sort-select").value;

  const list = (state.payload.listings || []).filter((l) => {
    if (state.activeAsset !== "all" && l.asset_class !== state.activeAsset) return false;
    if (src !== "all" && l.primary_source !== src) return false;
    if (loc === "REMOTE" && !l.is_remote) return false;
    if (loc !== "all" && loc !== "REMOTE" && (l.state || "").toUpperCase() !== loc) return false;

    if (minPrice > 0 && (!l.asking_price || l.asking_price < minPrice)) return false;
    if (maxPrice < Infinity && (!l.asking_price || l.asking_price > maxPrice)) return false;
    if (minCf > 0 && (!l.cash_flow || l.cash_flow < minCf)) return false;
    if (maxMult < Infinity && (!l.asking_multiple || l.asking_multiple > maxMult)) return false;

    const dscr = l.score?.sba?.dscr ?? 0;
    if (minDscr > 0 && dscr < minDscr) return false;
    if (onlyRec && (!l.score || l.score.total_score < 64)) return false;
    if (onlySba && !l.score?.sba?.sba_feasible) return false;
    if (onlyDrops && !(l.price_change && l.price_change.pct_change < 0)) return false;
    if (onlyVerified && !["curated_audited", "payment_api_verified"].includes(l.verification_level)) return false;

    if (q) {
      const hay = [
        l.title,
        l.sector,
        l.sub_industry,
        l.state,
        l.city,
        ...(l.niches || []),
        ...(l.monetizations || []),
        ...(l.sources || []).map((s) => s.broker_site || s.source_name),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  list.sort((a, b) => {
    switch (sortBy) {
      case "mult_asc":
        return (a.asking_multiple ?? 999) - (b.asking_multiple ?? 999);
      case "dscr_desc":
        return (b.score?.sba?.dscr ?? -1) - (a.score?.sba?.dscr ?? -1);
      case "drop_desc":
        return (a.price_change?.pct_change ?? 0) - (b.price_change?.pct_change ?? 0);
      case "cf_desc":
        return (b.cash_flow ?? -1) - (a.cash_flow ?? -1);
      case "price_asc":
        return (a.asking_price ?? 1e12) - (b.asking_price ?? 1e12);
      case "price_desc":
        return (b.asking_price ?? -1) - (a.asking_price ?? -1);
      case "age_asc":
        return (a.observed_age_days ?? 99999) - (b.observed_age_days ?? 99999);
      case "score_desc":
      default:
        return (b.score?.total_score ?? 0) - (a.score?.total_score ?? 0);
    }
  });

  state.filtered = list;
  state.visibleCount = state.pageSize;
  renderDealList();
}

function renderDealCardHTML(l) {
  const score = l.score || { total_score: 0, tier: "incomplete", highlights: [], red_flags: [] };
  const sba = score.sba;
  const location = l.is_remote
    ? `Online / ${l.country || "Global"}`
    : [l.city, l.state].filter(Boolean).join(", ") || l.country || "US";

  const brokerLabel = l.sources?.[0]?.broker_site || l.primary_source;
  const ageText = l.observed_age_days !== null && l.observed_age_days !== undefined ? `${l.observed_age_days}d listed` : "";
  const multDiff = score.multiple_vs_benchmark_pct;
  let multSub = `vs ${score.benchmark_multiple?.toFixed(2) ?? "—"}× avg`;
  let multClass = "";
  if (multDiff !== null && multDiff !== undefined) {
    if (multDiff <= -10) {
      multSub = `${Math.abs(multDiff).toFixed(0)}% below ${score.benchmark_multiple}× avg`;
      multClass = "good";
    } else if (multDiff >= 20) {
      multSub = `+${multDiff.toFixed(0)}% above ${score.benchmark_multiple}× avg`;
      multClass = "warn";
    }
  }

  const dscrVal = sba?.dscr ? `${sba.dscr.toFixed(2)}×` : "—";
  const dscrClass = sba?.dscr ? (sba.dscr >= 1.25 ? "good" : "warn") : "";
  const dscrSub = sba?.cash_on_cash_roi_pct !== null && sba?.cash_on_cash_roi_pct !== undefined
    ? `${Math.round(sba.cash_on_cash_roi_pct)}% CoC ROI`
    : "Est. SBA 7(a)";

  const priceExtra = l.price_change && l.price_change.pct_change < 0
    ? `<span class="strike-price">${fmtCurrency(l.price_change.from_price)}</span>`
    : "";

  const dropPill = l.price_change && l.price_change.pct_change < 0
    ? `<span class="meta-pill drop-pill">${l.price_change.pct_change.toFixed(1)}% cut</span>`
    : "";

  const verifiedPill = ["curated_audited", "payment_api_verified"].includes(l.verification_level)
    ? `<span class="meta-pill verified-pill">Vetted</span>`
    : "";

  const posTags = (score.highlights || [])
    .slice(0, 4)
    .map((h) => `<span class="signal-tag pos">${esc(h)}</span>`)
    .join("");
  const negTags = (score.red_flags || [])
    .slice(0, 2)
    .map((f) => `<span class="signal-tag neg">${esc(f)}</span>`)
    .join("");

  return `
    <article class="deal-card" role="listitem" tabindex="0" data-deal-id="${esc(l.canonical_id)}">
      <div class="score-badge tier-${esc(score.tier)}" title="Deal Attractiveness Score">
        <span class="score-num">${Math.round(score.total_score)}</span>
        <span class="score-tier">${esc(TIER_LABELS[score.tier] || score.tier)}</span>
      </div>
      <div class="deal-main">
        <div class="deal-top">
          <div>
            <h3 class="deal-title">${esc(l.title)}</h3>
            <div class="deal-meta-row">
              <span class="meta-pill">${esc(ASSET_LABELS[l.asset_class] || l.asset_class)}</span>
              <span class="meta-pill source-pill">${esc(brokerLabel)}</span>
              ${verifiedPill}
              ${dropPill}
              <span>${esc(location)}</span>
              <span>· ${esc(l.sub_industry)}</span>
              ${ageText ? `<span>· ${esc(ageText)}</span>` : ""}
            </div>
          </div>
        </div>

        <div class="deal-financials">
          <div class="fin-cell">
            <span class="fin-label">Asking Price</span>
            <span class="fin-val">${fmtCurrency(l.asking_price)}${priceExtra}</span>
            <span class="fin-sub">${sba ? `10% down: ${fmtCurrency(sba.down_payment)}` : "—"}</span>
          </div>
          <div class="fin-cell">
            <span class="fin-label">Annual ${esc(l.cash_flow_type || "SDE")}</span>
            <span class="fin-val">${fmtCurrency(l.cash_flow)}</span>
            <span class="fin-sub">${l.profit_margin_pct ? `${l.profit_margin_pct}% margin` : "Margin n/a"}</span>
          </div>
          <div class="fin-cell">
            <span class="fin-label">Gross Revenue</span>
            <span class="fin-val">${fmtCurrency(l.gross_revenue)}</span>
            <span class="fin-sub">${l.revenue_multiple ? `${l.revenue_multiple}× rev` : "—"}</span>
          </div>
          <div class="fin-cell">
            <span class="fin-label">Earnings Multiple</span>
            <span class="fin-val">${l.asking_multiple ? `${l.asking_multiple.toFixed(2)}×` : "—"}</span>
            <span class="fin-sub ${multClass}">${esc(multSub)}</span>
          </div>
          <div class="fin-cell">
            <span class="fin-label">SBA 7(a) DSCR</span>
            <span class="fin-val">${dscrVal}</span>
            <span class="fin-sub ${dscrClass}">${esc(dscrSub)}</span>
          </div>
        </div>

        ${posTags || negTags ? `<div class="deal-signals">${posTags}${negTags}</div>` : ""}
      </div>
    </article>
  `;
}

function renderDealList() {
  const container = document.getElementById("deal-list");
  const slice = state.filtered.slice(0, state.visibleCount);

  document.getElementById("visible-count").textContent = slice.length.toLocaleString();
  document.getElementById("filtered-count").textContent = state.filtered.length.toLocaleString();

  if (slice.length === 0) {
    container.innerHTML = `<div class="empty-state">No businesses match your current buy-box filters. Try relaxing max multiple, minimum DSCR, or price range.</div>`;
  } else {
    container.innerHTML = slice.map(renderDealCardHTML).join("");
  }

  const pag = document.getElementById("pagination-bar");
  const btn = document.getElementById("btn-load-more");
  if (state.visibleCount < state.filtered.length) {
    pag.classList.remove("hidden");
    btn.textContent = `Load More (${state.filtered.length - state.visibleCount} remaining)`;
  } else {
    pag.classList.add("hidden");
  }
}

function renderPriceDropsView() {
  const drops = (state.payload.listings || [])
    .filter((l) => l.price_change && l.price_change.pct_change < 0)
    .sort((a, b) => a.price_change.pct_change - b.price_change.pct_change);

  const container = document.getElementById("drops-list");
  if (!drops.length) {
    container.innerHTML = `<div class="empty-state">No verified price cuts in the current snapshot.</div>`;
    return;
  }
  container.innerHTML = drops.map(renderDealCardHTML).join("");
}

function renderBenchmarksView() {
  const counts = {};
  for (const l of state.payload.listings || []) {
    counts[l.sector] = (counts[l.sector] || 0) + 1;
  }
  const tbody = document.getElementById("benchmarks-tbody");
  tbody.innerHTML = (state.payload.benchmarks || [])
    .map(
      (b) => `
      <tr>
        <td><strong>${esc(b.sector)}</strong></td>
        <td class="num">${Number(b.earnings_multiple).toFixed(2)}×</td>
        <td class="num">${Number(b.revenue_multiple).toFixed(2)}×</td>
        <td class="num">${fmtExactCurrency(b.median_sale_price)}</td>
        <td class="num">${(counts[b.sector] || 0).toLocaleString()}</td>
      </tr>
    `
    )
    .join("");
}

function renderSourcesView() {
  const grid = document.getElementById("connector-status-grid");
  grid.innerHTML = (state.payload.connectors || [])
    .map((c) => {
      const cls = c.status === "live" ? "status-live" : c.status === "requires_api_key" ? "status-key" : "status-err";
      const label = c.status === "live" ? "Live API" : c.status === "requires_api_key" ? "API Key Needed" : "Error";
      return `
        <div class="connector-card">
          <div class="connector-head">
            <span class="connector-name">${esc(c.source_name)}</span>
            <span class="status-dot ${cls}">${label}</span>
          </div>
          <div class="kpi-sub">Fetched <strong class="mono">${(c.fetched_count || 0).toLocaleString()}</strong> listings${c.total_matching_upstream ? ` (${c.total_matching_upstream.toLocaleString()} upstream)` : ""}</div>
          ${c.note ? `<div class="kpi-sub" style="margin-top:4px">${esc(c.note)}</div>` : ""}
        </div>
      `;
    })
    .join("");

  renderSourcesTable();
}

function renderSourcesTable() {
  const tier = state.activeSourceTier;
  const rows = (state.payload.catalog || []).filter((s) => tier === "all" || s.priority_tier === tier);
  const tbody = document.getElementById("sources-tbody");
  tbody.innerHTML = rows
    .map(
      (s) => `
      <tr>
        <td><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)}</a></td>
        <td><span class="meta-pill ${s.priority_tier === "P0" ? "verified-pill" : ""}">${esc(s.priority_tier)}</span></td>
        <td>${esc(s.category.replace(/_/g, " "))}</td>
        <td>${esc((s.region || []).join(", "))}</td>
        <td><code class="mono" style="font-size:11.5px">${esc(s.access_method)}</code></td>
        <td>${esc((s.buyer_fee_model || "").replace(/_/g, " "))}</td>
        <td style="max-width:340px;color:var(--ink-secondary)">${esc(s.notes || s.syndication_overlap || "")}</td>
      </tr>
    `
    )
    .join("");
}

/* Underwriting Drawer & Live SBA Calculator */
function openDrawer(canonicalId) {
  const deal = (state.payload.listings || []).find((l) => l.canonical_id === canonicalId);
  if (!deal) return;
  state.selectedDeal = deal;
  const score = deal.score || { total_score: 0, tier: "incomplete" };

  document.getElementById("drawer-badges").innerHTML = `
    <span class="meta-pill tier-${esc(score.tier)}">Score ${Math.round(score.total_score)} / 100 · ${esc(TIER_LABELS[score.tier] || score.tier)}</span>
    <span class="meta-pill">${esc(ASSET_LABELS[deal.asset_class] || deal.asset_class)}</span>
    <span class="meta-pill">${esc(deal.sub_industry)}</span>
    ${deal.price_change ? `<span class="meta-pill drop-pill">Price Cut ${deal.price_change.pct_change.toFixed(1)}%</span>` : ""}
  `;
  document.getElementById("drawer-title").textContent = deal.title;
  const loc = deal.is_remote
    ? `Online / ${deal.country || "Global"}`
    : [deal.city, deal.state, deal.country].filter(Boolean).join(", ");
  document.getElementById("drawer-meta").textContent = [
    loc,
    deal.years_in_business ? `${deal.years_in_business} yrs operating` : null,
    deal.hours_worked_per_week !== null && deal.hours_worked_per_week !== undefined ? `${deal.hours_worked_per_week} hrs/wk owner time` : null,
    deal.observed_age_label || null,
  ]
    .filter(Boolean)
    .join(" · ");

  document.getElementById("drawer-metrics").innerHTML = `
    <div class="drawer-metric">
      <div class="fin-label">Asking Price</div>
      <div class="fin-val">${fmtExactCurrency(deal.asking_price)}</div>
    </div>
    <div class="drawer-metric">
      <div class="fin-label">Annual ${esc(deal.cash_flow_type || "SDE")}</div>
      <div class="fin-val">${fmtExactCurrency(deal.cash_flow)}</div>
    </div>
    <div class="drawer-metric">
      <div class="fin-label">Gross Revenue</div>
      <div class="fin-val">${fmtExactCurrency(deal.gross_revenue)}</div>
    </div>
    <div class="drawer-metric">
      <div class="fin-label">Multiple vs Peer</div>
      <div class="fin-val">${deal.asking_multiple ? `${deal.asking_multiple.toFixed(2)}×` : "—"} <span class="fin-sub">/ ${score.benchmark_multiple}×</span></div>
    </div>
  `;

  // Score breakdown bars
  const bars = [
    ["Valuation vs Peer", score.valuation_score, 25, "good"],
    ["SBA 7(a) Financeability", score.financeability_score, 25, "good"],
    ["Business Quality", score.quality_score, 25, ""],
    ["Market Momentum", score.momentum_score, 15, ""],
    ["Data Transparency", score.transparency_bonus, 10, ""],
  ];
  let barsHtml = bars
    .map(([label, val, max, cls]) => {
      const pct = Math.min(100, Math.max(0, ((val || 0) / max) * 100));
      return `
        <div class="score-bar-row">
          <span>${label}</span>
          <div class="bar-track"><div class="bar-fill ${cls}" style="width:${pct}%"></div></div>
          <span class="mono" style="text-align:right">${(val || 0).toFixed(1)}/${max}</span>
        </div>
      `;
    })
    .join("");
  if (score.risk_penalty && score.risk_penalty < 0) {
    barsHtml += `
      <div class="score-bar-row">
        <span style="color:var(--crimson)">Red-Flag Penalty</span>
        <div class="bar-track"><div class="bar-fill warn" style="width:${Math.min(100, Math.abs(score.risk_penalty) * 4)}%"></div></div>
        <span class="mono" style="text-align:right;color:var(--crimson)">${score.risk_penalty.toFixed(1)}</span>
      </div>
    `;
  }
  document.getElementById("drawer-score-bars").innerHTML = barsHtml;

  document.getElementById("drawer-highlights").innerHTML =
    (score.highlights || []).length
      ? score.highlights.map((h) => `<li>${esc(h)}</li>`).join("")
      : `<li style="color:var(--ink-muted)">No standout positive signals detected</li>`;

  document.getElementById("drawer-flags").innerHTML =
    (score.red_flags || []).length
      ? score.red_flags.map((f) => `<li>${esc(f)}</li>`).join("")
      : `<li style="color:var(--ink-muted)">No automated red flags detected</li>`;

  // Populate live SBA modeler inputs
  document.getElementById("calc-price").value = deal.asking_price ? Math.round(deal.asking_price) : "";
  document.getElementById("calc-cf").value = deal.cash_flow ? Math.round(deal.cash_flow) : "";
  document.getElementById("calc-down").value = 10;
  document.getElementById("calc-seller").value = 10;
  document.getElementById("calc-rate").value = 10.25;
  document.getElementById("calc-salary").value = 0;
  recalcSBA();

  // Narrative
  const narSec = document.getElementById("drawer-narrative-section");
  if (deal.summary || (deal.opportunities || []).length || (deal.risks || []).length) {
    narSec.classList.remove("hidden");
    document.getElementById("drawer-summary").textContent = deal.summary || "";
    const oppHtml = (deal.opportunities || []).length
      ? `<div><h4>Stated Opportunities</h4><ul class="signal-list positive">${deal.opportunities.map((o) => `<li>${esc(o)}</li>`).join("")}</ul></div>`
      : "";
    const riskHtml = (deal.risks || []).length
      ? `<div><h4>Stated Risks</h4><ul class="signal-list warning">${deal.risks.map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div>`
      : "";
    document.getElementById("drawer-opps-risks").innerHTML = oppHtml + riskHtml;
  } else {
    narSec.classList.add("hidden");
  }

  // Sources
  document.getElementById("drawer-sources").innerHTML = (deal.sources || [])
    .map(
      (s, i) => `
      <a class="source-link-card" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">
        <div>
          <strong>${esc(s.source_name)}</strong>
          <div class="kpi-sub">${i === 0 ? "Lowest-fee primary link · " : ""}Buyer fee: ${s.buyer_fee_pct_est ? `~${s.buyer_fee_pct_est}%` : "$0 (free to buyer)"}</div>
        </div>
        <span class="btn-secondary">Open Listing ↗</span>
      </a>
    `
    )
    .join("");

  document.getElementById("drawer-backdrop").classList.remove("hidden");
  document.getElementById("deal-drawer").classList.remove("hidden");
  document.body.style.overflow = "hidden";
}

function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.add("hidden");
  document.getElementById("deal-drawer").classList.add("hidden");
  document.body.style.overflow = "";
}

function annualPayment(principal, rateDecimal, years) {
  if (principal <= 0 || years <= 0) return 0;
  const n = years * 12;
  const r = rateDecimal / 12;
  if (r === 0) return (principal / n) * 12;
  const m = (principal * (r * Math.pow(1 + r, n))) / (Math.pow(1 + r, n) - 1);
  return m * 12;
}

function recalcSBA() {
  const price = Number(document.getElementById("calc-price").value) || 0;
  const cf = Number(document.getElementById("calc-cf").value) || 0;
  const downPct = (Number(document.getElementById("calc-down").value) || 0) / 100;
  const sellerPct = (Number(document.getElementById("calc-seller").value) || 0) / 100;
  const sbaRate = (Number(document.getElementById("calc-rate").value) || 10.25) / 100;
  const salary = Number(document.getElementById("calc-salary").value) || 0;

  const down = price * downPct;
  const sellerNote = price * sellerPct;
  const sbaLoan = Math.max(0, price - down - sellerNote);
  const annualDebt = annualPayment(sbaLoan, sbaRate, 10) + annualPayment(sellerNote, 0.07, 10);
  const monthlyDebt = annualDebt / 12;
  const availCf = Math.max(0, cf - salary);
  const dscr = annualDebt > 0 && cf > 0 ? availCf / annualDebt : null;
  const netCash = cf > 0 ? availCf - annualDebt : null;
  const coc = netCash !== null && down > 0 ? (netCash / down) * 100 : null;

  const dscrColor = dscr === null ? "" : dscr >= 1.25 ? "color:var(--emerald)" : "color:var(--crimson)";
  const cashColor = netCash === null ? "" : netCash >= 0 ? "color:var(--emerald)" : "color:var(--crimson)";

  document.getElementById("calc-outputs").innerHTML = `
    <div>
      <div class="fin-label">Cash Down</div>
      <div class="fin-val">${fmtExactCurrency(down)}</div>
      <div class="fin-sub">SBA Loan: ${fmtCurrency(sbaLoan)}</div>
    </div>
    <div>
      <div class="fin-label">Monthly Debt</div>
      <div class="fin-val">${fmtExactCurrency(monthlyDebt)}</div>
      <div class="fin-sub">${fmtCurrency(annualDebt)}/yr</div>
    </div>
    <div>
      <div class="fin-label">Modeled DSCR</div>
      <div class="fin-val" style="${dscrColor}">${dscr !== null ? `${dscr.toFixed(2)}×` : "—"}</div>
      <div class="fin-sub">${dscr !== null ? (dscr >= 1.25 ? "SBA Bankable" : "Below 1.25× floor") : "Enter SDE"}</div>
    </div>
    <div>
      <div class="fin-label">Free Cash / Yr</div>
      <div class="fin-val" style="${cashColor}">${netCash !== null ? fmtExactCurrency(netCash) : "—"}</div>
      <div class="fin-sub">${coc !== null ? `${Math.round(coc)}% Cash-on-Cash` : "—"}</div>
    </div>
  `;
}

function exportFilteredCSV() {
  const cols = [
    "canonical_id",
    "score",
    "tier",
    "title",
    "asset_class",
    "sector",
    "sub_industry",
    "state",
    "asking_price",
    "cash_flow",
    "gross_revenue",
    "asking_multiple",
    "benchmark_multiple",
    "sba_dscr",
    "price_cut_pct",
    "primary_url",
  ];
  const lines = [cols.join(",")];
  for (const l of state.filtered) {
    const row = [
      l.canonical_id,
      l.score?.total_score ?? "",
      l.score?.tier ?? "",
      `"${String(l.title || "").replace(/"/g, '""')}"`,
      l.asset_class,
      `"${String(l.sector || "").replace(/"/g, '""')}"`,
      `"${String(l.sub_industry || "").replace(/"/g, '""')}"`,
      l.state || (l.is_remote ? "REMOTE" : ""),
      l.asking_price ?? "",
      l.cash_flow ?? "",
      l.gross_revenue ?? "",
      l.asking_multiple ?? "",
      l.score?.benchmark_multiple ?? "",
      l.score?.sba?.dscr ?? "",
      l.price_change?.pct_change ?? "",
      l.primary_url,
    ];
    lines.push(row.join(","));
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `dealdesk-export-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
}

/* Wire Events */
document.addEventListener("DOMContentLoaded", () => {
  // Navigation tabs
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".nav-tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".view-section").forEach((v) => v.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`view-${btn.dataset.view}`).classList.add("active");
      state.activeView = btn.dataset.view;
    });
  });

  // Asset chips
  document.querySelectorAll("#asset-class-chips .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll("#asset-class-chips .chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      state.activeAsset = chip.dataset.asset;
      applyFilters();
    });
  });

  // Source tier filter chips
  document.querySelectorAll(".sources-filter-bar .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".sources-filter-bar .chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      state.activeSourceTier = chip.dataset.tier;
      renderSourcesTable();
    });
  });

  // Filter inputs
  [
    "filter-search",
    "filter-source",
    "filter-state",
    "filter-min-price",
    "filter-max-price",
    "filter-min-cf",
    "filter-max-mult",
    "toggle-recommended",
    "toggle-sba",
    "toggle-drops",
    "toggle-verified",
    "sort-select",
  ].forEach((id) => {
    const el = document.getElementById(id);
    el.addEventListener("input", applyFilters);
    el.addEventListener("change", applyFilters);
  });

  const dscrRange = document.getElementById("filter-min-dscr");
  dscrRange.addEventListener("input", () => {
    const v = Number(dscrRange.value);
    document.getElementById("dscr-label").textContent = v > 0 ? `≥ ${v.toFixed(2)}×` : "Any";
    applyFilters();
  });

  document.getElementById("btn-reset-filters").addEventListener("click", () => {
    document.getElementById("filter-search").value = "";
    document.getElementById("filter-source").value = "all";
    document.getElementById("filter-state").value = "all";
    document.getElementById("filter-min-price").value = "";
    document.getElementById("filter-max-price").value = "";
    document.getElementById("filter-min-cf").value = "";
    document.getElementById("filter-max-mult").value = "";
    document.getElementById("filter-min-dscr").value = "0";
    document.getElementById("dscr-label").textContent = "Any";
    document.getElementById("toggle-recommended").checked = false;
    document.getElementById("toggle-sba").checked = false;
    document.getElementById("toggle-drops").checked = false;
    document.getElementById("toggle-verified").checked = false;
    document.getElementById("sort-select").value = "score_desc";
    state.activeAsset = "all";
    document.querySelectorAll("#asset-class-chips .chip").forEach((c) => c.classList.toggle("active", c.dataset.asset === "all"));
    applyFilters();
  });

  document.getElementById("btn-load-more").addEventListener("click", () => {
    state.visibleCount += state.pageSize;
    renderDealList();
  });

  document.getElementById("btn-export-csv").addEventListener("click", exportFilteredCSV);

  // Deal card click delegation (both explorer and price drops)
  ["deal-list", "drops-list"].forEach((listId) => {
    const el = document.getElementById(listId);
    el.addEventListener("click", (e) => {
      const card = e.target.closest(".deal-card");
      if (card) openDrawer(card.dataset.dealId);
    });
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        const card = e.target.closest(".deal-card");
        if (card) {
          e.preventDefault();
          openDrawer(card.dataset.dealId);
        }
      }
    });
  });

  // Drawer controls
  document.getElementById("btn-close-drawer").addEventListener("click", closeDrawer);
  document.getElementById("drawer-backdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });

  ["calc-price", "calc-cf", "calc-down", "calc-seller", "calc-rate", "calc-salary"].forEach((id) => {
    document.getElementById(id).addEventListener("input", recalcSBA);
  });

  document.getElementById("btn-offer-10off").addEventListener("click", () => {
    if (state.selectedDeal?.asking_price) {
      document.getElementById("calc-price").value = Math.round(state.selectedDeal.asking_price * 0.9);
      recalcSBA();
    }
  });

  // Unlock form for encrypted deployments
  document.getElementById("unlock-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const pass = document.getElementById("unlock-input").value;
    const errEl = document.getElementById("unlock-error");
    errEl.classList.add("hidden");
    try {
      const decrypted = await decryptEnvelope(state.encryptedEnvelope, pass);
      document.getElementById("unlock-overlay").classList.add("hidden");
      initApp(decrypted);
    } catch (_) {
      errEl.textContent = "Incorrect passphrase or corrupted encrypted payload.";
      errEl.classList.remove("hidden");
    }
  });

  loadData();
});
