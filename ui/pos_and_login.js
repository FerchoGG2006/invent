/* RONDA v2.0.0 — Login, Activación, Panel del Creador, Venta rápida (POS) y Cobro */
(function () {
  const R = window.Ronda;
  const { state, esc, cop, numInput, formatCopDigits, toast, api, esAdmin, openModal, closeModal, confirmModal, promptModal, showTicketModal, animateFlyThumb, calcCartTotals, stockBadgeInfo } = R;

  // =========================================================================
  // LOGIN, ACTIVACIÓN Y PANEL OCULTO DEL CREADOR (5 clics logo / Ctrl+Shift+R)
  // =========================================================================
  let _logoClicks = 0;
  let _logoClickTimer = null;

  function setupLoginEvents() {
    const trigger = document.getElementById('login-logo-trigger');
    if (trigger && !trigger.dataset.bound) {
      trigger.dataset.bound = '1';
      trigger.addEventListener('click', () => {
        _logoClicks += 1;
        clearTimeout(_logoClickTimer);
        _logoClickTimer = setTimeout(() => { _logoClicks = 0; }, 1600);
        if (_logoClicks >= 5) {
          _logoClicks = 0;
          openCreatorPanel();
        }
      });
    }
    const themeBtn = document.getElementById('login-theme-btn');
    if (themeBtn && !themeBtn.dataset.bound) {
      themeBtn.dataset.bound = '1';
      themeBtn.addEventListener('click', () => window.RondaApp.toggleTheme());
    }
  }

  function renderLoginView() {
    setupLoginEvents();
    const lv = document.getElementById('login-view');
    const shell = document.getElementById('app-shell');
    lv.classList.remove('hidden');
    shell.classList.add('hidden');

    document.getElementById('login-brand-business').textContent = state.config.nombre_empresa || 'Estancos y Resto-bares';
    document.getElementById('login-version').textContent = 'Ronda v' + (state.version || '2.0.0');

    const hi = document.getElementById('login-highlights');
    if (hi) {
      hi.innerHTML = [
        ['cart', 'Mostrador rápido con escáner de códigos y combos'],
        ['table', 'Control de mesas, barra, comandas y pre-cuentas'],
        ['cash', 'Turnos de caja con arqueo por billetes y cierre ciego'],
        ['wifiOff', '100% operativo sin internet, respaldo local automático'],
      ].map(([ic, txt]) => '<li>' + window.rIcon(ic, 'icon-sm') + '<span>' + esc(txt) + '</span></li>').join('');
    }

    const licPill = document.getElementById('login-license-pill');
    const lic = state.licencia || {};
    if (lic.acceso_permitido) {
      licPill.className = 'badge badge-success';
      licPill.textContent = (lic.plan || 'Activa') + (lic.fecha_vence ? ' · hasta ' + lic.fecha_vence : '');
    } else {
      licPill.className = 'badge badge-warning';
      licPill.textContent = lic.estado || 'Requiere activación';
    }

    renderCredentialsCard();
  }

  function renderCredentialsCard() {
    const card = document.getElementById('login-card');
    card.classList.remove('login-card-compact');
    const remU = (state.remembered && state.remembered.usuario) || '';
    const remP = (state.remembered && state.remembered.clave) || '';
    const isActivated = Boolean(state.licencia && state.licencia.acceso_permitido && state.hasUsers);
    const bizSubtitle = isActivated
      ? 'Ingresa con tu usuario para abrir <strong>' + esc(state.config.nombre_empresa || 'tu negocio') + '</strong>.'
      : 'Ingresa con tu usuario para continuar.';
    card.innerHTML =
      '<h2>Iniciar sesión</h2>' +
      '<p class="subtitle">' + bizSubtitle + '</p>' +
      '<form class="login-form" id="login-form">' +
        '<div id="login-error" class="login-error hidden" role="alert"></div>' +
        '<div class="field-group">' +
          '<label class="field-label" for="lg-user">Usuario o correo</label>' +
          '<input id="lg-user" class="r-input" type="text" autocomplete="username" placeholder="Ej. admin o cliente@negocio.com" value="' + esc(remU) + '">' +
        '</div>' +
        '<div class="field-group">' +
          '<label class="field-label" for="lg-pass">Contraseña</label>' +
          '<div class="password-wrap">' +
            '<input id="lg-pass" class="r-input" type="password" autocomplete="current-password" placeholder="Tu clave" value="' + esc(remP) + '">' +
            '<button type="button" class="password-toggle" id="lg-toggle-pass" aria-label="Mostrar u ocultar contraseña">' + window.rIcon('eye', 'icon-sm') + '</button>' +
          '</div>' +
        '</div>' +
        '<label class="login-check"><input type="checkbox" id="lg-remember" ' + (remU ? 'checked' : '') + '><span>Recordar mis credenciales en este equipo</span></label>' +
        '<button type="submit" class="r-btn r-primary" id="lg-submit" style="min-height:48px;font-size:15px;">' +
          '<span>Entrar a Ronda</span>' + window.rIcon('arrowRight', 'icon-sm') +
        '</button>' +
      '</form>' +
      '<div class="login-links">' +
        '<h3 class="login-cta-title">¿Quieres activar tu negocio aquí?</h3>' +
        '<button type="button" class="link-btn login-wa-link" id="lg-wa-activate">' +
          window.rIcon('whatsapp', 'icon-sm') + '<span>Escríbenos por WhatsApp</span>' +
        '</button>' +
        (isActivated ? '<button type="button" class="link-btn" id="lg-forgot">¿Olvidaste tu contraseña?</button>' : '') +
        '<button type="button" class="link-btn" id="lg-go-activate">¿Ya tienes un código de activación?</button>' +
      '</div>';

    const passInp = document.getElementById('lg-pass');
    const toggleBtn = document.getElementById('lg-toggle-pass');
    toggleBtn.onclick = () => {
      const show = passInp.type === 'password';
      passInp.type = show ? 'text' : 'password';
      toggleBtn.innerHTML = window.rIcon(show ? 'eyeOff' : 'eye', 'icon-sm');
    };
    const waAct = document.getElementById('lg-wa-activate');
    if (waAct) {
      waAct.onclick = async () => {
        const res = await api('open_vendor_support', 'access', '');
        if (!res.ok) toast(res.error || 'WhatsApp no configurado', 'warning');
      };
    }
    const forgotBtn = document.getElementById('lg-forgot');
    if (forgotBtn) {
      forgotBtn.onclick = async () => {
        const u = document.getElementById('lg-user').value.trim();
        const res = await api('open_vendor_support', 'password', u);
        if (!res.ok) toast(res.error || 'Soporte no configurado', 'warning');
      };
    }
    document.getElementById('lg-go-activate').onclick = () => renderActivationCard(true);

    document.getElementById('login-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('login-error');
      const btn = document.getElementById('lg-submit');
      errBox.classList.add('hidden');
      btn.disabled = true;
      const u = document.getElementById('lg-user').value.trim();
      const p = document.getElementById('lg-pass').value;
      const rec = document.getElementById('lg-remember').checked;
      const res = await api('login', u, p, rec);
      btn.disabled = false;
      if (!res.ok) {
        errBox.textContent = res.error || 'No se pudo iniciar sesión.';
        errBox.classList.remove('hidden');
        return;
      }
      state.user = res.user;
      if (res.config) state.config = res.config;
      if (res.licencia) state.licencia = res.licencia;
      state.alertasStock = res.alertas_stock || 0;
      if (window.RondaApp && window.RondaApp.syncBrandLabels) window.RondaApp.syncBrandLabels();
      if (res.pulled && (res.pulled.productos || res.pulled.ventas)) {
        toast('Datos restaurados desde la nube (' + res.pulled.productos + ' prod., ' + res.pulled.ventas + ' ventas)', 'success');
      }
      await window.RondaApp.enterWorkspace();
    });

    setTimeout(() => {
      const target = document.getElementById(remU ? 'lg-pass' : 'lg-user');
      if (target) target.focus();
    }, 50);
  }

  function renderActivationCard(allowBack = false) {
    const card = document.getElementById('login-card');
    card.classList.add('login-card-compact');
    card.innerHTML =
      '<h2>Activar Ronda</h2>' +
      '<p class="subtitle">Ingresa tu código de licencia para configurar este equipo por primera vez o renovar.</p>' +
      '<form class="login-form" id="act-form">' +
        '<div id="act-error" class="login-error hidden" role="alert"></div>' +
        '<div class="field-group">' +
          '<label class="field-label" for="act-code">Código de activación</label>' +
          '<input id="act-code" class="r-input" placeholder="RND-ANU-20271229-XXXX-XXXXXXXX" required>' +
        '</div>' +
        '<div class="form-grid-2">' +
          '<div class="field-group">' +
            '<label class="field-label" for="act-local">Nombre del negocio</label>' +
            '<input id="act-local" class="r-input" placeholder="Ej. Estanco La 23" value="' + esc(state.config.nombre_empresa || '') + '">' +
          '</div>' +
          '<div class="field-group">' +
            '<label class="field-label" for="act-tipo">Tipo de negocio</label>' +
            '<select id="act-tipo" class="r-select">' +
              '<option>Estanco / Resto-bar</option>' +
              '<option>Licorera / Estanco</option>' +
              '<option>Bar / Discoteca</option>' +
              '<option>Restaurante / Comidas rápidas</option>' +
            '</select>' +
          '</div>' +
        '</div>' +
        '<div class="field-group">' +
          '<label class="field-label" for="act-wa">WhatsApp del dueño (para cierres de caja)</label>' +
          '<input id="act-wa" class="r-input" placeholder="Ej. 3001234567" value="' + esc(state.config.whatsapp_dueno || '') + '">' +
        '</div>' +
        (!state.hasUsers ? (
          '<div class="form-grid-2">' +
            '<div class="field-group"><label class="field-label" for="act-user">Usuario Admin</label><input id="act-user" class="r-input" value="admin"></div>' +
            '<div class="field-group"><label class="field-label" for="act-pass">Clave Admin</label><input id="act-pass" class="r-input" type="password" placeholder="Mín. 4 caracteres"></div>' +
          '</div>' +
          '<label class="login-check"><input type="checkbox" id="act-catalog" checked><span>Cargar catálogo de ejemplo (Estanco / Resto-bar Colombia)</span></label>'
        ) : '') +
        '<button type="submit" class="r-btn r-primary" id="act-submit" style="min-height:48px;">' +
          window.rIcon('key', 'icon-sm') + '<span>Activar y continuar</span>' +
        '</button>' +
      '</form>' +
      '<div class="login-links">' +
        '<button type="button" class="link-btn" id="act-request">Solicitar código de activación por WhatsApp</button>' +
        (allowBack ? '<button type="button" class="link-btn" id="act-back">Volver a iniciar sesión</button>' : '') +
      '</div>';

    document.getElementById('act-request').onclick = async () => {
      const res = await api('open_vendor_support', 'access', '');
      if (!res.ok) toast(res.error || 'WhatsApp no configurado', 'warning');
    };
    const backBtn = document.getElementById('act-back');
    if (backBtn) backBtn.onclick = () => renderCredentialsCard();

    document.getElementById('act-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('act-error');
      errBox.classList.add('hidden');
      const payload = {
        codigo: document.getElementById('act-code').value.trim(),
        nombre_local: document.getElementById('act-local').value.trim(),
        tipo_negocio: document.getElementById('act-tipo').value,
        whatsapp_dueno: document.getElementById('act-wa').value.trim(),
        admin_usuario: (document.getElementById('act-user') || {}).value || '',
        admin_clave: (document.getElementById('act-pass') || {}).value || '',
        cargar_catalogo: document.getElementById('act-catalog') ? document.getElementById('act-catalog').checked : false,
      };
      const btn = document.getElementById('act-submit');
      btn.disabled = true;
      const res = await api('activate_local', payload);
      btn.disabled = false;
      if (!res.ok) {
        errBox.textContent = res.mensaje || res.error || 'Código inválido.';
        errBox.classList.remove('hidden');
        return;
      }
      state.licencia = res.licencia || state.licencia;
      state.config = res.config || state.config;
      state.hasUsers = Boolean(res.has_users);
      toast(res.mensaje || 'Local activado correctamente', 'success');
      renderLoginView();
    });
  }

  async function openCreatorPanel() {
    const pin = await promptModal({
      title: 'Panel del Creador',
      label: 'Ingresa el PIN maestro',
      type: 'password',
      placeholder: 'PIN',
      confirmLabel: 'Desbloquear',
    });
    if (!pin) return;
    const res = await api('creator_verify_pin', pin);
    if (!res.ok) {
      toast(res.error || 'PIN incorrecto', 'error');
      return;
    }
    showCreatorModal(res.state);
  }

  function showCreatorModal(st) {
    const lic = st.licencia || {};
    const cfg = st.config || {};
    const negocios = st.negocios || [];
    const usersHtml = (st.users || []).map((u) =>
      '<tr><td>' + esc(u.usuario) + '</td><td>' + esc(u.nombre) + '</td><td>' + esc(u.rol) + '</td>' +
      '<td class="num"><div class="table-actions">' +
        '<button type="button" class="r-btn r-btn-sm cr-reset-pw" data-uid="' + u.id + '">Clave</button>' +
        '<button type="button" class="icon-btn danger cr-del-user" data-uid="' + u.id + '" title="Eliminar">' + window.rIcon('trash', 'icon-sm') + '</button>' +
      '</div></td></tr>'
    ).join('');
    const negociosHtml = negocios.map((n) => {
      const inCloud = Boolean(n.supabase_negocio_id);
      const badgeCloud = inCloud
        ? '<span class="badge badge-success" style="margin-left:4px;">En Supabase</span>'
        : '<span class="badge badge-warning" style="margin-left:4px;">Solo local</span>';
      return '<div class="negocio-row' + (n.activo ? ' is-active' : '') + '">' +
        '<div class="negocio-meta">' +
          '<strong>' + esc(n.nombre) + (n.activo ? ' <span class="badge badge-neutral" style="margin-left:4px;">En uso</span>' : '') + badgeCloud + '</strong>' +
          '<span><code>' + esc(n.local_id || n.id) + '</code> · ' + Number(n.num_productos || 0) + ' prod. · ' + Number(n.num_ventas || 0) + ' ventas · ' + Number(n.num_usuarios || 0) + ' usr.</span>' +
        '</div>' +
        '<div class="negocio-actions">' +
          (n.activo ? '' : '<button type="button" class="r-btn r-btn-sm cr-sw-neg" data-nid="' + esc(n.id) + '">Usar</button>') +
          '<button type="button" class="r-btn r-btn-sm cr-xlsx-neg" data-nid="' + esc(n.id) + '">' + window.rIcon('download', 'icon-sm') + '<span>Descargar Excel</span></button>' +
          '<button type="button" class="r-btn r-btn-sm ' + (inCloud ? '' : 'r-primary ') + 'cr-upload-neg" data-nid="' + esc(n.id) + '">' + (inCloud ? 'Sincronizar nube' : 'Subir a nube') + '</button>' +
          '<button type="button" class="r-btn r-btn-sm cr-exp-neg" data-nid="' + esc(n.id) + '">Exportar BD</button>' +
          ((n.principal || n.activo) ? '' : '<button type="button" class="icon-btn danger cr-del-neg" data-nid="' + esc(n.id) + '" data-nom="' + esc(n.nombre) + '" title="Eliminar">' + window.rIcon('trash', 'icon-sm') + '</button>') +
        '</div>' +
      '</div>';
    }).join('');

    openModal({
      title: 'Panel Maestro del Creador',
      size: 'wide',
      onClose: () => { api('creator_lock'); },
      bodyHtml:
        '<div class="diff-box"><span>ID Local: <code>' + esc(st.local_id) + '</code></span><span class="badge ' + (lic.acceso_permitido ? 'badge-success' : 'badge-warning') + '">' + esc(lic.estado || '') + ' · ' + esc(lic.plan || '') + '</span></div>' +
        '<div class="r-panel" style="padding:14px;">' +
          '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;">' +
            '<h4 style="margin:0;">Negocios guardados en este PC (' + negocios.length + ')</h4>' +
            '<button type="button" class="r-btn r-btn-sm" id="cr-toggle-new-neg">+ Nuevo local</button>' +
          '</div>' +
          '<div class="negocios-list">' + (negociosHtml || '<span style="color:var(--r-muted);font-size:13px;">Solo el negocio actual.</span>') + '</div>' +
          '<div id="cr-upload-panel" class="negocio-form hidden">' +
            '<div class="diff-box ok" id="cu-summary" style="margin:0;"></div>' +
            '<div class="form-grid-2">' +
              '<select id="cu-target-neg" class="r-select"><option value="">+ Crear negocio nuevo en Supabase</option></select>' +
              '<input id="cu-nom" class="r-input" placeholder="Nombre en Supabase">' +
            '</div>' +
            '<div class="form-grid-3">' +
              '<input id="cu-email" type="email" class="r-input" placeholder="Correo cliente (opcional)">' +
              '<input id="cu-pass" type="password" class="r-input" placeholder="Clave cliente (mín. 6)">' +
              '<select id="cu-rol" class="r-select"><option selected>Administrador</option><option>Cajero</option><option>Mesero</option></select>' +
            '</div>' +
            '<div class="form-grid-2">' +
              '<select id="cu-plan" class="r-select"><option>Prueba</option><option>Mensual</option><option>Trimestral</option><option selected>Anual</option><option>Vitalicia</option></select>' +
              '<input id="cu-wa" class="r-input" placeholder="WhatsApp dueño (opcional)">' +
            '</div>' +
            '<div id="cu-out" style="font-size:12px;"></div>' +
            '<div style="display:flex;justify-content:flex-end;gap:8px;">' +
              '<button type="button" class="r-btn r-btn-sm" id="cu-cancel">Cancelar</button>' +
              '<button type="button" class="r-btn r-btn-sm r-primary" id="cu-submit">Subir datos a Supabase</button>' +
            '</div>' +
          '</div>' +
          '<div id="cr-new-neg-form" class="negocio-form hidden">' +
            '<div class="diff-box bad" style="margin:0;"><span>Este formulario crea el negocio <strong>solo en este PC</strong>. Si lo quieres en otros PCs con Supabase, créalo en la sección de abajo o súbelo luego con <strong>Subir a nube</strong>.</span></div>' +
            '<div class="form-grid-2">' +
              '<input id="cn-nom" class="r-input" placeholder="Nombre del negocio (ej. Zona Alta)">' +
              '<select id="cn-tipo" class="r-select"><option selected>Estanco / Resto-bar</option><option>Licorera</option><option>Bar / Discoteca</option></select>' +
            '</div>' +
            '<div class="form-grid-3">' +
              '<input id="cn-usr" class="r-input" placeholder="Usuario admin (ej. admin-za)">' +
              '<input id="cn-pwd" class="r-input" type="password" placeholder="Contraseña (mín. 4)">' +
              '<input id="cn-wa" class="r-input" placeholder="WhatsApp dueño (opcional)">' +
            '</div>' +
            '<div class="form-grid-2">' +
              '<select id="cn-plan" class="r-select"><option>Prueba</option><option>Mensual</option><option>Trimestral</option><option selected>Anual</option><option>Vitalicia</option></select>' +
              '<input id="cn-vence" class="r-input" placeholder="Vence YYYY-MM-DD (opcional)">' +
            '</div>' +
            '<div style="display:flex;flex-wrap:wrap;gap:14px;font-size:13px;">' +
              '<label style="display:inline-flex;align-items:center;gap:6px;"><input type="checkbox" id="cn-tpl"> Cargar plantilla bar de ejemplo</label>' +
              '<label style="display:inline-flex;align-items:center;gap:6px;"><input type="checkbox" id="cn-switch" checked> Entrar a este negocio al crearlo</label>' +
            '</div>' +
            '<div style="display:flex;justify-content:flex-end;gap:8px;">' +
              '<button type="button" class="r-btn r-btn-sm" id="cn-cancel">Cancelar</button>' +
              '<button type="button" class="r-btn r-btn-sm r-primary" id="cn-create">Crear solo local</button>' +
            '</div>' +
          '</div>' +
          '<div class="negocio-note">Los negocios marcados <strong>Solo local</strong> guardan todo en este PC. Conéctate abajo a <strong>Nube Supabase</strong> y pulsa <strong>Subir a nube</strong> para publicar su inventario, ventas, clientes y turnos sin perder nada.</div>' +
        '</div>' +
        (() => {
          const sb = st.supabase_sync || {};
          const sbOk = Boolean(sb.autenticado);
          return '<div class="r-panel" style="padding:14px;display:flex;flex-direction:column;gap:10px;">' +
            '<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">' +
              '<h4 style="margin:0;">Nube Supabase (multi-dispositivo / RLS)</h4>' +
              '<span class="badge ' + (sbOk ? 'badge-success' : 'badge-warning') + '">' + esc(sbOk ? (sb.rol || 'Conectado') : 'Sin sesión') + '</span>' +
            '</div>' +
            '<div class="form-grid-2">' +
              '<input id="cr-sb-url" class="r-input" placeholder="https://msfiyykybzxpurdwvlwv.supabase.co" value="' + esc(cfg.supabase_url || '') + '">' +
              '<input id="cr-sb-key" class="r-input" type="password" placeholder="sb_publishable_..." value="' + esc(cfg.supabase_key || '') + '">' +
            '</div>' +
            '<div style="display:flex;gap:8px;justify-content:flex-end;">' +
              '<button type="button" class="r-btn r-btn-sm" id="cr-sb-test">Probar</button>' +
              '<button type="button" class="r-btn r-btn-sm" id="cr-sb-save">Guardar claves</button>' +
            '</div>' +
            (sbOk ? (
              '<div class="diff-box ok"><span>Sesión: <strong>' + esc(sb.email || '') + '</strong>' + (sb.negocio_id ? ' · Negocio <code>' + esc(String(sb.negocio_id).slice(0, 8)) + '</code>' : '') + '</span>' +
                '<div style="display:flex;gap:6px;flex-wrap:wrap;">' +
                  '<button type="button" class="r-btn r-btn-sm" id="cr-sb-load-neg">Ver negocios</button>' +
                  '<button type="button" class="r-btn r-btn-sm" id="cr-sb-load-usr">Ver usuarios</button>' +
                  '<button type="button" class="r-btn r-btn-sm" id="cr-sb-logout">Salir nube</button>' +
                '</div>' +
              '</div>' +
              '<div id="cr-sb-neg-list" style="display:flex;flex-direction:column;gap:6px;font-size:12px;"></div>' +
              '<div id="cr-sb-usr-list" style="display:flex;flex-direction:column;gap:6px;font-size:12px;"></div>' +
              '<div style="border-top:1px solid var(--r-line);padding-top:10px;display:flex;flex-direction:column;gap:8px;">' +
                '<strong style="font-size:12.5px;">Crear negocio y credenciales válidas al instante</strong>' +
                '<div class="form-grid-2">' +
                  '<select id="cr-sb-target-neg" class="r-select"><option value="">+ Nuevo negocio en Supabase</option></select>' +
                  '<input id="cr-sb-new-nom" class="r-input" placeholder="Nombre del negocio (ej. Zona Alta)">' +
                '</div>' +
                '<div class="form-grid-3">' +
                  '<input id="cr-sb-u-email" type="email" class="r-input" placeholder="Correo cliente (login)">' +
                  '<input id="cr-sb-u-pass" type="password" class="r-input" placeholder="Clave (mín. 6)">' +
                  '<select id="cr-sb-u-rol" class="r-select"><option selected>Administrador</option><option>Cajero</option><option>Mesero</option><option>Creador</option></select>' +
                '</div>' +
                '<div class="form-grid-3">' +
                  '<input id="cr-sb-u-nombre" class="r-input" placeholder="Nombre visible (opcional)">' +
                  '<select id="cr-sb-new-plan" class="r-select"><option>Prueba</option><option>Mensual</option><option>Trimestral</option><option selected>Anual</option><option>Vitalicia</option></select>' +
                  '<button type="button" class="r-btn r-btn-sm r-primary" id="cr-sb-provision">Crear negocio + acceso</button>' +
                '</div>' +
                '<div id="cr-sb-prov-out" style="font-size:12px;"></div>' +
              '</div>' +
              '<div class="negocio-note">La nube Supabase está activa. Si ya creaste el negocio e inventario en este PC, usa <strong>Subir a nube</strong> arriba para subir todo sin volver a digitarlo.</div>'
            ) : (
              '<div class="form-grid-3">' +
                '<input id="cr-sb-email" type="email" class="r-input" placeholder="Correo Creador Auth" value="' + esc(sb.email || '') + '">' +
                '<input id="cr-sb-pass" type="password" class="r-input" placeholder="Contraseña Auth">' +
                '<button type="button" class="r-btn r-btn-sm r-primary" id="cr-sb-login">Conectar nube</button>' +
              '</div>'
            )) +
          '</div>';
        })() +
        '<div class="r-panel" style="padding:14px;">' +
          '<h4 style="margin:0 0 10px;">Generar código de activación</h4>' +
          '<div class="form-grid-3">' +
            '<select id="cr-plan" class="r-select"><option>Mensual</option><option>Trimestral</option><option selected>Anual</option><option>Vitalicia</option></select>' +
            '<input id="cr-vence" class="r-input" placeholder="YYYY-MM-DD (opcional)">' +
            '<button type="button" class="r-btn r-primary" id="cr-gen-btn">Generar código</button>' +
          '</div>' +
          '<div id="cr-code-out" style="margin-top:8px;font-family:var(--r-mono);font-size:13px;"></div>' +
        '</div>' +
        '<div class="r-panel" style="padding:14px;">' +
          '<h4 style="margin:0 0 10px;">Licencia manual y soporte</h4>' +
          '<div class="form-grid-3">' +
            '<select id="cr-lic-estado" class="r-select"><option ' + (lic.estado === 'Activa' ? 'selected' : '') + '>Activa</option><option ' + (lic.estado === 'Prueba' ? 'selected' : '') + '>Prueba</option><option ' + (lic.estado === 'Vencida' ? 'selected' : '') + '>Vencida</option><option ' + (lic.estado === 'Suspendida' ? 'selected' : '') + '>Suspendida</option></select>' +
            '<input id="cr-wa-vendor" class="r-input" placeholder="WhatsApp soporte" value="' + esc(st.vendor_whatsapp || '') + '">' +
            '<button type="button" class="r-btn" id="cr-save-lic">Guardar licencia y WA</button>' +
          '</div>' +
        '</div>' +
        '<div class="r-panel" style="padding:14px;">' +
          '<h4 style="margin:0 0 10px;">Datos del local activo</h4>' +
          '<div class="form-grid-2">' +
            '<input id="cr-nom" class="r-input" placeholder="Nombre local" value="' + esc(cfg.nombre_empresa || '') + '">' +
            '<input id="cr-wa-dueno" class="r-input" placeholder="WhatsApp dueño" value="' + esc(cfg.whatsapp_dueno || '') + '">' +
          '</div>' +
          '<button type="button" class="r-btn r-btn-sm" id="cr-save-local" style="margin-top:8px;">Guardar local</button>' +
        '</div>' +
        '<div class="r-panel" style="padding:14px;">' +
          '<h4 style="margin:0 0 10px;">Usuarios de ' + esc(cfg.nombre_empresa || 'este local') + '</h4>' +
          '<table class="r-table"><thead><tr><th>Usuario</th><th>Nombre</th><th>Rol</th><th class="num">Acciones</th></tr></thead><tbody>' + usersHtml + '</tbody></table>' +
          '<div class="form-grid-3" style="margin-top:10px;">' +
            '<input id="cr-new-u" class="r-input" placeholder="Usuario">' +
            '<input id="cr-new-p" class="r-input" type="password" placeholder="Clave">' +
            '<div style="display:flex;gap:6px;"><select id="cr-new-r" class="r-select"><option>Administrador</option><option>Cajero</option><option>Mesero</option></select><button type="button" class="r-btn r-btn-sm" id="cr-add-u">Crear</button></div>' +
          '</div>' +
        '</div>' +
        '<div style="display:flex;flex-wrap:wrap;gap:8px;justify-content:space-between;">' +
          '<div style="display:flex;gap:8px;">' +
            '<button type="button" class="r-btn r-btn-sm" id="cr-folder">Abrir carpeta BD</button>' +
            '<button type="button" class="r-btn r-btn-sm" id="cr-backup">Respaldar BD</button>' +
            '<button type="button" class="r-btn r-btn-sm" id="cr-pin">Cambiar PIN</button>' +
          '</div>' +
          '<button type="button" class="r-btn r-btn-sm r-btn-danger" id="cr-reset-db">Reiniciar BD actual</button>' +
        '</div>',
      onMount: (root) => {
        const negForm = document.getElementById('cr-new-neg-form');
        const uploadPanel = document.getElementById('cr-upload-panel');
        let activeUploadNeg = null;
        document.getElementById('cr-toggle-new-neg').onclick = () => {
          if (uploadPanel) uploadPanel.classList.add('hidden');
          negForm.classList.toggle('hidden');
        };
        document.getElementById('cn-cancel').onclick = () => negForm.classList.add('hidden');
        const syncUploadMode = () => {
          const selEl = document.getElementById('cu-target-neg');
          const nomEl = document.getElementById('cu-nom');
          const btnEl = document.getElementById('cu-submit');
          if (!selEl || !nomEl || !btnEl) return;
          const existing = Boolean(selEl.value);
          nomEl.disabled = existing;
          btnEl.textContent = existing ? 'Actualizar datos en Supabase' : 'Subir datos a Supabase';
        };
        const cuTargetSel = document.getElementById('cu-target-neg');
        if (cuTargetSel) cuTargetSel.onchange = syncUploadMode;
        const cuCancel = document.getElementById('cu-cancel');
        if (cuCancel) cuCancel.onclick = () => {
          if (uploadPanel) uploadPanel.classList.add('hidden');
          activeUploadNeg = null;
        };
        const cuSubmit = document.getElementById('cu-submit');
        if (cuSubmit) cuSubmit.onclick = async () => {
          if (!activeUploadNeg) return;
          const emailVal = document.getElementById('cu-email').value.trim();
          const passVal = document.getElementById('cu-pass').value;
          const outEl = document.getElementById('cu-out');
          cuSubmit.disabled = true;
          const r = await api('creator_supabase_upload_local', {
            local_id: activeUploadNeg.id,
            target_negocio_id: document.getElementById('cu-target-neg').value,
            negocio_nombre: document.getElementById('cu-nom').value.trim() || activeUploadNeg.nombre,
            tipo_negocio: activeUploadNeg.tipo_negocio || 'Estanco / Resto-bar',
            email: emailVal,
            password: passVal,
            rol: document.getElementById('cu-rol').value,
            lic_plan: document.getElementById('cu-plan').value,
            whatsapp_dueno: document.getElementById('cu-wa').value.trim(),
          });
          cuSubmit.disabled = false;
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (!r.ok) {
            if (outEl) outEl.innerHTML = '<div class="diff-box bad"><span>' + esc(r.error || 'Error al subir datos') + '</span></div>';
            if (r.state && r.negocio) {
              activeUploadNeg = { ...activeUploadNeg, supabase_negocio_id: r.negocio.id || activeUploadNeg.supabase_negocio_id };
            }
            return;
          }
          if (r.user && r.user.email) {
            const shareText = 'Acceso Ronda\nNegocio: ' + ((r.negocio && r.negocio.nombre) || activeUploadNeg.nombre) + '\nCorreo: ' + r.user.email + '\nClave: ' + passVal;
            if (navigator.clipboard) navigator.clipboard.writeText(shareText).catch(() => {});
            toast('Credenciales listas y copiadas para WhatsApp', 'success');
          }
          if (r.state) showCreatorModal(r.state);
        };
        document.getElementById('cn-create').onclick = async () => {
          const btn = document.getElementById('cn-create');
          btn.disabled = true;
          const r = await api('creator_create_negocio', {
            nombre: document.getElementById('cn-nom').value.trim(),
            tipo_negocio: document.getElementById('cn-tipo').value,
            admin_usuario: document.getElementById('cn-usr').value.trim(),
            admin_clave: document.getElementById('cn-pwd').value,
            whatsapp_dueno: document.getElementById('cn-wa').value.trim(),
            plan: document.getElementById('cn-plan').value,
            fecha_vence: document.getElementById('cn-vence').value.trim(),
            plantilla_bar: document.getElementById('cn-tpl').checked,
            activar_ahora: document.getElementById('cn-switch').checked,
          });
          btn.disabled = false;
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok && r.state) {
            if (r.bootstrap) {
              state.config = r.bootstrap.config || state.config;
              state.licencia = r.bootstrap.licencia || state.licencia;
              state.hasUsers = Boolean(r.bootstrap.has_users);
              state.remembered = r.bootstrap.remembered || { usuario: '', clave: '' };
              window.RondaApp.syncBrandLabels();
              renderLoginView();
            }
            showCreatorModal(r.state);
          }
        };
        root.querySelectorAll('.cr-sw-neg').forEach((b) => {
          b.onclick = async () => {
            const r = await api('creator_switch_negocio', b.dataset.nid);
            toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
            if (r.ok && r.state) {
              if (r.bootstrap) {
                state.user = null;
                state.config = r.bootstrap.config || state.config;
                state.licencia = r.bootstrap.licencia || state.licencia;
                state.hasUsers = Boolean(r.bootstrap.has_users);
                state.remembered = r.bootstrap.remembered || { usuario: '', clave: '' };
                window.RondaApp.syncBrandLabels();
                renderLoginView();
              }
              showCreatorModal(r.state);
            }
          };
        });
        root.querySelectorAll('.cr-upload-neg').forEach((b) => {
          b.onclick = async () => {
            const sb = st.supabase_sync || {};
            if (!sb.autenticado) {
              toast("Primero inicia sesión en 'Nube Supabase' abajo y vuelve a pulsar 'Subir a nube'.", 'warning', 4500);
              const emInp = document.getElementById('cr-sb-email');
              if (emInp) { emInp.scrollIntoView({ behavior: 'smooth', block: 'center' }); emInp.focus(); }
              return;
            }
            const target = negocios.find((x) => x.id === b.dataset.nid);
            if (!target || !uploadPanel) return;
            activeUploadNeg = target;
            if (negForm) negForm.classList.add('hidden');
            uploadPanel.classList.remove('hidden');
            document.getElementById('cu-summary').innerHTML =
              '<span>Subir <strong>' + esc(target.nombre) + '</strong>: ' +
              Number(target.num_productos || 0) + ' prod. · ' +
              Number(target.num_ventas || 0) + ' ventas · ' +
              Number(target.num_clientes || 0) + ' clientes · ' +
              Number(target.num_turnos || 0) + ' turnos.</span>';
            document.getElementById('cu-nom').value = target.nombre || '';
            document.getElementById('cu-wa').value = target.whatsapp_dueno || '';
            document.getElementById('cu-email').value = '';
            document.getElementById('cu-pass').value = '';
            document.getElementById('cu-out').innerHTML = '';
            const planSel = document.getElementById('cu-plan');
            if (planSel && target.lic_plan) {
              const hasPlan = Array.from(planSel.options).some((o) => o.value === target.lic_plan);
              if (hasPlan) planSel.value = target.lic_plan;
            }
            const selEl = document.getElementById('cu-target-neg');
            selEl.innerHTML = '<option value="">+ Crear negocio nuevo en Supabase</option>';
            const rList = await api('creator_supabase_list_negocios');
            if (rList.ok && Array.isArray(rList.negocios)) {
              selEl.innerHTML = '<option value="">+ Crear negocio nuevo en Supabase</option>' +
                rList.negocios.map((cn) => '<option value="' + esc(cn.id) + '">Subir a existente: ' + esc(cn.nombre) + ' (' + esc(cn.slug || '') + ')</option>').join('');
              const match = rList.negocios.find((cn) => cn.id === target.supabase_negocio_id) ||
                rList.negocios.find((cn) => (cn.nombre || '').toLowerCase() === (target.nombre || '').toLowerCase());
              if (match) selEl.value = match.id;
            }
            syncUploadMode();
            uploadPanel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
          };
        });
        root.querySelectorAll('.cr-xlsx-neg').forEach((b) => {
          b.onclick = async () => {
            const r = await api('creator_export_negocio_excel', b.dataset.nid);
            if (!r.cancelled) toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          };
        });
        root.querySelectorAll('.cr-exp-neg').forEach((b) => {
          b.onclick = async () => {
            const r = await api('creator_export_negocio_db', b.dataset.nid);
            if (!r.cancelled) toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          };
        });
        root.querySelectorAll('.cr-del-neg').forEach((b) => {
          b.onclick = async () => {
            const ok = await confirmModal({
              title: 'Eliminar negocio',
              message: 'Se eliminará "' + (b.dataset.nom || '') + '" y todos sus datos locales en este PC. Esta acción no se puede deshacer.',
              confirmLabel: 'Eliminar',
              danger: true,
            });
            if (!ok) return;
            const r = await api('creator_delete_negocio', b.dataset.nid);
            toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
            if (r.ok && r.state) showCreatorModal(r.state);
          };
        });
        const renderCloudNegocios = (rows) => {
          const listEl = document.getElementById('cr-sb-neg-list');
          const selEl = document.getElementById('cr-sb-target-neg');
          if (selEl) {
            const cur = selEl.value;
            selEl.innerHTML = '<option value="">+ Nuevo negocio en Supabase</option>' +
              (rows || []).map((n) => '<option value="' + esc(n.id) + '">Agregar usuario a: ' + esc(n.nombre) + '</option>').join('');
            if (cur && (rows || []).some((n) => n.id === cur)) selEl.value = cur;
          }
          if (!listEl) return;
          if (!rows || !rows.length) {
            listEl.innerHTML = '<span style="color:var(--r-muted);">Aún no hay negocios en Supabase.</span>';
            return;
          }
          listEl.innerHTML = rows.map((n) =>
            '<div class="negocio-row"><div class="negocio-meta"><strong>' + esc(n.nombre) + '</strong><span><code>' + esc(String(n.id || '').slice(0, 8)) + '</code> · ' + esc(n.slug || '') + ' · ' + esc(n.lic_estado || '') + ' ' + esc(n.lic_plan || '') + '</span></div></div>'
          ).join('');
        };
        const renderCloudUsuarios = (rows) => {
          const listEl = document.getElementById('cr-sb-usr-list');
          if (!listEl) return;
          if (!rows || !rows.length) {
            listEl.innerHTML = '<span style="color:var(--r-muted);">Aún no hay usuarios nube registrados.</span>';
            return;
          }
          listEl.innerHTML = rows.map((u) =>
            '<div class="negocio-row"><div class="negocio-meta"><strong>' + esc(u.email || u.usuario) + ' · ' + esc(u.rol || '') + '</strong><span>' + esc(u.negocio_nombre || u.negocio_slug || '') + ' (' + esc(u.usuario || '') + ')</span></div></div>'
          ).join('');
        };
        const syncProvisionMode = () => {
          const selEl = document.getElementById('cr-sb-target-neg');
          const nomEl = document.getElementById('cr-sb-new-nom');
          const btnEl = document.getElementById('cr-sb-provision');
          if (!selEl || !nomEl || !btnEl) return;
          const existing = Boolean(selEl.value);
          nomEl.disabled = existing;
          nomEl.placeholder = existing ? '(Negocio existente seleccionado)' : 'Nombre del negocio (ej. Zona Alta)';
          btnEl.textContent = existing ? 'Crear acceso' : 'Crear negocio + acceso';
        };
        const crSbTargetNeg = document.getElementById('cr-sb-target-neg');
        if (crSbTargetNeg) crSbTargetNeg.onchange = syncProvisionMode;
        const crSbTest = document.getElementById('cr-sb-test');
        if (crSbTest) crSbTest.onclick = async () => {
          const r = await api('creator_test_supabase', document.getElementById('cr-sb-url').value.trim(), document.getElementById('cr-sb-key').value.trim());
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        };
        const crSbSave = document.getElementById('cr-sb-save');
        if (crSbSave) crSbSave.onclick = async () => {
          const r = await api('creator_save_supabase', document.getElementById('cr-sb-url').value.trim(), document.getElementById('cr-sb-key').value.trim());
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        };
        const crSbLogin = document.getElementById('cr-sb-login');
        if (crSbLogin) crSbLogin.onclick = async () => {
          crSbLogin.disabled = true;
          const r = await api(
            'creator_supabase_sign_in',
            document.getElementById('cr-sb-url').value.trim(),
            document.getElementById('cr-sb-key').value.trim(),
            document.getElementById('cr-sb-email').value.trim(),
            document.getElementById('cr-sb-pass').value,
          );
          crSbLogin.disabled = false;
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok && r.state) showCreatorModal(r.state);
        };
        const crSbLogout = document.getElementById('cr-sb-logout');
        if (crSbLogout) crSbLogout.onclick = async () => {
          const r = await api('creator_supabase_sign_out');
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok && r.state) showCreatorModal(r.state);
        };
        const crSbLoadNeg = document.getElementById('cr-sb-load-neg');
        if (crSbLoadNeg) crSbLoadNeg.onclick = async () => {
          const r = await api('creator_supabase_list_negocios');
          if (!r.ok) { toast(r.error || 'Error', 'error'); return; }
          renderCloudNegocios(r.negocios);
        };
        const crSbLoadUsr = document.getElementById('cr-sb-load-usr');
        if (crSbLoadUsr) crSbLoadUsr.onclick = async () => {
          const r = await api('creator_supabase_list_usuarios', (document.getElementById('cr-sb-target-neg') || {}).value || '');
          if (!r.ok) { toast(r.error || 'Error', 'error'); return; }
          renderCloudUsuarios(r.usuarios);
        };
        const crSbProvision = document.getElementById('cr-sb-provision');
        if (crSbProvision) crSbProvision.onclick = async () => {
          const negId = document.getElementById('cr-sb-target-neg').value;
          const negNom = document.getElementById('cr-sb-new-nom').value.trim();
          const emailVal = document.getElementById('cr-sb-u-email').value.trim();
          const passVal = document.getElementById('cr-sb-u-pass').value;
          const rolVal = document.getElementById('cr-sb-u-rol').value;
          const nombreVal = document.getElementById('cr-sb-u-nombre').value.trim();
          const planVal = document.getElementById('cr-sb-new-plan').value;
          const outEl = document.getElementById('cr-sb-prov-out');

          crSbProvision.disabled = true;
          let r;
          if (!negId && !emailVal && !passVal) {
            r = await api('creator_supabase_create_negocio', { nombre: negNom, lic_plan: planVal });
          } else {
            r = await api('creator_supabase_provision', {
              negocio_id: negId,
              negocio_nombre: negNom,
              email: emailVal,
              password: passVal,
              rol: rolVal,
              nombre: nombreVal,
              lic_plan: planVal,
            });
          }
          crSbProvision.disabled = false;
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (!r.ok) {
            if (outEl) outEl.innerHTML = '<div class="diff-box bad"><span>' + esc(r.error || 'Error') + '</span></div>';
            return;
          }
          if (r.negocios && r.negocios.length) renderCloudNegocios(r.negocios);
          if (r.usuarios && r.usuarios.length) renderCloudUsuarios(r.usuarios);
          document.getElementById('cr-sb-new-nom').value = '';
          document.getElementById('cr-sb-u-email').value = '';
          document.getElementById('cr-sb-u-pass').value = '';
          document.getElementById('cr-sb-u-nombre').value = '';
          if (outEl && r.user && r.user.email) {
            const shareText = 'Acceso Ronda\nNegocio: ' + ((r.negocio && r.negocio.nombre) || negNom) + '\nCorreo: ' + r.user.email + '\nClave: ' + passVal;
            outEl.innerHTML = '<div class="diff-box ok"><span>Listo al instante: <strong>' + esc(r.user.email) + '</strong> (' + esc(rolVal) + ')</span><button type="button" class="r-btn r-btn-sm" id="cr-sb-copy-cred">Copiar acceso</button></div>';
            const cp = document.getElementById('cr-sb-copy-cred');
            if (cp) cp.onclick = () => {
              if (navigator.clipboard) navigator.clipboard.writeText(shareText).catch(() => {});
              toast('Credenciales copiadas para WhatsApp', 'success');
            };
          } else if (outEl) {
            outEl.innerHTML = '<div class="diff-box ok"><span>' + esc(r.mensaje || 'Creado.') + '</span></div>';
          }
          syncProvisionMode();
        };
        document.getElementById('cr-gen-btn').onclick = async () => {
          const r = await api('creator_generate_code', document.getElementById('cr-plan').value, document.getElementById('cr-vence').value.trim(), cfg.nombre_empresa || '');
          if (r.ok) {
            document.getElementById('cr-code-out').innerHTML = 'Código: <strong>' + esc(r.codigo) + '</strong> ' + (r.fecha_vence ? '(vence ' + esc(r.fecha_vence) + ') ' : '') + '<button type="button" class="r-btn r-btn-sm" id="cr-copy-code">Copiar</button>';
            const cp = document.getElementById('cr-copy-code');
            if (cp) cp.onclick = () => {
              if (navigator.clipboard) navigator.clipboard.writeText(r.codigo).catch(() => {});
              toast('Código copiado', 'success');
            };
            toast('Código generado', 'success');
          } else toast(r.error || 'Error', 'error');
        };
        document.getElementById('cr-save-lic').onclick = async () => {
          await api('creator_save_license', document.getElementById('cr-lic-estado').value, document.getElementById('cr-plan').value, document.getElementById('cr-vence').value.trim());
          await api('creator_save_whatsapp', document.getElementById('cr-wa-vendor').value.trim());
          const b = await api('bootstrap');
          if (b.ok) state.licencia = b.licencia;
          toast('Licencia y soporte actualizados', 'success');
          renderLoginView();
        };
        document.getElementById('cr-save-local').onclick = async () => {
          const r = await api('creator_save_local_config', { nombre_empresa: document.getElementById('cr-nom').value.trim(), whatsapp_dueno: document.getElementById('cr-wa-dueno').value.trim() });
          if (r.ok) { state.config = r.config; toast('Local actualizado', 'success'); renderLoginView(); if (r.state) showCreatorModal(r.state); }
        };
        document.getElementById('cr-add-u').onclick = async () => {
          const u = document.getElementById('cr-new-u').value.trim();
          const p = document.getElementById('cr-new-p').value;
          const rol = document.getElementById('cr-new-r').value;
          const r = await api('creator_create_user', u, p, rol, u);
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok && r.state) showCreatorModal(r.state);
        };
        root.querySelectorAll('.cr-reset-pw').forEach((b) => {
          b.onclick = async () => {
            const np = await promptModal({ title: 'Cambiar contraseña', label: 'Nueva clave (mín. 4 caracteres)', type: 'password' });
            if (!np) return;
            const r = await api('creator_reset_password', b.dataset.uid, np);
            toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          };
        });
        root.querySelectorAll('.cr-del-user').forEach((b) => {
          b.onclick = async () => {
            const ok = await confirmModal({ title: 'Eliminar usuario', message: '¿Seguro deseas eliminar este usuario?', danger: true });
            if (!ok) return;
            const r = await api('creator_delete_user', b.dataset.uid);
            toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
            if (r.ok && r.state) showCreatorModal(r.state);
          };
        });
        document.getElementById('cr-folder').onclick = () => api('creator_open_db_folder');
        document.getElementById('cr-backup').onclick = async () => {
          const r = await api('creator_backup_db');
          if (!r.cancelled) toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        };
        document.getElementById('cr-pin').onclick = async () => {
          const np = await promptModal({ title: 'Cambiar PIN maestro', label: 'Nuevo PIN (mín. 4 caracteres)', type: 'password' });
          if (!np) return;
          const r = await api('creator_change_pin', np);
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        };
        document.getElementById('cr-reset-db').onclick = async () => {
          const ok = await confirmModal({ title: 'Reiniciar base de datos actual', message: 'Se borrarán TODOS los productos, ventas y usuarios de "' + (cfg.nombre_empresa || 'este local') + '". Esta acción no se puede deshacer.', confirmLabel: 'Reiniciar todo', danger: true });
          if (!ok) return;
          const r = await api('creator_reset_db');
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          closeModal();
          const b = await api('bootstrap');
          if (b.ok) { state.hasUsers = b.has_users; state.licencia = b.licencia; }
          renderLoginView();
        };
      },
    });
  }

  // =========================================================================
  // VENTA RÁPIDA (POS) — Diseño GPU exacto según referencia.png
  // =========================================================================
  async function loadPosData() {
    const res = await api('get_pos_catalog');
    if (!res.ok) return;
    state.catalog = res.productos || [];
    state.bodega = res.bodega;
    state.popularesIds = res.populares_ids || [];
    state.categories = res.categorias || [];
    state.mesas = res.mesas || [];
    state.alertasStock = res.alertas_stock || 0;
    window.RondaApp.updateBadges();
    renderPosView();
    const title = document.querySelector('#pos-layout .pos-header h1');
    if (title) title.textContent = 'Venta rápida' + (state.bodega ? ' · ' + state.bodega : '');
  }

  function filteredCatalog() {
    const q = (state.posQuery || '').trim().toLowerCase();
    let list = state.catalog;
    if (q) {
      list = list.filter((p) =>
        p.nombre.toLowerCase().includes(q) ||
        (p.codigo || '').toLowerCase().includes(q) ||
        (p.categoria || '').toLowerCase().includes(q)
      );
      return list;
    }
    if (state.posCategory === '__POPULARES__') {
      const idxMap = new Map();
      state.popularesIds.forEach((id, i) => idxMap.set(id, i));
      return [...list].sort((a, b) => (idxMap.has(a.id) ? idxMap.get(a.id) : 9999) - (idxMap.has(b.id) ? idxMap.get(b.id) : 9999));
    }
    if (state.posCategory === '__TODAS__') return list;
    return list.filter((p) => p.categoria === state.posCategory);
  }

  function renderPosView() {
    const host = document.getElementById('view-pos');
    if (!host) return;
    if (!document.getElementById('pos-layout')) {
      host.innerHTML =
        '<div id="pos-layout" class="pos-layout">' +
          '<div class="pos-catalog">' +
            '<div class="pos-header">' +
              '<h1 class="view-title">Venta rápida</h1>' +
              '<div class="pos-header-right">' +
                '<div class="view-toggle" role="group" aria-label="Vista del catálogo">' +
                  '<button type="button" id="pos-vt-grid" title="Vista cuadrícula">' + window.rIcon('grid', 'icon-sm') + '</button>' +
                  '<button type="button" id="pos-vt-table" title="Vista tabla">' + window.rIcon('list', 'icon-sm') + '</button>' +
                '</div>' +
                '<span id="pos-conn-pill" class="conn-status"><span class="dot dot-success"></span><span>En línea</span></span>' +
              '</div>' +
            '</div>' +
            '<div class="search-bar">' +
              window.rIcon('search', 'icon-sm') +
              '<input id="pos-search" type="search" placeholder="Buscar producto o escanear código" autocomplete="off" aria-label="Buscar producto o escanear código">' +
              '<span title="Lector de código de barras activo">' + window.rIcon('barcode', 'icon-sm') + '</span>' +
            '</div>' +
            '<div class="cat-row" id="pos-cat-row" role="tablist" aria-label="Categorías"></div>' +
            '<div class="catalog-scroll" id="pos-catalog-scroll"></div>' +
          '</div>' +
          '<div class="mobile-cart-bar" id="mobile-cart-bar">' +
            '<div><div style="font-size:12px;color:var(--r-muted);" id="mob-cart-units">0 productos</div><strong style="font-size:20px;" id="mob-cart-total">$0</strong></div>' +
            '<button type="button" class="r-btn r-primary" id="mob-cart-open">Ver pedido</button>' +
          '</div>' +
          '<aside class="cart-panel" id="cart-panel" aria-label="Pedido actual">' +
            '<div class="cart-head">' +
              '<h2>Pedido actual</h2>' +
              '<div style="display:flex;align-items:center;gap:4px;">' +
                '<button type="button" class="icon-btn" id="cart-close-mob" style="display:none;" aria-label="Cerrar pedido">' + window.rIcon('x', 'icon-sm') + '</button>' +
                '<button type="button" class="icon-btn" id="cart-more-btn" aria-label="Más opciones del pedido">' + window.rIcon('more', 'icon-sm') + '</button>' +
              '</div>' +
              '<div id="cart-more-menu" class="dropdown-menu hidden"></div>' +
            '</div>' +
            '<div class="cart-mode-row">' +
              '<button type="button" class="mode-btn active" id="mode-mostrador">' + window.rIcon('store', 'icon-sm') + '<span>Mostrador</span></button>' +
              '<button type="button" class="mode-btn" id="mode-send-mesa">' + window.rIcon('table', 'icon-sm') + '<span>Enviar a mesa</span></button>' +
            '</div>' +
            '<div class="cart-items" id="cart-items-container"></div>' +
            '<div class="cart-options" id="cart-options"></div>' +
            '<div class="cart-footer" id="cart-footer"></div>' +
          '</aside>' +
        '</div>';

      const searchInp = document.getElementById('pos-search');
      searchInp.addEventListener('input', () => {
        state.posQuery = searchInp.value;
        renderPosProducts();
      });
      searchInp.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          handleBarcodeEnter(searchInp.value.trim());
        }
      });

      document.getElementById('pos-vt-grid').onclick = () => { state.posViewMode = 'grid'; renderPosToggle(); renderPosProducts(); };
      document.getElementById('pos-vt-table').onclick = () => { state.posViewMode = 'table'; renderPosToggle(); renderPosProducts(); };
      document.getElementById('mode-mostrador').onclick = () => { toast('Modo mostrador activo', 'info', 1600); };
      document.getElementById('mode-send-mesa').onclick = () => openSendToMesaModal();
      document.getElementById('cart-more-btn').onclick = (e) => {
        e.stopPropagation();
        toggleCartMoreMenu();
      };
      document.getElementById('mob-cart-open').onclick = () => {
        state.cartDrawerOpen = true;
        document.getElementById('pos-layout').classList.add('cart-open');
        const cb = document.getElementById('cart-close-mob');
        if (cb) cb.style.display = 'inline-flex';
      };
      document.getElementById('cart-close-mob').onclick = () => {
        state.cartDrawerOpen = false;
        document.getElementById('pos-layout').classList.remove('cart-open');
      };
    }

    renderPosConn();
    renderPosToggle();
    renderPosCategories();
    renderPosProducts();
    renderCart();
  }

  function renderPosConn() {
    const el = document.getElementById('pos-conn-pill');
    if (!el) return;
    if (state.online) {
      el.className = 'conn-status';
      el.innerHTML = '<span class="dot dot-success"></span><span>En línea</span>';
    } else {
      el.className = 'conn-status offline';
      el.innerHTML = '<span class="dot dot-warning"></span><span>Modo local</span>';
    }
  }

  function renderPosToggle() {
    const g = document.getElementById('pos-vt-grid');
    const t = document.getElementById('pos-vt-table');
    if (g) g.classList.toggle('active', state.posViewMode === 'grid');
    if (t) t.classList.toggle('active', state.posViewMode === 'table');
  }

  function renderPosCategories() {
    const row = document.getElementById('pos-cat-row');
    if (!row) return;
    const catNames = [...new Set(state.categories.map((c) => c.nombre).concat(state.catalog.map((p) => p.categoria)))].filter(Boolean);
    const visible = catNames.slice(0, 3);
    const overflow = catNames.slice(3);

    let scrollHtml =
      '<button type="button" role="tab" class="cat-pill ' + (state.posCategory === '__POPULARES__' ? 'active' : '') + '" data-cat="__POPULARES__" aria-selected="' + (state.posCategory === '__POPULARES__') + '">' +
        '<span class="star-gold">' + window.rIcon('star', 'icon-sm') + '</span><span>Populares</span>' +
      '</button>' +
      '<button type="button" role="tab" class="cat-pill ' + (state.posCategory === '__TODAS__' ? 'active' : '') + '" data-cat="__TODAS__" aria-selected="' + (state.posCategory === '__TODAS__') + '">Todas</button>';

    visible.forEach((cn) => {
      const act = state.posCategory === cn;
      scrollHtml += '<button type="button" role="tab" class="cat-pill ' + (act ? 'active' : '') + '" data-cat="' + esc(cn) + '" aria-selected="' + act + '">' + esc(cn) + '</button>';
    });

    let html = '<div class="cat-scroll">' + scrollHtml + '</div>';

    if (overflow.length > 0) {
      const inOverflow = overflow.includes(state.posCategory);
      html +=
        '<div class="cat-more-wrap">' +
          '<button type="button" class="cat-pill ' + (inOverflow ? 'active' : '') + '" id="cat-more-btn">' +
            '<span>' + esc(inOverflow ? state.posCategory : 'Más') + '</span>' + window.rIcon('chevronDown', 'icon-sm') +
          '</button>' +
        '</div>';
    }
    row.innerHTML = html;

    row.querySelectorAll('[data-cat]').forEach((btn) => {
      btn.onclick = () => {
        state.posCategory = btn.dataset.cat;
        state.posQuery = '';
        const inp = document.getElementById('pos-search');
        if (inp) inp.value = '';
        renderPosCategories();
        renderPosProducts();
      };
    });

    const moreBtn = document.getElementById('cat-more-btn');
    if (moreBtn) {
      moreBtn.onclick = (e) => {
        e.stopPropagation();
        openModal({
          title: 'Más categorías',
          size: 'narrow',
          bodyHtml: '<div style="display:grid;gap:8px;">' +
            overflow.map((cn) => '<button type="button" class="r-btn ' + (state.posCategory === cn ? 'r-primary' : '') + ' ov-cat-btn" data-cat="' + esc(cn) + '">' + esc(cn) + '</button>').join('') +
            '</div>',
          onMount: (root) => {
            root.querySelectorAll('.ov-cat-btn').forEach((b) => {
              b.onclick = () => {
                state.posCategory = b.dataset.cat;
                closeModal();
                renderPosCategories();
                renderPosProducts();
              };
            });
          },
        });
      };
    }
  }

  function renderPosProducts() {
    const scroll = document.getElementById('pos-catalog-scroll');
    if (!scroll) return;
    const list = filteredCatalog();
    if (!list.length) {
      scroll.innerHTML =
        '<div class="empty-state">' +
          window.rIcon('search') +
          '<strong>No se encontraron productos</strong>' +
          '<span>Prueba otro nombre, código o selecciona "Todas".</span>' +
        '</div>';
      return;
    }

    if (state.posViewMode === 'table') {
      scroll.innerHTML =
        '<div class="table-card"><div class="table-scroll" style="max-height:none;">' +
          '<table class="r-table"><thead><tr><th>Código</th><th>Producto</th><th>Categoría</th><th class="num">Stock</th><th class="num">Precio</th><th class="num">Acción</th></tr></thead><tbody>' +
          list.map((p) => {
            const st = stockBadgeInfo(p);
            return '<tr data-pid="' + p.id + '">' +
              '<td><code>' + esc(p.codigo || '—') + '</code></td>' +
              '<td><strong>' + esc(p.nombre) + '</strong></td>' +
              '<td>' + esc(p.categoria) + '</td>' +
              '<td class="num"><span class="dot ' + st.cls + '"></span> ' + esc(p.es_combo ? 'Combo · ' + p.stock : p.stock) + '</td>' +
              '<td class="num"><strong>' + cop(p.precio_venta) + '</strong></td>' +
              '<td class="num"><button type="button" class="r-btn r-btn-sm r-primary tbl-add-btn" data-pid="' + p.id + '" ' + (p.stock <= 0 ? 'disabled' : '') + '>' + window.rIcon('plus', 'icon-sm') + ' Agregar</button></td>' +
            '</tr>';
          }).join('') +
          '</tbody></table></div></div>';
      scroll.querySelectorAll('.tbl-add-btn').forEach((btn) => {
        btn.onclick = () => {
          const prod = state.catalog.find((x) => x.id === Number(btn.dataset.pid));
          if (prod) addToCart(prod, btn);
        };
      });
      return;
    }

    scroll.innerHTML =
      '<div class="product-grid">' +
      list.map((p) => {
        const st = stockBadgeInfo(p);
        const out = p.stock <= 0;
        const pulse = state.posAddedPulseId === p.id;
        return '<div class="r-product product-card' + (out ? ' out-of-stock' : '') + (pulse ? ' recently-added' : '') + '" role="button" tabindex="0" data-pid="' + p.id + '" title="' + esc(p.nombre + ' · ' + (p.codigo || 'sin código')) + '" aria-label="Agregar ' + esc(p.nombre) + ' por ' + cop(p.precio_venta) + '">' +
          (p.es_combo ? '<span class="combo-tag">Combo</span>' : '') +
          '<div class="product-thumb"><img src="' + esc(p.imagen_url) + '" alt="" loading="eager" decoding="async" onerror="this.src=\'/assets/products/generico.png\'"></div>' +
          '<div class="product-info">' +
            '<div>' +
              '<div class="product-name">' + esc(p.nombre_corto || p.nombre) + '</div>' +
              '<div class="product-pres">' + esc(p.presentacion || '—') + '</div>' +
              '<div class="product-stock"><span class="dot ' + st.cls + '"></span><span>' + esc(st.text) + '</span></div>' +
            '</div>' +
            '<div class="product-bottom">' +
              '<span class="product-price">' + cop(p.precio_venta) + '</span>' +
              '<button type="button" class="add-circle" data-add-pid="' + p.id + '" aria-label="Sumar uno de ' + esc(p.nombre) + '" ' + (out ? 'disabled' : '') + '>' + window.rIcon('plus', 'icon-sm') + '</button>' +
            '</div>' +
          '</div>' +
        '</div>';
      }).join('') +
      '</div>';

    scroll.querySelectorAll('.product-card').forEach((card) => {
      const pid = Number(card.dataset.pid);
      const prod = state.catalog.find((x) => x.id === pid);
      if (!prod) return;
      const fire = (e) => {
        if (e) e.stopPropagation();
        addToCart(prod, card.querySelector('.product-thumb img') || card);
      };
      card.addEventListener('click', fire);
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          fire();
        }
      });
    });
  }

  function handleBarcodeEnter(code) {
    if (!code) return;
    const lower = code.toLowerCase();
    const exact = state.catalog.find((p) => (p.codigo || '').toLowerCase() === lower);
    if (exact) {
      addToCart(exact, null, true);
      const inp = document.getElementById('pos-search');
      if (inp) { inp.value = ''; state.posQuery = ''; renderPosProducts(); }
      return;
    }
    const matches = filteredCatalog();
    if (matches.length === 1) {
      addToCart(matches[0], null, true);
      const inp = document.getElementById('pos-search');
      if (inp) { inp.value = ''; state.posQuery = ''; renderPosProducts(); }
    } else {
      toast('Código no encontrado: ' + code, 'warning');
    }
  }

  function addToCart(prod, sourceEl = null, fromScan = false) {
    if (Number(prod.stock || 0) <= 0) {
      toast(prod.nombre + ' está agotado.', 'warning');
      return;
    }
    const existing = state.cart.find((it) => it.id === prod.id);
    if (existing) {
      if (existing.cantidad + 1 > Number(prod.stock || 0)) {
        toast('Stock máximo disponible: ' + prod.stock, 'warning');
        return;
      }
      existing.cantidad += 1;
    } else {
      state.cart.push({
        id: prod.id,
        codigo: prod.codigo || '',
        nombre: prod.nombre,
        precio: Number(prod.precio_venta || 0),
        cantidad: 1,
        nota: '',
        imagen_url: prod.imagen_url || '/assets/products/generico.png',
        es_combo: prod.es_combo || 0,
        stock: Number(prod.stock || 0),
      });
    }

    if (sourceEl) animateFlyThumb(sourceEl, prod.imagen_url);
    state.posAddedPulseId = prod.id;
    clearTimeout(state.posAddedPulseTimer);
    state.posAddedPulseTimer = setTimeout(() => {
      state.posAddedPulseId = null;
      const prevCard = document.querySelector('.product-card.recently-added');
      if (prevCard) prevCard.classList.remove('recently-added');
      const prevPill = document.querySelector('.plus-one-pill');
      if (prevPill) prevPill.remove();
    }, 900);

    // Highlight card without full DOM rebuild
    document.querySelectorAll('.product-card.recently-added').forEach((el) => el.classList.remove('recently-added'));
    const curCard = document.querySelector('.product-card[data-pid="' + prod.id + '"]');
    if (curCard) curCard.classList.add('recently-added');

    renderCart();

    // Agrupar avisos de escáner repetitivo
    const now = Date.now();
    if (fromScan && now - state.posLastScanToastAt < 1200) {
      state.posLastScanCount += 1;
    } else {
      state.posLastScanCount = 1;
    }
    state.posLastScanToastAt = now;
    if (state.posLastScanCount === 1) {
      toast('Producto agregado: ' + (prod.nombre_corto || prod.nombre), 'success', 1700, 'cart-add');
    } else {
      toast(state.posLastScanCount + '× ' + (prod.nombre_corto || prod.nombre), 'success', 1500, 'cart-add');
    }
  }

  function updateMobileTotals({ units, total }) {
    const mobU = document.getElementById('mob-cart-units');
    const mobT = document.getElementById('mob-cart-total');
    if (mobU) mobU.textContent = units + (units === 1 ? ' producto' : ' productos');
    if (mobT) mobT.textContent = cop(total);
  }

  function summaryLabels({ subtotal, desc, prop }) {
    return '<span>Subtotal: ' + cop(subtotal) + '</span><span>' +
        (desc > 0 ? 'Desc: −' + cop(desc) + ' ' : '') +
        (prop > 0 ? 'Propina: +' + cop(prop) : '') +
        '</span>';
  }

  function renderCart() {
    const itemsBox = document.getElementById('cart-items-container');
    const optsBox = document.getElementById('cart-options');
    const footBox = document.getElementById('cart-footer');
    if (!itemsBox || !optsBox || !footBox) return;

    const { subtotal, units, desc, prop, total } = calcCartTotals();

    updateMobileTotals({ units, total });

    if (state.cart.length === 0) {
      itemsBox.innerHTML =
        '<div class="cart-empty">' +
          window.rIcon('cart') +
          '<strong>El pedido está vacío</strong>' +
          '<p>Haz clic en un producto o escanea su código para empezar.</p>' +
        '</div>';
    } else {
      itemsBox.innerHTML = state.cart.map((it, idx) => {
        const isPulse = state.posAddedPulseId === it.id;
        return '<div class="cart-row' + (isPulse ? ' r-added' : '') + '" data-idx="' + idx + '">' +
          '<div class="cart-row-img" data-detail-idx="' + idx + '" title="Ver detalle"><img src="' + esc(it.imagen_url) + '" alt="" onerror="this.src=\'/assets/products/generico.png\'"></div>' +
          '<div class="cart-row-body" data-detail-idx="' + idx + '">' +
            '<div class="cart-row-title-line">' +
              '<span class="cart-row-name" title="' + esc(it.nombre) + '">' + esc(it.nombre) + '</span>' +
              (isPulse ? '<span class="plus-one-pill">+1</span>' : '') +
            '</div>' +
            '<div class="cart-row-sub">' + cop(it.precio) + ' c/u</div>' +
            (it.nota ? '<div class="cart-row-note">Nota: ' + esc(it.nota) + '</div>' : '') +
          '</div>' +
          '<div class="cart-row-right">' +
            '<div class="stepper">' +
              '<button type="button" data-dec="' + idx + '" aria-label="Quitar uno de ' + esc(it.nombre) + '">−</button>' +
              R.quantityInput(it) +
              '<button type="button" data-inc="' + idx + '" aria-label="Sumar uno de ' + esc(it.nombre) + '">+</button>' +
            '</div>' +
            '<span class="cart-row-total">' + cop(it.precio * it.cantidad) + '</span>' +
          '</div>' +
        '</div>';
      }).join('');

      itemsBox.querySelectorAll('.stepper input').forEach((input, i) => {
        const it = state.cart[i];
        R.bindQuantity(input, it, (qty) => {
          if (it.stock > 0 && qty > it.stock) {
            toast('Stock máximo disponible: ' + it.stock, 'warning');
            return;
          }
          it.cantidad = qty;
          input.value = qty;
          input.closest('.cart-row').querySelector('.cart-row-total').textContent = cop(it.precio * qty);
          // Conservar los botones al salir del campo para que reciban el clic.
          const totals = calcCartTotals();
          updateMobileTotals(totals);
          document.getElementById('cart-total-value').textContent = cop(totals.total);
          const meta = footBox.querySelector('.cart-summary-meta');
          if (meta) meta.innerHTML = summaryLabels(totals);
          if (totals.desc) document.querySelector('#cart-disc-btn span:last-child').textContent = '−' + cop(totals.desc);
        });
      });
      itemsBox.querySelectorAll('[data-dec]').forEach((b) => {
        b.onclick = () => {
          const i = Number(b.dataset.dec);
          if (!state.cart[i]) return;
          state.cart[i].cantidad -= 1;
          if (state.cart[i].cantidad <= 0) state.cart.splice(i, 1);
          renderCart();
        };
      });
      itemsBox.querySelectorAll('[data-inc]').forEach((b) => {
        b.onclick = () => {
          const i = Number(b.dataset.inc);
          const it = state.cart[i];
          if (!it) return;
          if (it.stock > 0 && it.cantidad + 1 > it.stock) {
            toast('Stock máximo disponible: ' + it.stock, 'warning');
            return;
          }
          it.cantidad += 1;
          renderCart();
        };
      });
      itemsBox.querySelectorAll('[data-detail-idx]').forEach((el) => {
        el.onclick = () => openLineDetailModal(Number(el.dataset.detailIdx));
      });
    }

    const cliLabel = state.cartClient.nombre ? state.cartClient.nombre : 'Agregar cliente';
    const quickMethods = [
      ['Efectivo', 'cash', 'Efectivo'],
      ['Datáfono', 'credit', 'Tarjeta'],
      ['Transferencia', 'transfer', 'Transf.'],
    ];

    optsBox.innerHTML =
      '<div class="cart-quick-links">' +
        '<button type="button" class="cart-link-btn" id="cart-note-btn">' + window.rIcon('note', 'icon-sm') + '<span>Añadir nota</span></button>' +
        '<button type="button" class="cart-link-btn" id="cart-split-btn">' + window.rIcon('scissors', 'icon-sm') + '<span>Dividir cuenta</span></button>' +
      '</div>' +
      '<button type="button" class="client-accordion-btn" id="cart-client-toggle" aria-expanded="' + state.cartClientOpen + '">' +
        '<span style="display:inline-flex;align-items:center;gap:8px;">' + window.rIcon('user', 'icon-sm') + '<span>' + esc(cliLabel) + '</span></span>' +
        window.rIcon('chevronDown', 'icon-sm') +
      '</button>' +
      (state.cartClientOpen ? (
        '<div class="client-box">' +
          '<input id="cli-search-inp" class="r-input" style="min-height:36px;" placeholder="Nombre o ' + esc(state.config.label_id_corto || 'CC/NIT') + '" value="' + esc(state.cartClient.nombre) + '">' +
          '<div id="cli-ac-list" class="autocomplete-list hidden"></div>' +
          '<div class="form-grid-2">' +
            '<input id="cli-id-inp" class="r-input" style="min-height:36px;" placeholder="' + esc(state.config.label_id_corto || 'CC/NIT') + '" value="' + esc(state.cartClient.identificacion) + '">' +
            '<input id="cli-tel-inp" class="r-input" style="min-height:36px;" placeholder="WhatsApp / Tel" value="' + esc(state.cartClient.telefono) + '">' +
          '</div>' +
          '<div style="display:flex;justify-content:flex-end;gap:6px;">' +
            '<button type="button" class="r-btn r-btn-sm" id="cli-clear-btn">Limpiar</button>' +
            '<button type="button" class="r-btn r-btn-sm r-primary" id="cli-save-btn">Guardar cliente</button>' +
          '</div>' +
        '</div>'
      ) : '') +
      '<div class="cart-adj-row">' +
        '<button type="button" class="adj-btn' + (desc > 0 ? ' has-value' : '') + '" id="cart-disc-btn">' + window.rIcon('tag', 'icon-sm') + '<span>' + (desc > 0 ? '−' + cop(desc) : 'Descuento') + '</span></button>' +
        '<button type="button" class="adj-btn' + (prop > 0 ? ' has-value' : '') + '" id="cart-tip-btn">' + window.rIcon('heart', 'icon-sm') + '<span>' + (prop > 0 ? '+' + cop(prop) : 'Propina') + '</span></button>' +
      '</div>' +
      '<div>' +
        '<div class="pay-label">Método de pago</div>' +
        '<div class="pay-chips">' +
          quickMethods.map(([val, ic, lbl]) =>
            '<button type="button" class="pay-chip' + (state.cartPayMethod === val ? ' active' : '') + '" data-pay="' + val + '">' + window.rIcon(ic, 'icon-sm') + '<span>' + lbl + '</span></button>'
          ).join('') +
        '</div>' +
      '</div>';

    document.getElementById('cart-note-btn').onclick = () => openQuickNoteModal();
    document.getElementById('cart-split-btn').onclick = () => openSplitCartModal();
    document.getElementById('cart-client-toggle').onclick = () => {
      state.cartClientOpen = !state.cartClientOpen;
      renderCart();
    };
    if (state.cartClientOpen) {
      const sInp = document.getElementById('cli-search-inp');
      const idInp = document.getElementById('cli-id-inp');
      const telInp = document.getElementById('cli-tel-inp');
      const ac = document.getElementById('cli-ac-list');
      sInp.oninput = async () => {
        state.cartClient.nombre = sInp.value;
        if (sInp.value.trim().length < 2) { ac.classList.add('hidden'); return; }
        const r = await api('autocomplete_clients', sInp.value.trim());
        if (r.ok && r.clientes && r.clientes.length) {
          ac.innerHTML = r.clientes.map((c) => '<button type="button" data-cn="' + esc(c.nombre) + '" data-ci="' + esc(c.identificacion) + '">' + esc(c.nombre) + (c.identificacion ? ' · ' + esc(c.identificacion) : '') + '</button>').join('');
          ac.classList.remove('hidden');
          ac.querySelectorAll('button').forEach((b) => {
            b.onclick = async () => {
              state.cartClient.nombre = b.dataset.cn;
              state.cartClient.identificacion = b.dataset.ci;
              const lk = b.dataset.ci ? await api('lookup_client', b.dataset.ci) : null;
              if (lk && lk.ok && lk.cliente) state.cartClient.telefono = lk.cliente.telefono || '';
              ac.classList.add('hidden');
              renderCart();
            };
          });
        } else {
          ac.classList.add('hidden');
        }
      };
      idInp.oninput = () => { state.cartClient.identificacion = idInp.value; };
      telInp.oninput = () => { state.cartClient.telefono = telInp.value; };
      document.getElementById('cli-clear-btn').onclick = () => {
        state.cartClient = { nombre: '', identificacion: '', telefono: '' };
        state.cartClientOpen = false;
        renderCart();
      };
      document.getElementById('cli-save-btn').onclick = async () => {
        if (!state.cartClient.nombre.trim()) return toast('Ingresa un nombre de cliente', 'warning');
        await api('save_client', state.cartClient);
        state.cartClientOpen = false;
        toast('Cliente asignado', 'success');
        renderCart();
      };
    }

    document.getElementById('cart-disc-btn').onclick = async () => {
      const val = await promptModal({ title: 'Descuento del pedido', label: 'Valor en pesos colombianos ($0 para quitar)', value: calcCartTotals().desc || '', placeholder: 'Ej. 5.000', confirmLabel: 'Aplicar', money: true });
      if (val === null) return;
      state.cartDiscount = Math.max(0, numInput(val));
      renderCart();
    };
    document.getElementById('cart-tip-btn').onclick = () => openTipModal(calcCartTotals().subtotal);
    optsBox.querySelectorAll('[data-pay]').forEach((b) => {
      b.onclick = () => {
        state.cartPayMethod = b.dataset.pay;
        renderCart();
      };
    });

    footBox.innerHTML =
      ((desc > 0 || prop > 0) ? (
        '<div class="cart-summary-meta">' + summaryLabels({ subtotal, desc, prop }) + '</div>'
      ) : '') +
      '<div class="cart-total-row">' +
        '<span class="cart-total-label">Total</span>' +
        '<span class="cart-total-value" id="cart-total-value">' + cop(total) + '</span>' +
      '</div>' +
      '<button type="button" class="r-btn r-primary r-checkout" id="cart-checkout-btn" ' + (state.cart.length === 0 || state.cartSubmitting ? 'disabled' : '') + '>' +
        '<span class="r-checkout-label">Cobrar ' + window.rIcon('arrowRight', 'icon-sm') + '</span>' +
      '</button>';

    const coBtn = document.getElementById('cart-checkout-btn');
    if (coBtn) coBtn.onclick = () => openCheckoutModal();
  }

  function toggleCartMoreMenu() {
    const menu = document.getElementById('cart-more-menu');
    if (!menu) return;
    if (!menu.classList.contains('hidden')) {
      menu.classList.add('hidden');
      return;
    }
    menu.innerHTML =
      '<button type="button" id="cm-tip10">' + window.rIcon('heart', 'icon-sm') + '<span>Aplicar propina +' + (state.config.propina_porcentaje || 10) + '%</span></button>' +
      '<button type="button" id="cm-cortesia">' + window.rIcon('gift', 'icon-sm') + '<span>Marcar cortesía (Admin)</span></button>' +
      '<button type="button" id="cm-clear" class="danger-item">' + window.rIcon('trash', 'icon-sm') + '<span>Vaciar pedido</span></button>';
    menu.classList.remove('hidden');
    document.getElementById('cm-tip10').onclick = () => {
      menu.classList.add('hidden');
      const { subtotal } = calcCartTotals();
      state.cartTip = Math.round(subtotal * ((state.config.propina_porcentaje || 10) / 100));
      renderCart();
      toast('Propina aplicada: ' + cop(state.cartTip), 'success');
    };
    document.getElementById('cm-cortesia').onclick = () => {
      menu.classList.add('hidden');
      if (state.cart.length === 0) return toast('Agrega productos primero', 'warning');
      openCheckoutModal(null, true);
    };
    document.getElementById('cm-clear').onclick = async () => {
      menu.classList.add('hidden');
      if (state.cart.length === 0) return;
      const ok = await confirmModal({ title: 'Vaciar pedido', message: '¿Quitar todos los productos del pedido actual?', confirmLabel: 'Vaciar', danger: true });
      if (ok) {
        clearCartState();
        renderCart();
      }
    };
  }

  function clearCartState() {
    state.cart = [];
    state.cartDiscount = 0;
    state.cartTip = 0;
    state.cartClient = { nombre: '', identificacion: '', telefono: '' };
    state.cartClientOpen = false;
  }

  function openTipModal(subtotal) {
    const pct = state.config.propina_porcentaje || 10;
    const sug = Math.round(subtotal * (pct / 100));
    openModal({
      title: 'Propina voluntaria',
      size: 'narrow',
      bodyHtml:
        '<div style="display:flex;gap:8px;flex-wrap:wrap;">' +
          '<button type="button" class="r-btn r-btn-sm" id="tp-zero">$0 (Quitar)</button>' +
          '<button type="button" class="r-btn r-btn-sm r-primary" id="tp-sug">+' + pct + '% (' + cop(sug) + ')</button>' +
        '</div>' +
        '<div class="field-group"><label class="field-label" for="tp-val">Valor personalizado</label><input id="tp-val" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="' + formatCopDigits(state.cartTip || '') + '" placeholder="Ej. 3.000"></div>',
      footHtml: '<button type="button" class="r-btn" id="tp-cancel">Cancelar</button><button type="button" class="r-btn r-primary" id="tp-apply">Aplicar</button>',
      onMount: () => {
        document.getElementById('tp-zero').onclick = () => { state.cartTip = 0; closeModal(); renderCart(); };
        document.getElementById('tp-sug').onclick = () => { state.cartTip = sug; closeModal(); renderCart(); };
        document.getElementById('tp-cancel').onclick = closeModal;
        document.getElementById('tp-apply').onclick = () => { state.cartTip = Math.max(0, numInput(document.getElementById('tp-val').value)); closeModal(); renderCart(); };
      },
    });
  }

  function openLineDetailModal(idx) {
    const it = state.cart[idx];
    if (!it) return;
    openModal({
      title: 'Detalle de línea',
      size: 'narrow',
      bodyHtml:
        '<div class="diff-box"><span>ID #' + it.id + ' · Ref: <code>' + esc(it.codigo || '—') + '</code></span><strong>' + cop(it.precio) + ' c/u</strong></div>' +
        '<div class="field-group"><label class="field-label">Producto</label><div style="font-weight:750;">' + esc(it.nombre) + '</div></div>' +
        '<div class="form-grid-2">' +
          '<div class="field-group"><label class="field-label" for="ld-qty">Cantidad</label><input id="ld-qty" class="r-input" type="number" min="1" value="' + it.cantidad + '"></div>' +
          '<div class="field-group"><label class="field-label">Subtotal</label><div id="ld-sub" style="padding-top:10px;font-size:20px;font-weight:850;">' + cop(it.precio * it.cantidad) + '</div></div>' +
        '</div>' +
        '<div class="field-group"><label class="field-label" for="ld-note">Nota para barra / cocina</label><input id="ld-note" class="r-input" placeholder="Ej. bien fría, sin hielo, michelada" value="' + esc(it.nota || '') + '"></div>',
      footHtml:
        '<button type="button" class="r-btn r-btn-danger" id="ld-del">' + window.rIcon('trash', 'icon-sm') + '<span>Quitar</span></button>' +
        '<button type="button" class="r-btn r-primary" id="ld-save">Guardar cambios</button>',
      onMount: () => {
        const qtyInp = document.getElementById('ld-qty');
        qtyInp.oninput = () => {
          document.getElementById('ld-sub').textContent = cop(Math.max(1, parseInt(qtyInp.value, 10) || 1) * it.precio);
        };
        document.getElementById('ld-del').onclick = () => { state.cart.splice(idx, 1); closeModal(); renderCart(); };
        document.getElementById('ld-save').onclick = () => {
          const q = Math.max(1, parseInt(qtyInp.value, 10) || 1);
          if (it.stock > 0 && q > it.stock) {
            toast('Stock máximo: ' + it.stock, 'warning');
            return;
          }
          it.cantidad = q;
          it.nota = document.getElementById('ld-note').value.trim();
          closeModal();
          renderCart();
        };
      },
    });
  }

  async function openQuickNoteModal() {
    if (!state.cart.length) return toast('Agrega un producto primero', 'warning');
    const lastIdx = state.cart.length - 1;
    openLineDetailModal(lastIdx);
  }

  function openSplitCartModal() {
    if (!state.cart.length) return toast('Agrega productos primero', 'warning');
    const { total } = calcCartTotals();
    openModal({
      title: 'Dividir cuenta',
      size: 'narrow',
      bodyHtml:
        '<p style="margin:0;color:var(--r-muted);font-size:14px;">Total actual del pedido: <strong>' + cop(total) + '</strong></p>' +
        '<div class="field-group"><label class="field-label" for="sp-ppl">Número de personas</label><input id="sp-ppl" class="r-input" type="number" min="2" max="50" value="2"></div>' +
        '<div class="diff-box ok"><span>Por persona</span><strong id="sp-each">' + cop(Math.ceil(total / 2)) + '</strong></div>' +
        '<p style="margin:0;font-size:13px;color:var(--r-muted);">Tip: para cobrar ítems separados, usa "Enviar a mesa" y divide por ítems desde Mesas y barra.</p>',
      footHtml: '<button type="button" class="r-btn r-primary" id="sp-ok">Entendido</button>',
      onMount: () => {
        const inp = document.getElementById('sp-ppl');
        inp.oninput = () => {
          const n = Math.max(2, parseInt(inp.value, 10) || 2);
          document.getElementById('sp-each').textContent = cop(Math.ceil(total / n));
        };
        document.getElementById('sp-ok').onclick = closeModal;
      },
    });
  }

  async function openSendToMesaModal() {
    if (!state.cart.length) return toast('El pedido está vacío', 'warning');
    const res = await api('get_mesas', 'Todas');
    if (res.ok) state.mesas = res.mesas || [];
    if (!state.mesas.length) return toast('No hay mesas registradas. Créalas en Mesas y barra.', 'warning');
    openModal({
      title: 'Enviar pedido a mesa / barra',
      size: 'wide',
      bodyHtml:
        '<div class="mesas-grid">' +
        state.mesas.map((m) =>
          '<button type="button" class="mesa-card ' + (m.estado === 'Ocupada' ? 'occupied' : '') + ' pick-mesa-btn" data-mid="' + m.id + '">' +
            '<span class="badge ' + (m.estado === 'Ocupada' ? 'badge-warning' : 'badge-success') + '">' + esc(m.estado) + '</span>' +
            '<div class="mesa-name">' + esc(m.nombre) + '</div>' +
            '<div style="font-size:12px;color:var(--r-muted);">' + esc(m.tipo) + (m.cliente_nombre ? ' · ' + esc(m.cliente_nombre) : '') + '</div>' +
            '<div class="mesa-total">' + cop(m.subtotal) + '</div>' +
          '</button>'
        ).join('') +
        '</div>',
      onMount: (root) => {
        root.querySelectorAll('.pick-mesa-btn').forEach((b) => {
          b.onclick = async () => {
            const r = await api('send_cart_to_mesa', Number(b.dataset.mid), state.cart, state.cartClient.nombre || '');
            if (!r.ok) return toast(r.error || 'Error enviando a mesa', 'error');
            clearCartState();
            closeModal();
            renderCart();
            toast(r.mensaje || 'Enviado a mesa', 'success');
          };
        });
      },
    });
  }

  // Modal de Cobro (reutilizable para Mostrador y Mesas)
  function openCheckoutModal(customOpts = null, startCortesia = false) {
    const isMesa = Boolean(customOpts && customOpts.mesaId);
    const quote = customOpts?.cotizacion;
    const externo = isMesa || Boolean(quote);
    const items = externo ? customOpts.items : state.cart;
    if (!items || !items.length) return toast('No hay productos para cobrar', 'warning');

    const subtotal = items.reduce((a, it) => a + (Number(it.precio) * Number(it.cantidad)), 0);
    let descuento = externo ? 0 : state.cartDiscount;
    let propina = externo ? 0 : state.cartTip;
    let domCost = isMesa ? Number(customOpts.valorDomicilio || 0) : 0;
    let metodo = externo ? 'Efectivo' : (state.cartPayMethod || 'Efectivo');
    let esCortesia = Boolean(startCortesia);
    let recibido = 0;

    const allMethods = ['Efectivo', 'Nequi', 'Daviplata', 'Transferencia', 'Datáfono', 'Mixto', 'Fiado'];
    const calcTot = () => esCortesia ? 0 : Math.max(0, subtotal - descuento) + propina + domCost;

    openModal({
      title: isMesa ? ('Cobrar ' + customOpts.mesaNombre) : quote ? 'Cobrar COT-' + quote : 'Finalizar cobro',
      size: 'wide',
      bodyHtml:
        '<div id="co-body-wrap" style="display:flex;flex-direction:column;gap:14px;">' +
          '<div class="diff-box" style="background:var(--r-selected);border-color:var(--r-amber);">' +
            '<div><div style="font-size:12px;color:var(--r-muted);">Total a cobrar</div><strong id="co-total-disp" style="font-size:32px;line-height:1.1;">' + cop(calcTot()) + '</strong></div>' +
            '<div style="text-align:right;font-size:13px;color:var(--r-muted);" id="co-breakdown"></div>' +
          '</div>' +
          '<div class="field-group">' +
            '<label class="field-label">Método de pago</label>' +
            '<div style="display:flex;flex-wrap:wrap;gap:6px;" id="co-methods">' +
              allMethods.map((m) => '<button type="button" class="r-btn r-btn-sm' + (!esCortesia && metodo === m ? ' r-primary' : '') + '" data-cm="' + m + '">' + m + '</button>').join('') +
              '<button type="button" class="r-btn r-btn-sm' + (esCortesia ? ' r-primary' : '') + '" id="co-cortesia-btn">' + window.rIcon('gift', 'icon-sm') + '<span>Cortesía</span></button>' +
            '</div>' +
          '</div>' +
          '<div id="co-dynamic-section"></div>' +
          '<div class="form-grid-3">' +
            '<div class="field-group"><label class="field-label" for="co-desc">Descuento ($)</label><input id="co-desc" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="' + formatCopDigits(descuento || '') + '" placeholder="0"></div>' +
            '<div class="field-group"><label class="field-label" for="co-prop">Propina ($)</label><input id="co-prop" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="' + formatCopDigits(propina || '') + '" placeholder="0"></div>' +
            '<div class="field-group"><label class="field-label" for="co-cli">Cliente (obligatorio en Fiado)</label><input id="co-cli" class="r-input" value="' + esc(externo ? (customOpts.clienteNombre || '') : (state.cartClient.nombre || '')) + '" placeholder="Consumidor final"></div>' +
          '</div>' +
          '<label class="login-check"><input type="checkbox" id="co-print"><span>Imprimir ticket térmico automáticamente al cobrar</span></label>' +
          '<div id="co-error" class="login-error hidden" role="alert"></div>' +
        '</div>',
      footHtml:
        '<button type="button" class="r-btn" id="co-cancel">Cancelar</button>' +
        '<button type="button" class="r-btn r-primary" id="co-confirm" style="min-height:48px;padding:0 24px;">' + window.rIcon('check', 'icon-sm') + '<span>Confirmar cobro</span></button>',
      onMount: () => {
        const updateView = () => {
          const tot = calcTot();
          document.getElementById('co-total-disp').textContent = cop(tot);
          document.getElementById('co-breakdown').innerHTML =
            'Subtotal: ' + cop(subtotal) +
            (descuento > 0 && !esCortesia ? '<br>Descuento: −' + cop(descuento) : '') +
            (propina > 0 && !esCortesia ? '<br>Propina: +' + cop(propina) : '') +
            (domCost > 0 && !esCortesia ? '<br>Domicilio: +' + cop(domCost) : '');

          document.querySelectorAll('[data-cm]').forEach((b) => {
            b.classList.toggle('r-primary', !esCortesia && b.dataset.cm === metodo);
          });
          document.getElementById('co-cortesia-btn').classList.toggle('r-primary', esCortesia);

          const dyn = document.getElementById('co-dynamic-section');
          if (esCortesia) {
            dyn.innerHTML =
              '<div class="field-group"><label class="field-label" for="co-admin-pin">Clave de Administrador (requerida para cortesía)</label>' +
              '<input id="co-admin-pin" type="password" class="r-input" placeholder="Clave Admin"></div>';
          } else if (metodo === 'Efectivo') {
            const bills = [tot, 10000, 20000, 50000, 100000].filter((v, i, arr) => v >= 0 && arr.indexOf(v) === i);
            dyn.innerHTML =
              '<div class="form-grid-2">' +
                '<div class="field-group"><label class="field-label" for="co-rec">Efectivo recibido</label><input id="co-rec" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="' + formatCopDigits(recibido || '') + '" placeholder="Exacto: ' + cop(tot) + '"></div>' +
                '<div class="diff-box ' + (recibido >= tot || recibido === 0 ? 'ok' : 'bad') + '" id="co-change-box" style="align-self:end;"><span>Vueltas / Cambio</span><strong id="co-change">' + cop(recibido > 0 ? Math.max(0, recibido - tot) : 0) + '</strong></div>' +
              '</div>' +
              '<div class="bills-grid" style="margin-top:8px;">' +
                bills.map((b, idx) => '<button type="button" class="r-btn r-btn-sm co-bill" data-val="' + b + '">' + (idx === 0 ? 'Exacto (' + cop(b) + ')' : cop(b)) + '</button>').join('') +
              '</div>';
            const recInp = document.getElementById('co-rec');
            const refreshCh = () => {
              const ch = recibido > 0 ? recibido - tot : 0;
              document.getElementById('co-change').textContent = cop(Math.max(0, ch));
              const box = document.getElementById('co-change-box');
              box.className = 'diff-box ' + (recibido === 0 || ch >= 0 ? 'ok' : 'bad');
            };
            recInp.oninput = () => { recibido = Math.max(0, numInput(recInp.value)); refreshCh(); };
            dyn.querySelectorAll('.co-bill').forEach((b) => {
              b.onclick = () => { recibido = Number(b.dataset.val); recInp.value = formatCopDigits(recibido); refreshCh(); };
            });
          } else if (metodo === 'Mixto') {
            dyn.innerHTML =
              '<div class="form-grid-2">' +
                '<div class="field-group"><label class="field-label" for="mx-efe">Efectivo ($)</label><input id="mx-efe" class="r-input mx-inp" type="text" inputmode="numeric" autocomplete="off" data-money="1" placeholder="0"></div>' +
                '<div class="field-group"><label class="field-label" for="mx-neq">Nequi ($)</label><input id="mx-neq" class="r-input mx-inp" type="text" inputmode="numeric" autocomplete="off" data-money="1" placeholder="0"></div>' +
                '<div class="field-group"><label class="field-label" for="mx-dav">Daviplata ($)</label><input id="mx-dav" class="r-input mx-inp" type="text" inputmode="numeric" autocomplete="off" data-money="1" placeholder="0"></div>' +
                '<div class="field-group"><label class="field-label" for="mx-dat">Datáfono / Transf. ($)</label><input id="mx-dat" class="r-input mx-inp" type="text" inputmode="numeric" autocomplete="off" data-money="1" placeholder="0"></div>' +
              '</div>' +
              '<div class="diff-box" id="mx-status" style="margin-top:8px;"><span>Suma registrada: $0</span><span>Falta: ' + cop(tot) + '</span></div>';
            const syncMx = () => {
              const sum = ['mx-efe', 'mx-neq', 'mx-dav', 'mx-dat'].reduce((a, id) => a + Math.max(0, numInput(document.getElementById(id).value)), 0);
              const diff = tot - sum;
              const st = document.getElementById('mx-status');
              st.className = 'diff-box ' + (Math.abs(diff) <= 1 ? 'ok' : 'bad');
              st.innerHTML = '<span>Suma: ' + cop(sum) + '</span><span>' + (Math.abs(diff) <= 1 ? 'Exacto' : (diff > 0 ? 'Falta: ' + cop(diff) : 'Excede: ' + cop(-diff))) + '</span>';
            };
            dyn.querySelectorAll('.mx-inp').forEach((el) => { el.oninput = syncMx; });
          } else if (metodo === 'Fiado') {
            dyn.innerHTML = '<div class="diff-box bad" style="background:var(--r-warning-bg);color:var(--r-warning);border-color:var(--r-amber);"><span>Se registrará en Créditos (Fiados) por cobrar al cliente indicado abajo.</span></div>';
          } else {
            dyn.innerHTML = '<div class="diff-box ok"><span>Cobro exacto por ' + esc(metodo) + ': <strong>' + cop(tot) + '</strong></span></div>';
          }
        };

        document.querySelectorAll('[data-cm]').forEach((b) => {
          b.onclick = () => { esCortesia = false; metodo = b.dataset.cm; updateView(); };
        });
        document.getElementById('co-cortesia-btn').onclick = () => { esCortesia = true; updateView(); };
        document.getElementById('co-desc').oninput = (e) => { descuento = Math.max(0, numInput(e.target.value)); updateView(); };
        document.getElementById('co-prop').oninput = (e) => { propina = Math.max(0, numInput(e.target.value)); updateView(); };
        document.getElementById('co-cancel').onclick = closeModal;

        if (quote) {
          document.getElementById('co-cortesia-btn').hidden = true;
          document.getElementById('co-desc').disabled = true;
          document.getElementById('co-cli').readOnly = true;
        }
        const confirmBtn = document.getElementById('co-confirm');
        confirmBtn.onclick = async () => {
          if (state.cartSubmitting) return;
          const errBox = document.getElementById('co-error');
          errBox.classList.add('hidden');
          const tot = calcTot();
          const cli = document.getElementById('co-cli').value.trim();

          let autorizadoPor = '';
          if (esCortesia) {
            if (esAdmin()) {
              autorizadoPor = state.user.nombre;
            } else {
              const pinEl = document.getElementById('co-admin-pin');
              const vr = await api('verify_admin_pin', pinEl ? pinEl.value : '');
              if (!vr.ok) { errBox.textContent = vr.error || 'PIN Admin inválido'; errBox.classList.remove('hidden'); return; }
              autorizadoPor = vr.autorizado_por;
            }
          }

          if (metodo === 'Fiado' && !esCortesia && !cli) {
            errBox.textContent = 'Para fiado debes indicar el nombre del cliente.';
            errBox.classList.remove('hidden');
            return;
          }

          if (metodo === 'Efectivo' && !esCortesia && recibido > 0 && recibido < tot) {
            errBox.textContent = 'El efectivo recibido es menor al total a cobrar.';
            errBox.classList.remove('hidden');
            return;
          }

          const pagosMixtos = [];
          if (metodo === 'Mixto' && !esCortesia) {
            const pairs = [['Efectivo', 'mx-efe'], ['Nequi', 'mx-neq'], ['Daviplata', 'mx-dav'], ['Datáfono', 'mx-dat']];
            pairs.forEach(([m, id]) => {
              const v = Math.max(0, numInput((document.getElementById(id) || {}).value));
              if (v > 0) pagosMixtos.push({ metodo: m, monto: v });
            });
          }

          const payload = {
            cotizacion_id: quote || null,
            items: items.map((it) => ({ id: it.id, codigo: it.codigo, nombre: it.nombre, precio: it.precio, cantidad: it.cantidad, nota: it.nota || '' })),
            metodo_pago: metodo,
            descuento,
            propina,
            valor_domicilio: domCost,
            pagos_mixtos: pagosMixtos,
            monto_recibido: metodo === 'Efectivo' ? (recibido || tot) : tot,
            cliente_nombre: cli,
            cliente_identificacion: externo ? '' : (state.cartClient.identificacion || ''),
            cliente_telefono: externo ? (customOpts.clienteTelefono || '') : (state.cartClient.telefono || ''),
            es_cortesia: esCortesia,
            autorizado_por: autorizadoPor,
            imprimir: document.getElementById('co-print').checked,
          };

          state.cartSubmitting = true;
          confirmBtn.disabled = true;
          confirmBtn.innerHTML = '<span>Procesando cobro…</span>';

          const res = isMesa
            ? await api('checkout_mesa', customOpts.mesaId, payload, customOpts.itemQtyMap || null)
            : await api('checkout', payload);

          state.cartSubmitting = false;
          confirmBtn.disabled = false;
          confirmBtn.innerHTML = window.rIcon('check', 'icon-sm') + '<span>Confirmar cobro</span>';

          if (!res.ok) {
            errBox.textContent = res.error || 'No se pudo completar el cobro. El pedido se conserva.';
            errBox.classList.remove('hidden');
            return;
          }

          closeModal();
          if (externo) {
            if (typeof customOpts.onSuccess === 'function') customOpts.onSuccess(res);
          } else {
            clearCartState();
            await loadPosData();
          }

          const cambioMsg = res.cambio > 0 ? (' · Vueltas: ' + cop(res.cambio)) : '';
          toast('Venta registrada: ' + cop(res.total_cobrado) + cambioMsg, 'success', 4000);
          if (res.print_status && !res.print_status.ok) {
            toast('Aviso impresora: ' + res.print_status.mensaje, 'warning', 4500);
          }
          showTicketModal('Comprobante #' + (res.ticket_grupo || ''), res.ticket_text || '', payload.cliente_telefono || '', 'ticket_' + (res.ticket_grupo || 'ronda') + '.pdf');
        };

        updateView();
      },
    });
  }

  window.RondaPOS = {
    renderLoginView,
    openCreatorPanel,
    loadPosData,
    renderPosView,
    renderPosConn,
    renderCart,
    addToCart,
    openCheckoutModal,
    clearCartState,
  };
})();
