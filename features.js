/**
 * features.js  —  DataLens Advanced Features
 * Provides: Drill-Down, Bookmarks, Calculated Columns
 * Loaded by web_dashboard.py via /features.js route
 * Depends on globals from web_dashboard: getPal, getPalA, gridCol, mutedCol,
 *   inkCol, bgCol, _rawRecords, chartRegistry, liveInstances, mkChart,
 *   buildCfg, regChart, toast, fmtN, addCard, renderDash, _filterOpts
 */

/* ================================================================
   UTILITY — wait for dashboard globals to be ready
   ================================================================ */
function featuresReady(fn) {
  if (typeof getPal === 'function' && typeof toast === 'function') { fn(); }
  else { setTimeout(() => featuresReady(fn), 120); }
}

featuresReady(() => {
  injectFeaturesUI();
  initBookmarks();
  initCalcCols();
  initDrillDown();
  console.log('[DataLens] features.js loaded — Drill-Down, Bookmarks, Calculated Columns ready.');
});

/* ================================================================
   INJECT UI  — adds Feature buttons to toolbar + panels to DOM
   ================================================================ */
function injectFeaturesUI() {
  // -- Toolbar buttons ------------------------------------------
  const toolbar = document.getElementById('toolbar');
  if (toolbar) {
    const sep = document.createElement('div');
    sep.style.cssText = 'width:1px;height:22px;background:var(--border);margin:0 4px;flex-shrink:0;';
    toolbar.appendChild(sep);

    const bkBtn = makeToolbarBtn('&#9873; Bookmarks', 'openBookmarks()');
    bkBtn.id = 'btn-bookmarks';
    toolbar.appendChild(bkBtn);

    const ccBtn = makeToolbarBtn('&#402; Calc Column', 'openCalcCols()');
    ccBtn.id = 'btn-calccols';
    toolbar.appendChild(ccBtn);
  }

  // -- Inject CSS -----------------------------------------------
  const style = document.createElement('style');
  style.textContent = `
/* ── FEATURES PANEL BASE ─────────────────────────────── */
.feat-overlay{
  position:fixed;inset:0;z-index:600;
  background:rgba(0,0,0,0.35);backdrop-filter:blur(3px);
  opacity:0;pointer-events:none;transition:opacity .25s;
  display:flex;align-items:center;justify-content:center;
}
.feat-overlay.open{opacity:1;pointer-events:all;}
.feat-panel{
  background:var(--bg2);border-radius:20px;
  border:1px solid var(--border);
  box-shadow:0 20px 60px rgba(0,0,0,.25);
  width:min(480px,92vw);max-height:80vh;
  display:flex;flex-direction:column;
  animation:panelIn .25s ease;
}
@keyframes panelIn{from{transform:translateY(20px) scale(.97);opacity:0}to{transform:none;opacity:1}}
.feat-head{
  display:flex;align-items:center;justify-content:space-between;
  padding:18px 22px 14px;
  border-bottom:1px solid var(--border);flex-shrink:0;
}
.feat-head h3{
  font-family:'Cormorant Garamond',serif;
  font-size:1.25rem;font-weight:600;color:var(--ink);
}
.feat-close{
  width:28px;height:28px;border-radius:8px;border:1px solid var(--border);
  background:var(--bg);cursor:pointer;font-size:1rem;
  display:flex;align-items:center;justify-content:center;
  color:var(--muted);transition:background .15s,color .15s;
}
.feat-close:hover{background:var(--accent);color:#fff;}
.feat-body{padding:18px 22px;overflow-y:auto;flex:1;}

/* ── BOOKMARKS ───────────────────────────────────────── */
.bk-list{display:flex;flex-direction:column;gap:8px;margin-bottom:14px;}
.bk-item{
  display:flex;align-items:center;gap:10px;
  padding:10px 14px;border-radius:12px;
  border:1px solid var(--border);background:var(--card);
  transition:background .13s;
}
.bk-item:hover{background:var(--border);}
.bk-name{flex:1;font-size:.85rem;font-weight:500;color:var(--ink);cursor:pointer;}
.bk-name:hover{color:var(--accent);}
.bk-meta{font-size:.7rem;color:var(--muted);}
.bk-del{cursor:pointer;color:var(--muted);font-size:.9rem;padding:2px 6px;border-radius:6px;transition:background .13s;}
.bk-del:hover{background:rgba(200,50,50,.15);color:#c00;}
.bk-save-row{display:flex;gap:8px;}
.bk-input{
  flex:1;padding:8px 12px;border-radius:10px;
  border:1px solid var(--border);background:var(--bg);
  font-size:.82rem;color:var(--ink);outline:none;
  font-family:'DM Sans',sans-serif;
}
.bk-save-btn{
  padding:8px 18px;border-radius:10px;border:none;cursor:pointer;
  background:linear-gradient(135deg,var(--accent),var(--accent2));
  color:#fff;font-size:.82rem;font-weight:500;
  font-family:'DM Sans',sans-serif;
  box-shadow:0 2px 10px rgba(0,0,0,.15);transition:transform .15s;
}
.bk-save-btn:hover{transform:translateY(-1px);}
.bk-empty{font-size:.82rem;color:var(--muted);text-align:center;padding:18px 0;}

/* ── CALCULATED COLUMNS ──────────────────────────────── */
.cc-list{display:flex;flex-direction:column;gap:7px;margin-bottom:14px;}
.cc-item{
  display:flex;align-items:center;gap:8px;
  padding:8px 12px;border-radius:10px;
  border:1px solid var(--border);background:var(--card);
  font-size:.78rem;color:var(--ink);
}
.cc-item .cc-del{cursor:pointer;color:var(--muted);margin-left:auto;padding:2px 6px;border-radius:6px;transition:background .13s;}
.cc-item .cc-del:hover{background:rgba(200,50,50,.15);color:#c00;}
.cc-form{display:flex;flex-direction:column;gap:10px;}
.cc-form label{font-size:.72rem;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);}
.cc-form input,.cc-form select{
  padding:8px 12px;border-radius:10px;
  border:1px solid var(--border);background:var(--bg);
  font-size:.82rem;color:var(--ink);outline:none;width:100%;
  font-family:'DM Sans',sans-serif;
}
.cc-hint{font-size:.73rem;color:var(--muted);line-height:1.5;padding:8px 12px;
  background:var(--border2);border-radius:8px;}
.cc-apply{
  padding:9px;border-radius:10px;border:none;cursor:pointer;width:100%;
  background:linear-gradient(135deg,var(--accent),var(--accent2));
  color:#fff;font-size:.84rem;font-weight:500;font-family:'DM Sans',sans-serif;
  box-shadow:0 2px 10px rgba(0,0,0,.15);transition:transform .15s;margin-top:4px;
}
.cc-apply:hover{transform:translateY(-1px);}

/* ── DRILL-DOWN PANEL ────────────────────────────────── */
#drill-overlay{
  position:fixed;inset:0;z-index:550;
  background:var(--bg);
  opacity:0;pointer-events:none;transition:opacity .3s;
  display:flex;flex-direction:column;
}
#drill-overlay.open{opacity:1;pointer-events:all;}
#drill-header{
  display:flex;align-items:center;gap:14px;flex-wrap:wrap;
  padding:18px 28px 14px;
  border-bottom:1px solid var(--border2);
  background:var(--card);backdrop-filter:blur(14px);flex-shrink:0;
}
#drill-title{font-family:'Cormorant Garamond',serif;font-size:1.3rem;font-weight:600;color:var(--ink);}
#drill-breadcrumb{font-size:.78rem;color:var(--muted);}
#drill-body{flex:1;padding:24px;overflow:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:18px;align-content:start;}
.drill-card{background:var(--card);backdrop-filter:blur(14px);border-radius:18px;padding:20px 22px;border:1px solid var(--border);box-shadow:var(--sh);}
.drill-card h4{font-size:.72rem;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin-bottom:12px;}
.drill-card .cw{height:220px;}.drill-card .cw canvas{width:100%!important;height:100%!important;}
`;
  document.head.appendChild(style);

  // -- Bookmark overlay -----------------------------------------
  document.body.insertAdjacentHTML('beforeend', `
<div class="feat-overlay" id="bk-overlay">
  <div class="feat-panel">
    <div class="feat-head">
      <h3>&#9873; Bookmarks</h3>
      <div class="feat-close" onclick="closeBookmarks()">&#10005;</div>
    </div>
    <div class="feat-body">
      <div class="bk-list" id="bk-list"></div>
      <div class="bk-save-row">
        <input class="bk-input" id="bk-name-input" placeholder="Name this view..." maxlength="40"/>
        <button class="bk-save-btn" onclick="saveBookmark()">Save</button>
      </div>
    </div>
  </div>
</div>

<div class="feat-overlay" id="cc-overlay">
  <div class="feat-panel">
    <div class="feat-head">
      <h3>&#402; Calculated Column</h3>
      <div class="feat-close" onclick="closeCalcCols()">&#10005;</div>
    </div>
    <div class="feat-body">
      <div class="cc-list" id="cc-list"></div>
      <div class="cc-form">
        <div>
          <label>New Column Name</label>
          <input id="cc-name" placeholder="e.g.  Profit_Margin"/>
        </div>
        <div>
          <label>Formula (use existing column names as variables)</label>
          <input id="cc-formula" placeholder="e.g.  Profit / Revenue * 100"/>
        </div>
        <div class="cc-hint" id="cc-cols-hint">Available columns will appear here after upload.</div>
        <button class="cc-apply" onclick="applyCalcCol()">&#10003; Add Column &amp; Re-analyse</button>
      </div>
    </div>
  </div>
</div>

<div id="drill-overlay">
  <div id="drill-header">
    <button onclick="closeDrillDown()" style="display:flex;align-items:center;gap:7px;cursor:pointer;border:1px solid var(--border);outline:none;padding:8px 16px;border-radius:30px;background:var(--card);font-size:.8rem;font-weight:500;font-family:'DM Sans',sans-serif;color:var(--ink);">&#8592; Back</button>
    <div>
      <div id="drill-title">Drill-Down</div>
      <div id="drill-breadcrumb"></div>
    </div>
  </div>
  <div id="drill-body"></div>
</div>
`);
}

function makeToolbarBtn(html, onclick) {
  const b = document.createElement('button');
  b.className = 'tb-btn';
  b.innerHTML = html;
  b.setAttribute('onclick', onclick);
  return b;
}

/* ================================================================
   FEATURE 1 — BOOKMARKS / SAVED VIEWS
   ================================================================
   Saves: active theme, filter checkbox states, filter range values,
   chart-type overrides, and active calculated columns.
   Stored in localStorage as JSON array under key 'datalens_bookmarks'.
   ================================================================ */

const BK_KEY = 'datalens_bookmarks';

function initBookmarks() { /* nothing to init — driven by UI */ }

function openBookmarks() {
  renderBookmarkList();
  document.getElementById('bk-overlay').classList.add('open');
  document.getElementById('bk-name-input').focus();
}
function closeBookmarks() {
  document.getElementById('bk-overlay').classList.remove('open');
}

function getBookmarks() {
  try { return JSON.parse(localStorage.getItem(BK_KEY) || '[]'); }
  catch(e) { return []; }
}
function setBookmarks(arr) {
  localStorage.setItem(BK_KEY, JSON.stringify(arr));
}

function captureCurrentState() {
  // Theme
  const theme = document.body.getAttribute('data-theme') || 'default';

  // Filter checkboxes
  const checkboxes = {};
  document.querySelectorAll('#filter-groups input[type=checkbox]').forEach(cb => {
    if (!checkboxes[cb.dataset.col]) checkboxes[cb.dataset.col] = [];
    if (cb.checked) checkboxes[cb.dataset.col].push(cb.dataset.val);
  });

  // Numeric range filters
  const ranges = {};
  if (typeof _filterOpts !== 'undefined') {
    Object.entries(_filterOpts).forEach(([col, opt]) => {
      if (opt.type === 'numeric') {
        const mi = document.getElementById(`fmin-${col}`)?.value;
        const ma = document.getElementById(`fmax-${col}`)?.value;
        if (mi != null) ranges[col] = { min: mi, max: ma };
      }
    });
  }

  // Chart-type overrides (from registry)
  const chartTypes = {};
  if (typeof chartRegistry !== 'undefined') {
    chartRegistry.forEach(e => { chartTypes[e.id] = e.kind; });
  }

  // Active calculated columns
  const calcCols = window._calcCols || [];

  return { theme, checkboxes, ranges, chartTypes, calcCols,
           ts: new Date().toLocaleString() };
}

function saveBookmark() {
  const nameInput = document.getElementById('bk-name-input');
  const name = nameInput.value.trim();
  if (!name) { toast('Enter a name for this bookmark'); return; }
  const bks = getBookmarks();
  bks.unshift({ name, state: captureCurrentState() });
  setBookmarks(bks);
  nameInput.value = '';
  renderBookmarkList();
  toast(`Bookmark saved: "${name}"`);
}

function deleteBookmark(idx) {
  const bks = getBookmarks();
  bks.splice(idx, 1);
  setBookmarks(bks);
  renderBookmarkList();
}

function loadBookmark(idx) {
  const bk = getBookmarks()[idx];
  if (!bk) return;
  const s = bk.state;

  // Restore theme
  if (s.theme) {
    document.body.setAttribute('data-theme', s.theme);
    document.querySelectorAll('.theme-item').forEach(el => {
      el.classList.toggle('active', el.dataset.t === s.theme);
    });
    const dot = document.querySelector('.theme-trigger .dot');
    if (dot) {
      const swatch = document.querySelector(`.theme-item[data-t="${s.theme}"] .swatch`);
      if (swatch) dot.style.background = swatch.style.background;
    }
    if (typeof initParticles === 'function') initParticles(s.theme);
  }

  // Restore checkboxes
  document.querySelectorAll('#filter-groups input[type=checkbox]').forEach(cb => {
    const vals = s.checkboxes?.[cb.dataset.col] || [];
    cb.checked = vals.includes(cb.dataset.val);
  });

  // Restore ranges
  if (s.ranges) {
    Object.entries(s.ranges).forEach(([col, r]) => {
      const mi = document.getElementById(`fmin-${col}`);
      const ma = document.getElementById(`fmax-${col}`);
      if (mi) mi.value = r.min;
      if (ma) ma.value = r.max;
    });
  }

  // Restore chart types
  if (s.chartTypes && typeof chartRegistry !== 'undefined') {
    Object.entries(s.chartTypes).forEach(([id, kind]) => {
      const reg = chartRegistry.find(e => e.id === id);
      if (reg && reg.kind !== kind) {
        reg.kind = kind;
        if (liveInstances[id]) { try { liveInstances[id].destroy(); } catch(e) {} delete liveInstances[id]; }
        if (typeof mkChart === 'function') mkChart(id, buildCfg(reg));
      }
    });
  }

  // Restore calculated columns and re-apply filters
  if (s.calcCols && s.calcCols.length && typeof applyCalcColsList === 'function') {
    applyCalcColsList(s.calcCols);
  } else if (typeof applyFilters === 'function') {
    setTimeout(applyFilters, 80);
  }

  if (typeof updateFilterBadge === 'function') updateFilterBadge();
  closeBookmarks();
  toast(`View restored: "${bk.name}"`);
}

function renderBookmarkList() {
  const list = document.getElementById('bk-list');
  const bks = getBookmarks();
  if (!bks.length) {
    list.innerHTML = '<div class="bk-empty">No bookmarks yet.<br/>Set up filters &amp; theme, then save a view.</div>';
    return;
  }
  list.innerHTML = bks.map((b, i) => `
    <div class="bk-item">
      <div>
        <div class="bk-name" onclick="loadBookmark(${i})">${b.name}</div>
        <div class="bk-meta">${b.state.ts} &middot; Theme: ${b.state.theme}</div>
      </div>
      <div class="bk-del" onclick="deleteBookmark(${i})" title="Delete">&#10005;</div>
    </div>`).join('');
}

/* ================================================================
   FEATURE 2 — CALCULATED COLUMNS
   ================================================================
   Lets user type a name + formula using existing column names.
   Formula is evaluated row-by-row using Function() with column
   values injected as local variables.
   New column is appended to _rawRecords, then sent to /analyse.
   ================================================================ */

window._calcCols = [];   // [{name, formula}]

function initCalcCols() { /* driven by UI */ }

function openCalcCols() {
  renderCalcColList();
  updateCalcColHint();
  document.getElementById('cc-overlay').classList.add('open');
}
function closeCalcCols() {
  document.getElementById('cc-overlay').classList.remove('open');
}

function updateCalcColHint() {
  const hint = document.getElementById('cc-cols-hint');
  if (!hint) return;
  if (!window._rawRecords || !window._rawRecords.length) {
    hint.textContent = 'Upload a dataset first.';
    return;
  }
  const cols = Object.keys(window._rawRecords[0]);
  hint.innerHTML = `<strong>Available columns:</strong> ${cols.join(', ')}<br/>
    <strong>Examples:</strong><br/>
    &bull; <code>Profit / Revenue * 100</code> &nbsp;→ Profit Margin %<br/>
    &bull; <code>Unit_Price * Quantity</code> &nbsp;→ Gross Revenue<br/>
    &bull; <code>Delay__Days_ > 0 ? 1 : 0</code> &nbsp;→ Is Delayed flag`;
}

function safeEvalFormula(formula, row) {
  // sanitize column names for use as JS variable names
  const colMap = {};
  Object.entries(row).forEach(([k, v]) => {
    const safeName = k.replace(/[^a-zA-Z0-9_]/g, '_');
    colMap[safeName] = isNaN(v) ? v : parseFloat(v);
  });
  const argNames = Object.keys(colMap);
  const argVals  = Object.values(colMap);
  // replace original names with sanitised names in formula
  let safeFormula = formula;
  Object.keys(row).forEach(k => {
    const safeName = k.replace(/[^a-zA-Z0-9_]/g, '_');
    // replace whole-word occurrences
    safeFormula = safeFormula.replace(new RegExp(`\\b${k.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}\\b`, 'g'), safeName);
  });
  try {
    const fn = new Function(...argNames, `return (${safeFormula});`);
    const result = fn(...argVals);
    return (result == null || isNaN(result)) ? null : Math.round(result * 10000) / 10000;
  } catch(e) {
    return null;
  }
}

function applyCalcCol() {
  const name    = document.getElementById('cc-name').value.trim();
  const formula = document.getElementById('cc-formula').value.trim();
  if (!name)    { toast('Enter a column name'); return; }
  if (!formula) { toast('Enter a formula'); return; }
  if (!window._rawRecords || !window._rawRecords.length) {
    toast('Upload a dataset first'); return;
  }
  // test on first row
  const testVal = safeEvalFormula(formula, window._rawRecords[0]);
  if (testVal === null) {
    toast('Formula error — check column names and syntax'); return;
  }
  // apply to all rows
  window._rawRecords.forEach(row => {
    row[name] = safeEvalFormula(formula, row);
  });
  // track
  window._calcCols.push({ name, formula });
  renderCalcColList();
  document.getElementById('cc-name').value = '';
  document.getElementById('cc-formula').value = '';
  toast(`Column "${name}" added — re-analysing...`);
  // re-send to backend
  reAnalyseWithCalcCols();
}

function applyCalcColsList(cols) {
  // used by bookmark restore
  cols.forEach(({ name, formula }) => {
    if (!window._rawRecords.length) return;
    window._rawRecords.forEach(row => { row[name] = safeEvalFormula(formula, row); });
    if (!window._calcCols.find(c => c.name === name)) window._calcCols.push({ name, formula });
  });
  reAnalyseWithCalcCols();
}

function deleteCalcCol(idx) {
  const col = window._calcCols[idx];
  // remove from records
  window._rawRecords.forEach(row => delete row[col.name]);
  window._calcCols.splice(idx, 1);
  renderCalcColList();
  toast(`Column "${col.name}" removed — re-analysing...`);
  reAnalyseWithCalcCols();
}

function reAnalyseWithCalcCols() {
  const records = typeof getFilteredRecords === 'function'
    ? getFilteredRecords() : window._rawRecords;
  fetch('/analyse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ records })
  })
  .then(r => r.json())
  .then(res => {
    if (res.success) {
      renderDash(res.data, false);
      updateCalcColHint();
      closeCalcCols();
      toast('Dashboard updated with new column!');
    } else { toast('Error: ' + res.error); }
  })
  .catch(e => toast('Error: ' + e.message));
}

function renderCalcColList() {
  const list = document.getElementById('cc-list');
  if (!list) return;
  if (!window._calcCols.length) { list.innerHTML = ''; return; }
  list.innerHTML = window._calcCols.map((c, i) => `
    <div class="cc-item">
      <strong>${c.name}</strong>
      <span style="color:var(--muted);font-size:.72rem;flex:1;margin-left:8px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"
            title="${c.formula}">= ${c.formula}</span>
      <div class="cc-del" onclick="deleteCalcCol(${i})" title="Remove">&#10005;</div>
    </div>`).join('');
}

/* ================================================================
   FEATURE 3 — DRILL-DOWN
   ================================================================
   When user clicks a bar/slice on a categorical chart:
     → shows a full-screen breakdown panel
     → filters _rawRecords to that value
     → auto-generates 4 sub-charts:
         1. Top sub-category breakdown (next cat column)
         2. Numeric distributions for that slice
         3. Time series (if date col exists)
         4. Comparison bar of numeric means
   Also triggered via "Drill Down" button that appears on hover.
   ================================================================ */

let _drillInstance = {};   // tracks Chart.js instances in drill view

function initDrillDown() {
  // Patch addCard to also inject a drill-down button on categorical charts
  // We hook into Chart.js click via a custom plugin registered globally
  Chart.register({
    id: 'drillPlugin',
    afterEvent(chart, args) {
      if (args.event.type !== 'click') return;
      const elements = chart.getElementsAtEventForMode(
        args.event.native, 'nearest', { intersect: true }, true);
      if (!elements.length) return;
      const idx = elements[0].index;
      const label = chart.data.labels?.[idx];
      if (label == null) return;
      // find registry entry
      const reg = (typeof chartRegistry !== 'undefined')
        ? chartRegistry.find(e => liveInstances[e.id] === chart) : null;
      if (!reg) return;
      if (!['bar','barH','doughnut','pie','polar'].includes(reg.kind)) return;
      const col = reg.extra?.label;
      if (!col || !(typeof _rawRecords !== 'undefined' && _rawRecords.length)) return;
      // check it's actually a column name in the data
      if (!Object.keys(_rawRecords[0] || {}).includes(col)) return;
      openDrillDown(col, String(label));
    }
  });
}

function openDrillDown(col, value) {
  if (!window._rawRecords || !window._rawRecords.length) {
    toast('No data loaded'); return;
  }

  // filter records
  const subset = window._rawRecords.filter(r => String(r[col]) === value);
  if (!subset.length) { toast(`No rows where ${col} = ${value}`); return; }

  // destroy previous drill charts
  Object.values(_drillInstance).forEach(ch => { try { ch.destroy(); } catch(e) {} });
  _drillInstance = {};

  // update header
  document.getElementById('drill-title').textContent = `Drill-Down: ${col} = "${value}"`;
  document.getElementById('drill-breadcrumb').textContent =
    `${subset.length.toLocaleString()} rows · click a chart below to explore further`;

  // render sub-charts
  const body = document.getElementById('drill-body');
  body.innerHTML = '';
  renderDrillCharts(subset, col, value, body);

  document.getElementById('drill-overlay').classList.add('open');
  document.body.style.overflow = 'hidden';
  toast(`Drilling into: ${col} = "${value}" (${subset.length.toLocaleString()} rows)`);
}

function closeDrillDown() {
  document.getElementById('drill-overlay').classList.remove('open');
  document.body.style.overflow = '';
  Object.values(_drillInstance).forEach(ch => { try { ch.destroy(); } catch(e) {} });
  _drillInstance = {};
}

function renderDrillCharts(subset, drillCol, drillValue, container) {
  const pal  = getPal();
  const palA = getPalA();
  const gc   = gridCol();
  const mc   = mutedCol();

  // identify columns
  const allCols = Object.keys(subset[0] || {});
  const numCols = allCols.filter(c => subset.slice(0,20).every(r => !isNaN(parseFloat(r[c])) && r[c] !== ''));
  const catCols = allCols.filter(c => !numCols.includes(c) && c !== drillCol).slice(0, 4);

  // ── CHART 1: Next categorical breakdown ──────────────────────
  if (catCols.length) {
    const nextCat = catCols[0];
    const counts  = {};
    subset.forEach(r => { const v = String(r[nextCat]); counts[v] = (counts[v]||0)+1; });
    const sorted  = Object.entries(counts).sort((a,b)=>b[1]-a[1]).slice(0,12);
    addDrillCard(container, `${nextCat} breakdown`, 'dc0', chart => {
      _drillInstance['dc0'] = new Chart(chart, {
        type: 'bar',
        data: { labels: sorted.map(e=>e[0]),
          datasets: [{ data: sorted.map(e=>e[1]), backgroundColor: palA, borderColor: pal, borderWidth:1.5, borderRadius:6 }]},
        options: { indexAxis:'y', responsive:true, maintainAspectRatio:false,
          plugins:{ legend:{display:false} },
          scales:{ x:{grid:{color:gc},ticks:{color:mc}}, y:{grid:{color:gc},ticks:{color:mc}} }}
      });
    });
  }

  // ── CHART 2: Numeric distributions ───────────────────────────
  numCols.slice(0, 3).forEach((nc, i) => {
    const vals = subset.map(r => parseFloat(r[nc])).filter(v => !isNaN(v));
    if (!vals.length) return;
    const min = Math.min(...vals), max = Math.max(...vals);
    const bins = 12, binW = (max - min) / bins || 1;
    const counts = Array(bins).fill(0);
    vals.forEach(v => {
      const b = Math.min(Math.floor((v - min) / binW), bins - 1);
      counts[b]++;
    });
    const labels = counts.map((_, i) => (min + i * binW).toFixed(1));
    const id = `dc_num_${i}`;
    addDrillCard(container, `${nc} distribution`, id, chart => {
      _drillInstance[id] = new Chart(chart, {
        type: 'bar',
        data: { labels, datasets: [{ data: counts, backgroundColor: pal[i % 10] + 'AA',
          borderColor: pal[i % 10], borderWidth:1.5, borderRadius:5 }]},
        options: { responsive:true, maintainAspectRatio:false,
          plugins:{ legend:{display:false} },
          scales:{ x:{grid:{color:gc},ticks:{color:mc,maxRotation:30}}, y:{grid:{color:gc},ticks:{color:mc}} }}
      });
    });
  });

  // ── CHART 3: Numeric means comparison ────────────────────────
  if (numCols.length >= 2) {
    const means = numCols.slice(0,6).map(nc => {
      const vals = subset.map(r => parseFloat(r[nc])).filter(v => !isNaN(v));
      return vals.length ? vals.reduce((a,b)=>a+b,0)/vals.length : 0;
    });
    // normalise so bars are visible together
    const maxM = Math.max(...means) || 1;
    addDrillCard(container, 'Numeric averages (normalised)', 'dc_means', chart => {
      _drillInstance['dc_means'] = new Chart(chart, {
        type: 'bar',
        data: { labels: numCols.slice(0,6),
          datasets: [{ data: means.map(v=>(v/maxM*100).toFixed(2)),
            backgroundColor: palA, borderColor: pal, borderWidth:1.5, borderRadius:6,
            label:'% of max' }]},
        options: { responsive:true, maintainAspectRatio:false,
          plugins:{ legend:{display:false},
            tooltip:{ callbacks:{ label: ctx => `${numCols[ctx.dataIndex]}: ${means[ctx.dataIndex].toFixed(2)}` }}},
          scales:{ x:{grid:{color:gc},ticks:{color:mc,maxRotation:35}}, y:{grid:{color:gc},ticks:{color:mc}} }}
      });
    });
  }

  // ── CHART 4: Pie of a second categorical ─────────────────────
  if (catCols.length >= 2) {
    const cat2 = catCols[1];
    const counts2 = {};
    subset.forEach(r => { const v = String(r[cat2]); counts2[v] = (counts2[v]||0)+1; });
    const top = Object.entries(counts2).sort((a,b)=>b[1]-a[1]).slice(0,8);
    addDrillCard(container, `${cat2} split`, 'dc_pie', chart => {
      _drillInstance['dc_pie'] = new Chart(chart, {
        type: 'doughnut',
        data: { labels: top.map(e=>e[0]),
          datasets:[{ data: top.map(e=>e[1]), backgroundColor: palA, borderColor: pal, borderWidth:1.5 }]},
        options:{ responsive:true, maintainAspectRatio:false,
          plugins:{ legend:{position:'right', labels:{color:mc,padding:10}} }}
      });
    });
  }

  if (!container.children.length) {
    container.innerHTML = '<div style="color:var(--muted);font-size:.9rem;grid-column:1/-1;padding:20px;">Not enough categorical or numeric columns to drill down further.</div>';
  }
}

function addDrillCard(container, title, id, renderFn) {
  const card = document.createElement('div');
  card.className = 'drill-card';
  card.innerHTML = `<h4>${title}</h4><div class="cw"><canvas id="${id}"></canvas></div>`;
  container.appendChild(card);
  requestAnimationFrame(() => {
    const el = document.getElementById(id);
    if (el) renderFn(el);
  });
}
