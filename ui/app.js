/* RONDA v2.0.0 — Arranque SPA, navegación lateral, atajos de teclado y hooks de prueba */
(function () {
  const R = window.Ronda;
  const { state, esc, toast, api, esAdmin, applyTheme, closeModal } = R;

  const NAV_ITEMS = [
    { key: 'pos', label: 'Venta rápida', icon: 'cart' },
    { key: 'mesas', label: 'Mesas y barra', icon: 'table' },
    { key: 'caja', label: 'Caja y turnos', icon: 'cash' },
    { key: 'creditos', label: 'Créditos', icon: 'credit' },
    { key: 'inventario', label: 'Inventario', icon: 'box', badgeKey: 'alertasStock' },
    { key: 'historial', label: 'Historial', icon: 'history' },
    { key: 'proveedores', label: 'Proveedores', icon: 'truck' },
    { key: 'analiticas', label: 'Analíticas', icon: 'trend' },
  ];

  function renderSidebar() {
    const nav = document.getElementById('sidebar-nav');
    if (nav) {
      nav.innerHTML = NAV_ITEMS.map((it) => {
        const badge = it.badgeKey === 'alertasStock' && state.alertasStock > 0
          ? '<span class="nav-badge" id="badge-inventario">' + state.alertasStock + '</span>'
          : '';
        return '<button type="button" class="nav-item' + (state.activeView === it.key ? ' active' : '') + '" data-view="' + it.key + '" title="' + esc(it.label) + '" aria-label="' + esc(it.label) + '">' +
          window.rIcon(it.icon) +
          '<span class="nav-label">' + esc(it.label) + '</span>' +
          badge +
        '</button>';
      }).join('');
      nav.querySelectorAll('.nav-item').forEach((btn) => {
        btn.onclick = () => switchView(btn.dataset.view);
      });
    }

    const ajBtn = document.getElementById('nav-ajustes');
    if (ajBtn) {
      ajBtn.classList.toggle('active', state.activeView === 'ajustes');
      ajBtn.classList.toggle('hidden', !esAdmin());
      ajBtn.innerHTML = window.rIcon('settings') + '<span class="nav-label">Ajustes</span>';
      ajBtn.onclick = () => switchView('ajustes');
    }

    const colBtn = document.getElementById('sidebar-collapse-btn');
    if (colBtn) {
      const compact = document.getElementById('app-shell').classList.contains('sidebar-compact');
      colBtn.innerHTML = window.rIcon(compact ? 'chevronRight' : 'chevronLeft', 'icon-sm');
    }
    const mobBtn = document.getElementById('mobile-menu-btn');
    if (mobBtn) mobBtn.innerHTML = window.rIcon('menu', 'icon-sm');
    const outBtn = document.getElementById('logout-btn');
    if (outBtn) outBtn.innerHTML = window.rIcon('logout', 'icon-sm');
  }

  function updateBadges() {
    renderSidebar();
  }

  function syncBrandLabels() {
    const biz = state.config.nombre_empresa || 'Estanco';
    const sb = document.getElementById('sidebar-business-name');
    if (sb) sb.textContent = biz;
    const mb = document.getElementById('mobile-business-name');
    if (mb) mb.textContent = biz;
    const lb = document.getElementById('login-brand-business');
    if (lb) lb.textContent = biz;
  }

  function applyResponsiveSidebar() {
    const shell = document.getElementById('app-shell');
    if (!shell) return;
    const w = window.innerWidth;
    const compact = state.sidebarCompact !== null ? state.sidebarCompact : (w >= 900 && w < 1280);
    shell.classList.toggle('sidebar-compact', compact);
    const colBtn = document.getElementById('sidebar-collapse-btn');
    if (colBtn) colBtn.innerHTML = window.rIcon(compact ? 'chevronRight' : 'chevronLeft', 'icon-sm');
  }

  async function switchView(key) {
    if (key === 'ajustes' && !esAdmin()) return;
    state.activeView = key;
    document.getElementById('app-shell').classList.remove('drawer-open');
    document.querySelectorAll('.view-panel').forEach((p) => {
      p.classList.toggle('active', p.id === 'view-' + key);
    });
    renderSidebar();

    if (key === 'pos') await window.RondaPOS.loadPosData();
    else if (key === 'mesas') await window.RondaModules.loadMesas();
    else if (key === 'caja') await window.RondaModules.loadCaja();
    else if (key === 'creditos') await window.RondaModules.loadCreditos();
    else if (key === 'inventario') await window.RondaModules.loadInventario();
    else if (key === 'historial') await window.RondaModules.loadHistorial();
    else if (key === 'proveedores') await window.RondaModules.loadProveedores();
    else if (key === 'analiticas') await window.RondaModules.loadAnaliticas();
    else if (key === 'ajustes') await window.RondaModules.loadAjustes();
  }

  async function enterWorkspace() {
    document.getElementById('login-view').classList.add('hidden');
    document.getElementById('app-shell').classList.remove('hidden');
    syncBrandLabels();
    const u = state.user || { nombre: 'Admin', rol: 'Administrador' };
    document.getElementById('user-name').textContent = u.nombre || u.usuario;
    document.getElementById('user-role').textContent = u.rol;
    document.getElementById('user-avatar').textContent = (u.nombre || u.usuario || 'A').charAt(0).toUpperCase();
    applyTheme(state.config.tema);
    applyResponsiveSidebar();
    await switchView('pos');
  }

  async function toggleTheme() {
    const next = state.config.tema === 'dark' ? 'light' : 'dark';
    applyTheme(next);
    await api('set_theme', next);
    // No se reinicia el carrito ni los filtros al cambiar el tema
  }

  function setupGlobalEvents() {
    document.getElementById('theme-switch').onclick = toggleTheme;
    document.getElementById('sidebar-collapse-btn').onclick = () => {
      const shell = document.getElementById('app-shell');
      const isCompact = shell.classList.contains('sidebar-compact');
      state.sidebarCompact = !isCompact;
      applyResponsiveSidebar();
    };
    document.getElementById('mobile-menu-btn').onclick = () => {
      document.getElementById('app-shell').classList.toggle('drawer-open');
    };
    document.getElementById('sidebar-backdrop').onclick = () => {
      document.getElementById('app-shell').classList.remove('drawer-open');
    };
    document.getElementById('logout-btn').onclick = async () => {
      await api('logout');
      state.user = null;
      window.RondaPOS.clearCartState();
      window.RondaPOS.renderLoginView();
    };

    document.addEventListener('click', () => {
      const cm = document.getElementById('cart-more-menu');
      if (cm && !cm.classList.contains('hidden')) cm.classList.add('hidden');
    });

    window.addEventListener('resize', applyResponsiveSidebar);

    document.addEventListener('keydown', (e) => {
      const modalOpen = Boolean(document.getElementById('active-modal-backdrop'));
      if (e.key === 'Escape') {
        if (modalOpen) { e.preventDefault(); closeModal(); return; }
        const cm = document.getElementById('cart-more-menu');
        if (cm && !cm.classList.contains('hidden')) cm.classList.add('hidden');
        document.getElementById('app-shell').classList.remove('drawer-open');
        const pl = document.getElementById('pos-layout');
        if (pl) pl.classList.remove('cart-open');
        return;
      }

      // Ctrl+Shift+R abre Panel Maestro del Creador cuando está en Login
      if (e.ctrlKey && e.shiftKey && (e.key === 'R' || e.key === 'r')) {
        if (!state.user) {
          e.preventDefault();
          window.RondaPOS.openCreatorPanel();
        }
        return;
      }

      if (!state.user || modalOpen) return;

      if (e.key === 'F2') {
        e.preventDefault();
        if (state.activeView !== 'pos') switchView('pos');
        setTimeout(() => {
          const inp = document.getElementById('pos-search');
          if (inp) { inp.focus(); inp.select(); }
        }, 40);
        return;
      }

      if (e.key === 'F12') {
        e.preventDefault();
        if (state.activeView === 'pos' && state.cart.length > 0) {
          window.RondaPOS.openCheckoutModal();
        }
        return;
      }

      if (e.ctrlKey && !e.shiftKey && !e.altKey) {
        const idx = parseInt(e.key, 10);
        if (idx >= 1 && idx <= NAV_ITEMS.length) {
          e.preventDefault();
          switchView(NAV_ITEMS[idx - 1].key);
        }
      }
    });
  }

  async function pollNetwork() {
    const r = await api('check_network');
    if (r && r.ok) {
      state.online = Boolean(r.online);
      window.RondaPOS.renderPosConn();
    }
  }

  function waitForPywebviewReady(maxMs = 15000) {
    if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.bootstrap === 'function') {
      return Promise.resolve(true);
    }
    return new Promise((resolve) => {
      let done = false;
      const finish = (ok) => {
        if (done) return;
        done = true;
        clearInterval(poll);
        clearTimeout(timer);
        window.removeEventListener('pywebviewready', onReady);
        resolve(ok);
      };
      const onReady = () => finish(true);
      window.addEventListener('pywebviewready', onReady);
      const poll = setInterval(() => {
        if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.bootstrap === 'function') {
          finish(true);
        }
      }, 50);
      const timer = setTimeout(() => finish(Boolean(window.pywebview && window.pywebview.api)), maxMs);
    });
  }

  function renderBridgeError(detail) {
    const lv = document.getElementById('login-view');
    const shell = document.getElementById('app-shell');
    if (lv) lv.classList.remove('hidden');
    if (shell) shell.classList.add('hidden');
    const pill = document.getElementById('login-license-pill');
    if (pill) {
      pill.className = 'badge badge-warning';
      pill.textContent = 'Sin conexión interna';
    }
    const card = document.getElementById('login-card');
    if (!card) return;
    card.innerHTML =
      '<h2>No se pudo leer tu sesión local</h2>' +
      '<p class="subtitle">Tu información y tu licencia siguen guardadas. Vuelve a intentarlo en unos segundos.</p>' +
      (detail ? '<div class="login-error" style="margin-bottom:14px;">' + esc(detail) + '</div>' : '') +
      '<button type="button" class="r-btn r-primary" id="bridge-retry-btn" style="width:100%;min-height:48px;">Reintentar</button>';
    const btn = document.getElementById('bridge-retry-btn');
    if (btn) btn.onclick = () => { btn.disabled = true; init(); };
  }

  async function init() {
    setupGlobalEvents();
    const card = document.getElementById('login-card');
    if (card && !card.innerHTML.trim()) {
      card.innerHTML =
        '<h2>Abriendo Ronda</h2>' +
        '<p class="subtitle" style="margin-bottom:0;">Cargando tu local y preferencias…</p>';
    }

    const ready = await waitForPywebviewReady(15000);
    let boot = { ok: false, error: 'El motor local tardó demasiado en responder.' };
    if (ready) {
      for (let attempt = 0; attempt < 5; attempt++) {
        boot = await api('bootstrap');
        if (boot && boot.ok) break;
        await new Promise((r) => setTimeout(r, 250 * (attempt + 1)));
      }
    }

    if (!boot || !boot.ok) {
      renderBridgeError((boot && boot.error) || 'No se pudo conectar con la base de datos local.');
      window.__RONDA_READY__ = true;
      return;
    }

    state.version = boot.version || state.version;
    state.config = boot.config || state.config;
    state.licencia = boot.licencia || state.licencia;
    state.hasUsers = Boolean(boot.has_users);
    state.remembered = boot.remembered || state.remembered;
    state.vendorWhatsapp = boot.vendor_whatsapp || '';
    state.sync = boot.sync || state.sync;
    state.alertasStock = boot.alertas_stock || 0;
    if (boot.user) state.user = boot.user;

    applyTheme(state.config.tema);
    syncBrandLabels();

    if (state.user) await enterWorkspace();
    else window.RondaPOS.renderLoginView();

    window.__RONDA_READY__ = true;

    // Verificar red y actualizaciones de base (.exe) en segundo plano sin bloquear el arranque
    setTimeout(pollNetwork, 1200);
    setInterval(pollNetwork, 45000);
    setTimeout(async () => {
      const upd = await api('check_updates');
      if (upd && upd.update_available) {
        toast('Nueva versión disponible: Ronda v' + upd.remote_version, 'warning', 5500);
      }
    }, 3500);
  }

  // Hooks limpios para smoke test y capturas reales en Windows CI
  window.RondaApp = { enterWorkspace, switchView, toggleTheme, updateBadges, syncBrandLabels };
  window.__RONDA_TEST__ = {
    getState: () => ({
      view: state.activeView,
      tema: state.config.tema,
      cartLen: state.cart.length,
      cartTotal: R.calcCartTotals().total,
      catalogLen: state.catalog.length,
      loggedIn: Boolean(state.user),
      esAdmin: esAdmin(),
      online: state.online,
    }),
    reloadBootstrap: async () => {
      const boot = await api('bootstrap');
      if (boot.ok) {
        state.config = boot.config || state.config;
        state.licencia = boot.licencia || state.licencia;
        state.hasUsers = Boolean(boot.has_users);
      }
      applyTheme(state.config.tema);
      window.RondaPOS.renderLoginView();
      return true;
    },
    setTheme: (t) => { applyTheme(t); return api('set_theme', t); },
    switchView: (v) => switchView(v),
    setSidebarCompact: (val) => { state.sidebarCompact = val; applyResponsiveSidebar(); },
    loginAs: async (u, p) => {
      const res = await api('login', u, p, false);
      if (!res.ok) return res;
      state.user = res.user;
      state.config = res.config || state.config;
      await enterWorkspace();
      return { ok: true, user: res.user };
    },
    seedCartFromNames: (entries) => {
      window.RondaPOS.clearCartState();
      entries.forEach(([substr, qty]) => {
        const prod = state.catalog.find((p) => p.nombre.toLowerCase().includes(substr.toLowerCase()));
        if (prod) {
          for (let i = 0; i < qty; i++) window.RondaPOS.addToCart(prod, null, false);
        }
      });
      return R.calcCartTotals();
    },
    decFirstCartItem: () => {
      if (state.cart.length) {
        state.cart[0].cantidad -= 1;
        if (state.cart[0].cantidad <= 0) state.cart.shift();
        window.RondaPOS.renderCart();
      }
      return R.calcCartTotals();
    },
    seedStressCart: (count = 50) => {
      const base = state.catalog[0];
      if (!base) return 0;
      state.cart = Array.from({ length: count }, (_, i) => ({
        id: base.id,
        codigo: 'REF-' + i,
        nombre: 'Producto prueba largo #' + (i + 1) + ' edición especial 750ml',
        precio: 1000,
        cantidad: 1,
        nota: 'Nota ' + (i + 1),
        imagen_url: base.imagen_url,
        es_combo: 1,
        stock: 999,
      }));
      window.RondaPOS.renderCart();
      return R.calcCartTotals().total;
    },
    openCheckout: () => window.RondaPOS.openCheckoutModal(),
    openClientAccordion: () => { state.cartClientOpen = true; window.RondaPOS.renderCart(); },
    closeModal: () => closeModal(),
    logoutToLogin: async () => {
      await api('logout');
      state.user = null;
      window.RondaPOS.clearCartState();
      window.RondaPOS.renderLoginView();
    },
    benchCategorySwitch: async () => {
      const cats = ['__POPULARES__', '__TODAS__'].concat(state.categories.slice(0, 4).map((c) => c.nombre));
      const t0 = performance.now();
      let switches = 0;
      for (let round = 0; round < 3; round++) {
        for (const cat of cats) {
          state.posCategory = cat;
          const btn = document.querySelector('.cat-pill[data-cat="' + cat.replace(/"/g, '\\"') + '"]');
          if (btn) btn.click();
          await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
          switches += 1;
        }
      }
      const avg = (performance.now() - t0) / Math.max(1, switches);
      return { avgMs: Math.round(avg * 100) / 100, switches };
    },
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
