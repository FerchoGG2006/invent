/* RONDA v2.0.0 — Estado global, puente pywebview, modales accesibles y utilidades COP */
(function () {
  const state = {
    version: '2.8.4',
    updateInfo: null,
    updateProgress: null,
    updateDismissed: false,
    updateFallbackNote: '',
    config: { nombre_empresa: 'Ronda', tema: 'light', propina_porcentaje: 10, pais_operacion: 'Colombia', label_id_fiscal: 'Cédula / NIT', label_id_corto: 'CC/NIT' },
    licencia: { acceso_permitido: false, estado: 'Verificando…' },
    hasUsers: false,
    remembered: { usuario: '', clave: '' },
    vendorWhatsapp: '',
    user: null,
    online: true,
    sync: { estado: 'No configurado', ultimo_intento: '', ultimo_error: '' },
    alertasStock: 0,
    activeView: 'pos',
    sidebarCompact: null, // null = auto por ancho
    // Catálogo POS en RAM (filtrado 0ms sin llamadas IPC)
    catalog: [],
    popularesIds: [],
    categories: [],
    mesas: [],
    posCategory: '__POPULARES__',
    posQuery: '',
    posViewMode: 'grid', // 'grid' | 'table'
    posAddedPulseId: null,
    posAddedPulseTimer: null,
    posLastScanToastAt: 0,
    posLastScanCount: 0,
    // Carrito (se conserva al cambiar de tema o vista)
    cart: [],
    cartClientOpen: false,
    cartClient: { nombre: '', identificacion: '', telefono: '' },
    cartDiscount: 0,
    cartTip: 0,
    cartPayMethod: 'Efectivo',
    cartSubmitting: false,
    cartDrawerOpen: false,
    // Estado persistente de módulos
    mesasFilter: 'Todas',
    selectedMesaId: null,
    mesaDetail: null,
    invQuery: '',
    invSubtab: 'productos',
    histFilter: 'Hoy',
    histDate: '',
    provQuery: '',
    provSubtab: 'proveedores',
    analyticsFilter: 'Este mes',
    analyticsDate: '',
    cajaSubtab: 'turno',
    ajustesSubtab: 'negocio',
    credQuery: '',
  };

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function cop(n) {
    const val = Math.round(Number(n) || 0);
    const sign = val < 0 ? '-' : '';
    const abs = Math.abs(val);
    return sign + '$' + abs.toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  }

  function numInput(val) {
    const cleaned = String(val == null ? '' : val).replace(/[^\d.,-]/g, '').replace(/\./g, '').replace(',', '.');
    const n = parseFloat(cleaned);
    return isNaN(n) ? 0 : n;
  }

  function formatCopDigits(val) {
    if (val == null || val === '') return '';
    const digits = String(val).replace(/\D/g, '');
    if (!digits) return '';
    const normalized = digits.replace(/^0+(?=\d)/, '');
    return normalized.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  }

  // Formateo en vivo con punto de mil para todos los campos [data-money] (conservando el cursor)
  document.addEventListener('input', (e) => {
    const el = e.target;
    if (!el || !el.matches || !el.matches('[data-money]')) return;
    const raw = el.value;
    const selStart = typeof el.selectionStart === 'number' ? el.selectionStart : raw.length;
    const digitsBefore = raw.slice(0, selStart).replace(/\D/g, '').length;
    const formatted = formatCopDigits(raw);
    if (raw === formatted) return;
    el.value = formatted;
    if (typeof el.setSelectionRange === 'function') {
      let seen = 0;
      let pos = 0;
      while (pos < formatted.length && seen < digitsBefore) {
        if (/\d/.test(formatted[pos])) seen += 1;
        pos += 1;
      }
      try { el.setSelectionRange(pos, pos); } catch (_err) {}
    }
  }, true);

  function shortDate(str) {
    if (!str) return '—';
    return String(str).replace('T', ' ').slice(0, 16);
  }

  function announce(msg) {
    const el = document.getElementById('aria-live');
    if (el) {
      el.textContent = '';
      setTimeout(() => { el.textContent = msg; }, 20);
    }
  }

  function toast(msg, kind = 'info', duration = 2600, groupKey = '') {
    const stack = document.getElementById('toast-stack');
    if (!stack) return;
    if (groupKey) {
      const prev = stack.querySelector('[data-group="' + groupKey + '"]');
      if (prev) prev.remove();
    }
    while (stack.children.length >= 2) {
      stack.firstElementChild.remove();
    }
    const iconName = kind === 'success' ? 'check' : kind === 'error' ? 'alert' : kind === 'warning' ? 'alert' : 'check';
    const el = document.createElement('div');
    el.className = 'toast ' + kind;
    if (groupKey) el.dataset.group = groupKey;
    el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    el.innerHTML = window.rIcon(iconName, 'icon-sm') + '<span>' + esc(msg) + '</span>';
    stack.appendChild(el);
    announce(msg);
    setTimeout(() => {
      if (!el.isConnected) return;
      el.style.opacity = '0';
      el.style.transform = 'translateY(6px)';
      el.style.transition = 'opacity 180ms ease, transform 180ms ease';
      setTimeout(() => el.remove(), 200);
    }, duration);
  }

  async function api(method, ...args) {
    if (!window.pywebview || !window.pywebview.api || typeof window.pywebview.api[method] !== 'function') {
      return { ok: false, error: 'Puente Python no disponible (' + method + ').' };
    }
    try {
      const res = await window.pywebview.api[method](...args);
      return res == null ? { ok: true } : res;
    } catch (err) {
      console.error('API error:', method, err);
      return { ok: false, error: String((err && err.message) || err) };
    }
  }

  function esAdmin() {
    return Boolean(state.user && state.user.rol === 'Administrador');
  }

  function applyTheme(tema) {
    const norm = (String(tema || '').toLowerCase() === 'dark') ? 'dark' : 'light';
    state.config.tema = norm;
    document.documentElement.setAttribute('data-ronda', norm);
    const sw = document.getElementById('theme-switch');
    if (sw) sw.setAttribute('aria-checked', norm === 'dark' ? 'true' : 'false');
    const iconSlot = document.getElementById('theme-icon-slot');
    if (iconSlot) iconSlot.innerHTML = window.rIcon(norm === 'dark' ? 'sun' : 'moon', 'icon-sm');
    const loginBtn = document.getElementById('login-theme-btn');
    if (loginBtn) {
      loginBtn.innerHTML = window.rIcon(norm === 'dark' ? 'sun' : 'moon', 'icon-sm') +
        '<span>' + (norm === 'dark' ? 'Modo día' : 'Modo noche') + '</span>';
    }
  }

  // Motor de modales con retorno de foco al cerrar y cierre por Esc
  let _lastFocused = null;
  let _modalCloseCb = null;

  function openModal({ title, bodyHtml, footHtml = '', size = '', onMount = null, onClose = null, dismissible = true }) {
    const root = document.getElementById('modal-root');
    if (!root) return;
    if (!_lastFocused) _lastFocused = document.activeElement;
    _modalCloseCb = onClose;
    const sizeCls = size ? ' ' + size : '';
    root.innerHTML =
      '<div class="modal-backdrop" id="active-modal-backdrop" role="dialog" aria-modal="true" aria-label="' + esc(title) + '">' +
        '<div class="modal-card' + sizeCls + '" id="active-modal-card">' +
          '<div class="modal-head">' +
            '<h3>' + esc(title) + '</h3>' +
            '<button type="button" class="icon-btn" id="modal-close-x" aria-label="Cerrar diálogo">' + window.rIcon('x', 'icon-sm') + '</button>' +
          '</div>' +
          '<div class="modal-body" id="modal-body">' + bodyHtml + '</div>' +
          (footHtml ? '<div class="modal-foot" id="modal-foot">' + footHtml + '</div>' : '') +
        '</div>' +
      '</div>';

    const closeBtn = document.getElementById('modal-close-x');
    if (closeBtn) closeBtn.onclick = () => { if (dismissible) closeModal(); };
    const backdrop = document.getElementById('active-modal-backdrop');
    if (backdrop && dismissible) {
      backdrop.addEventListener('mousedown', (e) => {
        if (e.target === backdrop) closeModal();
      });
    }
    if (typeof onMount === 'function') onMount(root);
    // Foco inicial accesible dentro del diálogo
    setTimeout(() => {
      const focusable = root.querySelector('[data-autofocus], input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled]), button:not(#modal-close-x):not([disabled])');
      if (focusable) focusable.focus();
      else if (closeBtn) closeBtn.focus();
    }, 20);
  }

  function closeModal() {
    const root = document.getElementById('modal-root');
    if (root) root.innerHTML = '';
    const cb = _modalCloseCb;
    _modalCloseCb = null;
    if (typeof cb === 'function') cb();
    const prev = _lastFocused;
    _lastFocused = null;
    if (prev && typeof prev.focus === 'function' && document.body.contains(prev)) {
      setTimeout(() => prev.focus(), 10);
    }
  }

  function confirmModal({ title, message, confirmLabel = 'Confirmar', danger = false }) {
    return new Promise((resolve) => {
      let resolved = false;
      const done = (val) => {
        if (resolved) return;
        resolved = true;
        closeModal();
        resolve(val);
      };
      openModal({
        title,
        size: 'narrow',
        bodyHtml: '<p style="margin:0;color:var(--r-ink);font-size:15px;">' + esc(message) + '</p>',
        footHtml:
          '<button type="button" class="r-btn" id="cfm-cancel">Cancelar</button>' +
          '<button type="button" class="r-btn ' + (danger ? 'r-btn-danger' : 'r-primary') + '" id="cfm-ok">' + esc(confirmLabel) + '</button>',
        onMount: () => {
          document.getElementById('cfm-cancel').onclick = () => done(false);
          document.getElementById('cfm-ok').onclick = () => done(true);
        },
        onClose: () => {
          if (!resolved) { resolved = true; resolve(false); }
        },
      });
    });
  }

  function promptModal({ title, label, placeholder = '', value = '', type = 'text', confirmLabel = 'Guardar', money = false }) {
    return new Promise((resolve) => {
      let resolved = false;
      const done = (val) => {
        if (resolved) return;
        resolved = true;
        closeModal();
        resolve(val);
      };
      openModal({
        title,
        size: 'narrow',
        bodyHtml:
          '<div class="field-group">' +
            '<label class="field-label" for="prm-input">' + esc(label) + '</label>' +
            '<input id="prm-input" class="r-input" type="' + esc(money ? 'text' : type) + '"' + (money ? ' inputmode="numeric" autocomplete="off" data-money="1"' : '') + ' placeholder="' + esc(placeholder) + '" value="' + esc(money ? formatCopDigits(value) : value) + '" data-autofocus>' +
          '</div>',
        footHtml:
          '<button type="button" class="r-btn" id="prm-cancel">Cancelar</button>' +
          '<button type="button" class="r-btn r-primary" id="prm-ok">' + esc(confirmLabel) + '</button>',
        onMount: () => {
          const inp = document.getElementById('prm-input');
          document.getElementById('prm-cancel').onclick = () => done(null);
          document.getElementById('prm-ok').onclick = () => done(inp.value);
          inp.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') { e.preventDefault(); done(inp.value); }
          });
        },
        onClose: () => {
          if (!resolved) { resolved = true; resolve(null); }
        },
      });
    });
  }

  function showTicketModal(title, texto, whatsappTel = '', filename = 'comprobante_ronda.pdf') {
    openModal({
      title,
      size: 'narrow',
      bodyHtml: '<pre class="ticket-pre" id="ticket-modal-pre">' + esc(texto) + '</pre>',
      footHtml:
        (whatsappTel !== null ? '<button type="button" class="r-btn" id="tk-wa">' + window.rIcon('whatsapp', 'icon-sm') + '<span>WhatsApp</span></button>' : '') +
        '<button type="button" class="r-btn" id="tk-pdf">' + window.rIcon('download', 'icon-sm') + '<span>PDF</span></button>' +
        '<button type="button" class="r-btn r-primary" id="tk-print">' + window.rIcon('printer', 'icon-sm') + '<span>Imprimir</span></button>',
      onMount: () => {
        const waBtn = document.getElementById('tk-wa');
        if (waBtn) {
          waBtn.onclick = async () => {
            let tel = whatsappTel || state.config.whatsapp_dueno || '';
            if (!tel) {
              tel = await promptModal({ title: 'Enviar por WhatsApp', label: 'Número de WhatsApp (ej. 3001234567)', placeholder: '3001234567', confirmLabel: 'Abrir WhatsApp' });
              if (!tel) return;
            }
            const res = await api('open_whatsapp', tel, texto);
            if (!res.ok) toast(res.error || 'No se pudo abrir WhatsApp', 'error');
          };
        }
        document.getElementById('tk-pdf').onclick = async () => {
          const res = await api('save_ticket_pdf', texto, filename);
          if (res.cancelled) return;
          if (res.ok) toast(res.mensaje || 'PDF guardado', 'success');
          else toast(res.error || 'Error guardando PDF', 'error');
        };
        document.getElementById('tk-print').onclick = async () => {
          const res = await api('print_ticket', texto);
          if (res.ok) toast(res.mensaje || 'Enviado a impresora', 'success');
          else toast(res.error || 'No hay impresora configurada', 'warning');
        };
      },
    });
  }

  function animateFlyThumb(sourceEl, imgUrl) {
    if (!sourceEl || !imgUrl) return;
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const cartEl = document.getElementById('cart-items-container');
    if (!cartEl) return;
    const sRect = sourceEl.getBoundingClientRect();
    const dRect = cartEl.getBoundingClientRect();
    if (dRect.width === 0 || sRect.width === 0) return;
    const fly = document.createElement('img');
    fly.src = imgUrl;
    fly.className = 'fly-thumb';
    fly.alt = '';
    fly.style.left = (sRect.left + sRect.width / 2 - 24) + 'px';
    fly.style.top = (sRect.top + sRect.height / 2 - 29) + 'px';
    fly.style.opacity = '0.95';
    fly.style.transform = 'translate3d(0,0,0) scale(1)';
    document.body.appendChild(fly);
    requestAnimationFrame(() => {
      const dx = (dRect.left + 32) - (sRect.left + sRect.width / 2);
      const dy = (dRect.top + Math.min(dRect.height - 30, 80)) - (sRect.top + sRect.height / 2);
      fly.style.transform = 'translate3d(' + dx + 'px,' + dy + 'px,0) scale(0.55)';
      fly.style.opacity = '0.15';
    });
    setTimeout(() => fly.remove(), 310);
  }

  function calcCartTotals() {
    const subtotal = state.cart.reduce((acc, it) => acc + (Number(it.precio) * Number(it.cantidad)), 0);
    const units = state.cart.reduce((acc, it) => acc + Number(it.cantidad), 0);
    const desc = Math.min(subtotal, Math.max(0, Number(state.cartDiscount) || 0));
    const prop = Math.max(0, Number(state.cartTip) || 0);
    const total = Math.max(0, subtotal - desc) + prop;
    return { subtotal, units, desc, prop, total };
  }

  function stockBadgeInfo(prod) {
    if (prod.es_combo) return { cls: 'dot-info', text: 'Combo disponible', label: 'Combo' };
    const st = Number(prod.stock || 0);
    const min = Number(prod.stock_minimo || 0);
    if (st <= 0) return { cls: 'dot-danger', text: 'Agotado', label: 'Agotado' };
    if (st <= min) return { cls: 'dot-warning', text: 'Stock: ' + st, label: 'Bajo' };
    return { cls: 'dot-success', text: 'Stock: ' + st, label: 'Stock' };
  }

  function quantityInput(it) {
    return '<input type="text" inputmode="numeric" autocomplete="off" aria-label="Cantidad de ' +
      esc(it.nombre) + '" value="' + Number(it.cantidad) + '">';
  }

  function bindQuantity(input, it, commit) {
    input.onfocus = () => input.select();
    input.onkeydown = (e) => {
      if (e.key !== 'Enter' && e.key !== 'Escape') return;
      e.preventDefault();
      e.stopPropagation();
      if (e.key === 'Escape') input.value = it.cantidad;
      input.blur();
    };
    input.onblur = () => {
      const raw = input.value.trim();
      const qty = Number(raw);
      input.value = it.cantidad;
      if (!/^\d+$/.test(raw) || !Number.isSafeInteger(qty) || qty < 1) {
        toast('Escribe una cantidad entera mayor que cero.', 'warning');
        return;
      }
      if (qty !== Number(it.cantidad)) commit(qty);
    };
  }

  window.Ronda = {
    quantityInput, bindQuantity,
    state,
    esc,
    cop,
    numInput,
    formatCopDigits,
    shortDate,
    announce,
    toast,
    api,
    esAdmin,
    applyTheme,
    openModal,
    closeModal,
    confirmModal,
    promptModal,
    showTicketModal,
    animateFlyThumb,
    calcCartTotals,
    stockBadgeInfo,
  };
})();
