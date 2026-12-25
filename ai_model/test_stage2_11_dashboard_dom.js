const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const VIS_DIR = 'J:/Nutriscan/ai_model/dataset/image_recognition_v1/supplemental_v1/visual_review';
const TARGET_CATS = ['dal', 'naan', 'dabeli', 'kofta', 'pakora', 'kathi_roll', 'biryani'];

function makeStorage(seed = {}) {
  const store = { ...seed };
  return {
    getItem(k) { return Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null; },
    setItem(k, v) { store[k] = String(v); },
    _raw: store,
  };
}

function makeFakeElement(tag = 'DIV', attrs = {}) {
  const classes = new Set((attrs.className || '').split(/\s+/).filter(Boolean));
  const listeners = {};
  const el = {
    tagName: tag.toUpperCase(),
    dataset: { ...(attrs.dataset || {}) },
    textContent: '',
    innerHTML: '',
    value: attrs.value || '',
    style: {},
    children: [],
    listeners,
    classList: {
      add(...xs) { xs.forEach(x => classes.add(x)); },
      remove(...xs) { xs.forEach(x => classes.delete(x)); },
      toggle(x, force) {
        if (force === undefined) { classes.has(x) ? classes.delete(x) : classes.add(x); }
        else if (force) classes.add(x); else classes.delete(x);
      },
      contains(x) { return classes.has(x); },
    },
    get className() { return Array.from(classes).join(' '); },
    set className(v) { classes.clear(); String(v).split(/\s+/).filter(Boolean).forEach(x => classes.add(x)); },
    querySelectorAll(sel) {
      if (sel === '.dec-btn') return el._decBtns || [];
      return [];
    },
    querySelector(sel) {
      if (sel === '.pill') return el._pill || null;
      if (sel === '.r-in') return el._rIn || null;
      return null;
    },
    closest(sel) {
      if (sel === 'article.card' && el.tagName === 'ARTICLE') return el;
      return el._parentCard || null;
    },
    addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
    scrollIntoView() {},
  };
  return el;
}

function parseCardsFromHtml(htmlText) {
  const cards = [];
  const fnRe = /<article class="card state-pending" data-fn="([^"]+)"/g;
  let m;
  while ((m = fnRe.exec(htmlText)) !== null) {
    const fn = m[1];
    const card = makeFakeElement('ARTICLE', { className: 'card state-pending', dataset: { fn, human: 'pending' } });
    const pill = makeFakeElement('SPAN', { className: 'pill pill-pending', dataset: { pill: fn } });
    const rIn = makeFakeElement('INPUT', { className: 'r-in', dataset: { fn } });
    const btns = ['KEEP', 'FLAG', 'REJECT', 'pending'].map(val => {
      const b = makeFakeElement('BUTTON', { className: val === 'pending' ? 'dec-btn active' : 'dec-btn', dataset: { fn, val } });
      b._parentCard = card;
      b.closest = (sel) => (sel === '.dec-btn' ? b : sel === 'article.card' ? card : null);
      return b;
    });
    card._pill = pill;
    card._rIn = rIn;
    card._decBtns = btns;
    card.textContent = fn;
    cards.push(card);
  }
  return cards;
}

function loadPageVm(htmlPath, sharedStorage) {
  const htmlText = fs.readFileSync(htmlPath, 'utf8');
  const scriptMatch = htmlText.match(/<script>([\s\S]*?)<\/script>/);
  assert(scriptMatch, `Missing <script> in ${htmlPath}`);

  const cards = parseCardsFromHtml(htmlText);
  const byId = {};
  ['statPill', 'activeCardLabel', 'searchInput', 'lbTitle', 'lbImg', 'lbMeta', 'lightboxModal',
   'conflictModal', 'conflictSummary', 'conflictList', 'cardsGrid',
   'kpiTotal', 'kpiReviewed', 'kpiPending', 'kpiKeep', 'kpiFlag', 'kpiReject', 'kpiPct', 'dashBody'
  ].forEach(id => { byId[id] = makeFakeElement(id === 'cardsGrid' ? 'DIV' : 'SPAN'); });

  const filterBtns = ['ALL', 'pending', 'REVIEWED', 'KEEP', 'FLAG', 'REJECT'].map(f =>
    makeFakeElement('BUTTON', { className: f === 'ALL' ? 'filter-btn active' : 'filter-btn', dataset: { filter: f } })
  );
  const docListeners = {};
  const document = {
    activeElement: { tagName: 'BODY' },
    getElementById(id) { return byId[id] || (byId[id] = makeFakeElement('DIV')); },
    querySelectorAll(sel) {
      if (sel === 'article.card') return cards;
      if (sel === '.filter-btn') return filterBtns;
      if (sel === '#lightboxModal .dec-btn') return [];
      return [];
    },
    createElement() { return makeFakeElement('A'); },
    addEventListener(ev, fn) { (docListeners[ev] = docListeners[ev] || []).push(fn); },
  };

  const ctx = {
    console,
    Date,
    JSON,
    Math,
    Set,
    Object,
    Array,
    String,
    Number,
    Error,
    Blob: function(parts, opts) { this.parts = parts; this.opts = opts; },
    URL: { createObjectURL: () => 'blob:mock' },
    CSS: { escape: (s) => s },
    localStorage: sharedStorage,
    document,
    location: { href: '' },
    alert: (msg) => { ctx._lastAlert = msg; },
    setTimeout,
  };
  vm.createContext(ctx);
  vm.runInContext(scriptMatch[1], ctx, { filename: path.basename(htmlPath) });
  ctx._eval = (expr) => vm.runInContext(expr, ctx);
  return { ctx, cards, byId, docListeners };
}

function runAllTests() {
  const sharedStorage = makeStorage();
  let totalCands = 0;

  // Test all 7 category v2 pages
  for (const cat of TARGET_CATS) {
    const p = path.join(VIS_DIR, `${cat}_review_v2.html`);
    assert(fs.existsSync(p), `Missing page: ${p}`);
    const page = loadPageVm(p, sharedStorage);
    const rows = page.ctx._eval('CATEGORY_ROWS');
    totalCands += rows.length;
    assert.strictEqual(page.cards.length, rows.length, `${cat}: DOM card count mismatch`);

    if (rows.length === 0) {
      // Empty category must still export header-only CSV safely without crashing
      const csvStr = page.ctx.buildCategoryCsvContent();
      assert(csvStr.includes('human_final_decision'), `${cat}: empty CSV export failed`);
      console.log(`[PASS] ${cat}: 0 candidates, JS syntax OK, empty CSV safe`);
      continue;
    }

    const firstFn = rows[0].filename;
    const cardsGrid = page.byId.cardsGrid;
    const findCard = (fn) => page.cards.find(c => c.dataset.fn === fn);

    // 1. KEEP via real delegated button click event
    const keepBtn = findCard(firstFn)._decBtns[0];
    cardsGrid.listeners.click.forEach(fn => fn({ target: keepBtn }));
    assert.strictEqual(findCard(firstFn).dataset.human, 'KEEP');
    assert.strictEqual(findCard(firstFn)._pill.textContent, 'KEEP');
    assert.strictEqual(keepBtn.classList.contains('active'), true);
    assert.strictEqual(page.ctx.getCategoryCounts().KEEP, 1);

    // 2. FLAG via delegated click
    const flagBtn = findCard(firstFn)._decBtns[1];
    cardsGrid.listeners.click.forEach(fn => fn({ target: flagBtn }));
    assert.strictEqual(findCard(firstFn).dataset.human, 'FLAG');
    assert.strictEqual(page.ctx.getCategoryCounts().FLAG, 1);

    // 3. REJECT via delegated click
    const rejBtn = findCard(firstFn)._decBtns[2];
    cardsGrid.listeners.click.forEach(fn => fn({ target: rejBtn }));
    assert.strictEqual(findCard(firstFn).dataset.human, 'REJECT');
    assert.strictEqual(page.ctx.getCategoryCounts().REJECT, 1);

    // 4. Restore PENDING
    const pendBtn = findCard(firstFn)._decBtns[3];
    cardsGrid.listeners.click.forEach(fn => fn({ target: pendBtn }));
    assert.strictEqual(findCard(firstFn).dataset.human, 'pending');
    assert.strictEqual(page.ctx.getCategoryCounts().reviewed, 0);

    // Apply keyboard shortcut K -> KEEP on active image, ArrowRight -> Next image, F -> FLAG
    page.ctx.handleKeydown({ key: 'k', preventDefault() {} });
    assert.strictEqual(findCard(firstFn).dataset.human, 'KEEP');
    if (rows.length > 1) {
      page.ctx.handleKeydown({ key: 'ArrowRight', preventDefault() {} });
      assert.strictEqual(page.ctx._eval('activeFn'), rows[1].filename);
      page.ctx.handleKeydown({ key: 'f', preventDefault() {} });
      assert.strictEqual(findCard(rows[1].filename).dataset.human, 'FLAG');
    }

    // Search and Filter test
    page.ctx.setFilter('KEEP', null);
    assert.strictEqual(findCard(firstFn).style.display, 'flex');
    if (rows.length > 1) assert.strictEqual(findCard(rows[1].filename).style.display, 'none');
    page.ctx.setFilter('ALL', null);
    page.byId.searchInput.value = firstFn;
    page.ctx.applyFilters();
    assert.strictEqual(findCard(firstFn).style.display, 'flex');
    page.byId.searchInput.value = '';
    page.ctx.applyFilters();

    // Verify input focus ignores keyboard shortcuts
    const origActive = page.ctx.document.activeElement;
    page.ctx.document.activeElement = { tagName: 'INPUT' };
    page.ctx.setActiveCard(firstFn);
    page.ctx.handleKeydown({ key: 'r' });
    assert.strictEqual(findCard(firstFn).dataset.human, 'KEEP', 'Shortcut should not fire inside INPUT');
    page.ctx.document.activeElement = origActive;

    // 5. Simulate Page Refresh using persisted localStorage
    const refreshed = loadPageVm(p, sharedStorage);
    assert.strictEqual(refreshed.cards.find(c => c.dataset.fn === firstFn).dataset.human, 'KEEP');
    assert(refreshed.byId.statPill.textContent.includes('KEEP: 1'));

    console.log(`[PASS] ${cat}: ${rows.length} candidates, click/keyboard/nav/filter/refresh verified`);
  }

  assert.strictEqual(totalCands, 211, `Expected 211 total candidates across 7 pages, got ${totalCands}`);

  // 6 & 9. Dashboard v2 counter sync & Export JSON (211 records)
  const dashPath = path.join(VIS_DIR, '00_supplemental_dashboard_v2.html');
  const dash = loadPageVm(dashPath, sharedStorage);
  assert.strictEqual(dash.byId.kpiTotal.textContent, 211);
  assert.strictEqual(dash.byId.kpiKeep.textContent, 5); // 5 populated categories marked KEEP on #1
  assert.strictEqual(dash.byId.kpiFlag.textContent, 5); // 5 populated categories marked FLAG on #2
  assert.strictEqual(dash.byId.kpiReviewed.textContent, 10);
  assert.strictEqual(dash.byId.kpiPending.textContent, 201);

  const exportedJson = dash.ctx.buildSafeSaveJsonObject();
  assert.strictEqual(exportedJson.total_records, 211);
  assert.strictEqual(Object.keys(exportedJson.decisions).length, 211);
  assert.strictEqual(exportedJson.decisions['dal_supp_0001.jpg'].human_final_decision, 'KEEP');

  // 7. Import JSON into clean localStorage restores all 10 decisions
  const cleanStorage = makeStorage();
  const dashFresh = loadPageVm(dashPath, cleanStorage);
  assert.strictEqual(dashFresh.byId.kpiReviewed.textContent, 0);
  const analysisClean = dashFresh.ctx.analyzeImportPayload(exportedJson);
  assert.strictEqual(analysisClean.conflicts.length, 0);
  dashFresh.ctx.applyImportAnalysis(analysisClean, 'skip_conflicts');
  assert.strictEqual(dashFresh.byId.kpiReviewed.textContent, 10);
  assert.strictEqual(dashFresh.byId.kpiKeep.textContent, 5);

  // 8. Conflicting import detection (try importing REJECT over existing KEEP for dal_supp_0001.jpg)
  const conflictingPayload = JSON.parse(JSON.stringify(exportedJson));
  conflictingPayload.decisions['dal_supp_0001.jpg'].human_final_decision = 'REJECT';
  const analysisConflict = dashFresh.ctx.analyzeImportPayload(conflictingPayload);
  assert.strictEqual(analysisConflict.conflicts.length, 1);
  assert.strictEqual(analysisConflict.conflicts[0].filename, 'dal_supp_0001.jpg');
  // In skip_conflicts mode, existing KEEP must be preserved
  dashFresh.ctx.applyImportAnalysis(analysisConflict, 'skip_conflicts');
  assert.strictEqual(dashFresh.ctx.getMergedDecision('dal_supp_0001.jpg').d, 'KEEP');

  console.log('[PASS] Dashboard v2 counters, Export Safe-Save JSON (211), Import JSON, and conflict detection all verified.');
  console.log('ALL_DOM_TESTS_PASSED');
}

runAllTests();
