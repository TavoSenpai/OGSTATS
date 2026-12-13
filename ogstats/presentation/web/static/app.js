/* OGSTATS v2.5 — Client Application (Welcome Hub + Date-Ordered Football & NBA + Live + Reports) */

(() => {
  'use strict';

  const USER_TZ = (() => {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
    } catch {
      return 'UTC';
    }
  })();

  function getLocalTodayISO() {
    const now = new Date();
    const yyyy = now.getFullYear();
    const mm = String(now.getMonth() + 1).padStart(2, '0');
    const dd = String(now.getDate()).padStart(2, '0');
    return `${yyyy}-${mm}-${dd}`;
  }

  function addDaysISO(baseIso, deltaDays) {
    const [y, m, d] = baseIso.split('-').map(Number);
    const dt = new Date(y, m - 1, d + deltaDays);
    const yyyy = dt.getFullYear();
    const mm = String(dt.getMonth() + 1).padStart(2, '0');
    const dd = String(dt.getDate()).padStart(2, '0');
    return `${yyyy}-${mm}-${dd}`;
  }

  function toLocalISODate(isoStr) {
    if (!isoStr) return getLocalTodayISO();
    if (/^\d{4}-\d{2}-\d{2}$/.test(isoStr)) return isoStr;
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return getLocalTodayISO();
    const yyyy = dt.getFullYear();
    const mm = String(dt.getMonth() + 1).padStart(2, '0');
    const dd = String(dt.getDate()).padStart(2, '0');
    return `${yyyy}-${mm}-${dd}`;
  }

  const ALL_LEAGUE_CODES = ['PL', 'PD', 'SA', 'BL1', 'FL1', 'MX', 'CL', 'EL', 'ECL', 'DED', 'PPL'];
  const LEAGUE_META_UI = {
    ALL: { label: 'Todos (Todas las ligas)', short: 'ALL' },
    PL: { label: 'Premier League', short: 'EPL' },
    PD: { label: 'LaLiga EA Sports', short: 'LAL' },
    SA: { label: 'Serie A', short: 'SEA' },
    BL1: { label: 'Bundesliga', short: 'BUN' },
    FL1: { label: 'Ligue 1', short: 'L1' },
    MX: { label: 'Liga MX', short: 'LMX' },
    CL: { label: 'UEFA Champions League', short: 'UCL' },
    EL: { label: 'UEFA Europa League', short: 'UEL' },
    ECL: { label: 'UEFA Conference League', short: 'UECL' },
    DED: { label: 'Eredivisie', short: 'ERE' },
    PPL: { label: 'Primeira Liga', short: 'LPT' },
  };

  const _reducedMotionQuery = window.matchMedia?.('(prefers-reduced-motion: reduce)');
  let _cardRevealObserver = null;

  function animateWithMotion(el, keyframes, options = {}) {
    if (!el || _reducedMotionQuery?.matches) return null;
    const motionLib = window.Motion;
    try {
      if (motionLib && typeof motionLib.animate === 'function') {
        const durSec = typeof options.duration === 'number' && options.duration > 10
          ? options.duration / 1000
          : (options.duration ?? 0.32);
        return motionLib.animate(el, keyframes, { ...options, duration: durSec });
      }
      if (typeof el.animate === 'function') {
        const durMs = typeof options.duration === 'number' && options.duration <= 10
          ? options.duration * 1000
          : (options.duration ?? 320);
        const easing = Array.isArray(options.easing)
          ? `cubic-bezier(${options.easing.join(', ')})`
          : (options.easing || 'cubic-bezier(0.16, 1, 0.3, 1)');
        return el.animate(keyframes, { duration: durMs, easing, fill: options.fill || 'both' });
      }
    } catch {
      return null;
    }
    return null;
  }

  function moveTopbarPill(tabName, { immediate = false } = {}) {
    const nav = document.querySelector('.topbar-nav');
    const pill = document.getElementById('topbar-active-pill');
    const targetBtn = nav?.querySelector(`.nav-tab-btn[data-tab="${tabName}"]`);
    if (!nav || !pill || !targetBtn || targetBtn.offsetWidth === 0) return;

    const x = targetBtn.offsetLeft;
    const w = targetBtn.offsetWidth;
    nav.classList.add('has-sliding-pill');

    if (immediate || _reducedMotionQuery?.matches) {
      pill.style.transition = 'none';
      pill.style.width = `${w}px`;
      pill.style.transform = `translate3d(${x}px, 0, 0)`;
      void pill.offsetWidth;
      pill.style.transition = '';
    } else {
      pill.style.width = `${w}px`;
      pill.style.transform = `translate3d(${x}px, 0, 0)`;
    }
  }

  function getCardRevealObserver() {
    if (_cardRevealObserver || typeof IntersectionObserver !== 'function') return _cardRevealObserver;
    _cardRevealObserver = new IntersectionObserver((entries, observer) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-visible');
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -24px 0px' });
    return _cardRevealObserver;
  }

  function observeCardReveals(containerEl, { skipAnimation = false } = {}) {
    if (!containerEl) return;
    const cards = Array.from(containerEl.querySelectorAll('.card-reveal:not(.is-visible)'));
    if (!cards.length) return;
    const instant = Boolean(skipAnimation) || Boolean(_reducedMotionQuery?.matches) || typeof IntersectionObserver !== 'function';
    const observer = instant ? null : getCardRevealObserver();

    cards.forEach((card, idx) => {
      card.style.setProperty('--item-index', String(idx));
      card.style.setProperty('--card-idx', String(Math.min(idx, 8)));
      if (instant) {
        card.classList.add('is-visible');
      } else {
        observer.observe(card);
      }
    });
  }

  function triggerFilterRefreshAnim(gridId) {
    const el = document.getElementById(gridId);
    if (!el || _reducedMotionQuery?.matches) return;
    el.classList.remove('view-filter-refresh');
    void el.offsetWidth;
    el.classList.add('view-filter-refresh');
  }

  function renderConfidencePill(pctStr) {
    const val = parseFloat(String(pctStr || '0').replace('%', '')) || 0;
    if (val >= 72) return '<span class="confidence-pill is-high">Alta confianza</span>';
    if (val >= 58) return '<span class="confidence-pill is-good">Buena opción</span>';
    return '<span class="confidence-pill is-moderate">Riesgo moderado</span>';
  }

  const TAB_ORDER = ['welcome', 'matches', 'players', 'nba', 'reports', 'simulator', 'standings'];

  const state = {
    activeTab: 'welcome',
    prevTabIndex: 0,
    hasInitializedTab: false,
    leagueCode: 'PL',
    lastSingleLeagueCode: 'PL',
    dateMode: 'today',
    fromDate: getLocalTodayISO(),
    nbaDateMode: 'today',
    nbaExactDate: getLocalTodayISO(),
    lastTodayIso: getLocalTodayISO(),
    includeAbsences: true,
    welcomeSelectedIdx: 0,
    welcomeSearchQuery: '',
    welcomeRenderedPicks: [],
    commandPaletteItems: [],
    commandPaletteSelectedIdx: 0,
    listSelectedIdx: -1,
    onlyLiveFilter: false,
    liveCount: 0,
    activeModalMatchId: null,
    leaguesCatalog: {},
    matchesCache: new Map(),
    matchesNextDate: null,
    expandedPickMatchIds: new Set(),
    finishedDetailsOpen: false,
    nbaFinishedDetailsOpen: false,
    welcomeMarketFilter: 'ALL',
    welcomeData: null,
    welcomeLoaded: false,
    mcChart: null,
    recalcTimer: null,
    livePollTimer: null,
    nbaTimer: null,
    reportChart: null,
  };

  function esc(val) {
    const str = String(val ?? '');
    return str
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatMatchDate(isoDate) {
    try {
      const todayIso = getLocalTodayISO();
      const tomorrowIso = addDaysISO(todayIso, 1);
      const localIso = toLocalISODate(isoDate);
      const timeStr = new Intl.DateTimeFormat('es-ES', {
        hour: '2-digit',
        minute: '2-digit',
      }).format(new Date(isoDate));
      if (localIso === todayIso) return `Hoy, ${timeStr}`;
      if (localIso === tomorrowIso) return `Mañana, ${timeStr}`;
      return new Intl.DateTimeFormat('es-ES', {
        weekday: 'short',
        day: 'numeric',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
      }).format(new Date(isoDate));
    } catch {
      return esc(isoDate);
    }
  }

  function formatDayHeading(localIso) {
    try {
      const todayIso = getLocalTodayISO();
      const tomorrowIso = addDaysISO(todayIso, 1);
      const [y, m, d] = localIso.split('-').map(Number);
      const dt = new Date(y, m - 1, d);
      const pretty = new Intl.DateTimeFormat('es-ES', {
        weekday: 'long',
        day: 'numeric',
        month: 'long',
      }).format(dt);
      const cap = pretty.charAt(0).toUpperCase() + pretty.slice(1);
      if (localIso === todayIso) return `Hoy · ${cap}`;
      if (localIso === tomorrowIso) return `Mañana · ${cap}`;
      return cap;
    } catch {
      return esc(localIso);
    }
  }

  function formatShortDay(localIso) {
    if (!localIso) return '';
    try {
      const todayIso = getLocalTodayISO();
      const tomorrowIso = addDaysISO(todayIso, 1);
      if (localIso === todayIso) return 'Hoy';
      if (localIso === tomorrowIso) return 'Mañana';
      const [y, m, d] = localIso.split('-').map(Number);
      return new Intl.DateTimeFormat('es-ES', { day: 'numeric', month: 'short' }).format(new Date(y, m - 1, d));
    } catch {
      return localIso;
    }
  }

  function getDateWindow(mode, exactVal) {
    const today = getLocalTodayISO();
    if (mode === 'today') return { from: today, to: today };
    if (mode === 'tomorrow') {
      const tmr = addDaysISO(today, 1);
      return { from: tmr, to: tmr };
    }
    if (mode === 'week') return { from: today, to: addDaysISO(today, 6) };
    if (mode === 'exact') {
      const d = exactVal || today;
      return { from: d, to: d };
    }
    return { from: today, to: null };
  }

  function syncFootballDateUI() {
    document.querySelectorAll('.football-date-pill').forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.dateMode === state.dateMode);
    });
    const inp = document.getElementById('from-date-input');
    if (inp) {
      inp.min = getLocalTodayISO();
      const w = getDateWindow(state.dateMode, state.fromDate);
      if (state.dateMode !== 'week' && state.dateMode !== 'all') {
        inp.value = w.from;
      }
    }
  }

  function syncNbaDateUI() {
    document.querySelectorAll('.nba-date-pill').forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.nbaMode === state.nbaDateMode);
    });
    const inp = document.getElementById('nba-from-date');
    if (inp) {
      inp.min = getLocalTodayISO();
      const w = getDateWindow(state.nbaDateMode, state.nbaExactDate);
      if (state.nbaDateMode !== 'all') {
        inp.value = w.from;
      }
    }
  }

  function formatCurrentClockTime() {
    try {
      return new Intl.DateTimeFormat('es-ES', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      }).format(new Date());
    } catch {
      return '';
    }
  }

  function setupDialogLightDismissFallback(dialog) {
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      dialog.addEventListener('click', (event) => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const isDialogContent = (
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width
        );
        if (isDialogContent) return;
        dialog.close();
      });
    }
  }

  function syncLeagueDropdownUI(code) {
    const meta = LEAGUE_META_UI[code] || { label: code, short: code };
    const badgeEl = document.getElementById('league-trigger-badge');
    const labelEl = document.getElementById('league-trigger-label');
    if (badgeEl) badgeEl.textContent = meta.short;
    if (labelEl) labelEl.textContent = meta.label;

    document.querySelectorAll('#league-select-menu .raycast-select-option').forEach((opt) => {
      const selected = opt.dataset.value === code;
      opt.classList.toggle('is-selected', selected);
      opt.setAttribute('aria-selected', selected ? 'true' : 'false');
    });
  }

  function updateLeagueUI(code) {
    state.leagueCode = code;
    if (code && code !== 'ALL') {
      state.lastSingleLeagueCode = code;
    }
    const select = document.getElementById('league-selector');
    if (select && select.value !== code) {
      select.value = code;
    }

    syncLeagueDropdownUI(code);

    document.querySelectorAll('.league-pill').forEach((pill) => {
      pill.classList.toggle('is-active', pill.dataset.league === code);
    });

    const meta = state.leaguesCatalog[code];
    const badge = document.getElementById('league-meta-badge');
    if (badge) {
      if (code === 'ALL') {
        badge.textContent = `${ALL_LEAGUE_CODES.length} competiciones activas · Orden cronológico`;
      } else if (meta) {
        badge.textContent = `Media: ${meta.avg_goals} goles · ${meta.avg_corners} córners · ${meta.avg_cards} tarj.`;
      }
    }
  }

  function switchTab(tabName) {
    const wasInitialized = state.hasInitializedTab;
    const prevIdx = state.prevTabIndex;
    const nextIdx = TAB_ORDER.indexOf(tabName);
    const dirClass = !wasInitialized || nextIdx === prevIdx || nextIdx < 0
      ? 'view-enter-fade'
      : nextIdx > prevIdx
        ? 'view-enter-right'
        : 'view-enter-left';

    state.activeTab = tabName;
    if (nextIdx >= 0) state.prevTabIndex = nextIdx;
    state.hasInitializedTab = true;
    state.listSelectedIdx = -1;
    document.querySelectorAll('.match-card.is-kbd-focused').forEach((el) => el.classList.remove('is-kbd-focused'));
    ['welcome', 'matches', 'players', 'simulator', 'standings', 'nba', 'reports'].forEach((t) => {
      const view = document.getElementById(`view-${t}`);
      if (!view) return;
      const isTarget = t === tabName;
      view.classList.toggle('hidden', !isTarget);
      view.classList.remove('view-enter-right', 'view-enter-left', 'view-enter-fade');
      if (isTarget && !_reducedMotionQuery?.matches) {
        view.getAnimations?.().forEach((a) => a.cancel());
        const offsetX = dirClass === 'view-enter-right' ? '56px' : dirClass === 'view-enter-left' ? '-56px' : '0px';
        const offsetY = dirClass === 'view-enter-fade' ? '14px' : '0px';
        const anim = animateWithMotion(
          view,
          [
            { opacity: 0, transform: `translate3d(${offsetX}, ${offsetY}, 0) scale(0.985)` },
            { opacity: 1, transform: 'translate3d(0, 0, 0) scale(1)' },
          ],
          { duration: 360, easing: [0.16, 1, 0.3, 1], fill: 'both' },
        );
        if (!anim) {
          void view.offsetWidth;
          view.classList.add(dirClass);
        }
      }
    });

    document.querySelectorAll('.nav-tab-btn, .mobile-nav-btn').forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.tab === tabName);
    });
    requestAnimationFrame(() => moveTopbarPill(tabName, { immediate: !wasInitialized }));

    const filterBar = document.getElementById('global-filter-bar');
    if (filterBar) {
      filterBar.classList.toggle(
        'hidden',
        tabName === 'welcome' || tabName === 'nba' || tabName === 'simulator' || tabName === 'reports',
      );
    }

    if (tabName === 'welcome') {
      if (!state.welcomeLoaded) loadWelcomeOverview();
    } else if (tabName === 'matches') {
      if (!state.matchesCache.size) loadMatches();
    } else if (tabName === 'reports') {
      loadReport();
    } else if (tabName === 'nba') {
      loadNBA();
    } else if (tabName === 'players') {
      loadPlayerLeaders();
    } else if (tabName === 'standings') {
      loadStandings();
    } else if (tabName === 'simulator' && !state.mcChart) {
      runMonteCarloSimulation();
    }
  }

  // ---------- WELCOME HUB ----------
  function renderWelcomeLeagueCard(lg) {
    const isNba = lg.sport === 'nba';
    let badgeHtml = '';
    if (lg.live_count > 0) {
      const extraToday = lg.today_count > lg.live_count ? ` · ${lg.today_count} hoy` : '';
      badgeHtml = `<span class="inline-flex items-center gap-1.5 text-2xs font-mono px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
        <span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>${esc(lg.live_count)} en vivo${esc(extraToday)}
      </span>`;
    } else if (lg.today_count > 0) {
      badgeHtml = `<span class="text-2xs font-mono px-2 py-0.5 rounded-md bg-emerald-500/10 text-emerald-400 border border-emerald-500/25">${esc(lg.today_count)} hoy</span>`;
    } else if (lg.next_date) {
      badgeHtml = `<span class="text-2xs font-mono px-2 py-0.5 rounded-md bg-zinc-900 text-zinc-400 border border-zinc-800">Próx. ${esc(formatShortDay(lg.next_date))}</span>`;
    } else {
      badgeHtml = `<span class="text-2xs font-mono px-2 py-0.5 rounded-md bg-zinc-900 text-zinc-500 border border-zinc-800">Sin agenda</span>`;
    }

    const typeTag = isNba ? 'Baloncesto' : lg.tier_type === 'CONTINENTAL' ? 'UEFA' : lg.region;
    return `
      <button
        type="button"
        class="league-select-card card-reveal"
        data-pick-league="${esc(lg.code)}"
        data-pick-sport="${esc(lg.sport)}"
        data-today-count="${esc(lg.today_count)}"
      >
        <div class="flex items-start justify-between gap-2 w-full">
          <div class="min-w-0">
            <span class="text-2xs font-mono uppercase tracking-wider text-zinc-500 block">${esc(typeTag)}</span>
            <strong class="text-sm font-semibold text-zinc-100 block truncate mt-0.5">${esc(lg.name)}</strong>
          </div>
          <span class="text-xs text-zinc-500 shrink-0">→</span>
        </div>
        <div class="flex items-center justify-between gap-2 w-full">
          ${badgeHtml}
          <span class="text-2xs font-mono text-zinc-500">${esc(lg.upcoming_count)} prox.</span>
        </div>
      </button>
    `;
  }

  function renderTrendDots(dots, label, recentMatches) {
    const arr = Array.isArray(dots) && dots.length ? dots : [1, 1, 0, 1, 1];
    const dotsHtml = arr
      .map((v) => `<span class="trend-dot ${v ? 'is-hit' : 'is-miss'}" aria-hidden="true"></span>`)
      .join('');
    const list = Array.isArray(recentMatches) ? recentMatches : [];
    if (!list.length) {
      return `
        <span class="inline-flex items-center gap-1.5 text-2xs text-zinc-400">
          <span class="trend-dots-group">${dotsHtml}</span>
          ${label ? `<span class="font-medium text-zinc-300">${esc(label)}</span>` : ''}
        </span>
      `;
    }
    const rowsHtml = list.map((m) => {
      const dt = m.date ? esc(String(m.date).slice(5)) : '--';
      const valText = m.stat_label || m.score || '--';
      const badge = m.hit === true
        ? '<span class="text-emerald-400 font-semibold">✔</span>'
        : (m.hit === false
          ? '<span class="text-rose-400 font-semibold">✘</span>'
          : (m.result ? `<span class="text-zinc-400 font-mono">${esc(m.result)}</span>` : ''));
      return `
        <div class="trend-history-row">
          <span class="text-zinc-500 font-mono shrink-0">${dt}</span>
          <span class="text-zinc-300 truncate flex-1">${esc(m.matchup || '')}</span>
          <span class="font-mono font-semibold text-zinc-100 shrink-0">${esc(valText)}</span>
          ${badge ? `<span class="shrink-0 w-4 text-right">${badge}</span>` : ''}
        </div>
      `;
    }).join('');
    return `
      <details class="trend-history-disclosure">
        <summary class="trend-history-trigger" title="Ver resultados de los últimos 5 partidos">
          <span class="trend-dots-group">${dotsHtml}</span>
          ${label ? `<span class="font-medium text-zinc-300 underline decoration-dotted underline-offset-2">${esc(label)}</span>` : ''}
          <span class="trend-history-caret" aria-hidden="true">▾</span>
        </summary>
        <div class="trend-history-panel">${rowsHtml}</div>
      </details>
    `;
  }

  function renderMiniForm(formStr) {
    if (!formStr) return '';
    const chars = String(formStr).toUpperCase().replace(/[^WDL]/g, '').slice(-5).split('');
    if (!chars.length) return '';
    const mapLabel = { W: 'V', D: 'E', L: 'D' };
    const mapCls = { W: 'is-w', D: 'is-d', L: 'is-l' };
    return `<span class="form-mini-strip" title="Forma reciente">${chars
      .map((c) => `<span class="form-mini-char ${mapCls[c]}">${mapLabel[c]}</span>`)
      .join('')}</span>`;
  }

  function renderPickRoleBadge(role) {
    if (!role) return '';
    if (role === 'sweet_spot') {
      return '<span class="pick-role-badge pick-role-sweet">Punto Medio</span>';
    }
    if (role === 'anchor') {
      return '<span class="pick-role-badge pick-role-anchor">Ancla</span>';
    }
    if (role === 'value_upside') {
      return '<span class="pick-role-badge pick-role-upside">Alto Valor</span>';
    }
    return '';
  }

  function renderRaycastCategoryBadge(pk) {
    const isNba = pk.sport === 'nba';
    const cat = String(pk.category || '');
    let cls = 'raycast-badge-result';
    let svgPath = '<circle cx="12" cy="12" r="8"/><path stroke-linecap="round" stroke-linejoin="round" d="M12 8v8M8 12h8"/>';

    if (isNba || cat === 'NBA') {
      cls = 'raycast-badge-nba';
      svgPath = '<circle cx="12" cy="12" r="9"/><path stroke-linecap="round" d="M3.6 9.5c4.5 1.8 12.3 1.8 16.8 0M3.6 14.5c4.5-1.8 12.3-1.8 16.8 0M12 3v18"/>';
    } else if (cat === 'Goles') {
      cls = 'raycast-badge-goals';
      svgPath = '<circle cx="12" cy="12" r="9"/><path stroke-linecap="round" stroke-linejoin="round" d="M12 7l3 2.2-1.1 3.6h-3.8L9 9.2 12 7z"/>';
    } else if (cat === 'Córners') {
      cls = 'raycast-badge-corners';
      svgPath = '<path stroke-linecap="round" stroke-linejoin="round" d="M5 19V5m0 0l10 3.5L5 12"/>';
    } else if (cat === 'Tarjetas') {
      cls = 'raycast-badge-cards';
      svgPath = '<rect x="7" y="4" width="10" height="16" rx="1.8"/>';
    } else if (cat === 'Jugador' || cat === 'Goleador') {
      cls = 'raycast-badge-player';
      svgPath = '<path stroke-linecap="round" stroke-linejoin="round" d="M16 10a4 4 0 10-8 0 4 4 0 008 0zm-11 9a7 7 0 0114 0"/>';
    }

    return `<span class="raycast-icon-badge ${cls}" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">${svgPath}</svg></span>`;
  }

  function renderWelcomeTopPickCard(pk, idx = 0, isSelected = false) {
    const timeLabel = pk.status_state === 'in'
      ? 'EN VIVO'
      : esc(formatMatchDate(pk.date));
    const edgeText = pk.edge_pct !== null && pk.edge_pct !== undefined && Number(pk.edge_pct) >= 2.0
      ? `+${esc(pk.edge_pct)}% EV`
      : esc(pk.confidence_label || '');
    const edgeColor = pk.edge_pct !== null && pk.edge_pct !== undefined && Number(pk.edge_pct) >= 2.0
      ? 'text-[#30D158]'
      : 'text-amber-300';

    return `
      <button
        type="button"
        role="option"
        aria-selected="${isSelected ? 'true' : 'false'}"
        data-pick-idx="${idx}"
        class="raycast-pick-row card-reveal ${isSelected ? 'is-selected' : ''}"
      >
        <div class="flex items-center gap-2.5 min-w-0 flex-1">
          ${renderRaycastCategoryBadge(pk)}
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-1.5 min-w-0">
              <span class="text-[13px] font-medium text-zinc-100 truncate">${esc(pk.home_team)} vs ${esc(pk.away_team)}</span>
              ${pk.status_state === 'in' ? '<span class="w-1.5 h-1.5 rounded-full bg-[#30D158] animate-pulse shrink-0"></span>' : ''}
            </div>
            <span class="text-[11px] text-zinc-400 block truncate">${esc(pk.league_name)} · ${timeLabel} · <strong class="font-medium text-zinc-300">${esc(pk.selection)}</strong></span>
          </div>
        </div>
        <div class="flex items-center gap-2.5 shrink-0 font-mono text-xs tabular-nums">
          <span class="hidden sm:inline text-zinc-400">@${esc(pk.fair_odd ?? '--')}</span>
          <span class="font-semibold text-zinc-100">${esc(pk.probability_pct)}</span>
          <span class="hidden sm:inline font-semibold ${edgeColor}">${edgeText}</span>
          <kbd class="raycast-pick-enter">Enter ↵</kbd>
        </div>
      </button>
    `;
  }

  function renderWelcomeInspector(pk) {
    const panel = document.getElementById('welcome-inspector-panel');
    if (!panel) return;
    if (!pk) {
      panel.innerHTML = `<div class="py-10 text-center text-xs text-zinc-500">Selecciona un pick de la lista para ver su proyección estadística, tendencia y cuota justa.</div>`;
      return;
    }
    panel.classList.remove('raycast-inspector-enter');
    void panel.offsetWidth;
    panel.classList.add('raycast-inspector-enter');

    const confCls = pk.confidence_label === 'Máxima'
      ? 'bg-emerald-500/15 text-[#30D158] border-[#30D158]/35'
      : 'bg-amber-500/15 text-[#FFD60A] border-[#FFD60A]/30';
    const timeBadge = pk.status_state === 'in'
      ? `<span class="inline-flex items-center gap-1 text-2xs px-1.5 py-0.5 rounded bg-emerald-500/15 text-[#30D158] font-semibold"><span class="w-1.5 h-1.5 rounded-full bg-[#30D158] animate-pulse"></span>En vivo</span>`
      : `<span class="text-2xs text-zinc-400">${esc(formatMatchDate(pk.date))}</span>`;
    const edgeHtml = pk.edge_pct !== null && pk.edge_pct !== undefined && Number(pk.edge_pct) >= 2.0
      ? `<span class="edge-badge">Valor +${esc(pk.edge_pct)}%</span>`
      : `<span class="text-2xs px-2 py-0.5 rounded border font-medium ${confCls}">${esc(pk.confidence_label)}</span>`;
    const evTags = (pk.evidence_tags || [])
      .map((t) => `<span class="evidence-chip">${esc(t)}</span>`)
      .join('');
    const probWidth = Math.max(0, Math.min(100, parseFloat(String(pk.probability_pct || '0').replace('%', '')) || 0));

    panel.innerHTML = `
      <div class="space-y-1.5">
        <div class="flex items-center justify-between gap-2 flex-wrap">
          <span class="hero-eyebrow">${esc(pk.league_name)} · ${esc(pk.category)}</span>
          ${edgeHtml}
        </div>
        <h3 class="text-base font-semibold text-zinc-100 leading-snug">${esc(pk.home_team)} vs ${esc(pk.away_team)}</h3>
        <div class="flex items-center gap-2 flex-wrap">
          ${timeBadge}
          ${renderPickRoleBadge(pk.pick_role)}
        </div>
      </div>

      <div class="pick-selection-surface" style="margin-top: 0;">
        <div class="flex items-center justify-between gap-3">
          <div class="min-w-0">
            <span class="text-2xs text-zinc-500 block">${esc(pk.market_label)}</span>
            <strong class="text-sm font-semibold text-zinc-100 block truncate">${esc(pk.selection)}</strong>
          </div>
          <div class="text-right font-mono shrink-0">
            <strong class="text-lg font-bold text-[#30D158] block leading-tight">${esc(pk.probability_pct)}</strong>
            <span class="text-2xs text-zinc-400">Cuota mín. @${esc(pk.fair_odd ?? '--')}</span>
          </div>
        </div>
        <div class="flex items-center justify-between gap-2 mt-1.5">
          ${renderConfidencePill(pk.probability_pct)}
          <span class="text-[11px] text-zinc-500">Probabilidad estimada</span>
        </div>
        <div class="pick-prob-bar-track" aria-hidden="true">
          <div class="pick-prob-bar-fill" style="width: ${probWidth}%"></div>
        </div>
      </div>

      <div class="space-y-2 pt-2 border-t border-zinc-800/70">
        <span class="text-[11px] font-semibold uppercase tracking-wider text-zinc-500 block">Tendencia y Evidencia</span>
        <div class="flex items-center gap-1.5 flex-wrap">
          ${renderTrendDots(pk.trend_dots, pk.trend_label, pk.recent_matches)}
          ${evTags}
        </div>
      </div>

      <button
        type="button"
        class="inspector-cta-btn"
        data-jump-pick-sport="${esc(pk.sport)}"
        data-jump-pick-league="${esc(pk.league_code)}"
        data-jump-pick-match="${esc(pk.match_id)}"
        data-jump-pick-date="${esc(pk.local_date)}"
      >
        <span>Investigación 360°</span>
        <kbd class="!bg-[#0A0A0B]/20 !text-[#0A0A0B] !border-transparent">Enter ↵</kbd>
      </button>
    `;
    const barFill = panel.querySelector('.pick-prob-bar-fill');
    if (barFill) {
      animateWithMotion(
        barFill,
        [{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }],
        { duration: 520, easing: [0.16, 1, 0.3, 1] },
      );
    }
  }

  function matchesPickFilter(pk, filterVal) {
    if (!filterVal || filterVal === 'ALL') return true;
    if (filterVal === 'NBA') return pk.sport === 'nba';
    if (pk.sport === 'nba') return false;
    if (filterVal === 'Jugador') return pk.category === 'Jugador' || pk.category === 'Goleador';
    return pk.category === filterVal;
  }

  function matchesPickSearch(pk, query) {
    if (!query) return true;
    const q = query.trim().toLowerCase();
    if (!q) return true;
    const haystack = `${pk.home_team} ${pk.away_team} ${pk.league_name} ${pk.selection} ${pk.category} ${pk.market_label}`.toLowerCase();
    return haystack.includes(q);
  }

  function renderWelcomePicksFromState() {
    const picksGrid = document.getElementById('welcome-top-picks-grid');
    const picksMeta = document.getElementById('welcome-picks-meta');
    const footerStatus = document.getElementById('footer-system-status');
    if (!picksGrid || !state.welcomeData) return;

    const data = state.welcomeData;
    const f = state.welcomeMarketFilter || 'ALL';
    const q = state.welcomeSearchQuery || '';
    const topPicks = (data.top_picks || []).filter((pk) => matchesPickFilter(pk, f) && matchesPickSearch(pk, q));
    const tomorrowPicks = (data.tomorrow_picks || []).filter((pk) => matchesPickFilter(pk, f) && matchesPickSearch(pk, q));

    const combined = [...topPicks, ...tomorrowPicks];
    state.welcomeRenderedPicks = combined;
    if (state.welcomeSelectedIdx >= combined.length) {
      state.welcomeSelectedIdx = Math.max(0, combined.length - 1);
    }

    if (picksMeta) {
      picksMeta.textContent = `${topPicks.length} picks activos · ${data.stats.leagues_playing_today} ligas hoy`;
    }
    if (footerStatus) {
      footerStatus.textContent = `Live Sync · ${topPicks.length} picks activos · ${data.stats.leagues_playing_today} ligas hoy`;
    }

    if (combined.length > 0) {
      let html = topPicks.map((pk, idx) => renderWelcomeTopPickCard(pk, idx, idx === state.welcomeSelectedIdx)).join('');
      if (tomorrowPicks.length > 0) {
        const offset = topPicks.length;
        html += `
          <div class="pt-2.5 pb-1 px-2 border-t border-zinc-800/70 flex items-center justify-between">
            <span class="text-xs font-semibold text-zinc-300">Adelanto de mañana (${esc(formatShortDay(data.tomorrow || addDaysISO(getLocalTodayISO(), 1)))})</span>
            <span class="text-2xs font-mono text-zinc-500">${tomorrowPicks.length} selecciones</span>
          </div>
        ` + tomorrowPicks.map((pk, i) => renderWelcomeTopPickCard(pk, offset + i, offset + i === state.welcomeSelectedIdx)).join('');
      }
      picksGrid.innerHTML = html;
      renderWelcomeInspector(combined[state.welcomeSelectedIdx]);
      observeCardReveals(picksGrid);
      requestAnimationFrame(() => {
        picksGrid.classList.toggle('has-scroll-fade', picksGrid.scrollHeight > picksGrid.clientHeight + 4);
      });
    } else {
      picksGrid.innerHTML = `<div class="p-8 text-center text-sm text-zinc-400">No hay picks que coincidan con este filtro o búsqueda.</div>`;
      picksGrid.classList.remove('has-scroll-fade');
      renderWelcomeInspector(null);
    }
  }

  function renderWelcomeParlayCard(parlay) {
    const profileCls = parlay.profile === 'Conservador'
      ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/35'
      : parlay.profile === 'Equilibrado'
        ? 'bg-sky-500/15 text-sky-300 border-sky-500/35'
        : 'bg-amber-500/15 text-amber-300 border-amber-500/35';

    const legsHtml = (parlay.legs || []).map((leg) => `
      <div class="parlay-leg-row">
        <div class="min-w-0">
          <div class="flex items-center gap-1.5 flex-wrap">
            <span class="text-2xs font-semibold text-zinc-300">${esc(leg.league_name)}</span>
            <span class="text-2xs text-zinc-500 truncate">${esc(leg.home_team)} vs ${esc(leg.away_team)}</span>
          </div>
          <strong class="text-xs font-semibold text-zinc-100 block truncate">${esc(leg.selection)}</strong>
        </div>
        <div class="text-right font-mono shrink-0">
          <span class="text-xs font-bold text-emerald-400 block">${esc(leg.probability_pct)}</span>
          <span class="text-2xs text-zinc-400">@${esc(leg.fair_odd)}</span>
        </div>
      </div>
    `).join('');

    return `
      <article class="parlay-card card-reveal">
        <div class="space-y-2">
          <div class="flex items-center justify-between gap-2">
            <span class="text-2xs px-2 py-0.5 rounded border font-semibold ${profileCls}">${esc(parlay.profile)}</span>
            <span class="text-2xs font-mono text-zinc-400">${esc(parlay.legs_count)} selecciones</span>
          </div>
          <div>
            <h3 class="text-sm font-semibold text-zinc-100">${esc(parlay.title)}</h3>
            <p class="text-xs text-zinc-400 mt-0.5">${esc(parlay.recommendation_copy)}</p>
          </div>
          <div class="space-y-1.5 pt-1">
            ${legsHtml}
          </div>
        </div>
        <div class="flex items-center justify-between gap-2 pt-2.5 border-t border-zinc-800/60 font-mono">
          <div>
            <span class="text-2xs text-zinc-500 block">Prob. combinada</span>
            <strong class="text-sm font-bold text-zinc-200">${esc(parlay.combined_probability_pct)}</strong>
          </div>
          <div class="text-right">
            <span class="text-2xs text-zinc-500 block">Momio estimado</span>
            <strong class="text-base font-bold text-emerald-400">${esc(parlay.estimated_odd)}x</strong>
          </div>
        </div>
      </article>
    `;
  }

  function renderWelcomeParlaysFromState() {
    const section = document.getElementById('welcome-parlays-section');
    const grid = document.getElementById('welcome-parlays-grid');
    const meta = document.getElementById('welcome-parlays-meta');
    if (!section || !grid || !state.welcomeData) return;

    const parlays = state.welcomeData.recommended_parlays || [];
    if (parlays.length === 0) {
      section.classList.add('hidden');
      grid.innerHTML = '';
      return;
    }

    section.classList.remove('hidden');
    if (meta) {
      meta.textContent = `${parlays.length} combinaciones activas`;
    }
    grid.innerHTML = parlays.map(renderWelcomeParlayCard).join('');
    observeCardReveals(grid);
  }

  async function loadWelcomeOverview(forceRefresh = false) {
    const leaguesGrid = document.getElementById('welcome-leagues-grid');
    const picksGrid = document.getElementById('welcome-top-picks-grid');
    const todayLbl = document.getElementById('welcome-today-label');
    const liveBadge = document.getElementById('welcome-live-badge');
    const picksMeta = document.getElementById('welcome-picks-meta');
    if (!leaguesGrid || !picksGrid) return;

    if (forceRefresh) {
      leaguesGrid.innerHTML = `<div class="surface-panel rounded-xl p-6 text-center text-sm text-zinc-400 animate-pulse sm:col-span-2 lg:col-span-4">Actualizando ligas y picks destacados...</div>`;
    }

    try {
      const qs = new URLSearchParams({ tz: USER_TZ });
      if (forceRefresh) qs.set('refresh', 'true');
      const res = await fetch(`/api/overview/welcome?${qs.toString()}`);
      const data = await res.json();
      state.welcomeLoaded = true;

      if (todayLbl) {
        const tzDisplay = data.timezone || USER_TZ;
        todayLbl.textContent = `${formatDayHeading(data.today || getLocalTodayISO())} · ${tzDisplay}`;
      }
      if (liveBadge) {
        if (data.stats && data.stats.live_now > 0) {
          liveBadge.classList.remove('hidden');
          liveBadge.textContent = `● ${data.stats.live_now} partidos en vivo ahora`;
        } else {
          liveBadge.classList.add('hidden');
        }
      }

      const allLeagues = [data.nba, ...(data.leagues || [])].filter(Boolean);
      leaguesGrid.innerHTML = allLeagues.map(renderWelcomeLeagueCard).join('');
      observeCardReveals(leaguesGrid);

      state.welcomeData = data;
      renderWelcomePicksFromState();
      renderWelcomeParlaysFromState();
    } catch (err) {
      console.error(err);
      leaguesGrid.innerHTML = `<div class="surface-panel rounded-xl p-6 text-center text-sm text-rose-400 sm:col-span-2 lg:col-span-4">Error al cargar el resumen inicial.</div>`;
    }
  }

  async function loadLeaguesCatalog() {
    try {
      const res = await fetch('/api/leagues');
      const list = await res.json();
      list.forEach((item) => {
        state.leaguesCatalog[item.code] = item;
      });
      updateLeagueUI(state.leagueCode);
    } catch (err) {
      console.error('Error loading leagues catalog:', err);
    }
  }

  function renderPicksItemsHtml(picks) {
    if (!picks || picks.length === 0) {
      return `<p class="text-xs text-zinc-500">Partido parejo · Sin ventaja estadística clara en este instante.</p>`;
    }

    return picks.map((pk) => {
      const tierClass = pk.confidence_label === 'Alta'
        ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
        : pk.confidence_label === 'Valor Prop'
          ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
          : 'bg-zinc-800 text-zinc-300 border-zinc-700';
      const edgeTag = pk.edge_pct !== null && pk.edge_pct !== undefined && Number(pk.edge_pct) >= 2.0
        ? `<span class="edge-badge">Valor +${esc(pk.edge_pct)}%</span>`
        : `<span class="text-2xs px-1.5 py-0.5 rounded border font-medium ${tierClass}">${esc(pk.confidence_label)}</span>`;
      const evTags = (pk.evidence_tags || [])
        .map((t) => `<span class="evidence-chip">${esc(t)}</span>`)
        .join('');

      return `
        <div class="pick-item-card space-y-1.5">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <div class="flex items-center gap-1.5 flex-wrap mb-0.5">
                <span class="text-2xs font-medium text-zinc-400">${esc(pk.category)} · ${esc(pk.market_label)}</span>
                ${edgeTag}
                ${renderPickRoleBadge(pk.pick_role)}
              </div>
              <strong class="text-sm font-semibold text-zinc-100 block">${esc(pk.selection)}</strong>
            </div>
            <div class="text-right font-mono shrink-0">
              <strong class="text-sm font-bold text-emerald-400 block">${esc(pk.probability_pct)}</strong>
              <span class="text-2xs text-zinc-400">Cuota mín. @${esc(pk.fair_odd)}</span>
            </div>
          </div>
          <div class="flex items-center gap-1.5 flex-wrap">
            ${pk.trend_dots ? renderTrendDots(pk.trend_dots, pk.trend_label, pk.recent_matches) : ''}
            ${evTags}
          </div>
          <p class="text-xs text-zinc-400">${esc(pk.rationale)}</p>
        </div>
      `;
    }).join('');
  }

  function renderSettledPicksHtml(picks, summary) {
    if (!picks || picks.length === 0) {
      return `<p class="text-xs text-zinc-500">Sin picks prepartido registrados para este partido.</p>`;
    }
    const badgeMap = {
      won: ['✔ Acertado', 'bg-emerald-500/15 text-emerald-400 border-emerald-500/35'],
      lost: ['✘ Fallado', 'bg-rose-500/15 text-rose-400 border-rose-500/35'],
      void: ['– Anulado', 'bg-zinc-800 text-zinc-400 border-zinc-700'],
      pending: ['⏳ Pendiente', 'bg-zinc-800 text-zinc-400 border-zinc-700'],
    };
    const header = summary
      ? `<div class="flex items-center justify-between text-2xs font-mono text-zinc-400 pb-1">
           <span>Picks prepartido (${esc(summary.total)})</span>
           <span><strong class="text-emerald-400">${esc(summary.won)}✔</strong> · <strong class="text-rose-400">${esc(summary.lost)}✘</strong></span>
         </div>`
      : '';
    return header + picks.map((pk) => {
      const [lbl, cls] = badgeMap[pk.status] || badgeMap.pending;
      return `
        <div class="pick-item-card space-y-1">
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <div class="flex items-center gap-1.5 flex-wrap">
                <span class="text-2xs font-mono text-zinc-400">${esc(pk.category)}</span>
                <span class="text-2xs font-mono px-1.5 py-0.5 rounded border font-medium ${cls}">${lbl}</span>
              </div>
              <strong class="text-xs font-semibold text-zinc-100 block mt-0.5">${esc(pk.selection)}</strong>
            </div>
            <div class="text-right font-mono shrink-0">
              <strong class="text-xs font-semibold text-emerald-400 block">${esc(pk.probability_pct)}</strong>
              <span class="text-2xs text-zinc-400">@${esc(pk.fair_odd ?? '--')}</span>
            </div>
          </div>
          ${pk.result_note ? `<p class="text-2xs font-mono text-zinc-400">${esc(pk.result_note)}</p>` : ''}
        </div>
      `;
    }).join('');
  }

  function formatEventPill(ev) {
    if (ev.event_type === 'GOAL' || ev.event_type === 'PENALTY_GOAL' || ev.event_type === 'OWN_GOAL') {
      const suffix = ev.event_type === 'PENALTY_GOAL' ? ' (P)' : ev.event_type === 'OWN_GOAL' ? ' (PP)' : '';
      return `<span class="text-2xs font-mono px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/25">Gol ${esc(ev.minute_display)} ${esc(ev.player_name)}${suffix}</span>`;
    }
    if (ev.event_type === 'RED_CARD') {
      return `<span class="text-2xs font-mono px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">Roja ${esc(ev.minute_display)} ${esc(ev.player_name)}</span>`;
    }
    return `<span class="text-2xs font-mono px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/20">Amar. ${esc(ev.minute_display)} ${esc(ev.player_name)}</span>`;
  }

  function renderMatchCard(m) {
    const pred = m.prediction;
    const p1x2 = pred.probabilities_1x2;
    const corners = m.corners;
    const cards = m.cards;
    const abs = m.absences_impact;
    const h2h = m.h2h || { has_history: false };
    const lp = m.live_progression;
    const isLive = Boolean(lp && lp.is_live);
    const picks = m.recommended_picks || [];
    const topScorer = m.player_props.top_goalscorers[0];
    const topShooter = m.player_props.top_shots_on_target[0];

    const matchIdNum = Number(m.id);
    const isPicksOpen = state.expandedPickMatchIds.has(matchIdNum);

    const totalAbsCount = abs.home_absences.length + abs.away_absences.length;
    const xgDeltaHome = abs.xg_deltas.xg_home_delta;
    const xgDeltaAway = abs.xg_deltas.xg_away_delta;

    const absBadgeHtml = state.includeAbsences && totalAbsCount > 0
      ? `<span class="text-2xs font-mono px-2 py-0.5 rounded bg-rose-500/10 text-rose-300">
           ${totalAbsCount} baja(s) · Impacto en goles ${xgDeltaHome >= 0 ? '+' : ''}${xgDeltaHome} / ${xgDeltaAway >= 0 ? '+' : ''}${xgDeltaAway}
         </span>`
      : '';

    const h2hBadgeHtml = h2h.has_history
      ? `<span class="text-2xs font-mono text-zinc-400" title="${esc(h2h.insight)}">
           Historial (${esc(h2h.matches_count)}): <strong class="text-zinc-200">${esc(h2h.summary_short)}</strong>
         </span>`
      : '';

    const eloH2hDelta = Number(m.elo_ratings.h2h_delta_home || 0);
    const homeEloExtra = eloH2hDelta !== 0
      ? `<span class="text-zinc-500">(${eloH2hDelta > 0 ? '+' : ''}${eloH2hDelta} hist.)</span>`
      : '';

    const overCornerLine = corners.total_lines.find((l) => l.line === 9.5) || corners.total_lines[1] || corners.total_lines[0];
    const overCardLine = cards.card_lines.find((l) => l.line === 4.5) || cards.card_lines[1] || cards.card_lines[0];

    const venueLabel = m.venue ? `<span class="text-zinc-600">·</span><span class="truncate max-w-[175px]">${esc(m.venue)}</span>` : '';

    const isFinished = m.status_state === 'post';
    const finScore = m.final_score || (lp ? lp.score : null);
    const dateLabel = m.time_valid === false
      ? `${formatShortDay(m.local_date || toLocalISODate(m.date))} · Horario por confirmar`
      : formatMatchDate(m.date);

    const leagueBadgeHtml = state.leagueCode === 'ALL' && m._leagueName
      ? `<span class="match-league-badge">${esc(m._leagueName)}</span>`
      : '';

    const metaLeftHtml = isLive
      ? `<span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-semibold text-2xs">
           <span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
           EN VIVO · ${esc(lp.display_clock)} (${esc(lp.phase_label)})
         </span>
         ${leagueBadgeHtml}
         ${venueLabel}`
      : isFinished
        ? `<span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-zinc-900 text-zinc-300 border border-zinc-700 font-semibold text-2xs">
             FINALIZADO${finScore ? ` · ${esc(finScore.home)} - ${esc(finScore.away)}` : ''}
           </span>
           ${leagueBadgeHtml}
           ${venueLabel}`
        : `${leagueBadgeHtml}<span class="text-zinc-300">${esc(dateLabel)}</span>${venueLabel}`;

    const redHomeBadge = isLive && lp.live_stats.red_cards_home > 0
      ? `<span class="px-1 py-0.2 rounded bg-rose-500 text-white text-2xs font-mono font-semibold" title="Tarjetas rojas local">${esc(lp.live_stats.red_cards_home)}R</span>`
      : '';
    const redAwayBadge = isLive && lp.live_stats.red_cards_away > 0
      ? `<span class="px-1 py-0.2 rounded bg-rose-500 text-white text-2xs font-mono font-semibold" title="Tarjetas rojas visitante">${esc(lp.live_stats.red_cards_away)}R</span>`
      : '';

    const homeRightMetricHtml = (isLive || isFinished) && finScore
      ? `<div class="font-mono shrink-0 flex items-baseline gap-2.5">
           <span class="text-2xs text-zinc-400">${esc(pred.expected_goals.home)} goles esp.</span>
           <strong class="text-lg font-semibold text-zinc-100 bg-zinc-900 border border-zinc-700/80 px-2 py-0.5 rounded-md">${esc(finScore.home)}</strong>
         </div>`
      : `<div class="font-mono shrink-0 text-right">
           <strong class="text-base font-semibold text-emerald-400">${esc(pred.expected_goals.home)}</strong>
           <span class="text-2xs text-zinc-500 ml-0.5">goles esp.</span>
         </div>`;

    const awayRightMetricHtml = (isLive || isFinished) && finScore
      ? `<div class="font-mono shrink-0 flex items-baseline gap-2.5">
           <span class="text-2xs text-zinc-400">${esc(pred.expected_goals.away)} goles esp.</span>
           <strong class="text-lg font-semibold text-zinc-100 bg-zinc-900 border border-zinc-700/80 px-2 py-0.5 rounded-md">${esc(finScore.away)}</strong>
         </div>`
      : `<div class="font-mono shrink-0 text-right">
           <strong class="text-base font-semibold text-zinc-200">${esc(pred.expected_goals.away)}</strong>
           <span class="text-2xs text-zinc-500 ml-0.5">goles esp.</span>
         </div>`;

    let liveTrackerStripHtml = '';
    if (isLive) {
      const ls = lp.live_stats;
      const keyEvents = (lp.events || [])
        .filter((e) => e.event_type !== 'YELLOW_CARD')
        .concat((lp.events || []).filter((e) => e.event_type === 'YELLOW_CARD'))
        .slice(0, 4);
      const eventsRow = keyEvents.length > 0
        ? `<div class="flex items-center flex-wrap gap-1 pt-0.5">${keyEvents.map(formatEventPill).join('')}</div>`
        : '';

      liveTrackerStripHtml = `
        <div class="p-2.5 rounded-lg bg-zinc-950/90 border border-zinc-800/80 space-y-2">
          <div class="flex items-center justify-between text-2xs font-mono text-zinc-400">
            <span>En juego · ${esc(lp.display_clock)} (${esc(lp.phase_label)})</span>
            <span class="text-emerald-400">xG rest: +${esc(lp.remaining_projections.xg_home)} / +${esc(lp.remaining_projections.xg_away)}</span>
          </div>
          <progress class="match-progress-bar" max="90" value="${esc(lp.progress_value_90)}" aria-label="Tiempo de juego ${esc(lp.display_clock)}"></progress>
          <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-2xs font-mono text-zinc-300">
            <span>Pos: <strong>${esc(ls.possession_home)}%</strong>–<strong>${esc(ls.possession_away)}%</strong></span>
            <span>Tiros: <strong>${esc(ls.shots_home)}</strong>–<strong>${esc(ls.shots_away)}</strong> (${esc(ls.sot_home)}–${esc(ls.sot_away)} a puerta)</span>
            <span>Córners: <strong>${esc(ls.corners_home)}</strong>–<strong>${esc(ls.corners_away)}</strong></span>
            <span>Tarj: <strong>${esc(ls.yellow_cards_home)}A</strong>–<strong>${esc(ls.yellow_cards_away)}A</strong></span>
          </div>
          ${eventsRow}
        </div>
      `;
    } else if (isFinished && m.final_stats) {
      const fs = m.final_stats;
      const finEvents = (fs.events || [])
        .filter((e) => e.event_type !== 'YELLOW_CARD')
        .slice(0, 5);
      const finEventsRow = finEvents.length > 0
        ? `<div class="flex items-center flex-wrap gap-1 pt-0.5">${finEvents.map(formatEventPill).join('')}</div>`
        : '';
      const settledHtml = m.settled_picks && m.settled_picks.length > 0
        ? `<div class="space-y-1.5 pt-2 border-t border-zinc-800/60">${renderSettledPicksHtml(m.settled_picks, m.picks_summary)}</div>`
        : '';
      liveTrackerStripHtml = `
        <div class="p-2.5 rounded-lg bg-zinc-950/90 border border-zinc-800/80 space-y-2">
          <div class="flex items-center justify-between text-2xs font-mono text-zinc-400">
            <span>Estadísticas finales</span>
            <span>Pos: <strong class="text-zinc-200">${esc(fs.possession.home)}%</strong>–<strong class="text-zinc-200">${esc(fs.possession.away)}%</strong></span>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-2xs font-mono text-zinc-300">
            <span>Tiros: <strong>${esc(fs.shots.home)}</strong>–<strong>${esc(fs.shots.away)}</strong> (${esc(fs.sot.home)}–${esc(fs.sot.away)} SOT)</span>
            <span>Córners: <strong>${esc(fs.corners.home)}</strong>–<strong>${esc(fs.corners.away)}</strong></span>
            <span>Tarj: <strong>${esc(fs.yellow_cards.home)}A</strong>–<strong>${esc(fs.yellow_cards.away)}A</strong></span>
          </div>
          ${finEventsRow}
          ${settledHtml}
        </div>
      `;
    }

    const article = document.createElement('article');
    article.className = isLive ? 'match-card card-reveal is-live-card' : 'match-card card-reveal';
    article.innerHTML = `
      <!-- Row 1: Date/Live Clock, Venue & Official Referee -->
      <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-400 pb-2 border-b border-zinc-800/70">
        <div class="font-mono flex items-center gap-1.5 min-w-0">
          ${metaLeftHtml}
        </div>
        ${m.referee_is_official
          ? `<span class="font-mono text-2xs text-zinc-400">Árb: <strong class="text-zinc-200 font-medium">${esc(cards.referee.name)}</strong></span>`
          : ''}
      </div>

      <!-- Row 2: Scoreboard Teams, Elo & xG -->
      <div class="space-y-2.5">
        <div class="space-y-1.5">
          <div class="flex items-center justify-between gap-3">
            <div class="flex items-center gap-2 min-w-0">
              <h3 class="font-semibold text-base text-zinc-100 truncate">${esc(m.home_team)}</h3>
              ${redHomeBadge}
              ${m.team_forms && m.team_forms.home ? renderMiniForm(m.team_forms.home) : `<span class="text-xs font-mono text-zinc-400 shrink-0">Elo ${esc(m.elo_ratings.home)}</span>`}
            </div>
            ${homeRightMetricHtml}
          </div>

          <div class="flex items-center justify-between gap-3">
            <div class="flex items-center gap-2 min-w-0">
              <h3 class="font-semibold text-base text-zinc-100 truncate">${esc(m.away_team)}</h3>
              ${redAwayBadge}
              ${m.team_forms && m.team_forms.away ? renderMiniForm(m.team_forms.away) : `<span class="text-xs font-mono text-zinc-400 shrink-0">Elo ${esc(m.elo_ratings.away)}</span>`}
            </div>
            ${awayRightMetricHtml}
          </div>
        </div>

        ${!isFinished && picks[0] ? `
          <div class="featured-pick-strip">
            <div class="min-w-0">
              <div class="flex items-center gap-1.5 flex-wrap">
                <span class="text-2xs font-semibold uppercase tracking-wide text-emerald-400">Pick Destacado</span>
                ${picks[0].edge_pct && Number(picks[0].edge_pct) >= 2.0 ? `<span class="edge-badge">+${esc(picks[0].edge_pct)}% valor</span>` : ''}
              </div>
              <strong class="text-xs font-semibold text-zinc-100 block truncate">${esc(picks[0].selection)}</strong>
              <div class="mt-0.5">${renderTrendDots(picks[0].trend_dots, picks[0].trend_label, picks[0].recent_matches)}</div>
            </div>
            <div class="text-right font-mono shrink-0">
              <strong class="text-sm font-bold text-emerald-400 block">${esc(picks[0].probability_pct)}</strong>
              <span class="text-2xs text-zinc-400">@${esc(picks[0].fair_odd)}</span>
            </div>
          </div>
        ` : ''}

        ${liveTrackerStripHtml}

        <div class="flex items-center justify-between flex-wrap gap-1.5 pt-0.5">
          <div class="flex items-center flex-wrap gap-1.5">
            ${h2hBadgeHtml}
            ${absBadgeHtml}
          </div>
          <span class="text-2xs font-mono text-zinc-500">Marcador Top: <strong class="text-zinc-300">${esc(pred.top_exact_scores[0].score)}</strong> (${esc(pred.top_exact_scores[0].percentage)})</span>
        </div>
      </div>

      <!-- Row 3: 1X2 Probabilities + Minimalist Secondary Grid -->
      <div class="space-y-3">
        <div class="space-y-1.5">
          <div class="grid grid-cols-3 text-xs font-mono">
            <div class="text-left">
              <span class="text-zinc-500">1</span>
              <strong class="text-emerald-400 font-semibold ml-1">${esc(p1x2.home_win_pct)}</strong>
              <span class="text-zinc-500 text-2xs ml-0.5">@${esc(p1x2.fair_odds['1'] ?? '--')}</span>
            </div>
            <div class="text-center">
              <span class="text-zinc-500">X</span>
              <strong class="text-zinc-300 font-semibold ml-1">${esc(p1x2.draw_pct)}</strong>
              <span class="text-zinc-500 text-2xs ml-0.5">@${esc(p1x2.fair_odds['X'] ?? '--')}</span>
            </div>
            <div class="text-right">
              <span class="text-zinc-500">2</span>
              <strong class="text-rose-400 font-semibold ml-1">${esc(p1x2.away_win_pct)}</strong>
              <span class="text-zinc-500 text-2xs ml-0.5">@${esc(p1x2.fair_odds['2'] ?? '--')}</span>
            </div>
          </div>
          <div class="prob-bar-track" style="--prob-home: ${esc(p1x2.home_win_pct)}; --prob-draw: ${esc(p1x2.draw_pct)}; --prob-away: ${esc(p1x2.away_win_pct)};">
            <div class="prob-seg-home"></div>
            <div class="prob-seg-draw"></div>
            <div class="prob-seg-away"></div>
          </div>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <div class="p-2 rounded-lg bg-zinc-900/70 border border-zinc-800/70">
            <span class="text-2xs text-zinc-500 block">${isLive ? 'Córners Proy.' : 'Córners'}</span>
            <strong class="text-xs font-mono font-semibold text-zinc-100 block">${esc(corners.expected.total)}</strong>
            <span class="text-2xs font-mono text-zinc-400">+${esc(overCornerLine.line)}: ${esc(overCornerLine.over_pct)}</span>
          </div>
          <div class="p-2 rounded-lg bg-zinc-900/70 border border-zinc-800/70">
            <span class="text-2xs text-zinc-500 block">${isLive ? 'Tarjetas Proy.' : 'Tarjetas'}</span>
            <strong class="text-xs font-mono font-semibold text-zinc-100 block">${esc(cards.expected_cards.total_cards)}</strong>
            <span class="text-2xs font-mono text-zinc-400">+${esc(overCardLine.line)}: ${esc(overCardLine.over_pct)}</span>
          </div>
          <div class="p-2 rounded-lg bg-zinc-900/70 border border-zinc-800/70 min-w-0">
            <span class="text-2xs text-zinc-500 block">${isLive ? 'Próx. Gol' : 'Goleador'}</span>
            <strong class="text-xs font-medium text-zinc-100 truncate block">${esc(topScorer ? topScorer.name : '--')}</strong>
            <span class="text-2xs font-mono text-emerald-400">${esc(topScorer ? topScorer.goalscoring.anytime_pct : '--')}</span>
          </div>
          <div class="p-2 rounded-lg bg-zinc-900/70 border border-zinc-800/70 min-w-0">
            <span class="text-2xs text-zinc-500 block">Al Arco</span>
            <strong class="text-xs font-medium text-zinc-100 truncate block">${esc(topShooter ? topShooter.name : '--')}</strong>
            <span class="text-2xs font-mono text-zinc-300">${esc(topShooter ? topShooter.shooting.expected_sot + ' tiros al arco' : '--')}</span>
          </div>
        </div>
      </div>

      <!-- Row 4: Action Bar (Picks Button + Deep Modal Button) -->
      <div class="pt-2.5 border-t border-zinc-800/70 flex flex-wrap items-center justify-between gap-2">
        <div class="text-2xs font-mono text-zinc-400">
          +2.5 goles: <strong class="text-zinc-200">${esc(pred.goals_markets.over_2_5_pct)}</strong>
          <span class="text-zinc-700 mx-1">·</span>
          Ambos marcan: <strong class="text-zinc-200">${esc(pred.goals_markets.btts_yes_pct)}</strong>
        </div>

        <div class="flex items-center gap-2">
          <button
            type="button"
            data-toggle-picks="${esc(m.id)}"
            aria-expanded="${isPicksOpen ? 'true' : 'false'}"
            aria-controls="picks-panel-${esc(m.id)}"
            class="btn-picks-toggle px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 text-zinc-200 border border-zinc-700/80 text-xs font-medium transition"
          >
            ${isPicksOpen ? 'Ocultar Picks' : `Ver Picks (${picks.length})`}
          </button>

          <button
            type="button"
            data-open-match="${esc(m.id)}"
            class="px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500 hover:text-zinc-950 text-emerald-400 border border-emerald-500/30 text-xs font-semibold transition"
          >
            Detalles
          </button>
        </div>
      </div>

      <!-- Collapsible Picks Panel (visible only when toggled via button) -->
      <div id="picks-panel-${esc(m.id)}" class="picks-drawer space-y-2" ${isPicksOpen ? '' : 'hidden'}>
        <div class="flex items-center justify-between text-2xs font-mono text-zinc-400">
          <span>${isLive ? 'PICKS EN VIVO RECALCULADOS' : 'PICKS RECOMENDADOS'}</span>
          <span>Cuota recomendada</span>
        </div>
        <div class="space-y-2">
          ${renderPicksItemsHtml(picks)}
        </div>
      </div>
    `;
    return article;
  }

  function renderCardsFromCache(skipAnimation = false) {
    const grid = document.getElementById('matches-grid');
    if (!grid) return;
    state.listSelectedIdx = -1;
    grid.innerHTML = '';

    const activeItems = [];
    const finishedItems = [];
    state.matchesCache.forEach((m) => {
      if (state.onlyLiveFilter && !m.live_progression) return;
      if (m.status_state === 'post') {
        finishedItems.push(m);
      } else {
        activeItems.push(m);
      }
    });

    if (activeItems.length === 0 && finishedItems.length === 0) {
      if (state.onlyLiveFilter) {
        grid.innerHTML = `<div class="surface-panel rounded-xl p-8 text-center text-sm text-zinc-400">No hay partidos en vivo en este momento para el torneo seleccionado.</div>`;
        return;
      }
      const nextHint = state.matchesNextDate
        ? `<button type="button" id="btn-jump-next-date" data-next-date="${esc(state.matchesNextDate)}" class="mt-3 px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 text-xs font-semibold transition">
             Ver próxima jornada (${esc(formatShortDay(state.matchesNextDate))}) →
           </button>`
        : `<button type="button" id="btn-show-all-dates" class="mt-3 px-4 py-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 text-zinc-200 border border-zinc-700 text-xs font-medium transition">
             Ver todos los próximos partidos
           </button>`;
      grid.innerHTML = `
        <div class="surface-panel rounded-xl p-8 text-center space-y-1">
          <p class="text-sm font-medium text-zinc-200">Sin partidos programados para la fecha seleccionada.</p>
          <p class="text-xs text-zinc-400">${state.matchesNextDate ? `Próximo partido disponible: ${esc(formatDayHeading(state.matchesNextDate))}.` : 'Prueba seleccionando otro rango de fechas o competición.'}</p>
          <div>${nextHint}</div>
        </div>
      `;
      return;
    }

    if (activeItems.length === 0 && finishedItems.length > 0) {
      const nextHint = state.matchesNextDate
        ? `<button type="button" id="btn-jump-next-date" data-next-date="${esc(state.matchesNextDate)}" class="px-3.5 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 text-xs font-semibold transition shrink-0">
             Ver próxima jornada (${esc(formatShortDay(state.matchesNextDate))}) →
           </button>`
        : '';
      const infoBanner = document.createElement('div');
      infoBanner.className = 'surface-panel rounded-xl p-4 flex flex-wrap items-center justify-between gap-3';
      infoBanner.innerHTML = `
        <div>
          <p class="text-sm font-medium text-zinc-200">Los partidos de hoy en esta liga ya finalizaron.</p>
          <p class="text-xs text-zinc-400">${state.matchesNextDate ? `Próxima jornada disponible: ${esc(formatDayHeading(state.matchesNextDate))}.` : 'Puedes revisar los marcadores de hoy abajo.'}</p>
        </div>
        ${nextHint}
      `;
      grid.appendChild(infoBanner);
    }

    // Group active matches chronologically by local calendar date
    const groups = new Map();
    activeItems.forEach((m) => {
      const dKey = m.local_date || toLocalISODate(m.date);
      if (!groups.has(dKey)) groups.set(dKey, []);
      groups.get(dKey).push(m);
    });

    const sortedDays = Array.from(groups.keys()).sort();
    sortedDays.forEach((dayIso) => {
      const dayMatches = groups.get(dayIso);
      const section = document.createElement('div');
      section.className = 'space-y-3';
      section.innerHTML = `
        <div class="day-section-header">
          <h3 class="text-sm font-semibold text-zinc-100">${esc(formatDayHeading(dayIso))}</h3>
          <span class="text-xs font-mono text-zinc-500">${esc(dayMatches.length)} partido(s)</span>
        </div>
      `;
      const cardsGrid = document.createElement('div');
      cardsGrid.className = 'matches-grid-container';
      dayMatches.forEach((m) => cardsGrid.appendChild(renderMatchCard(m)));
      section.appendChild(cardsGrid);
      grid.appendChild(section);
    });

    if (finishedItems.length > 0) {
      const details = document.createElement('details');
      details.id = 'finished-today-details';
      details.className = 'surface-panel rounded-xl p-4 space-y-3';
      details.open = Boolean(state.finishedDetailsOpen);
      details.addEventListener('toggle', () => {
        state.finishedDetailsOpen = details.open;
      });
      details.innerHTML = `
        <summary class="cursor-pointer text-sm font-semibold text-zinc-200 flex items-center justify-between">
          <span>Finalizados hoy (${finishedItems.length})</span>
          <span class="text-2xs font-mono text-zinc-500">Clic para ver marcadores</span>
        </summary>
      `;
      const finGrid = document.createElement('div');
      finGrid.className = 'matches-grid-container pt-3';
      finishedItems.forEach((m) => finGrid.appendChild(renderMatchCard(m)));
      details.appendChild(finGrid);
      grid.appendChild(details);
    }
    observeCardReveals(grid, { skipAnimation });
  }

  function syncLivePolling() {
    if (state.livePollTimer) {
      clearInterval(state.livePollTimer);
      state.livePollTimer = null;
    }
    if (state.liveCount > 0) {
      state.livePollTimer = setInterval(() => {
        if (document.visibilityState === 'visible' && state.activeTab === 'matches') {
          loadMatches(true);
        }
      }, 25000);
    }
  }

  function toggleMatchPicks(matchId, buttonEl) {
    const idNum = Number(matchId);
    const panel = document.getElementById(`picks-panel-${idNum}`);
    const matchData = state.matchesCache.get(idNum);
    if (!panel) return;

    const willExpand = panel.hasAttribute('hidden');
    if (willExpand) {
      panel.removeAttribute('hidden');
      state.expandedPickMatchIds.add(idNum);
      buttonEl.setAttribute('aria-expanded', 'true');
      buttonEl.textContent = 'Ocultar Picks';

      if (!_reducedMotionQuery?.matches) {
        panel.classList.remove('is-opening');
        void panel.offsetWidth;
        panel.classList.add('is-opening');
        const targetH = panel.scrollHeight;
        panel.style.overflow = 'hidden';
        const anim = animateWithMotion(
          panel,
          [
            { height: '0px', opacity: 0, transform: 'translateY(-8px)' },
            { height: `${targetH}px`, opacity: 1, transform: 'translateY(0)' },
          ],
          { duration: 280, easing: [0.16, 1, 0.3, 1] },
        );
        const cleanup = () => {
          panel.style.height = '';
          panel.style.overflow = '';
          panel.style.opacity = '';
          panel.style.transform = '';
          panel.classList.remove('is-opening');
        };
        if (anim && anim.finished) {
          anim.finished.then(cleanup, cleanup);
        } else {
          setTimeout(cleanup, 300);
        }
        panel.querySelectorAll('.pick-prob-bar-fill').forEach((bar) => {
          animateWithMotion(bar, [{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], { duration: 480, easing: [0.16, 1, 0.3, 1] });
        });
      }
    } else {
      state.expandedPickMatchIds.delete(idNum);
      buttonEl.setAttribute('aria-expanded', 'false');
      const count = matchData && matchData.recommended_picks ? matchData.recommended_picks.length : 0;
      buttonEl.textContent = `Ver Picks (${count})`;

      if (!_reducedMotionQuery?.matches && panel.scrollHeight > 0) {
        const startH = panel.scrollHeight;
        panel.style.overflow = 'hidden';
        const anim = animateWithMotion(
          panel,
          [
            { height: `${startH}px`, opacity: 1 },
            { height: '0px', opacity: 0 },
          ],
          { duration: 200, easing: [0.16, 1, 0.3, 1] },
        );
        const finishClose = () => {
          panel.setAttribute('hidden', '');
          panel.style.height = '';
          panel.style.overflow = '';
          panel.style.opacity = '';
        };
        if (anim && anim.finished) {
          anim.finished.then(finishClose, finishClose);
        } else {
          finishClose();
        }
      } else {
        panel.setAttribute('hidden', '');
      }
    }
  }

  async function loadMatches(isSilentRefresh = false) {
    const grid = document.getElementById('matches-grid');
    if (!grid) return;

    const isAllLeagues = state.leagueCode === 'ALL';
    if (!isSilentRefresh) {
      grid.innerHTML = isAllLeagues
        ? `<div class="surface-panel rounded-xl p-8 text-center text-sm text-zinc-400 animate-pulse">Cargando partidos de todas las ligas...</div>`
        : `<div class="surface-panel rounded-xl p-8 text-center text-sm text-zinc-400 animate-pulse">Cargando partidos ordenados por fecha para ${esc(state.leagueCode)}...</div>`;
    }

    try {
      syncFootballDateUI();
      const win = getDateWindow(state.dateMode, state.fromDate);
      const rangeLabel = win.to && win.to === win.from
        ? formatShortDay(win.from)
        : win.to
          ? `${formatShortDay(win.from)} – ${formatShortDay(win.to)}`
          : `Desde ${formatShortDay(win.from)}`;

      let combinedMatches = [];
      let totalLiveCount = 0;
      let nextAvailDate = null;
      let tzLabel = USER_TZ;

      if (isAllLeagues) {
        const results = await Promise.allSettled(
          ALL_LEAGUE_CODES.map(async (code) => {
            const params = new URLSearchParams({
              league_code: code,
              include_absences: String(state.includeAbsences),
              from_date: win.from,
              tz: USER_TZ,
            });
            if (win.to) params.set('to_date', win.to);
            if (state.dateMode === 'today') params.set('include_finished_today', 'true');
            const res = await fetch(`/api/matches/predictions?${params.toString()}`);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            return { code, data };
          }),
        );

        const seenIds = new Set();
        const nextDates = [];
        results.forEach((r) => {
          if (r.status !== 'fulfilled' || !r.value?.data) return;
          const { code, data } = r.value;
          if (data.timezone) tzLabel = data.timezone;
          totalLiveCount += Number(data.live_matches_count || 0);
          if (data.next_available_date) nextDates.push(data.next_available_date);
          const leagueLabel = data.league_name || LEAGUE_META_UI[code]?.label || code;
          (data.matches || []).forEach((m) => {
            const mid = Number(m.id);
            if (seenIds.has(mid)) return;
            seenIds.add(mid);
            m._leagueCode = code;
            m._leagueName = leagueLabel;
            combinedMatches.push(m);
          });
        });

        combinedMatches.sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime());
        nextDates.sort();
        nextAvailDate = nextDates[0] || null;
      } else {
        const params = new URLSearchParams({
          league_code: state.leagueCode,
          include_absences: String(state.includeAbsences),
          from_date: win.from,
          tz: USER_TZ,
        });
        if (win.to) params.set('to_date', win.to);
        if (state.dateMode === 'today') params.set('include_finished_today', 'true');

        const url = `/api/matches/predictions?${params.toString()}`;
        const res = await fetch(url);
        const data = await res.json();

        combinedMatches = data.matches || [];
        totalLiveCount = Number(data.live_matches_count || 0);
        nextAvailDate = data.next_available_date || null;
        tzLabel = data.timezone || USER_TZ;
      }

      state.matchesNextDate = nextAvailDate;
      state.liveCount = totalLiveCount;
      if (state.liveCount === 0 && state.onlyLiveFilter) {
        state.onlyLiveFilter = false;
      }

      const livePill = document.getElementById('live-status-pill');
      const liveFilterBtn = document.getElementById('btn-filter-live-only');
      if (livePill && liveFilterBtn) {
        if (state.liveCount > 0) {
          livePill.classList.remove('hidden');
          livePill.textContent = `● ${state.liveCount} en vivo · Sync ${formatCurrentClockTime()}`;
          liveFilterBtn.classList.remove('hidden');
          liveFilterBtn.setAttribute('aria-pressed', state.onlyLiveFilter ? 'true' : 'false');
        } else {
          livePill.classList.add('hidden');
          liveFilterBtn.classList.add('hidden');
        }
      }

      const srcBadge = document.getElementById('provider-source-badge');
      if (srcBadge) {
        srcBadge.textContent = isAllLeagues
          ? `${combinedMatches.length} partidos · ${ALL_LEAGUE_CODES.length} ligas · ${rangeLabel} (${tzLabel})`
          : `${combinedMatches.length} partidos · ${rangeLabel} (${tzLabel})`;
      }

      state.matchesCache.clear();
      combinedMatches.forEach((m) => {
        state.matchesCache.set(Number(m.id), m);
      });

      renderCardsFromCache(isSilentRefresh);
      syncLivePolling();

      // If modal is currently open for a live match during background refresh, keep it updated cleanly
      const dialog = document.getElementById('match-detail-dialog');
      if (isSilentRefresh && dialog && dialog.open && state.activeModalMatchId !== null) {
        const activeM = state.matchesCache.get(Number(state.activeModalMatchId));
        if (activeM && activeM.live_progression) {
          const container = document.getElementById('dialog-body-content');
          const prevScroll = container ? container.scrollTop : 0;
          renderMatchModalContent(activeM);
          if (container) container.scrollTop = prevScroll;
        }
      }
    } catch (err) {
      console.error(err);
      if (!isSilentRefresh) {
        grid.innerHTML = `<div class="surface-panel rounded-xl p-8 text-center text-sm text-rose-400">Error al cargar pronósticos desde el servidor.</div>`;
      }
    }
  }

  async function loadPlayerLeaders() {
    const gBody = document.getElementById('players-goalscorers-tbody');
    const sBody = document.getElementById('players-sot-tbody');
    const cStrip = document.getElementById('players-cards-strip');
    if (!gBody || !sBody) return;

    try {
      const targetLeague = state.leagueCode === 'ALL' ? (state.lastSingleLeagueCode || 'PL') : state.leagueCode;
      const win = getDateWindow(state.dateMode, state.fromDate);
      const params = new URLSearchParams({
        league_code: targetLeague,
        include_absences: String(state.includeAbsences),
        from_date: win.from,
        tz: USER_TZ,
      });
      if (win.to) params.set('to_date', win.to);
      if (state.dateMode === 'today') params.set('include_finished_today', 'true');

      const res = await fetch(`/api/players/leaders?${params.toString()}`);
      const data = await res.json();

      gBody.innerHTML = data.goalscorers.map((p) => {
        const penBadge = p.is_active_penalty_taker
          ? `<span class="ml-1 px-1.5 py-0.5 text-2xs font-mono rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/25">PEN</span>`
          : '';
        return `
          <tr>
            <th scope="row">${esc(p.name)} ${penBadge}<span class="block text-2xs font-normal text-zinc-500">${esc(p.short_team)} · ${esc(p.position)}</span></th>
            <td class="text-xs text-zinc-400">${esc(p.matchup)}</td>
            <td class="text-right font-mono font-medium text-emerald-400">${esc(p.goalscoring.xg)}</td>
            <td class="text-right font-mono font-semibold text-zinc-100">${esc(p.goalscoring.anytime_pct)}</td>
            <td class="text-right font-mono text-zinc-400">${esc(p.goalscoring.anytime_fair_odd ?? '--')}</td>
            <td class="text-right font-mono text-zinc-300">${esc(p.goalscoring.first_scorer_pct)}</td>
            <td class="text-right font-mono text-zinc-500">${esc(p.goalscoring.brace_2plus_pct)}</td>
          </tr>
        `;
      }).join('');

      sBody.innerHTML = data.shots_on_target.map((p) => `
        <tr>
          <th scope="row">${esc(p.name)}<span class="block text-2xs font-normal text-zinc-500">${esc(p.short_team)} (${esc(p.expected_minutes)}')</span></th>
          <td class="text-xs text-zinc-400">${esc(p.matchup)}</td>
          <td class="text-right font-mono text-zinc-300">${esc(p.shooting.expected_shots)}</td>
          <td class="text-right font-mono font-semibold text-emerald-400">${esc(p.shooting.expected_sot)}</td>
          <td class="text-right font-mono font-semibold text-zinc-100">${esc(p.shooting.sot_1plus_pct)}</td>
          <td class="text-right font-mono text-zinc-300">${esc(p.shooting.sot_2plus_pct)}</td>
          <td class="text-right font-mono text-zinc-500">${esc(p.shooting.shots_3plus_pct)}</td>
        </tr>
      `).join('');

      if (cStrip) {
        cStrip.innerHTML = data.card_candidates.slice(0, 6).map((p) => `
          <div class="p-3 rounded-lg bg-zinc-900/80 border border-zinc-800/80 flex items-center justify-between gap-2 card-reveal">
            <div class="min-w-0">
              <strong class="text-sm font-medium text-zinc-100 block truncate">${esc(p.name)}</strong>
              <span class="text-xs text-zinc-500">${esc(p.short_team)} · ${esc(p.matchup)}</span>
            </div>
            <span class="px-2 py-1 rounded-md bg-amber-500/10 text-amber-300 border border-amber-500/25 font-mono text-xs font-medium shrink-0">
              ${esc(p.discipline.card_pct)}
            </span>
          </div>
        `).join('');
        observeCardReveals(cStrip);
      }
    } catch (err) {
      console.error(err);
    }
  }

  async function loadStandings() {
    const tbody = document.getElementById('standings-tbody');
    if (!tbody) return;

    if (state.leagueCode === 'ALL') {
      tbody.innerHTML = `<tr><td colspan="10" class="py-8 text-center text-xs text-zinc-400">Selecciona una liga específica en el selector superior para ver su tabla de posiciones.</td></tr>`;
      return;
    }

    try {
      const res = await fetch(`/api/standings/${encodeURIComponent(state.leagueCode)}`);
      const data = await res.json();
      const table = (data.standings && data.standings[0] && data.standings[0].table) || [];

      tbody.innerHTML = table.map((row) => {
        const formHtml = String(row.form || 'W-D-W')
          .split('-')
          .map((f) => {
            const cls = f === 'W'
              ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
              : f === 'D'
                ? 'bg-zinc-800 text-zinc-300 border-zinc-700'
                : 'bg-rose-500/15 text-rose-300 border-rose-500/30';
            return `<span class="inline-block w-5 h-5 text-center leading-5 text-2xs font-medium rounded border ${cls} ml-0.5 font-mono">${esc(f)}</span>`;
          })
          .join('');

        const gd = Number(row.goalDifference || 0);
        return `
          <tr>
            <th scope="row">${esc(row.team.name)}</th>
            <td class="text-center font-mono font-semibold ${row.position <= 4 ? 'text-emerald-400' : 'text-zinc-400'}">${esc(row.position)}</td>
            <td class="text-center font-mono text-zinc-300">${esc(row.playedGames)}</td>
            <td class="text-center font-mono text-emerald-400">${esc(row.won)}</td>
            <td class="text-center font-mono text-zinc-400">${esc(row.draw)}</td>
            <td class="text-center font-mono text-rose-400">${esc(row.lost)}</td>
            <td class="text-center font-mono text-zinc-300">${esc(row.goalsFor)}</td>
            <td class="text-center font-mono text-zinc-400">${esc(row.goalsAgainst)}</td>
            <td class="text-center font-mono font-medium ${gd >= 0 ? 'text-emerald-400' : 'text-rose-400'}">${gd > 0 ? '+' : ''}${esc(gd)}</td>
            <td class="text-center font-mono">
              <strong class="text-zinc-100 text-sm mr-2">${esc(row.points)}</strong>
              <span class="inline-flex">${formHtml}</span>
            </td>
          </tr>
        `;
      }).join('');
    } catch (err) {
      console.error(err);
    }
  }

  function renderSplitStatRow(label, hVal, aVal, suffix = '') {
    const hNum = Number(hVal || 0);
    const aNum = Number(aVal || 0);
    const sum = hNum + aNum;
    const hPct = sum > 0 ? ((hNum / sum) * 100).toFixed(1) : '50.0';
    const aPct = sum > 0 ? ((aNum / sum) * 100).toFixed(1) : '50.0';
    return `
      <div class="space-y-1">
        <div class="flex items-center justify-between text-xs font-mono">
          <strong class="text-emerald-400">${esc(hVal)}${suffix}</strong>
          <span class="text-zinc-400 font-sans text-2xs">${esc(label)}</span>
          <strong class="text-zinc-200">${esc(aVal)}${suffix}</strong>
        </div>
        <div class="live-stat-split-track" style="--split-home: ${hPct}%; --split-away: ${aPct}%;">
          <div class="live-stat-seg-home"></div>
          <div class="live-stat-seg-away"></div>
        </div>
      </div>
    `;
  }

  function renderLiveProgressionModalSection(m) {
    const lp = m.live_progression;
    if (!lp || !lp.is_live) return '';

    const ls = lp.live_stats;
    const pre1x2 = lp.pre_match_1x2;
    const live1x2 = m.prediction.probabilities_1x2;
    const events = lp.events || [];

    const timelineHtml = events.length > 0
      ? events.map((ev) => {
        const teamLabel = ev.team_side === 'HOME' ? m.short_names.home : m.short_names.away;
        const typeLabel = ev.event_type === 'PENALTY_GOAL'
          ? 'Gol de Penalti'
          : ev.event_type === 'OWN_GOAL'
            ? 'Autogol'
            : ev.event_type === 'GOAL'
              ? 'Gol'
              : ev.event_type === 'RED_CARD'
                ? 'Tarjeta Roja'
                : 'Tarjeta Amarilla';
        const badgeCls = ev.event_type.includes('GOAL')
          ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
          : ev.event_type === 'RED_CARD'
            ? 'bg-rose-500/20 text-rose-300 border-rose-500/35'
            : 'bg-amber-500/15 text-amber-300 border-amber-500/25';

        return `
          <div class="px-3 py-2 rounded-lg bg-zinc-950 border border-zinc-800/80 flex items-center justify-between gap-2 text-xs">
            <div class="flex items-center gap-2 min-w-0">
              <span class="font-mono text-zinc-400 w-10 shrink-0">${esc(ev.minute_display)}</span>
              <span class="px-1.5 py-0.5 rounded border text-2xs font-mono ${badgeCls}">${esc(typeLabel)}</span>
              <strong class="text-zinc-100 font-medium truncate">${esc(ev.player_name)}</strong>
            </div>
            <span class="text-2xs font-mono text-zinc-400 shrink-0">${esc(teamLabel)}</span>
          </div>
        `;
      }).join('')
      : `<p class="text-xs text-zinc-500">Sin goles ni tarjetas registradas hasta el minuto ${esc(lp.display_clock)}.</p>`;

    return `
      <section class="p-4 rounded-xl bg-emerald-500/[0.04] border border-emerald-500/30 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-2">
            <span class="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
            <h3 class="text-sm font-semibold text-emerald-300">Progresión en Vivo · ${esc(lp.display_clock)} (${esc(lp.phase_label)})</h3>
          </div>
          <div class="font-mono text-base font-semibold text-zinc-100 bg-zinc-950 px-3 py-1 rounded-lg border border-zinc-800">
            ${esc(m.short_names.home)} <span class="text-emerald-400 mx-1.5">${esc(lp.score.display)}</span> ${esc(m.short_names.away)}
          </div>
        </div>

        <div class="space-y-1">
          <progress class="match-progress-bar" max="90" value="${esc(lp.progress_value_90)}" aria-label="Progreso del partido ${esc(lp.display_clock)}"></progress>
          <div class="flex justify-between text-2xs font-mono text-zinc-500">
            <span>0' Inicio</span>
            <span>45' Descanso</span>
            <span>90' Final</span>
          </div>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div class="p-3.5 rounded-lg bg-zinc-950/80 border border-zinc-800/80 space-y-2.5">
            <h4 class="text-xs font-medium text-zinc-300">Estadísticas Acumuladas en Vivo</h4>
            ${renderSplitStatRow('Posesión', ls.possession_home, ls.possession_away, '%')}
            ${renderSplitStatRow('Tiros Totales', ls.shots_home, ls.shots_away)}
            ${renderSplitStatRow('Tiros a Puerta (SOT)', ls.sot_home, ls.sot_away)}
            ${renderSplitStatRow('Córners', ls.corners_home, ls.corners_away)}
            ${renderSplitStatRow('Faltas Cometidas', ls.fouls_home, ls.fouls_away)}
          </div>

          <div class="p-3.5 rounded-lg bg-zinc-950/80 border border-zinc-800/80 space-y-2.5">
            <div class="flex items-center justify-between">
              <h4 class="text-xs font-medium text-zinc-300">Cronología de Eventos Clave</h4>
              <span class="text-2xs font-mono text-zinc-500">Pre → Vivo: 1 (${esc(pre1x2.home_win_pct)} → ${esc(live1x2.home_win_pct)})</span>
            </div>
            <div class="space-y-1.5 max-h-48 overflow-y-auto scrollable-squad-list pr-1">
              ${timelineHtml}
            </div>
          </div>
        </div>
      </section>
    `;
  }

  function renderH2HModalSection(m) {
    const h2h = m.h2h || { has_history: false };
    if (!h2h.has_history) {
      return `
        <section class="p-4 rounded-xl bg-zinc-900/50 border border-zinc-800/80 flex items-center justify-between gap-3 flex-wrap">
          <div>
            <h3 class="text-sm font-semibold text-zinc-200">Historial de Enfrentamientos Directos</h3>
            <p class="text-xs text-zinc-400 mt-0.5">${esc(h2h.insight)}</p>
          </div>
          <span class="text-xs font-mono px-2.5 py-1 rounded-md bg-zinc-900 text-zinc-500 border border-zinc-800">0 duelos previos</span>
        </section>
      `;
    }

    const dh = h2h.xg_impact.home_delta;
    const da = h2h.xg_impact.away_delta;
    const recentRowsHtml = (h2h.recent_matches || []).map((rm) => {
      const resBadge = rm.outcome_for_home === 'HOME'
        ? `<span class="px-1.5 py-0.5 rounded text-2xs font-mono bg-emerald-500/15 text-emerald-300 border border-emerald-500/25">Victoria ${esc(m.short_names.home)}</span>`
        : rm.outcome_for_home === 'AWAY'
          ? `<span class="px-1.5 py-0.5 rounded text-2xs font-mono bg-rose-500/15 text-rose-300 border border-rose-500/25">Victoria ${esc(m.short_names.away)}</span>`
          : `<span class="px-1.5 py-0.5 rounded text-2xs font-mono bg-zinc-800 text-zinc-300 border border-zinc-700">Empate</span>`;

      return `
        <div class="px-3 py-2 rounded-lg bg-zinc-950/80 border border-zinc-800/70 flex items-center justify-between gap-2 text-xs">
          <div class="flex items-center gap-2.5 min-w-0">
            <span class="font-mono text-zinc-500 shrink-0">${esc(rm.date)}</span>
            <span class="text-zinc-500 hidden sm:inline truncate">${esc(rm.competition)}</span>
          </div>
          <div class="flex items-center gap-2.5 shrink-0">
            <span class="text-zinc-300">${esc(rm.home_team)} <strong class="font-mono text-zinc-100 mx-1">${esc(rm.score)}</strong> ${esc(rm.away_team)}</span>
            ${resBadge}
          </div>
        </div>
      `;
    }).join('');

    return `
      <section class="p-4 rounded-xl bg-zinc-900/50 border border-zinc-800/80 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 class="text-sm font-semibold text-zinc-100">Enfrentamientos Directos Previos</h3>
            <p class="text-xs text-zinc-400">${esc(h2h.insight)}</p>
          </div>
          <span class="text-2xs font-mono px-2.5 py-1 rounded-md bg-emerald-500/10 text-emerald-300 border border-emerald-500/25">
            Impacto historial: ${dh >= 0 ? '+' : ''}${dh} / ${da >= 0 ? '+' : ''}${da} goles esp.
          </span>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center font-mono text-xs">
          <div class="p-2.5 rounded-lg bg-zinc-950 border border-zinc-800/80">
            <span class="text-2xs text-zinc-500 block">Triunfos ${esc(m.short_names.home)}</span>
            <strong class="text-base text-emerald-400">${esc(h2h.home_team_wins)}</strong>
          </div>
          <div class="p-2.5 rounded-lg bg-zinc-950 border border-zinc-800/80">
            <span class="text-2xs text-zinc-500 block">Empates</span>
            <strong class="text-base text-zinc-300">${esc(h2h.draws)}</strong>
          </div>
          <div class="p-2.5 rounded-lg bg-zinc-950 border border-zinc-800/80">
            <span class="text-2xs text-zinc-500 block">Triunfos ${esc(m.short_names.away)}</span>
            <strong class="text-base text-rose-400">${esc(h2h.away_team_wins)}</strong>
          </div>
          <div class="p-2.5 rounded-lg bg-zinc-950 border border-zinc-800/80">
            <span class="text-2xs text-zinc-500 block">Media Goles Directos</span>
            <strong class="text-base text-zinc-100">${esc(h2h.avg_total_goals)}</strong>
          </div>
        </div>

        <div class="space-y-1.5">
          ${recentRowsHtml}
        </div>
      </section>
    `;
  }

  function renderMatchModalContent(m) {
    const container = document.getElementById('dialog-body-content');
    const titleEl = document.getElementById('dialog-match-title');
    const stageEl = document.getElementById('dialog-league-stage');
    if (!container || !titleEl || !stageEl) return;

    stageEl.textContent = `${m.league_name} · Elo ${m.elo_ratings.home} vs ${m.elo_ratings.away} · Árbitro: ${m.cards.referee.name}`;
    titleEl.textContent = m.live_progression
      ? `${m.home_team} (${m.live_progression.score.home}) vs (${m.live_progression.score.away}) ${m.away_team}`
      : `${m.home_team} vs ${m.away_team}`;

    const abs = m.absences_impact;
    const unavailSet = new Set(abs.active_unavailable_ids || []);
    const pAdj = abs.adjusted_1x2;
    const pFull = abs.full_strength_1x2;

    const formatShift = (val) => {
      const num = Number(val);
      if (num > 0) return `<span class="text-emerald-400 font-mono">+${num.toFixed(1)} pp</span>`;
      if (num < 0) return `<span class="text-rose-400 font-mono">${num.toFixed(1)} pp</span>`;
      return `<span class="text-zinc-500 font-mono">0.0 pp</span>`;
    };

    const renderSquadCheckboxes = (players) => players.map((p) => {
      const isOut = unavailSet.has(p.id);
      const checked = isOut ? 'checked' : '';
      const statusBadge = isOut
        ? (p.status === 'SUSPENDED'
          ? `<span class="px-1.5 py-0.5 text-2xs rounded bg-amber-500/20 text-amber-300 font-mono">SANCIÓN</span>`
          : `<span class="px-1.5 py-0.5 text-2xs rounded bg-rose-500/20 text-rose-300 font-mono">BAJA</span>`)
        : p.status === 'DOUBTFUL'
          ? `<span class="px-1.5 py-0.5 text-2xs rounded bg-amber-500/15 text-amber-300 font-mono">DUDA</span>`
          : `<span class="px-1.5 py-0.5 text-2xs rounded bg-zinc-800 text-zinc-400 font-mono">APTO</span>`;

      return `
        <label class="squad-player-row text-xs">
          <span class="flex items-center gap-2.5 min-w-0">
            <input type="checkbox" name="absence-player-id" value="${esc(p.id)}" ${checked} class="checkbox-custom checkbox-absence">
            <span class="player-row-name truncate font-medium text-zinc-100">${esc(p.name)} <span class="text-zinc-500 font-mono">(${esc(p.position)})</span></span>
          </span>
          <span class="flex items-center gap-2 shrink-0">
            <span class="text-2xs font-mono text-zinc-500">-${esc(p.offensive_war_xg)}xG / +${esc(p.defensive_war_xga)}xGA</span>
            ${statusBadge}
          </span>
        </label>
      `;
    }).join('');

    const cornersLinesHtml = m.corners.total_lines.map((l) => `
      <div class="p-2.5 rounded-lg bg-zinc-950 border border-zinc-800/80 flex items-center justify-between text-xs font-mono">
        <span class="text-zinc-400">Más de ${esc(l.line)}</span>
        <strong class="text-zinc-100">${esc(l.over_pct)} <span class="text-zinc-500 font-normal">(@${esc(l.over_fair_odd ?? '--')})</span></strong>
      </div>
    `).join('');

    const cardsLinesHtml = m.cards.card_lines.map((l) => `
      <div class="p-2.5 rounded-lg bg-zinc-950 border border-zinc-800/80 flex items-center justify-between text-xs font-mono">
        <span class="text-zinc-400">Más de ${esc(l.line)}</span>
        <strong class="text-zinc-100">${esc(l.over_pct)} <span class="text-zinc-500 font-normal">(@${esc(l.over_fair_odd ?? '--')})</span></strong>
      </div>
    `).join('');

    const scorersHtml = m.player_props.top_goalscorers.slice(0, 6).map((p) => `
      <div class="p-2.5 rounded-lg bg-zinc-950/90 border border-zinc-800/80 flex items-center justify-between gap-2 text-xs">
        <div class="min-w-0">
          <strong class="text-zinc-100 font-medium truncate block">
            ${esc(p.name)}
            ${p.is_active_penalty_taker ? '<span class="ml-1 px-1 py-0.5 text-2xs font-mono rounded bg-emerald-500/15 text-emerald-300">PEN</span>' : ''}
          </strong>
          <span class="text-zinc-500 font-mono text-2xs">${esc(p.short_team)} · xG ${esc(p.goalscoring.xg)} · 1er Gol ${esc(p.goalscoring.first_scorer_pct)}</span>
        </div>
        <div class="text-right font-mono shrink-0">
          <strong class="text-emerald-400 text-sm block">${esc(p.goalscoring.anytime_pct)}</strong>
          <span class="text-2xs text-zinc-500">@${esc(p.goalscoring.anytime_fair_odd ?? '--')}</span>
        </div>
      </div>
    `).join('');

    const sotHtml = m.player_props.top_shots_on_target.slice(0, 6).map((p) => `
      <div class="p-2.5 rounded-lg bg-zinc-950/90 border border-zinc-800/80 flex items-center justify-between gap-2 text-xs">
        <div class="min-w-0">
          <strong class="text-zinc-100 font-medium truncate block">${esc(p.name)}</strong>
          <span class="text-zinc-500 font-mono text-2xs">${esc(p.short_team)} · ${esc(p.shooting.expected_shots)} tiros (${esc(p.shooting.expected_sot)} al arco)</span>
        </div>
        <div class="text-right font-mono shrink-0">
          <strong class="text-zinc-100 text-xs block">1+ al arco: ${esc(p.shooting.sot_1plus_pct)}</strong>
          <span class="text-2xs text-zinc-400">2+ al arco: ${esc(p.shooting.sot_2plus_pct)}</span>
        </div>
      </div>
    `).join('');

    const exactScoresHtml = m.prediction.top_exact_scores.map((s) => `
      <div class="p-2 rounded-lg bg-zinc-950 border border-zinc-800/80 text-center font-mono text-xs">
        <strong class="text-zinc-100 text-sm block">${esc(s.score)}</strong>
        <span class="text-emerald-400">${esc(s.percentage)}</span>
      </div>
    `).join('');

    container.innerHTML = `
      <!-- 0. Live Match Progression (shown when match is live) -->
      ${renderLiveProgressionModalSection(m)}

      <!-- 1. Head-to-Head History -->
      ${renderH2HModalSection(m)}

      <!-- 2. Absence Impact Comparison & Live Checkboxes -->
      <section class="p-4 rounded-xl bg-zinc-900/50 border border-zinc-800/80 space-y-4" data-modal-match-id="${esc(m.id)}">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 class="text-sm font-semibold text-zinc-100">Simulador de Bajas y Lesiones (WAR)</h3>
            <p class="text-xs text-zinc-400">Casilla marcada = <strong class="text-rose-400">Jugador Baja / Ausente</strong>. Marca o desmarca para recalcular al instante.</p>
          </div>
          <button type="button" id="btn-recalc-absences" data-match-id="${esc(m.id)}" class="px-3.5 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 text-xs font-semibold transition">
            Recalcular ahora
          </button>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-xs font-mono">
          <div class="p-3 rounded-lg bg-zinc-950 border border-zinc-800/80">
            <span class="text-zinc-500 block">1 · ${esc(m.short_names.home)} (xG pre ${esc(abs.full_strength_xg.home)} → ${esc(abs.adjusted_xg.home)})</span>
            <div class="mt-1 flex items-baseline justify-between">
              <strong class="text-base text-emerald-400">${esc(pAdj.home_win_pct)}</strong>
              <span class="text-zinc-500">Base ${esc(pFull.home_win_pct)} (${formatShift(abs.probability_shifts_pp.home_win_pp)})</span>
            </div>
          </div>
          <div class="p-3 rounded-lg bg-zinc-950 border border-zinc-800/80">
            <span class="text-zinc-500 block">X · Empate</span>
            <div class="mt-1 flex items-baseline justify-between">
              <strong class="text-base text-zinc-200">${esc(pAdj.draw_pct)}</strong>
              <span class="text-zinc-500">Base ${esc(pFull.draw_pct)} (${formatShift(abs.probability_shifts_pp.draw_pp)})</span>
            </div>
          </div>
          <div class="p-3 rounded-lg bg-zinc-950 border border-zinc-800/80">
            <span class="text-zinc-500 block">2 · ${esc(m.short_names.away)} (xG pre ${esc(abs.full_strength_xg.away)} → ${esc(abs.adjusted_xg.away)})</span>
            <div class="mt-1 flex items-baseline justify-between">
              <strong class="text-base text-rose-400">${esc(pAdj.away_win_pct)}</strong>
              <span class="text-zinc-500">Base ${esc(pFull.away_win_pct)} (${formatShift(abs.probability_shifts_pp.away_win_pp)})</span>
            </div>
          </div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="space-y-1.5">
            <h4 class="text-xs font-medium text-zinc-300">${esc(m.home_team)}</h4>
            <div class="scrollable-squad-list space-y-1.5 pr-1">
              ${renderSquadCheckboxes(m.squads.home)}
            </div>
          </div>
          <div class="space-y-1.5">
            <h4 class="text-xs font-medium text-zinc-300">${esc(m.away_team)}</h4>
            <div class="scrollable-squad-list space-y-1.5 pr-1">
              ${renderSquadCheckboxes(m.squads.away)}
            </div>
          </div>
        </div>
      </section>

      <!-- 3. Recommended Picks Summary -->
      <section class="p-4 rounded-xl bg-zinc-900/50 border border-zinc-800/80 space-y-2.5">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-zinc-100">Picks Recomendados del Partido</h3>
          <span class="text-2xs font-mono text-zinc-500">${m.live_progression ? 'Ajustados al estado en vivo' : 'Actualizados con bajas e historial'}</span>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          ${renderPicksItemsHtml(m.recommended_picks)}
        </div>
      </section>

      <!-- 4. Corners & Expected Cards -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section class="p-4 rounded-xl bg-zinc-900/50 border border-zinc-800/80 space-y-3">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-semibold text-zinc-100">Córners (Binomial Negativa)</h3>
            <span class="text-xs font-mono text-zinc-400">Total proy: <strong class="text-zinc-100">${esc(m.corners.expected.total)}</strong></span>
          </div>
          <div class="grid grid-cols-3 gap-2 text-center text-xs font-mono">
            <div class="p-2 rounded-lg bg-zinc-950 border border-zinc-800/80">
              <span class="text-zinc-500 block">${esc(m.short_names.home)}</span>
              <strong class="text-zinc-100 text-sm">${esc(m.corners.expected.home)}</strong>
              <span class="text-2xs text-zinc-400 block">+5.5: ${esc(m.corners.team_lines.home_over_5_5_pct)}</span>
            </div>
            <div class="p-2 rounded-lg bg-zinc-950 border border-zinc-800/80">
              <span class="text-zinc-500 block">1ª Mitad</span>
              <strong class="text-zinc-100 text-sm">${esc(m.corners.expected.first_half)}</strong>
              <span class="text-2xs text-zinc-500 block">Hánd -1.5: ${esc(m.corners.race_1x2.home_minus_1_5_pct)}</span>
            </div>
            <div class="p-2 rounded-lg bg-zinc-950 border border-zinc-800/80">
              <span class="text-zinc-500 block">${esc(m.short_names.away)}</span>
              <strong class="text-zinc-100 text-sm">${esc(m.corners.expected.away)}</strong>
              <span class="text-2xs text-zinc-400 block">+4.5: ${esc(m.corners.team_lines.away_over_4_5_pct)}</span>
            </div>
          </div>
          <div class="grid grid-cols-2 gap-2">
            ${cornersLinesHtml}
          </div>
        </section>

        <section class="p-4 rounded-xl bg-zinc-900/50 border border-zinc-800/80 space-y-3">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-semibold text-zinc-100">Tarjetas Esperadas</h3>
            <span class="text-xs font-mono text-zinc-400">Total proy: <strong class="text-zinc-100">${esc(m.cards.expected_cards.total_cards)}</strong></span>
          </div>
          <div class="grid grid-cols-3 gap-2 text-center text-xs font-mono">
            <div class="p-2 rounded-lg bg-zinc-950 border border-zinc-800/80">
              <span class="text-zinc-500 block">Amarillas</span>
              <strong class="text-zinc-100 text-sm">${esc(m.cards.expected_cards.home_yellows)} vs ${esc(m.cards.expected_cards.away_yellows)}</strong>
              <span class="text-2xs text-zinc-400 block">Ambos 2+: ${esc(m.cards.team_markets.both_teams_2plus_pct)}</span>
            </div>
            <div class="p-2 rounded-lg bg-zinc-950 border border-zinc-800/80">
              <span class="text-zinc-500 block">Booking Pts</span>
              <strong class="text-zinc-100 text-sm">${esc(m.cards.expected_cards.booking_points)}</strong>
              <span class="text-2xs text-zinc-500 block">Rigor x${esc(m.cards.referee.rigor_index)}</span>
            </div>
            <div class="p-2 rounded-lg bg-zinc-950 border border-zinc-800/80">
              <span class="text-zinc-500 block">Tarjeta Roja</span>
              <strong class="text-rose-400 text-sm">${esc(m.cards.expected_cards.red_card_prob_pct)}</strong>
              <span class="text-2xs text-zinc-500 block">${esc(m.cards.referee.strictness)}</span>
            </div>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
            ${cardsLinesHtml}
          </div>
        </section>
      </div>

      <!-- 5. Player Goalscorers & Shots on Target -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section class="p-4 rounded-xl bg-zinc-900/50 border border-zinc-800/80 space-y-2">
          <h3 class="text-sm font-semibold text-zinc-100">Goleadores Proyectados</h3>
          <div class="space-y-1.5">${scorersHtml}</div>
        </section>
        <section class="p-4 rounded-xl bg-zinc-900/50 border border-zinc-800/80 space-y-2">
          <h3 class="text-sm font-semibold text-zinc-100">Tiros al Arco por Jugador</h3>
          <div class="space-y-1.5">${sotHtml}</div>
        </section>
      </div>

      <!-- 6. Collapsible Exact Scorelines -->
      <details class="score-disclosure p-3.5 rounded-xl bg-zinc-900/35 border border-zinc-800/80">
        <summary>Marcadores exactos más probables (${m.live_progression ? 'Condicionales en vivo' : 'Dixon-Coles'})</summary>
        <div class="grid grid-cols-3 sm:grid-cols-6 gap-2 pt-3">
          ${exactScoresHtml}
        </div>
      </details>
    `;
  }

  function openMatchModal(matchId) {
    const idNum = Number(matchId);
    const matchData = state.matchesCache.get(idNum);
    const dialog = document.getElementById('match-detail-dialog');
    if (!matchData || !dialog) return;

    state.activeModalMatchId = idNum;
    renderMatchModalContent(matchData);
    dialog.showModal();
  }

  async function handleRecalculateAbsences(matchId, buttonEl) {
    const container = document.getElementById('dialog-body-content');
    if (!container) return;

    const scrollTopSnapshot = container.scrollTop;
    const checkedInputs = container.querySelectorAll('input[name="absence-player-id"]:checked');
    const unavailableIds = Array.from(checkedInputs).map((inp) => inp.value);

    const btn = buttonEl || container.querySelector('#btn-recalc-absences');
    const prevText = btn ? btn.textContent : '';
    if (btn) {
      btn.textContent = 'Actualizando...';
      btn.disabled = true;
    }

    try {
      const res = await fetch(`/api/matches/${encodeURIComponent(matchId)}/recalculate-absences`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ unavailable_player_ids: unavailableIds }),
      });
      if (res.ok) {
        const updatedReport = await res.json();
        state.matchesCache.set(Number(matchId), updatedReport);
        renderMatchModalContent(updatedReport);
        container.scrollTop = scrollTopSnapshot;
        renderCardsFromCache();
      }
    } catch (err) {
      console.error(err);
      if (btn) {
        btn.textContent = prevText;
        btn.disabled = false;
      }
    }
  }

  async function runMonteCarloSimulation(event) {
    if (event) event.preventDefault();

    const hName = document.getElementById('sim-home-name').value || 'Local';
    const aName = document.getElementById('sim-away-name').value || 'Visitante';
    const lh = parseFloat(document.getElementById('sim-lambda-h').value);
    const ma = parseFloat(document.getElementById('sim-mu-a').value);
    const ch = parseFloat(document.getElementById('sim-corn-h').value);
    const ca = parseFloat(document.getElementById('sim-corn-a').value);
    const yh = parseFloat(document.getElementById('sim-card-h').value);
    const ya = parseFloat(document.getElementById('sim-card-a').value);

    try {
      const res = await fetch('/api/simulate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          home_team: hName,
          away_team: aName,
          lambda_home: lh,
          mu_away: ma,
          corners_home: ch,
          corners_away: ca,
          cards_home: yh,
          cards_away: ya,
          simulations: 10000,
        }),
      });
      const data = await res.json();
      const p = data.empirical_probabilities;
      const sec = data.simulated_secondary_markets;

      document.getElementById('res-sim-home').textContent = p.home_win_pct;
      document.getElementById('res-sim-draw').textContent = p.draw_pct;
      document.getElementById('res-sim-away').textContent = p.away_win_pct;
      document.getElementById('res-xpts-home').textContent = `Puntos esp.: ${data.expected_points_xPTS.home}`;
      document.getElementById('res-xpts-away').textContent = `Puntos esp.: ${data.expected_points_xPTS.away}`;
      document.getElementById('res-sim-corners').textContent = `${sec.avg_total_corners} córners`;
      document.getElementById('res-sim-cards').textContent = `${sec.avg_total_cards} tarjetas`;

      const ctx = document.getElementById('mc-chart').getContext('2d');
      if (state.mcChart) state.mcChart.destroy();

      state.mcChart = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: [
            `1 (${hName})`,
            'Empate (X)',
            `2 (${aName})`,
            '+2.5 Goles',
            '+9.5 Córners',
            '+4.5 Tarjetas',
          ],
          datasets: [{
            label: 'Frecuencia Simulada (%)',
            data: [
              p.home_win * 100,
              p.draw * 100,
              p.away_win * 100,
              parseFloat(sec.over_2_5_goals_pct),
              parseFloat(sec.corners_over_9_5_pct),
              parseFloat(sec.cards_over_4_5_pct),
            ],
            backgroundColor: ['#1c7c48', '#C7762C', '#b42318', '#B25900', '#DE924F', '#663300'],
            borderRadius: 6,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            y: {
              beginAtZero: true,
              max: 100,
              grid: { color: 'rgba(150, 75, 0, 0.12)' },
              ticks: { color: '#964B00', font: { family: 'IBM Plex Mono' } },
            },
            x: {
              grid: { display: false },
              ticks: { color: '#422100', font: { family: 'DM Sans', weight: '500' } },
            },
          },
        },
      });
    } catch (err) {
      console.error(err);
    }
  }

  // ---------- NBA ----------
  function renderNbaCard(g, isOpen) {
    const a = g.analysis;
    const live = g.live;
    const wp = a.win_probability;
    const homeFav = wp.home >= wp.away;
    const meta = live
      ? `<span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-semibold text-2xs"><span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>EN VIVO · ${esc(live.detail || live.display_clock)}</span>`
      : `<span class="text-zinc-300">${esc(formatMatchDate(g.date))}</span>`;
    const venue = g.venue ? `<span class="text-zinc-600">·</span><span class="truncate max-w-[170px]">${esc(g.venue)}</span>` : '';
    const scoreBox = (v) => live ? `<strong class="text-lg font-semibold text-zinc-100 bg-zinc-900 border border-zinc-700/80 px-2 py-0.5 rounded-md font-mono">${esc(v)}</strong>` : '';
    const picks = a.picks.map((p) => `
      <div class="pick-item-card space-y-1.5">
        <div class="flex items-center justify-between gap-3">
          <div class="min-w-0"><span class="text-2xs font-mono text-zinc-400 block">${esc(p.market)}</span><strong class="text-sm font-semibold text-zinc-100">${esc(p.selection)}</strong></div>
          <div class="text-right font-mono shrink-0"><strong class="text-sm text-emerald-400 block">${esc(p.probability_pct)}</strong><span class="text-2xs text-zinc-400">Cuota mín. ${esc(p.fair_odd ?? '--')}</span></div>
        </div>
        ${p.trend_dots ? `<div>${renderTrendDots(p.trend_dots, p.trend_label, p.recent_matches)}</div>` : ''}
      </div>`).join('');

    const el = document.createElement('article');
    el.className = live ? 'match-card card-reveal is-live-card' : 'match-card card-reveal';
    el.innerHTML = `
      <div class="flex flex-wrap items-center gap-1.5 text-xs text-zinc-400 pb-2 border-b border-zinc-800/70 font-mono">${meta}${venue}</div>
      <div class="space-y-1.5">
        <div class="flex items-center justify-between gap-3">
          <div class="flex items-baseline gap-2 min-w-0"><h3 class="font-semibold text-base text-zinc-100 truncate">${esc(g.home.name)}</h3><span class="text-xs font-mono text-zinc-400 shrink-0">${esc(g.home.record)}</span></div>
          ${live ? scoreBox(live.home_score) : `<span class="font-mono text-base font-semibold ${homeFav ? 'text-emerald-400' : 'text-zinc-200'}">${esc(a.projected_score.home)}</span>`}
        </div>
        <div class="flex items-center justify-between gap-3">
          <div class="flex items-baseline gap-2 min-w-0"><h3 class="font-semibold text-base text-zinc-100 truncate">${esc(g.away.name)}</h3><span class="text-xs font-mono text-zinc-400 shrink-0">${esc(g.away.record)}</span></div>
          ${live ? scoreBox(live.away_score) : `<span class="font-mono text-base font-semibold ${!homeFav ? 'text-emerald-400' : 'text-zinc-200'}">${esc(a.projected_score.away)}</span>`}
        </div>
        <p class="text-2xs font-mono text-zinc-500">${live ? 'Proyección final' : 'Marcador proyectado'}: ${esc(a.projected_score.home)} – ${esc(a.projected_score.away)} · Total ${esc(a.projected_score.total)} · ATQ/DEF ${esc(g.ratings.home_off)}/${esc(g.ratings.home_def)} vs ${esc(g.ratings.away_off)}/${esc(g.ratings.away_def)}</p>
      </div>
      <div class="space-y-1.5">
        <div class="grid grid-cols-2 text-xs font-mono">
          <div><span class="text-zinc-500">${esc(g.home.short)}</span> <strong class="text-emerald-400 ml-1">${esc(wp.home_pct)}</strong> <span class="text-zinc-500 text-2xs">@${esc(wp.home_odd ?? '--')}</span></div>
          <div class="text-right"><span class="text-zinc-500">${esc(g.away.short)}</span> <strong class="text-rose-400 ml-1">${esc(wp.away_pct)}</strong> <span class="text-zinc-500 text-2xs">@${esc(wp.away_odd ?? '--')}</span></div>
        </div>
        <div class="prob-bar-track" style="--prob-home: ${esc(wp.home_pct)}; --prob-draw: 0%; --prob-away: ${esc(wp.away_pct)};"><div class="prob-seg-home"></div><div class="prob-seg-draw"></div><div class="prob-seg-away"></div></div>
      </div>
      <div class="grid grid-cols-2 gap-2">
        <div class="p-2 rounded-lg bg-zinc-900/70 border border-zinc-800/70"><span class="text-2xs text-zinc-500 block">Hándicap ${esc(g.home.short)} ${a.spread.home_line > 0 ? '+' : ''}${esc(a.spread.home_line)}</span><strong class="text-xs font-mono text-zinc-100">${esc(a.spread.home_cover_pct)} / ${esc(a.spread.away_cover_pct)}</strong></div>
        <div class="p-2 rounded-lg bg-zinc-900/70 border border-zinc-800/70"><span class="text-2xs text-zinc-500 block">Total ${esc(a.total.line)} (Más / Menos)</span><strong class="text-xs font-mono text-zinc-100">${esc(a.total.over_pct)} / ${esc(a.total.under_pct)}</strong></div>
      </div>
      <details class="score-disclosure pt-2 border-t border-zinc-800/70" data-nba-id="${esc(g.id)}" ${isOpen ? 'open' : ''}>
        <summary>Ver Picks (${a.picks.length})</summary>
        <div class="space-y-2 pt-2">${picks}</div>
      </details>`;
    return el;
  }

  async function loadNBA() {
    const grid = document.getElementById('nba-grid');
    const badge = document.getElementById('nba-source-badge');
    if (!grid) return;
    syncNbaDateUI();
    state.listSelectedIdx = -1;
    const open = new Set(Array.from(grid.querySelectorAll('details[open]')).map((d) => d.dataset.nbaId));
    if (!grid.children.length) {
      grid.innerHTML = `<div class="surface-panel rounded-xl p-8 text-center text-sm text-zinc-400 animate-pulse">Cargando partidos de la NBA...</div>`;
    }
    try {
      const win = getDateWindow(state.nbaDateMode, state.nbaExactDate);
      const params = new URLSearchParams({ from_date: win.from, tz: USER_TZ });
      if (win.to) params.set('to_date', win.to);
      if (state.nbaDateMode === 'today') params.set('include_finished_today', 'true');

      const res = await fetch(`/api/nba/games?${params.toString()}`);
      const data = await res.json();
      grid.innerHTML = '';

      const activeNba = (data.games || []).filter((g) => g.state !== 'post');
      const finishedNba = (data.games || []).filter((g) => g.state === 'post');

      if (!activeNba.length && !finishedNba.length) {
        grid.innerHTML = `<div class="surface-panel rounded-xl p-8 text-center text-sm text-zinc-400">No hay partidos de NBA programados para ${esc(formatShortDay(win.from))}.</div>`;
      } else {
        if (!activeNba.length && finishedNba.length) {
          const banner = document.createElement('div');
          banner.className = 'surface-panel rounded-xl p-4 text-sm text-zinc-300';
          banner.textContent = 'Todos los partidos de NBA de hoy ya finalizaron. Revisa los marcadores abajo.';
          grid.appendChild(banner);
        }
        const groups = new Map();
        activeNba.forEach((g) => {
          const dKey = g.local_date || toLocalISODate(g.date);
          if (!groups.has(dKey)) groups.set(dKey, []);
          groups.get(dKey).push(g);
        });
        Array.from(groups.keys()).sort().forEach((dayIso) => {
          const dayGames = groups.get(dayIso);
          const sec = document.createElement('div');
          sec.className = 'space-y-3';
          sec.innerHTML = `
            <div class="day-section-header">
              <h3 class="text-sm font-semibold text-zinc-100">${esc(formatDayHeading(dayIso))}</h3>
              <span class="text-xs font-mono text-zinc-500">${esc(dayGames.length)} partido(s)</span>
            </div>
          `;
          const inner = document.createElement('div');
          inner.className = 'matches-grid-container';
          dayGames.forEach((g) => inner.appendChild(renderNbaCard(g, open.has(String(g.id)))));
          sec.appendChild(inner);
          grid.appendChild(sec);
        });
        if (finishedNba.length > 0) {
          const details = document.createElement('details');
          details.id = 'nba-finished-today-details';
          details.className = 'surface-panel rounded-xl p-4 space-y-3';
          details.open = Boolean(state.nbaFinishedDetailsOpen);
          details.addEventListener('toggle', () => {
            state.nbaFinishedDetailsOpen = details.open;
          });
          details.innerHTML = `
            <summary class="cursor-pointer text-sm font-semibold text-zinc-200 flex items-center justify-between">
              <span>Finalizados hoy (${finishedNba.length})</span>
              <span class="text-2xs font-mono text-zinc-500">Clic para ver marcadores</span>
            </summary>
          `;
          const finInner = document.createElement('div');
          finInner.className = 'matches-grid-container pt-3';
          finishedNba.forEach((g) => finInner.appendChild(renderNbaCard(g, open.has(String(g.id)))));
          details.appendChild(finInner);
          grid.appendChild(details);
        }
      }

      if (badge) badge.textContent = `${data.total_games} partidos · ${data.live_games_count} en vivo · ${formatCurrentClockTime()}`;
      observeCardReveals(grid);
      if (state.nbaTimer) clearInterval(state.nbaTimer);
      state.nbaTimer = data.live_games_count > 0
        ? setInterval(() => { if (state.activeTab === 'nba' && document.visibilityState === 'visible') loadNBA(); }, 30000)
        : null;
    } catch (err) {
      console.error(err);
      grid.innerHTML = `<div class="surface-panel rounded-xl p-8 text-center text-sm text-rose-400">Error al cargar la NBA.</div>`;
    }
  }

  // ---------- REPORTS ----------
  const STATUS_CHIP = {
    won: ['✔ Acertado', 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'],
    lost: ['✘ Fallado', 'bg-rose-500/15 text-rose-400 border-rose-500/30'],
    pending: ['⏳ Pendiente', 'bg-zinc-800 text-zinc-400 border-zinc-700'],
    void: ['– Anulado', 'bg-zinc-800 text-zinc-500 border-zinc-700'],
  };

  function statusChip(st) {
    const [label, cls] = STATUS_CHIP[st] || STATUS_CHIP.pending;
    return `<span class="text-2xs font-mono px-1.5 py-0.5 rounded border whitespace-nowrap ${cls}">${label}</span>`;
  }

  function reportFilters() {
    return {
      sport: (document.getElementById('report-sport') || {}).value || '',
      days: (document.getElementById('report-days') || {}).value || '',
      status: (document.getElementById('report-status') || {}).value || '',
    };
  }

  function renderBarRows(items, withCalibration = false) {
    if (!items.length) return `<p class="text-xs text-zinc-500">Sin datos todavía.</p>`;
    return items.map((g) => {
      const graded = g.won + g.lost;
      const rate = g.hit_rate;
      const calib = withCalibration && rate !== null
        ? `<span class="text-zinc-500">modelo ${g.avg_probability}% · real <strong class="${rate >= g.avg_probability ? 'text-emerald-400' : 'text-rose-400'}">${rate}%</strong></span>`
        : `<span class="text-zinc-500">${g.won}✔ ${g.lost}✘${g.pending ? ' ' + g.pending + '⏳' : ''}</span>`;
      return `
        <div class="space-y-1">
          <div class="flex items-center justify-between text-xs">
            <strong class="font-medium text-zinc-200">${esc(g.key)}</strong>
            <span class="font-mono text-2xs flex items-center gap-2">${calib}<strong class="text-zinc-100">${rate === null ? '--' : rate + '%'}</strong></span>
          </div>
          <div class="live-stat-split-track" style="--split-home: ${rate ?? 0}%; --split-away: ${100 - (rate ?? 0)}%;"><div class="live-stat-seg-home"></div><div class="live-stat-seg-away"></div></div>
          ${graded === 0 ? '<span class="text-2xs text-zinc-500">Aún sin picks calificados</span>' : ''}
        </div>`;
    }).join('');
  }

  function renderReport(data, statusFilter) {
    const s = data.summary;
    const kpi = (label, val, cls = 'text-zinc-100') => `<div class="surface-panel rounded-xl p-4 card-reveal"><span class="text-xs text-zinc-400 block">${label}</span><strong class="text-2xl font-semibold font-mono ${cls}">${val}</strong></div>`;
    const unitsVal = s.graded > 0 ? `${s.net_units >= 0 ? '+' : ''}${s.net_units}u (${s.roi_pct >= 0 ? '+' : ''}${s.roi_pct}%)` : '--';
    const unitsCls = s.net_units > 0 ? 'text-emerald-400' : (s.net_units < 0 ? 'text-rose-400' : 'text-zinc-200');
    const reportKpisEl = document.getElementById('report-kpis');
    reportKpisEl.innerHTML =
      kpi('Picks registrados', s.total) +
      kpi('Acertados', s.won, 'text-emerald-400') +
      kpi('Fallados', s.lost, 'text-rose-400') +
      kpi('% de acierto', s.hit_rate === null ? '--' : s.hit_rate + '%', 'text-emerald-400') +
      kpi('Balance / Rendimiento', unitsVal, unitsCls) +
      kpi('Racha actual', s.streak || '--', (s.streak || '').endsWith('W') ? 'text-emerald-400' : 'text-zinc-200');
    observeCardReveals(reportKpisEl);

    document.getElementById('report-by-category').innerHTML = renderBarRows(data.by_category);
    document.getElementById('report-by-league').innerHTML = renderBarRows(data.by_sport.concat(data.by_league));
    document.getElementById('report-by-confidence').innerHTML = renderBarRows(data.by_confidence, true);

    const wonList = document.getElementById('report-won-highlights');
    const wonBadge = document.getElementById('report-won-count-badge');
    const wonPicks = data.won_picks || [];
    if (wonBadge) {
      wonBadge.textContent = `${s.won} acertado(s) de ${s.graded} calificado(s)`;
    }
    if (wonList) {
      if (!wonPicks.length) {
        wonList.innerHTML = `<p class="text-xs text-zinc-500 md:col-span-2">Todavía no hay picks finalizados para calificar. En cuanto terminen los partidos en curso aparecerán aquí.</p>`;
      } else {
        wonList.innerHTML = wonPicks.map((pk) => `
          <div class="pick-item-card card-reveal flex items-start justify-between gap-3">
            <div class="min-w-0">
              <div class="flex items-center gap-1.5 flex-wrap text-2xs font-mono text-zinc-500">
                <span>${esc(pk.sport === 'nba' ? 'NBA' : pk.league)}</span>
                <span>·</span>
                <span>${esc(pk.category)}</span>
                <span>·</span>
                <span>${esc(formatMatchDate(pk.date))}</span>
              </div>
              <strong class="text-sm font-semibold text-zinc-100 block truncate">${esc(pk.selection)}</strong>
              <span class="text-xs text-zinc-400 block truncate">${esc(pk.home)} vs ${esc(pk.away)}</span>
              ${pk.result_note ? `<span class="text-2xs font-mono text-emerald-400 block mt-0.5">✔ ${esc(pk.result_note)}</span>` : ''}
            </div>
            <div class="text-right font-mono shrink-0">
              <strong class="text-sm font-semibold text-emerald-400 block">${esc(pk.probability_pct)}</strong>
              <span class="text-2xs text-zinc-400">@${esc(pk.fair_odd ?? '--')}</span>
            </div>
          </div>
        `).join('');
        observeCardReveals(wonList);
      }
    }

    const ctx = document.getElementById('report-trend-chart').getContext('2d');
    if (state.reportChart) state.reportChart.destroy();
    state.reportChart = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: data.trend.map((d) => d.date.slice(5)),
        datasets: [
          { label: 'Acertados', data: data.trend.map((d) => d.won), backgroundColor: '#1c7c48', borderRadius: 4 },
          { label: 'Fallados', data: data.trend.map((d) => d.lost), backgroundColor: '#b42318', borderRadius: 4 },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { labels: { color: '#663300', font: { family: 'DM Sans' } } } },
        scales: {
          x: { stacked: true, grid: { display: false }, ticks: { color: '#663300' } },
          y: { stacked: true, beginAtZero: true, grid: { color: 'rgba(150,75,0,0.12)' }, ticks: { color: '#964B00', precision: 0 } },
        },
      },
    });

    const list = document.getElementById('report-matches');
    const matches = data.matches
      .map((m) => ({ ...m, picks: statusFilter ? m.picks.filter((p) => p.status === statusFilter) : m.picks }))
      .filter((m) => m.picks.length);
    if (!matches.length) {
      list.innerHTML = `<div class="surface-panel rounded-xl p-8 text-center text-sm text-zinc-400">Aún no hay picks para mostrar. Pulsa <strong>Capturar picks de hoy</strong> (o abre las pestañas de partidos); se calificarán solos cuando terminen los encuentros.</div>`;
      return;
    }
    list.innerHTML = matches.map((m, idx) => {
      const isGraded = (m.won + m.lost + (m.void || 0)) > 0;
      const pickRows = m.picks.map((p) => `
        <div class="flex items-center justify-between gap-3 px-3 py-2 rounded-lg bg-zinc-950/70 border border-zinc-800/70 text-xs">
          <div class="min-w-0"><span class="text-2xs font-mono text-zinc-500 block">${esc(p.category)} · ${esc(p.probability_pct)} @${esc(p.fair_odd ?? '--')}</span><strong class="font-medium text-zinc-100">${esc(p.selection)}</strong>${p.result_note ? `<span class="block text-2xs text-zinc-500">${esc(p.result_note)}</span>` : ''}</div>
          ${statusChip(p.status)}
        </div>`).join('');
      return `
        <details class="score-disclosure surface-panel rounded-xl px-4 py-2" ${isGraded && idx < 6 ? 'open' : ''}>
          <summary class="flex flex-wrap items-center justify-between gap-2">
            <span class="text-sm text-zinc-100 font-semibold">${esc(m.home)} vs ${esc(m.away)} <span class="text-2xs font-mono text-zinc-500 font-normal">· ${esc(m.sport === 'nba' ? 'NBA' : m.league)} · ${esc(formatMatchDate(m.date))}</span></span>
            <span class="text-2xs font-mono flex gap-1.5"><span class="text-emerald-400">${m.won}✔</span><span class="text-rose-400">${m.lost}✘</span>${m.pending ? `<span class="text-zinc-400">${m.pending}⏳</span>` : ''}</span>
          </summary>
          <div class="space-y-1.5 pb-2 pt-1">${pickRows}</div>
        </details>`;
    }).join('');
  }

  async function loadReport(action) {
    const msg = document.getElementById('report-status-msg');
    const f = reportFilters();
    const qs = new URLSearchParams();
    if (f.sport) qs.set('sport', f.sport);
    if (f.days) qs.set('days', f.days);
    try {
      if (msg) msg.textContent = action === 'capture' ? 'Capturando picks de hoy y mañana...' : 'Verificando marcadores finales...';
      if (action === 'capture') {
        const c = await (await fetch('/api/reports/capture', { method: 'POST' })).json();
        if (msg) msg.textContent = `Capturados: ${c.football_matches_seen} partidos de fútbol y ${c.nba_games_seen} de NBA.`;
      }
      const res = await fetch(`/api/reports/picks?${qs.toString()}`);
      const data = await res.json();
      renderReport(data, f.status);
      if (msg && action !== 'capture') {
        const st = data.settlement;
        const settledNow = st ? (st.won + st.lost + st.void) : 0;
        if (settledNow > 0) {
          msg.textContent = `Calificados ahora: ${settledNow} picks (${st.won} acertados, ${st.lost} fallados).`;
        } else if (st && st.provider_blocked) {
          msg.textContent = 'ESPN bloqueó temporalmente la consulta de marcadores (403). Intenta de nuevo en unos momentos.';
        } else if (st && st.failed > 0) {
          msg.textContent = `No se pudieron verificar ${st.failed} pick(s) por error de red con el proveedor.`;
        } else {
          msg.textContent = `Actualizado ${formatCurrentClockTime()} · ${data.summary.won} acertados en total.`;
        }
      }
    } catch (err) {
      console.error(err);
      if (msg) msg.textContent = 'Error al actualizar los resultados.';
    }
  }

  function bindAllEvents() {
    const dialog = document.getElementById('match-detail-dialog');
    if (dialog) {
      setupDialogLightDismissFallback(dialog);
      dialog.addEventListener('close', () => {
        state.activeModalMatchId = null;
      });
    }

    const brandHomeBtn = document.getElementById('brand-home-btn');
    if (brandHomeBtn) {
      brandHomeBtn.addEventListener('click', () => {
        switchTab('welcome');
        window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    }

    document.querySelectorAll('.nav-tab-btn, .mobile-nav-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        switchTab(btn.dataset.tab);
        window.scrollTo({ top: 0, behavior: 'smooth' });
      });
    });

    // Mobile Connect & PWA Install modal
    const mobileDialog = document.getElementById('mobile-connect-dialog');
    if (mobileDialog) setupDialogLightDismissFallback(mobileDialog);

    const openMobileBtn = document.getElementById('btn-open-mobile-connect');
    if (openMobileBtn && mobileDialog) {
      openMobileBtn.addEventListener('click', async () => {
        const urlEl = document.getElementById('mobile-lan-url');
        const feedbackEl = document.getElementById('mobile-copy-feedback');
        if (feedbackEl) feedbackEl.classList.add('hidden');
        mobileDialog.showModal();
        try {
          const info = await (await fetch('/api/overview/mobile-info')).json();
          if (urlEl) {
            urlEl.textContent = info.is_lan_available ? info.lan_url : window.location.origin;
          }
        } catch {
          if (urlEl) urlEl.textContent = window.location.origin;
        }
      });
    }

    const copyUrlBtn = document.getElementById('btn-copy-lan-url');
    if (copyUrlBtn) {
      copyUrlBtn.addEventListener('click', async () => {
        const urlEl = document.getElementById('mobile-lan-url');
        const feedbackEl = document.getElementById('mobile-copy-feedback');
        const txt = urlEl ? urlEl.textContent : '';
        if (!txt) return;
        try {
          await navigator.clipboard.writeText(txt);
          if (feedbackEl) feedbackEl.classList.remove('hidden');
        } catch {
          // ignore clipboard failures on insecure origins
        }
      });
    }

    let deferredPrompt = null;
    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault();
      deferredPrompt = e;
      const box = document.getElementById('mobile-install-prompt-box');
      if (box) box.classList.remove('hidden');
    });

    const installBtn = document.getElementById('btn-pwa-install');
    if (installBtn) {
      installBtn.addEventListener('click', async () => {
        if (!deferredPrompt) return;
        deferredPrompt.prompt();
        await deferredPrompt.userChoice;
        deferredPrompt = null;
        const box = document.getElementById('mobile-install-prompt-box');
        if (box) box.classList.add('hidden');
      });
    }

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js').catch(() => {});
    }

    // Welcome Hub interactions (League cards + Top Picks navigation)
    const welcomeRefresh = document.getElementById('btn-refresh-welcome');
    if (welcomeRefresh) {
      welcomeRefresh.addEventListener('click', () => loadWelcomeOverview(true));
    }

    const welcomeView = document.getElementById('view-welcome');
    if (welcomeView) {
      welcomeView.addEventListener('click', async (e) => {
        const filterBtn = e.target.closest('[data-pick-filter]');
        if (filterBtn) {
          state.welcomeMarketFilter = filterBtn.dataset.pickFilter || 'ALL';
          document.querySelectorAll('.pick-filter-pill').forEach((b) => {
            b.classList.toggle('is-active', b.dataset.pickFilter === state.welcomeMarketFilter);
          });
          renderWelcomePicksFromState();
          return;
        }

        const leagueBtn = e.target.closest('[data-pick-league]');
        if (leagueBtn) {
          const code = leagueBtn.dataset.pickLeague;
          const sport = leagueBtn.dataset.pickSport;
          const todayCount = Number(leagueBtn.dataset.todayCount || 0);
          window.scrollTo({ top: 0, behavior: 'smooth' });
          if (sport === 'nba') {
            state.nbaDateMode = 'today';
            state.nbaExactDate = getLocalTodayISO();
            syncNbaDateUI();
            switchTab('nba');
          } else {
            state.onlyLiveFilter = false;
            state.dateMode = 'today';
            state.fromDate = getLocalTodayISO();
            syncFootballDateUI();
            updateLeagueUI(code);
            switchTab('matches');
            await loadMatches();
          }
          return;
        }

        const jumpBtn = e.target.closest('[data-jump-pick-match]');
        if (jumpBtn) {
          const sport = jumpBtn.dataset.jumpPickSport;
          const code = jumpBtn.dataset.jumpPickLeague;
          const matchId = Number(jumpBtn.dataset.jumpPickMatch);
          const pDate = jumpBtn.dataset.jumpPickDate || getLocalTodayISO();
          window.scrollTo({ top: 0, behavior: 'smooth' });
          if (sport === 'nba') {
            state.nbaDateMode = 'exact';
            state.nbaExactDate = pDate;
            syncNbaDateUI();
            switchTab('nba');
          } else {
            state.onlyLiveFilter = false;
            state.dateMode = 'exact';
            state.fromDate = pDate;
            syncFootballDateUI();
            updateLeagueUI(code);
            switchTab('matches');
            await loadMatches();
            openMatchModal(matchId);
          }
        }
      });
    }

    const leagueSelect = document.getElementById('league-selector');
    const leagueCustomSelect = document.getElementById('league-custom-select');
    const leagueTrigger = document.getElementById('league-select-trigger');
    const leagueMenu = document.getElementById('league-select-menu');
    let leagueMenuHighlightedIdx = -1;

    const getLeagueMenuOptions = () =>
      leagueMenu ? Array.from(leagueMenu.querySelectorAll('.raycast-select-option')) : [];

    const setLeagueMenuHighlight = (idx) => {
      const opts = getLeagueMenuOptions();
      if (!opts.length) return;
      leagueMenuHighlightedIdx = ((idx % opts.length) + opts.length) % opts.length;
      opts.forEach((opt, i) => {
        const active = i === leagueMenuHighlightedIdx;
        opt.classList.toggle('is-kbd-highlighted', active);
        if (active) opt.scrollIntoView({ block: 'nearest' });
      });
    };

    const closeLeagueDropdown = (restoreFocus = false) => {
      if (!leagueMenu || !leagueTrigger) return;
      leagueMenu.hidden = true;
      leagueTrigger.setAttribute('aria-expanded', 'false');
      leagueMenuHighlightedIdx = -1;
      getLeagueMenuOptions().forEach((opt) => opt.classList.remove('is-kbd-highlighted'));
      if (restoreFocus) leagueTrigger.focus();
    };

    const openLeagueDropdown = () => {
      if (!leagueMenu || !leagueTrigger) return;
      leagueMenu.hidden = false;
      leagueTrigger.setAttribute('aria-expanded', 'true');
      const opts = getLeagueMenuOptions();
      const selectedIdx = opts.findIndex((o) => o.dataset.value === state.leagueCode);
      setLeagueMenuHighlight(selectedIdx >= 0 ? selectedIdx : 0);
    };

    const selectLeagueOption = (val) => {
      if (leagueSelect && val) {
        leagueSelect.value = val;
        leagueSelect.dispatchEvent(new Event('change', { bubbles: true }));
      }
      closeLeagueDropdown(false);
    };

    if (leagueTrigger && leagueMenu) {
      leagueTrigger.addEventListener('click', () => {
        if (leagueMenu.hidden) openLeagueDropdown();
        else closeLeagueDropdown(false);
      });

      leagueMenu.addEventListener('click', (e) => {
        const opt = e.target.closest('.raycast-select-option');
        if (!opt) return;
        selectLeagueOption(opt.dataset.value);
      });

      document.addEventListener('pointerdown', (e) => {
        if (!leagueMenu.hidden && leagueCustomSelect && !leagueCustomSelect.contains(e.target)) {
          closeLeagueDropdown(false);
        }
      });
    }

    if (leagueSelect) {
      leagueSelect.addEventListener('change', (e) => {
        state.onlyLiveFilter = false;
        updateLeagueUI(e.target.value);
        triggerFilterRefreshAnim('matches-grid');
        loadMatches();
        if (state.activeTab === 'players') loadPlayerLeaders();
        if (state.activeTab === 'standings') loadStandings();
      });
    }

    document.querySelectorAll('.league-pill').forEach((pill) => {
      pill.addEventListener('click', () => {
        state.onlyLiveFilter = false;
        updateLeagueUI(pill.dataset.league);
        triggerFilterRefreshAnim('matches-grid');
        loadMatches();
        if (state.activeTab === 'players') loadPlayerLeaders();
        if (state.activeTab === 'standings') loadStandings();
      });
    });

    // Football Date Filter Pills + Exact Date Input
    document.querySelectorAll('.football-date-pill').forEach((pill) => {
      pill.addEventListener('click', () => {
        state.dateMode = pill.dataset.dateMode || 'today';
        if (state.dateMode === 'today') state.fromDate = getLocalTodayISO();
        if (state.dateMode === 'tomorrow') state.fromDate = addDaysISO(getLocalTodayISO(), 1);
        syncFootballDateUI();
        triggerFilterRefreshAnim('matches-grid');
        loadMatches();
        if (state.activeTab === 'players') loadPlayerLeaders();
      });
    });

    const fromDateInput = document.getElementById('from-date-input');
    if (fromDateInput) {
      fromDateInput.min = getLocalTodayISO();
      fromDateInput.value = state.fromDate;
      fromDateInput.addEventListener('change', (e) => {
        state.fromDate = e.target.value || getLocalTodayISO();
        state.dateMode = 'exact';
        syncFootballDateUI();
        triggerFilterRefreshAnim('matches-grid');
        loadMatches();
        if (state.activeTab === 'players') loadPlayerLeaders();
      });
    }

    const absToggle = document.getElementById('global-absences-toggle');
    if (absToggle) {
      absToggle.addEventListener('change', (e) => {
        state.includeAbsences = Boolean(e.target.checked);
        loadMatches();
        if (state.activeTab === 'players') loadPlayerLeaders();
      });
    }

    const gen = document.getElementById('btn-report-generate');
    if (gen) gen.addEventListener('click', () => loadReport());
    const cap = document.getElementById('btn-report-capture');
    if (cap) cap.addEventListener('click', () => loadReport('capture'));
    ['report-sport', 'report-days', 'report-status'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('change', () => loadReport());
    });

    document.querySelectorAll('.nba-date-pill').forEach((pill) => {
      pill.addEventListener('click', () => {
        state.nbaDateMode = pill.dataset.nbaMode || 'today';
        if (state.nbaDateMode === 'today') state.nbaExactDate = getLocalTodayISO();
        if (state.nbaDateMode === 'tomorrow') state.nbaExactDate = addDaysISO(getLocalTodayISO(), 1);
        syncNbaDateUI();
        triggerFilterRefreshAnim('nba-grid');
        loadNBA();
      });
    });

    const nbaDate = document.getElementById('nba-from-date');
    if (nbaDate) {
      nbaDate.min = getLocalTodayISO();
      nbaDate.value = state.nbaExactDate;
      nbaDate.addEventListener('change', (e) => {
        state.nbaExactDate = e.target.value || getLocalTodayISO();
        state.nbaDateMode = 'exact';
        syncNbaDateUI();
        triggerFilterRefreshAnim('nba-grid');
        loadNBA();
      });
    }
    const nbaRefresh = document.getElementById('btn-refresh-nba');
    if (nbaRefresh) nbaRefresh.addEventListener('click', () => loadNBA());

    const refreshBtn = document.getElementById('btn-refresh-live');
    if (refreshBtn) {
      refreshBtn.addEventListener('click', () => {
        loadMatches(false);
      });
    }

    const liveOnlyBtn = document.getElementById('btn-filter-live-only');
    if (liveOnlyBtn) {
      liveOnlyBtn.addEventListener('click', () => {
        state.onlyLiveFilter = !state.onlyLiveFilter;
        liveOnlyBtn.setAttribute('aria-pressed', state.onlyLiveFilter ? 'true' : 'false');
        renderCardsFromCache();
      });
    }

    const matchesGrid = document.getElementById('matches-grid');
    if (matchesGrid) {
      matchesGrid.addEventListener('click', (e) => {
        const jumpNextBtn = e.target.closest('#btn-jump-next-date');
        if (jumpNextBtn) {
          state.dateMode = 'exact';
          state.fromDate = jumpNextBtn.dataset.nextDate || getLocalTodayISO();
          syncFootballDateUI();
          loadMatches();
          return;
        }
        const showAllBtn = e.target.closest('#btn-show-all-dates');
        if (showAllBtn) {
          state.dateMode = 'all';
          syncFootballDateUI();
          loadMatches();
          return;
        }

        const picksBtn = e.target.closest('[data-toggle-picks]');
        if (picksBtn) {
          toggleMatchPicks(picksBtn.dataset.togglePicks, picksBtn);
          return;
        }

        const modalBtn = e.target.closest('[data-open-match]');
        if (modalBtn) {
          openMatchModal(modalBtn.dataset.openMatch);
        }
      });
    }

    const dialogBody = document.getElementById('dialog-body-content');
    if (dialogBody) {
      dialogBody.addEventListener('click', (e) => {
        const recalcBtn = e.target.closest('#btn-recalc-absences');
        if (recalcBtn) {
          clearTimeout(state.recalcTimer);
          handleRecalculateAbsences(recalcBtn.dataset.matchId, recalcBtn);
        }
      });

      dialogBody.addEventListener('change', (e) => {
        if (e.target && e.target.name === 'absence-player-id') {
          const section = e.target.closest('[data-modal-match-id]');
          if (section) {
            clearTimeout(state.recalcTimer);
            state.recalcTimer = setTimeout(() => {
              handleRecalculateAbsences(section.dataset.modalMatchId, null);
            }, 240);
          }
        }
      });
    }

    const sliderBindings = [
      ['sim-lambda-h', 'lbl-sim-lh'],
      ['sim-mu-a', 'lbl-sim-ma'],
      ['sim-corn-h', 'lbl-sim-ch'],
      ['sim-corn-a', 'lbl-sim-ca'],
      ['sim-card-h', 'lbl-sim-yh'],
      ['sim-card-a', 'lbl-sim-ya'],
    ];
    sliderBindings.forEach(([inputId, labelId]) => {
      const inp = document.getElementById(inputId);
      const lbl = document.getElementById(labelId);
      if (inp && lbl) {
        inp.addEventListener('input', () => {
          lbl.textContent = inp.value;
        });
      }
    });

    const mcForm = document.getElementById('mc-simulator-form');
    if (mcForm) {
      mcForm.addEventListener('submit', runMonteCarloSimulation);
    }

    // Two-state color-scheme toggle (modern-web-guidance: dark-mode-toggle)
    const themeBtn = document.getElementById('btn-theme-toggle');
    if (themeBtn) {
      const metaScheme = document.querySelector('meta[name="color-scheme"]');
      const sysDarkQuery = window.matchMedia('(prefers-color-scheme: dark)');
      const applyTheme = (val) => {
        if (metaScheme) metaScheme.content = val;
        const isDark = val === 'dark' || (val === 'light dark' && sysDarkQuery.matches);
        const metaTheme = document.querySelector('meta[name="theme-color"]');
        if (metaTheme) metaTheme.content = isDark ? '#0B0F17' : '#FFFFFF';
      };

      themeBtn.addEventListener('click', () => {
        const currentStored = (() => { try { return localStorage.getItem('color-scheme'); } catch { return null; } })();
        const currentlyDark = currentStored ? currentStored === 'dark' : sysDarkQuery.matches;
        const target = currentlyDark ? 'light' : 'dark';
        const matchesSystem = (target === 'dark') === sysDarkQuery.matches;
        try {
          if (matchesSystem) {
            localStorage.removeItem('color-scheme');
            applyTheme('light dark');
          } else {
            localStorage.setItem('color-scheme', target);
            applyTheme(target);
          }
        } catch {
          applyTheme(target);
        }
      });

      window.addEventListener('storage', (ev) => {
        if (ev.key === 'color-scheme') {
          applyTheme(ev.newValue ?? 'light dark');
        }
      });
    }

    // Raycast Split-View selection, quick search, and Command Palette (Ctrl+K / Cmd+K)
    const welcomeSearch = document.getElementById('welcome-quick-search');
    if (welcomeSearch) {
      welcomeSearch.addEventListener('input', (e) => {
        state.welcomeSearchQuery = e.target.value || '';
        state.welcomeSelectedIdx = 0;
        renderWelcomePicksFromState();
      });
    }

    const welcomeGridEl = document.getElementById('welcome-top-picks-grid');
    if (welcomeGridEl) {
      welcomeGridEl.addEventListener('click', (e) => {
        const row = e.target.closest('[data-pick-idx]');
        if (!row) return;
        const idx = Number(row.dataset.pickIdx);
        if (!Number.isNaN(idx) && state.welcomeRenderedPicks[idx]) {
          state.welcomeSelectedIdx = idx;
          welcomeGridEl.querySelectorAll('.raycast-pick-row').forEach((el) => {
            const active = Number(el.dataset.pickIdx) === idx;
            el.classList.toggle('is-selected', active);
            el.setAttribute('aria-selected', active ? 'true' : 'false');
          });
          renderWelcomeInspector(state.welcomeRenderedPicks[idx]);
        }
      });
    }

    const cmdDialog = document.getElementById('command-palette-dialog');
    const cmdInput = document.getElementById('command-palette-input');
    const cmdResults = document.getElementById('command-palette-results');
    const cmdTrigger = document.getElementById('btn-command-trigger');

    const renderCommandPalette = (query = '') => {
      if (!cmdResults) return;
      const q = query.trim().toLowerCase();
      const views = [
        { type: 'tab', id: 'welcome', label: 'Inicio — Picks Inteligentes', hint: 'Vista 1', kbd: '1' },
        { type: 'tab', id: 'matches', label: 'Partidos — Todos los partidos', hint: 'Vista 2', kbd: '2' },
        { type: 'tab', id: 'players', label: 'Jugadores — Goleadores y tiros', hint: 'Vista 3', kbd: '3' },
        { type: 'tab', id: 'nba', label: 'NBA — Proyecciones & Picks', hint: 'Vista 4', kbd: '4' },
        { type: 'tab', id: 'reports', label: 'Reportes — Historial de aciertos', hint: 'Vista 5', kbd: '5' },
        { type: 'tab', id: 'simulator', label: 'Simulador — Prueba escenarios', hint: 'Vista 6', kbd: '6' },
        { type: 'tab', id: 'standings', label: 'Clasificación — Tablas', hint: 'Vista 7', kbd: '7' },
      ];
      const picks = (state.welcomeData?.top_picks || []).slice(0, 8).map((pk, i) => ({
        type: 'pick',
        idx: i,
        label: `${pk.home_team} vs ${pk.away_team}`,
        hint: `${pk.league_name} · ${pk.selection} (${pk.probability_pct})`,
        kbd: '↵',
        pk,
      }));
      const items = [...views, ...picks].filter((it) => !q || `${it.label} ${it.hint}`.toLowerCase().includes(q));
      state.commandPaletteItems = items;
      state.commandPaletteSelectedIdx = 0;

      if (!items.length) {
        cmdResults.innerHTML = '<div class="px-3 py-6 text-center text-xs text-zinc-500">Sin resultados para esa búsqueda.</div>';
        return;
      }
      cmdResults.innerHTML = items.map((it, i) => `
        <button type="button" data-cmd-idx="${i}" data-cmd-type="${it.type}" data-cmd-id="${esc(it.id || '')}" class="raycast-pick-row ${i === 0 ? 'is-selected' : ''}" role="option" aria-selected="${i === 0 ? 'true' : 'false'}">
          <div class="min-w-0">
            <span class="text-xs font-medium text-zinc-100 block truncate">${esc(it.label)}</span>
            <span class="text-[11px] text-zinc-400 block truncate">${esc(it.hint)}</span>
          </div>
          <kbd class="kbd-badge">${esc(it.kbd)}</kbd>
        </button>
      `).join('');
    };

    const executeCommandPaletteItem = (idx) => {
      const item = state.commandPaletteItems[idx];
      if (!item) return;
      if (item.type === 'tab') {
        switchTab(item.id);
      } else if (item.type === 'pick' && item.pk) {
        switchTab('welcome');
        let renderedIdx = state.welcomeRenderedPicks.indexOf(item.pk);
        if (renderedIdx < 0) {
          state.welcomeMarketFilter = 'ALL';
          state.welcomeSearchQuery = '';
          if (welcomeSearch) welcomeSearch.value = '';
          document.querySelectorAll('#welcome-market-filters .pick-filter-pill').forEach((btn) => {
            btn.classList.toggle('is-active', btn.dataset.pickFilter === 'ALL');
          });
          renderWelcomePicksFromState();
          renderedIdx = state.welcomeRenderedPicks.indexOf(item.pk);
        }
        if (renderedIdx >= 0) {
          state.welcomeSelectedIdx = renderedIdx;
          renderWelcomePicksFromState();
        }
      }
      cmdDialog?.close();
    };

    const openCommandPalette = () => {
      if (!cmdDialog) return;
      renderCommandPalette('');
      if (cmdInput) cmdInput.value = '';
      if (!cmdDialog.open) cmdDialog.showModal();
      cmdInput?.focus();
    };

    if (cmdTrigger) cmdTrigger.addEventListener('click', openCommandPalette);
    if (cmdInput) {
      cmdInput.addEventListener('input', (e) => renderCommandPalette(e.target.value));
    }
    if (cmdResults) {
      cmdResults.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-cmd-idx]');
        if (!btn) return;
        executeCommandPaletteItem(Number(btn.dataset.cmdIdx));
      });
    }

    // Delegated Spotlight Glow (pointer: fine & no reduced motion, rAF-throttled)
    const finePointer = window.matchMedia?.('(pointer: fine)').matches;
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (finePointer && !reducedMotion) {
      const SPOTLIGHT_SELECTOR = '.match-card, .top-pick-card, .parlay-card, .league-select-card, .welcome-inspector-panel';
      let activeSpotlightEl = null;
      let spotlightRaf = 0;
      let lastPointerEv = null;

      const clearSpotlight = () => {
        if (activeSpotlightEl) {
          activeSpotlightEl.classList.remove('is-spotlight-active');
          activeSpotlightEl = null;
        }
      };

      document.addEventListener('pointermove', (e) => {
        lastPointerEv = e;
        if (spotlightRaf) return;
        spotlightRaf = requestAnimationFrame(() => {
          spotlightRaf = 0;
          const ev = lastPointerEv;
          if (!ev) return;
          const targetCard = ev.target?.closest?.(SPOTLIGHT_SELECTOR) || null;
          if (activeSpotlightEl && activeSpotlightEl !== targetCard) {
            activeSpotlightEl.classList.remove('is-spotlight-active');
          }
          if (targetCard) {
            const rect = targetCard.getBoundingClientRect();
            targetCard.style.setProperty('--mouse-x', `${(ev.clientX - rect.left).toFixed(1)}px`);
            targetCard.style.setProperty('--mouse-y', `${(ev.clientY - rect.top).toFixed(1)}px`);
            targetCard.classList.add('is-spotlight-active');
            activeSpotlightEl = targetCard;
          } else {
            activeSpotlightEl = null;
          }
        });
      }, { passive: true });

      document.addEventListener('pointerleave', clearSpotlight, { passive: true });
      window.addEventListener('blur', clearSpotlight, { passive: true });
    }

    const getVisibleListCards = () => {
      const gridId = state.activeTab === 'matches' ? 'matches-grid' : state.activeTab === 'nba' ? 'nba-grid' : '';
      if (!gridId) return [];
      const grid = document.getElementById(gridId);
      if (!grid) return [];
      return Array.from(grid.querySelectorAll('.match-card')).filter(
        (card) => !card.closest('details:not([open])') && card.offsetParent !== null,
      );
    };

    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        if (leagueMenu && !leagueMenu.hidden) closeLeagueDropdown(false);
        if (cmdDialog?.open) cmdDialog.close();
        else openCommandPalette();
        return;
      }

      if (leagueMenu && !leagueMenu.hidden) {
        if (e.key === 'Escape') {
          e.preventDefault();
          closeLeagueDropdown(true);
        } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          const delta = e.key === 'ArrowDown' ? 1 : -1;
          setLeagueMenuHighlight(leagueMenuHighlightedIdx + delta);
        } else if (e.key === 'Enter') {
          e.preventDefault();
          const opts = getLeagueMenuOptions();
          const targetOpt = opts[leagueMenuHighlightedIdx] || opts.find((o) => o.dataset.value === state.leagueCode);
          if (targetOpt) selectLeagueOption(targetOpt.dataset.value);
          leagueTrigger?.focus();
        }
        return;
      }

      if (cmdDialog?.open) {
        const items = state.commandPaletteItems;
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          if (!items.length) return;
          e.preventDefault();
          const len = items.length;
          state.commandPaletteSelectedIdx = e.key === 'ArrowDown'
            ? (state.commandPaletteSelectedIdx + 1) % len
            : (state.commandPaletteSelectedIdx - 1 + len) % len;
          cmdResults?.querySelectorAll('.raycast-pick-row').forEach((el) => {
            const active = Number(el.dataset.cmdIdx) === state.commandPaletteSelectedIdx;
            el.classList.toggle('is-selected', active);
            el.setAttribute('aria-selected', active ? 'true' : 'false');
            if (active) el.scrollIntoView({ block: 'nearest' });
          });
        } else if (e.key === 'Enter') {
          if (!items.length) return;
          e.preventDefault();
          executeCommandPaletteItem(state.commandPaletteSelectedIdx);
        }
        return;
      }

      const tag = document.activeElement?.tagName;
      const inInput = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || document.activeElement?.isContentEditable;

      if (e.key === 'Escape') {
        if (document.querySelector('dialog[open]')) return;
        if (welcomeSearch && (document.activeElement === welcomeSearch || welcomeSearch.value)) {
          e.preventDefault();
          welcomeSearch.value = '';
          state.welcomeSearchQuery = '';
          state.welcomeSelectedIdx = 0;
          renderWelcomePicksFromState();
          welcomeSearch.blur();
        } else if (state.listSelectedIdx >= 0) {
          document.querySelectorAll('.match-card.is-kbd-focused').forEach((el) => el.classList.remove('is-kbd-focused'));
          state.listSelectedIdx = -1;
        }
        return;
      }

      if (!inInput && !e.ctrlKey && !e.metaKey && !e.altKey) {
        if (e.key === '/') {
          e.preventDefault();
          if (state.activeTab === 'welcome' && welcomeSearch) {
            welcomeSearch.focus();
            welcomeSearch.select();
          } else {
            openCommandPalette();
          }
          return;
        }

        const tabMap = { '1': 'welcome', '2': 'matches', '3': 'players', '4': 'nba', '5': 'reports', '6': 'simulator', '7': 'standings' };
        if (tabMap[e.key]) {
          e.preventDefault();
          switchTab(tabMap[e.key]);
          return;
        }
      }

      if (state.activeTab === 'welcome' && state.welcomeRenderedPicks.length > 0 && (!inInput || document.activeElement === welcomeSearch)) {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          const max = state.welcomeRenderedPicks.length - 1;
          state.welcomeSelectedIdx = e.key === 'ArrowDown'
            ? Math.min(max, state.welcomeSelectedIdx + 1)
            : Math.max(0, state.welcomeSelectedIdx - 1);
          const rows = welcomeGridEl?.querySelectorAll('.raycast-pick-row');
          rows?.forEach((el) => {
            const active = Number(el.dataset.pickIdx) === state.welcomeSelectedIdx;
            el.classList.toggle('is-selected', active);
            el.setAttribute('aria-selected', active ? 'true' : 'false');
            if (active) el.scrollIntoView({ block: 'nearest' });
          });
          renderWelcomeInspector(state.welcomeRenderedPicks[state.welcomeSelectedIdx]);
        } else if (e.key === 'Enter') {
          const cta = document.querySelector('#welcome-inspector-panel .inspector-cta-btn');
          if (cta) {
            e.preventDefault();
            cta.click();
          }
        }
        return;
      }

      if ((state.activeTab === 'matches' || state.activeTab === 'nba') && !inInput) {
        const cards = getVisibleListCards();
        if (!cards.length) return;
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          const max = cards.length - 1;
          if (state.listSelectedIdx < 0) {
            state.listSelectedIdx = e.key === 'ArrowDown' ? 0 : max;
          } else {
            state.listSelectedIdx = e.key === 'ArrowDown'
              ? Math.min(max, state.listSelectedIdx + 1)
              : Math.max(0, state.listSelectedIdx - 1);
          }
          cards.forEach((card, idx) => {
            const active = idx === state.listSelectedIdx;
            card.classList.toggle('is-kbd-focused', active);
            if (active) card.scrollIntoView({ block: 'nearest' });
          });
        } else if (e.key === 'Enter' && state.listSelectedIdx >= 0 && cards[state.listSelectedIdx]) {
          e.preventDefault();
          const selectedCard = cards[state.listSelectedIdx];
          if (state.activeTab === 'matches') {
            selectedCard.querySelector('[data-open-match]')?.click();
          } else {
            const det = selectedCard.querySelector('details');
            if (det) det.open = !det.open;
          }
        }
      }
    });

    let pillResizeRaf = 0;
    window.addEventListener('resize', () => {
      if (pillResizeRaf) return;
      pillResizeRaf = requestAnimationFrame(() => {
        pillResizeRaf = 0;
        moveTopbarPill(state.activeTab, { immediate: true });
      });
    }, { passive: true });

    // Midnight rollover watcher: auto-refresh Today if tab remains open across 00:00
    setInterval(() => {
      const nowIso = getLocalTodayISO();
      if (nowIso !== state.lastTodayIso) {
        state.lastTodayIso = nowIso;
        state.welcomeLoaded = false;
        if (state.dateMode === 'today') state.fromDate = nowIso;
        if (state.nbaDateMode === 'today') state.nbaExactDate = nowIso;
        syncFootballDateUI();
        syncNbaDateUI();
        if (state.activeTab === 'welcome') loadWelcomeOverview(true);
        else if (state.activeTab === 'matches') loadMatches();
        else if (state.activeTab === 'nba') loadNBA();
      }
    }, 60000);
  }

  document.addEventListener('DOMContentLoaded', async () => {
    bindAllEvents();
    syncFootballDateUI();
    syncNbaDateUI();
    switchTab('welcome');
    await Promise.all([loadLeaguesCatalog(), loadWelcomeOverview()]);
  });
})();
