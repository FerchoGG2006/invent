/* RONDA v2.0.0 — Mesas y barra, Caja, Créditos, Inventario, Historial, Proveedores, Analíticas y Ajustes */
(function () {
  const R = window.Ronda;
  const { state, esc, cop, numInput, formatCopDigits, shortDate, toast, api, esAdmin, openModal, closeModal, confirmModal, promptModal, showTicketModal, stockBadgeInfo } = R;

  function elapsedText(iso) {
    if (!iso) return '';
    const d = new Date(String(iso).replace(' ', 'T'));
    if (isNaN(d.getTime())) return '';
    const mins = Math.max(0, Math.floor((Date.now() - d.getTime()) / 60000));
    if (mins < 60) return mins + ' min';
    const h = Math.floor(mins / 60);
    return h + 'h ' + (mins % 60) + 'm';
  }

  // =========================================================================
  // 1. MESAS Y BARRA
  // =========================================================================
  async function loadMesas() {
    const res = await api('get_mesas', state.mesasFilter || 'Todas');
    if (!res.ok) return toast(res.error || 'Error cargando mesas', 'error');
    state.mesas = res.mesas || [];
    if (!state.selectedMesaId && state.mesas.length) { const occ = state.mesas.find((m) => m.estado === 'Ocupada'); state.selectedMesaId = (occ || state.mesas[0]).id; }
    if (state.selectedMesaId) {
      const exists = state.mesas.some((m) => m.id === state.selectedMesaId);
      if (exists) {
        const det = await api('get_mesa_detail', state.selectedMesaId);
        if (det.ok) state.mesaDetail = det;
      } else {
        state.selectedMesaId = null;
        state.mesaDetail = null;
      }
    }
    renderMesasView();
  }

  async function selectMesa(mesaId) {
    state.selectedMesaId = mesaId;
    const det = await api('get_mesa_detail', mesaId);
    if (det.ok) state.mesaDetail = det;
    renderMesasView();
  }

  function renderMesasView() {
    const host = document.getElementById('view-mesas');
    if (!host) return;
    const tipos = ['Todas', 'Mesa', 'Barra', 'Domicilio'];
    const det = state.mesaDetail;
    const mSel = det && det.mesa;
    const items = (det && det.items) || [];

    host.innerHTML =
      '<div class="split-panel">' +
        '<div class="split-left">' +
          '<div class="view-header" style="margin-bottom:0;">' +
            '<h1 class="view-title">Mesas y barra</h1>' +
            '<div class="view-actions">' +
              '<button type="button" class="r-btn r-btn-sm" id="ms-new-dom">' + window.rIcon('bike', 'icon-sm') + '<span>Domicilio</span></button>' +
              '<button type="button" class="r-btn r-btn-sm r-primary" id="ms-new-btn">' + window.rIcon('plus', 'icon-sm') + '<span>Nueva mesa / barra</span></button>' +
            '</div>' +
          '</div>' +
          '<div class="subtabs" style="margin-bottom:0;">' +
            tipos.map((t) => '<button type="button" class="subtab' + (state.mesasFilter === t ? ' active' : '') + '" data-mf="' + t + '">' + t + '</button>').join('') +
          '</div>' +
          '<div class="split-scroll">' +
            (state.mesas.length ? (
              '<div class="mesas-grid">' +
                state.mesas.map((m) => {
                  const occ = m.estado === 'Ocupada';
                  const sel = state.selectedMesaId === m.id;
                  const tElapsed = occ ? elapsedText(m.fecha_apertura) : '';
                  return '<button type="button" class="mesa-card' + (occ ? ' occupied' : '') + (sel ? ' selected' : '') + '" data-mid="' + m.id + '">' +
                    '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:4px;width:100%;">' +
                      '<span class="badge ' + (occ ? 'badge-warning' : 'badge-success') + '">' + window.rIcon(occ ? 'clock' : 'check', 'icon-sm') + ' ' + esc(m.estado) + '</span>' +
                      (m.pendientes_comanda > 0 ? '<span class="badge badge-danger" title="' + m.pendientes_comanda + ' sin enviar a comanda">' + m.pendientes_comanda + ' pend.</span>' : '') +
                    '</div>' +
                    '<div class="mesa-name">' + esc(m.nombre) + '</div>' +
                    '<div style="font-size:12.5px;color:var(--r-muted);">' + esc(m.tipo) + (tElapsed ? ' · ' + tElapsed : '') + (m.cliente_nombre ? ' · ' + esc(m.cliente_nombre) : '') + '</div>' +
                    '<div class="mesa-total">' + cop(m.subtotal) + '</div>' +
                  '</button>';
                }).join('') +
              '</div>'
            ) : '<div class="empty-state">' + window.rIcon('table') + '<strong>Sin mesas en este filtro</strong><span>Crea una mesa, barra o domicilio.</span></div>') +
          '</div>' +
        '</div>' +
        '<aside class="r-panel mesa-detail-panel">' +
          (mSel ? (
            '<div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px;">' +
              '<div>' +
                '<div style="font-size:12px;color:var(--r-muted);">Viendo cuenta · ' + esc(mSel.tipo) + '</div>' +
                '<h2 style="margin:2px 0;font-size:24px;font-weight:850;">' + esc(mSel.nombre) + '</h2>' +
                '<div style="font-size:12.5px;color:var(--r-muted);">' +
                  (mSel.cliente_nombre ? 'Cliente: ' + esc(mSel.cliente_nombre) + ' · ' : '') +
                  (mSel.mesero ? 'Atiende: ' + esc(mSel.mesero) : '') +
                '</div>' +
              '</div>' +
              '<span class="badge ' + (mSel.estado === 'Ocupada' ? 'badge-warning' : 'badge-success') + '">' + esc(mSel.estado) + '</span>' +
            '</div>' +
            '<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;">' +
              '<button type="button" class="r-btn r-btn-sm r-primary" id="md-add-item">' + window.rIcon('plus', 'icon-sm') + '<span>Añadir producto</span></button>' +
              '<button type="button" class="r-btn r-btn-sm" id="md-edit">' + window.rIcon('edit', 'icon-sm') + '<span>Datos</span></button>' +
              '<button type="button" class="r-btn r-btn-sm" id="md-move">' + window.rIcon('transfer', 'icon-sm') + '<span>Mover/Unir</span></button>' +
              (esAdmin() ? '<button type="button" class="icon-btn danger" id="md-del" title="Eliminar mesa">' + window.rIcon('trash', 'icon-sm') + '</button>' : '') +
            '</div>' +
            '<div class="mesa-detail-items">' +
              (items.length ? items.map((it) =>
                '<div class="cart-row" style="background:var(--r-canvas);">' +
                  '<div style="grid-column:1 / 3;min-width:0;">' +
                    '<div style="font-weight:700;font-size:13.5px;">' + esc(it.nombre) + (it.impreso_comanda ? ' <span class="badge badge-neutral" style="font-size:10px;">Comandado</span>' : ' <span class="badge badge-warning" style="font-size:10px;">Nuevo</span>') + '</div>' +
                    '<div class="cart-row-sub">' + cop(it.precio) + ' c/u' + (it.nota ? ' · ' + esc(it.nota) : '') + '</div>' +
                  '</div>' +
                  '<div class="cart-row-right">' +
                    '<div class="stepper">' +
                      '<button type="button" data-mdec="' + it.item_id + '">−</button>' +
                      R.quantityInput(it) +
                      '<button type="button" data-minc="' + it.item_id + '">+</button>' +
                    '</div>' +
                    '<span class="cart-row-total">' + cop(it.precio * it.cantidad) + '</span>' +
                  '</div>' +
                '</div>'
              ).join('') : '<div class="empty-state" style="padding:24px;">' + window.rIcon('receipt') + '<span>Sin consumos todavía.</span></div>') +
            '</div>' +
            '<div style="border-top:1px solid var(--r-line);padding-top:10px;display:flex;flex-direction:column;gap:8px;">' +
              '<div class="cart-total-row" style="margin:0;"><span style="font-weight:750;">Subtotal mesa</span><strong style="font-size:24px;">' + cop(mSel.subtotal) + '</strong></div>' +
              '<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">' +
                '<button type="button" class="r-btn r-btn-sm" id="md-comanda" ' + (!items.some((x) => !x.impreso_comanda) ? 'disabled' : '') + '>' + window.rIcon('printer', 'icon-sm') + '<span>Comanda</span></button>' +
                '<button type="button" class="r-btn r-btn-sm" id="md-precuenta" ' + (!items.length ? 'disabled' : '') + '>' + window.rIcon('receipt', 'icon-sm') + '<span>Pre-cuenta</span></button>' +
                '<button type="button" class="r-btn r-btn-sm" id="md-split" ' + (!items.length ? 'disabled' : '') + '>' + window.rIcon('scissors', 'icon-sm') + '<span>Cobro parcial</span></button>' +
                '<button type="button" class="r-btn r-btn-sm r-btn-danger" id="md-release">Liberar</button>' +
              '</div>' +
              '<button type="button" class="r-btn r-primary r-checkout" id="md-checkout" ' + (!items.length ? 'disabled' : '') + ' style="min-height:52px;font-size:17px;">' +
                '<span class="r-checkout-label">Cobrar mesa ' + window.rIcon('arrowRight', 'icon-sm') + '</span><span>' + cop(mSel.subtotal + (mSel.tipo === 'Domicilio' ? (mSel.costo_domicilio || 0) : 0)) + '</span>' +
              '</button>' +
            '</div>'
          ) : '<div class="empty-state" style="margin:auto;">' + window.rIcon('table') + '<strong>Selecciona una mesa</strong><span>Podrás ver su cuenta, enviar comanda, dividir o cobrar.</span></div>') +
        '</aside>' +
      '</div>';

    host.querySelectorAll('[data-mf]').forEach((b) => {
      b.onclick = () => { state.mesasFilter = b.dataset.mf; loadMesas(); };
    });
    host.querySelectorAll('.mesa-card[data-mid]').forEach((b) => {
      b.onclick = () => selectMesa(Number(b.dataset.mid));
    });
    document.getElementById('ms-new-btn').onclick = () => openNewMesaModal();
    document.getElementById('ms-new-dom').onclick = () => openNewDomicilioModal();

    if (mSel) {
      document.getElementById('md-add-item').onclick = () => openAddMesaItemModal(mSel);
      document.getElementById('md-edit').onclick = () => openEditMesaModal(mSel);
      document.getElementById('md-move').onclick = () => openMoveMesaModal(mSel);
      const delBtn = document.getElementById('md-del');
      if (delBtn) delBtn.onclick = async () => {
        if (!(await confirmModal({ title: 'Eliminar mesa', message: '¿Eliminar "' + mSel.nombre + '"?', danger: true }))) return;
        const r = await api('delete_mesa', mSel.id);
        toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        state.selectedMesaId = null; state.mesaDetail = null;
        loadMesas();
      };
      // Serializar los cambios antes de cobrar o imprimir la mesa.
      let pending = Promise.resolve(true);
      host.querySelectorAll('.stepper input').forEach((input, i) => {
        const it = items[i];
        const row = input.closest('.cart-row');
        const change = (value, relative = false) => {
          pending = pending.then(async () => {
            if (!input.isConnected) return false;
            const qty = relative ? Number(it.cantidad) + value : value;
            if (qty <= 0) {
              const r = await api('remove_mesa_item', it.item_id, mSel.id);
              if (!r.ok) toast(r.error || 'No se pudo quitar el producto', 'error');
              await loadMesas();
              return false;
            }
            input.readOnly = true;
            input.value = qty;
            const r = await api('update_mesa_item_qty', it.item_id, qty, mSel.id);
            input.readOnly = false;
            const saved = (r.items || []).find((x) => x.item_id === it.item_id);
            if (!r.ok || !saved || Number(saved.cantidad) !== qty || !r.mesa) {
              input.value = it.cantidad;
              toast(r.error || 'No se pudo cambiar la cantidad. Revisa el stock.', 'warning');
              return false;
            }
            Object.assign(it, saved);
            Object.assign(mSel, r.mesa);
            if (!input.isConnected) return false;
            row.querySelector('.cart-row-total').textContent = cop(it.precio * qty);
            host.querySelector('.cart-total-row strong').textContent = cop(mSel.subtotal);
            host.querySelector('#md-checkout span:last-child').textContent =
              cop(mSel.subtotal + (mSel.tipo === 'Domicilio' ? (mSel.costo_domicilio || 0) : 0));
            const card = host.querySelector('.mesa-card.selected .mesa-total');
            if (card) card.textContent = cop(mSel.subtotal);
            const mesa = state.mesas.find((m) => m.id === mSel.id);
            if (mesa) mesa.subtotal = mSel.subtotal;
            return true;
          });
          const saving = pending;
          saving.then(() => {
            if (pending === saving) pending = Promise.resolve(true);
          });
        };
        R.bindQuantity(input, it, change);
        row.querySelector('[data-mdec]').onclick = () => change(-1, true);
        row.querySelector('[data-minc]').onclick = () => change(1, true);
      });
      document.getElementById('md-comanda').onclick = async () => {
        const r = await api('send_comanda', mSel.id);
        if (!r.ok) return toast(r.error || 'Sin novedades', 'warning');
        showTicketModal('Comanda — ' + mSel.nombre, r.texto, mSel.cliente_telefono || '');
        selectMesa(mSel.id); loadMesas();
      };
      document.getElementById('md-precuenta').onclick = async () => {
        const r = await api('get_precuenta', mSel.id);
        if (!r.ok) return toast(r.error, 'error');
        showTicketModal('Pre-cuenta — ' + mSel.nombre, r.texto, mSel.cliente_telefono || '');
      };
      document.getElementById('md-split').onclick = () => openMesaSplitCheckout(mSel, items);
      document.getElementById('md-release').onclick = async () => {
        if (!(await confirmModal({ title: 'Liberar mesa', message: '¿Liberar "' + mSel.nombre + '" y vaciar sus ítems?', danger: true }))) return;
        const r = await api('release_mesa', mSel.id);
        toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        loadMesas();
      };
      document.getElementById('md-checkout').onclick = () => {
        window.RondaPOS.openCheckoutModal({
          mesaId: mSel.id,
          mesaNombre: mSel.nombre,
          items,
          clienteNombre: mSel.cliente_nombre || '',
          clienteTelefono: mSel.cliente_telefono || '',
          valorDomicilio: mSel.tipo === 'Domicilio' ? (mSel.costo_domicilio || 0) : 0,
          onSuccess: () => loadMesas(),
        });
      };
      for (const id of ['md-checkout', 'md-split', 'md-comanda', 'md-precuenta']) {
        const button = document.getElementById(id);
        const action = button.onclick;
        button.onclick = async () => {
          if (await pending && button.isConnected) action();
        };
      }
    }
  }

  function openNewMesaModal() {
    openModal({
      title: 'Nueva mesa o barra',
      size: 'narrow',
      bodyHtml:
        '<div class="field-group"><label class="field-label" for="nm-name">Nombre / Número</label><input id="nm-name" class="r-input" placeholder="Ej. Mesa 7 o Barra 2"></div>' +
        '<div class="field-group"><label class="field-label" for="nm-tipo">Tipo</label><select id="nm-tipo" class="r-select"><option>Mesa</option><option>Barra</option></select></div>',
      footHtml: '<button type="button" class="r-btn" id="nm-c">Cancelar</button><button type="button" class="r-btn r-primary" id="nm-ok">Crear</button>',
      onMount: () => {
        document.getElementById('nm-c').onclick = closeModal;
        document.getElementById('nm-ok').onclick = async () => {
          const r = await api('create_mesa', document.getElementById('nm-name').value.trim(), document.getElementById('nm-tipo').value);
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok) { closeModal(); loadMesas(); }
        };
      },
    });
  }

  function openNewDomicilioModal() {
    openModal({
      title: 'Nuevo pedido a domicilio',
      size: 'narrow',
      bodyHtml:
        '<div class="field-group"><label class="field-label" for="dm-cli">Cliente</label><input id="dm-cli" class="r-input"></div>' +
        '<div class="field-group"><label class="field-label" for="dm-tel">Teléfono / WhatsApp</label><input id="dm-tel" class="r-input"></div>' +
        '<div class="field-group"><label class="field-label" for="dm-dir">Dirección</label><input id="dm-dir" class="r-input"></div>' +
        '<div class="form-grid-2">' +
          '<div class="field-group"><label class="field-label" for="dm-dom">Domiciliario</label><input id="dm-dom" class="r-input"></div>' +
          '<div class="field-group"><label class="field-label" for="dm-fee">Valor envío ($)</label><input id="dm-fee" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="4.000"></div>' +
        '</div>',
      footHtml: '<button type="button" class="r-btn" id="dm-c">Cancelar</button><button type="button" class="r-btn r-primary" id="dm-ok">Crear domicilio</button>',
      onMount: () => {
        document.getElementById('dm-c').onclick = closeModal;
        document.getElementById('dm-ok').onclick = async () => {
          const r = await api('create_domicilio', {
            cliente_nombre: document.getElementById('dm-cli').value.trim(),
            cliente_telefono: document.getElementById('dm-tel').value.trim(),
            direccion: document.getElementById('dm-dir').value.trim(),
            domiciliario: document.getElementById('dm-dom').value.trim(),
            costo_domicilio: numInput(document.getElementById('dm-fee').value),
          });
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok) { closeModal(); if (r.mesa_id) state.selectedMesaId = r.mesa_id; loadMesas(); }
        };
      },
    });
  }

  function openEditMesaModal(m) {
    openModal({
      title: 'Datos de ' + m.nombre,
      size: 'narrow',
      bodyHtml:
        '<div class="field-group"><label class="field-label" for="em-cli">Cliente</label><input id="em-cli" class="r-input" value="' + esc(m.cliente_nombre) + '"></div>' +
        '<div class="field-group"><label class="field-label" for="em-mes">Mesero</label><input id="em-mes" class="r-input" value="' + esc(m.mesero) + '"></div>' +
        '<div class="field-group"><label class="field-label" for="em-tel">Teléfono</label><input id="em-tel" class="r-input" value="' + esc(m.cliente_telefono) + '"></div>' +
        '<div class="field-group"><label class="field-label" for="em-not">Notas</label><input id="em-not" class="r-input" value="' + esc(m.notas) + '"></div>',
      footHtml: '<button type="button" class="r-btn" id="em-c">Cancelar</button><button type="button" class="r-btn r-primary" id="em-ok">Guardar</button>',
      onMount: () => {
        document.getElementById('em-c').onclick = closeModal;
        document.getElementById('em-ok').onclick = async () => {
          await api('edit_mesa_data', m.id, {
            cliente_nombre: document.getElementById('em-cli').value.trim(),
            mesero: document.getElementById('em-mes').value.trim(),
            cliente_telefono: document.getElementById('em-tel').value.trim(),
            direccion: m.direccion || '',
            domiciliario: m.domiciliario || '',
            costo_domicilio: m.costo_domicilio || 0,
            notas: document.getElementById('em-not').value.trim(),
          });
          closeModal(); selectMesa(m.id); loadMesas();
        };
      },
    });
  }

  function openMoveMesaModal(m) {
    const others = state.mesas.filter((x) => x.id !== m.id);
    if (!others.length) return toast('No hay otra mesa disponible', 'warning');
    openModal({
      title: 'Mover o unir ' + m.nombre,
      size: 'narrow',
      bodyHtml: '<div style="display:grid;gap:8px;">' +
        others.map((o) => '<button type="button" class="r-btn mv-dest" data-id="' + o.id + '">' + esc(o.nombre) + ' (' + esc(o.estado) + ' · ' + cop(o.subtotal) + ')</button>').join('') +
        '</div>',
      onMount: (root) => {
        root.querySelectorAll('.mv-dest').forEach((b) => {
          b.onclick = async () => {
            const destId = Number(b.dataset.id);
            const r = await api('move_or_merge_mesa', m.id, destId);
            toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
            closeModal();
            if (r.ok) { state.selectedMesaId = destId; loadMesas(); }
          };
        });
      },
    });
  }

  async function openAddMesaItemModal(mesa) {
    if (!state.catalog.length) {
      const cat = await api('get_pos_catalog');
      if (cat.ok) state.catalog = cat.productos || [];
    }
    openModal({
      title: 'Añadir a ' + mesa.nombre,
      size: 'wide',
      bodyHtml:
        '<input id="ami-search" class="r-input" placeholder="Buscar producto...">' +
        '<div id="ami-list" style="max-height:360px;overflow-y:auto;display:grid;gap:6px;"></div>',
      onMount: () => {
        const renderList = (q) => {
          const list = state.catalog.filter((p) => p.nombre.toLowerCase().includes(q) || (p.codigo || '').toLowerCase().includes(q)).slice(0, 40);
          document.getElementById('ami-list').innerHTML = list.map((p) =>
            '<div style="display:flex;align-items:center;justify-content:space-between;padding:8px 12px;border:1px solid var(--r-line);border-radius:10px;">' +
              '<div><strong>' + esc(p.nombre) + '</strong><div style="font-size:12px;color:var(--r-muted);">' + cop(p.precio_venta) + ' · Stock: ' + (p.es_combo ? 'Combo' : p.stock) + '</div></div>' +
              '<button type="button" class="r-btn r-btn-sm r-primary ami-add" data-pid="' + p.id + '">+1</button>' +
            '</div>'
          ).join('');
          document.querySelectorAll('.ami-add').forEach((b) => {
            b.onclick = async () => {
              const p = state.catalog.find((x) => x.id === Number(b.dataset.pid));
              if (!p) return;
              await api('add_mesa_item', mesa.id, p.id, p.codigo, p.nombre, p.precio_venta, 1, '');
              toast('Añadido: ' + p.nombre, 'success', 1400);
              selectMesa(mesa.id); loadMesas();
            };
          });
        };
        renderList('');
        document.getElementById('ami-search').oninput = (e) => renderList(e.target.value.trim().toLowerCase());
      },
    });
  }

  function openMesaSplitCheckout(mesa, items) {
    openModal({
      title: 'Cobro parcial — ' + mesa.nombre,
      size: 'narrow',
      bodyHtml:
        '<p style="margin:0;color:var(--r-muted);font-size:13.5px;">Elige cuántas unidades cobrar en esta cuenta separada:</p>' +
        items.map((it) =>
          '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 0;border-bottom:1px solid var(--r-line);">' +
            '<div><strong>' + esc(it.nombre) + '</strong><div style="font-size:12px;color:var(--r-muted);">Máx ' + it.cantidad + ' · ' + cop(it.precio) + ' c/u</div></div>' +
            '<input type="number" class="r-input sp-item-qty" style="width:76px;min-height:36px;" min="0" max="' + it.cantidad + '" value="0" data-iid="' + it.item_id + '">' +
          '</div>'
        ).join(''),
      footHtml: '<button type="button" class="r-btn" id="sp-c">Cancelar</button><button type="button" class="r-btn r-primary" id="sp-go">Continuar a cobro</button>',
      onMount: () => {
        document.getElementById('sp-c').onclick = closeModal;
        document.getElementById('sp-go').onclick = () => {
          const map = {};
          const selected = [];
          document.querySelectorAll('.sp-item-qty').forEach((inp) => {
            const q = Math.max(0, parseInt(inp.value, 10) || 0);
            if (q > 0) {
              const iid = Number(inp.dataset.iid);
              map[iid] = q;
              const orig = items.find((x) => x.item_id === iid);
              if (orig) selected.push({ ...orig, cantidad: Math.min(orig.cantidad, q) });
            }
          });
          if (!selected.length) return toast('Selecciona al menos 1 unidad', 'warning');
          closeModal();
          window.RondaPOS.openCheckoutModal({
            mesaId: mesa.id,
            mesaNombre: mesa.nombre + ' (Parcial)',
            items: selected,
            itemQtyMap: map,
            clienteNombre: mesa.cliente_nombre || '',
            clienteTelefono: mesa.cliente_telefono || '',
            valorDomicilio: 0,
            onSuccess: () => loadMesas(),
          });
        };
      },
    });
  }

  // =========================================================================
  // 2. CAJA Y TURNOS (Cierre ciego + Arqueo billetes + Vista previa diferencia)
  // =========================================================================
  async function loadCaja() {
    const res = await api('get_caja_state');
    if (!res.ok) return toast(res.error, 'error');
    renderCajaView(res);
  }

  function renderCajaView(data) {
    const host = document.getElementById('view-caja');
    if (!host) return;
    const t = data.turno;
    const r = data.resumen;
    const movs = data.movimientos || [];
    const hist = data.historial || [];

    host.innerHTML =
      '<div class="view-scroll">' +
        '<div class="view-header">' +
          '<h1 class="view-title">Caja y turnos</h1>' +
          '<div class="view-actions">' +
            (t ? (
              '<button type="button" class="r-btn r-btn-sm" id="cj-ing">' + window.rIcon('plus', 'icon-sm') + '<span>Ingreso extra</span></button>' +
              '<button type="button" class="r-btn r-btn-sm" id="cj-egr">' + window.rIcon('minus', 'icon-sm') + '<span>Gasto / Salida</span></button>' +
              '<button type="button" class="r-btn r-btn-sm r-primary" id="cj-close">' + window.rIcon('cash', 'icon-sm') + '<span>Cerrar turno</span></button>'
            ) : '<button type="button" class="r-btn r-primary" id="cj-open">' + window.rIcon('key', 'icon-sm') + '<span>Abrir turno de caja</span></button>') +
          '</div>' +
        '</div>' +
        '<div class="subtabs">' +
          '<button type="button" class="subtab' + (state.cajaSubtab === 'turno' ? ' active' : '') + '" data-cs="turno">Turno actual</button>' +
          '<button type="button" class="subtab' + (state.cajaSubtab === 'hist' ? ' active' : '') + '" data-cs="hist">Historial de turnos</button>' +
        '</div>' +
        (state.cajaSubtab === 'turno' ? (
          t ? (
            '<div class="kpi-grid">' +
              '<div class="kpi-card"><div class="kpi-label">Base apertura</div><div class="kpi-value">' + cop(t.monto_apertura) + '</div><div class="kpi-sub">Turno #' + t.id + ' · ' + esc(t.cajero) + '</div></div>' +
              (r && r.ciego ? (
                '<div class="kpi-card"><div class="kpi-label">Transacciones</div><div class="kpi-value">' + (r.transacciones || 0) + '</div><div class="kpi-sub">Cierre ciego activo</div></div>'
              ) : (
                '<div class="kpi-card"><div class="kpi-label">Ventas turno</div><div class="kpi-value">' + cop(r ? r.total_ventas : 0) + '</div><div class="kpi-sub">' + (r ? r.transacciones : 0) + ' transacciones</div></div>' +
                '<div class="kpi-card"><div class="kpi-label">Efectivo esperado en caja</div><div class="kpi-value">' + cop(r ? r.esperado_efectivo : 0) + '</div><div class="kpi-sub">Base + efectivo + ingresos − salidas</div></div>' +
                '<div class="kpi-card"><div class="kpi-label">Pagos digitales</div><div class="kpi-value">' + cop(r ? r.digital_total : 0) + '</div><div class="kpi-sub">Nequi, Daviplata, Transf., Datáfono</div></div>'
              )) +
            '</div>' +
            '<div class="table-card"><div style="padding:14px 16px;border-bottom:1px solid var(--r-line);font-weight:750;">Movimientos de caja del turno</div>' +
              '<div class="table-scroll"><table class="r-table"><thead><tr><th>Hora</th><th>Tipo</th><th>Método</th><th>Descripción</th><th class="num">Monto</th></tr></thead><tbody>' +
              (movs.length ? movs.map((m) =>
                '<tr><td>' + esc(shortDate(m.fecha)) + '</td>' +
                '<td><span class="badge ' + (m.tipo === 'Ingreso' ? 'badge-success' : 'badge-danger') + '">' + esc(m.tipo) + '</span></td>' +
                '<td>' + esc(m.metodo_pago) + '</td><td>' + esc(m.descripcion) + '</td>' +
                '<td class="num"><strong>' + (m.tipo === 'Ingreso' ? '+' : '−') + cop(m.monto) + '</strong></td></tr>'
              ).join('') : '<tr><td colspan="5" style="text-align:center;color:var(--r-muted);padding:24px;">Sin ingresos o salidas manuales en este turno.</td></tr>') +
              '</tbody></table></div></div>'
          ) : '<div class="r-panel empty-state">' + window.rIcon('cash') + '<strong>No hay un turno de caja abierto</strong><span>Abre el turno indicando la base en efectivo para iniciar el control de arqueo.</span></div>'
        ) : (
          '<div class="table-card"><div class="table-scroll"><table class="r-table"><thead><tr><th>Turno</th><th>Cajero</th><th>Apertura</th><th>Cierre</th><th class="num">Base</th>' + (data.es_admin ? '<th class="num">Esperado</th>' : '') + '<th class="num">Real</th>' + (data.es_admin ? '<th class="num">Diferencia</th>' : '') + '<th class="num">Reporte</th></tr></thead><tbody>' +
          (hist.length ? hist.map((h) =>
            '<tr><td>#' + h.id + '</td><td>' + esc(h.cajero) + '</td><td>' + esc(shortDate(h.fecha_apertura)) + '</td><td>' + esc(shortDate(h.fecha_cierre)) + '</td>' +
            '<td class="num">' + cop(h.monto_apertura) + '</td>' +
            (data.es_admin ? '<td class="num">' + cop(h.esperado) + '</td>' : '') +
            '<td class="num">' + cop(h.real) + '</td>' +
            (data.es_admin ? '<td class="num"><span class="badge ' + (Math.abs(h.diferencia) < 1 ? 'badge-success' : (h.diferencia < 0 ? 'badge-danger' : 'badge-warning')) + '">' + cop(h.diferencia) + '</span></td>' : '') +
            '<td class="num"><button type="button" class="r-btn r-btn-sm cj-ver-rep" data-tid="' + h.id + '">Ver</button></td></tr>'
          ).join('') : '<tr><td colspan="9" style="text-align:center;color:var(--r-muted);padding:24px;">Aún no hay turnos registrados.</td></tr>') +
          '</tbody></table></div></div>'
        )) +
      '</div>';

    host.querySelectorAll('[data-cs]').forEach((b) => { b.onclick = () => { state.cajaSubtab = b.dataset.cs; renderCajaView(data); }; });
    const oBtn = document.getElementById('cj-open');
    if (oBtn) oBtn.onclick = async () => {
      const val = await promptModal({ title: 'Abrir turno de caja', label: 'Base inicial en efectivo ($ COP)', value: '100000', confirmLabel: 'Abrir turno', money: true });
      if (val === null) return;
      const res = await api('open_turno', numInput(val));
      toast(res.mensaje || res.error, res.ok ? 'success' : 'error');
      if (res.state) renderCajaView(res.state);
    };
    const mv = async (tipo) => {
      openModal({
        title: tipo === 'Ingreso' ? 'Registrar ingreso extra' : 'Registrar gasto / salida',
        size: 'narrow',
        bodyHtml:
          '<div class="field-group"><label class="field-label" for="mv-m">Monto ($)</label><input id="mv-m" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" placeholder="Ej. 25.000"></div>' +
          '<div class="field-group"><label class="field-label" for="mv-met">Método</label><select id="mv-met" class="r-select"><option>Efectivo</option><option>Nequi</option><option>Daviplata</option><option>Transferencia</option></select></div>' +
          '<div class="field-group"><label class="field-label" for="mv-d">Motivo / Descripción</label><input id="mv-d" class="r-input" placeholder="Ej. Pago hielo, domicilios, propina"></div>',
        footHtml: '<button type="button" class="r-btn" id="mv-c">Cancelar</button><button type="button" class="r-btn r-primary" id="mv-ok">Registrar</button>',
        onMount: () => {
          document.getElementById('mv-c').onclick = closeModal;
          document.getElementById('mv-ok').onclick = async () => {
            const res = await api('add_turno_movimiento', tipo, numInput(document.getElementById('mv-m').value), document.getElementById('mv-d').value.trim(), document.getElementById('mv-met').value);
            toast(res.mensaje || res.error, res.ok ? 'success' : 'error');
            if (res.ok) { closeModal(); renderCajaView(res.state); }
          };
        },
      });
    };
    const ingBtn = document.getElementById('cj-ing'); if (ingBtn) ingBtn.onclick = () => mv('Ingreso');
    const egrBtn = document.getElementById('cj-egr'); if (egrBtn) egrBtn.onclick = () => mv('Egreso');
    const clBtn = document.getElementById('cj-close'); if (clBtn) clBtn.onclick = () => openCloseTurnoModal(data);
    host.querySelectorAll('.cj-ver-rep').forEach((b) => {
      b.onclick = async () => {
        const rep = await api('get_turno_report_text', Number(b.dataset.tid));
        if (rep.ok) showTicketModal('Cierre turno #' + b.dataset.tid, rep.texto, data.whatsapp_dueno || '', 'cierre_turno_' + b.dataset.tid + '.pdf');
      };
    });
  }

  function openCloseTurnoModal(data) {
    const denoms = [100000, 50000, 20000, 10000, 5000, 2000, 1000, 500, 200, 100];
    const esAdminFlag = data.es_admin && data.resumen && !data.resumen.ciego;
    const esperado = esAdminFlag ? Number(data.resumen.esperado_efectivo || 0) : null;

    openModal({
      title: 'Cerrar turno #' + data.turno.id + (esAdminFlag ? '' : ' (Cierre ciego)'),
      size: 'wide',
      bodyHtml:
        '<p style="margin:0;color:var(--r-muted);font-size:13.5px;">Cuenta billetes y monedas o digita el efectivo contado real en caja.</p>' +
        '<div class="form-grid-3">' +
          denoms.map((d) =>
            '<div style="display:flex;align-items:center;gap:8px;"><span style="min-width:74px;font-weight:700;font-size:13px;">' + cop(d) + '</span>' +
            '<input type="number" min="0" class="r-input cj-den" style="min-height:36px;" data-d="' + d + '" placeholder="0"></div>'
          ).join('') +
        '</div>' +
        '<div class="field-group"><label class="field-label" for="cj-real-total">Total efectivo contado real ($)</label><input id="cj-real-total" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="0"></div>' +
        (esAdminFlag ? (
          '<div class="diff-box ok" id="cj-diff-box">' +
            '<span>Esperado: ' + cop(esperado) + '</span>' +
            '<strong id="cj-diff-txt">Diferencia: ' + cop(-esperado) + '</strong>' +
          '</div>'
        ) : '<div class="diff-box"><span>Cierre ciego: el administrador verá la diferencia en el reporte final.</span></div>'),
      footHtml: '<button type="button" class="r-btn" id="cc-c">Cancelar</button><button type="button" class="r-btn r-primary" id="cc-ok">Confirmar cierre de turno</button>',
      onMount: (root) => {
        const totalInp = document.getElementById('cj-real-total');
        const refreshDiff = (val) => {
          if (!esAdminFlag) return;
          const diff = val - esperado;
          const box = document.getElementById('cj-diff-box');
          const txt = document.getElementById('cj-diff-txt');
          box.className = 'diff-box ' + (Math.abs(diff) < 1 ? 'ok' : (diff < 0 ? 'bad' : ''));
          txt.textContent = Math.abs(diff) < 1 ? 'Cuadrada ($0)' : (diff < 0 ? 'Faltante: ' + cop(diff) : 'Sobrante: +' + cop(diff));
        };
        root.querySelectorAll('.cj-den').forEach((inp) => {
          inp.oninput = () => {
            let sum = 0;
            root.querySelectorAll('.cj-den').forEach((x) => { sum += (parseInt(x.value, 10) || 0) * Number(x.dataset.d); });
            totalInp.value = formatCopDigits(sum);
            refreshDiff(sum);
          };
        });
        totalInp.oninput = () => refreshDiff(numInput(totalInp.value));
        document.getElementById('cc-c').onclick = closeModal;
        document.getElementById('cc-ok').onclick = async () => {
          const val = numInput(totalInp.value);
          const r = await api('close_turno', val);
          if (!r.ok) return toast(r.error || 'Error cerrando turno', 'error');
          closeModal();
          renderCajaView(r.state);
          toast('Turno cerrado correctamente', 'success');
          showTicketModal('Resumen de cierre de turno', r.texto_cierre, r.whatsapp_dueno || '', 'cierre_turno.pdf');
        };
      },
    });
  }

  // =========================================================================
  // 3. CRÉDITOS (Fiados + Abonos con saldo resultante en vivo)
  // =========================================================================
  async function loadCreditos() {
    const res = await api('get_creditos');
    if (!res.ok) return toast(res.error, 'error');
    renderCreditosView(res);
  }

  function bindTableSearch(host, selector, key, records, fields, onCount) {
    const input = host.querySelector(selector);
    if (!input) return;
    const body = host.querySelector('tbody');
    const normalize = (text) => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const rows = records.map((record, i) => ({
      row: body.rows[i], text: normalize(fields(record).join(' '))
    }));
    const empty = body.insertRow();
    const cell = empty.insertCell();
    cell.colSpan = body.closest('table').tHead.rows[0].cells.length;
    cell.textContent = 'Sin coincidencias.';
    input.oninput = () => {
      state[key] = input.value;
      const query = normalize(input.value.trim());
      let count = 0;
      for (const { row, text } of rows) {
        row.hidden = !text.includes(query);
        if (!row.hidden) count++;
      }
      empty.hidden = !records.length || count > 0;
      if (onCount) onCount(count);
      body.closest('.table-scroll').scrollTop = 0;
    };
    input.oninput();
  }

  function renderCreditosView(data) {
    const host = document.getElementById('view-creditos');
    if (!host) return;
    const list = data.cuentas || [];

    host.innerHTML =
      '<div class="view-scroll">' +
        '<div class="view-header">' +
          '<h1 class="view-title">Créditos (Fiados)</h1>' +
          '<span class="badge badge-warning" style="font-size:14px;padding:6px 14px;">Por cobrar: ' + cop(data.total_pendiente || 0) + '</span>' +
        '</div>' +
        '<div class="toolbar-row">' +
          '<input id="cr-search" class="r-input" style="max-width:340px;" placeholder="Buscar cliente o teléfono..." value="' + esc(state.credQuery) + '">' +
        '</div>' +
        '<div class="table-card"><div class="table-scroll"><table class="r-table"><thead><tr><th>Cliente</th><th>Teléfono</th><th>Fecha</th><th>Estado</th><th class="num">Total</th><th class="num">Saldo</th><th class="num">Acciones</th></tr></thead><tbody>' +
        (list.length ? list.map((c) =>
          '<tr><td><strong>' + esc(c.cliente_nombre) + '</strong></td><td>' + esc(c.cliente_telefono || '—') + '</td><td>' + esc(shortDate(c.fecha_registro)) + '</td>' +
          '<td><span class="badge ' + (c.estado === 'Pendiente' ? 'badge-warning' : 'badge-success') + '">' + esc(c.estado) + '</span></td>' +
          '<td class="num">' + cop(c.monto_total) + '</td><td class="num"><strong>' + cop(c.saldo_pendiente) + '</strong></td>' +
          '<td class="num"><div class="table-actions">' +
            (c.estado === 'Pendiente' ? '<button type="button" class="r-btn r-btn-sm r-primary cr-abonar" data-id="' + c.id + '">Abonar</button>' : '') +
            '<button type="button" class="icon-btn cr-hist" data-id="' + c.id + '" title="Ver abonos">' + window.rIcon('history', 'icon-sm') + '</button>' +
            (c.estado === 'Pendiente' && c.cliente_telefono ? '<button type="button" class="icon-btn cr-wa" data-id="' + c.id + '" title="Recordar por WhatsApp">' + window.rIcon('whatsapp', 'icon-sm') + '</button>' : '') +
          '</div></td></tr>'
        ).join('') : '<tr><td colspan="7" style="text-align:center;color:var(--r-muted);padding:32px;">No hay créditos registrados.</td></tr>') +
        '</tbody></table></div></div>' +
      '</div>';

    bindTableSearch(host, '#cr-search', 'credQuery', list,
      (c) => [c.cliente_nombre, c.cliente_telefono]);
    host.querySelectorAll('.cr-abonar').forEach((b) => {
      b.onclick = () => {
        const c = data.cuentas.find((x) => x.id === Number(b.dataset.id));
        if (!c) return;
        openModal({
          title: 'Registrar abono — ' + c.cliente_nombre,
          size: 'narrow',
          bodyHtml:
            '<div class="diff-box"><span>Saldo actual</span><strong>' + cop(c.saldo_pendiente) + '</strong></div>' +
            '<div class="field-group"><label class="field-label" for="ab-monto">Importe del abono ($)</label><input id="ab-monto" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="' + formatCopDigits(Math.round(c.saldo_pendiente)) + '"></div>' +
            '<div class="field-group"><label class="field-label" for="ab-met">Método de pago</label><select id="ab-met" class="r-select"><option>Efectivo</option><option>Nequi</option><option>Daviplata</option><option>Transferencia</option></select></div>' +
            '<div class="diff-box ok" id="ab-res-box"><span>Saldo resultante</span><strong id="ab-res-val">$0</strong></div>',
          footHtml: '<button type="button" class="r-btn" id="ab-c">Cancelar</button><button type="button" class="r-btn r-primary" id="ab-ok">Registrar abono</button>',
          onMount: () => {
            const inp = document.getElementById('ab-monto');
            const sync = () => {
              const v = Math.max(0, numInput(inp.value));
              const rem = Math.max(0, c.saldo_pendiente - v);
              document.getElementById('ab-res-val').textContent = cop(rem);
              document.getElementById('ab-res-box').className = 'diff-box ' + (v > c.saldo_pendiente ? 'bad' : 'ok');
            };
            inp.oninput = sync; sync();
            document.getElementById('ab-c').onclick = closeModal;
            document.getElementById('ab-ok').onclick = async () => {
              const r = await api('register_abono', c.id, numInput(inp.value), document.getElementById('ab-met').value);
              toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
              if (r.ok) { closeModal(); renderCreditosView(r.data); }
            };
          },
        });
      };
    });
    host.querySelectorAll('.cr-hist').forEach((b) => {
      b.onclick = async () => {
        const c = data.cuentas.find((x) => x.id === Number(b.dataset.id));
        const r = await api('get_abonos', Number(b.dataset.id));
        if (!r.ok) return;
        openModal({
          title: 'Historial de abonos — ' + (c ? c.cliente_nombre : ''),
          size: 'narrow',
          bodyHtml: (r.abonos && r.abonos.length)
            ? '<table class="r-table"><thead><tr><th>Fecha</th><th>Método</th><th class="num">Monto</th></tr></thead><tbody>' + r.abonos.map((a) => '<tr><td>' + esc(shortDate(a.fecha)) + '</td><td>' + esc(a.metodo_pago) + '</td><td class="num"><strong>' + cop(a.monto) + '</strong></td></tr>').join('') + '</tbody></table>'
            : '<p style="margin:0;color:var(--r-muted);">Aún no hay abonos para esta cuenta.</p>',
        });
      };
    });
    host.querySelectorAll('.cr-wa').forEach((b) => {
      b.onclick = async () => {
        const c = data.cuentas.find((x) => x.id === Number(b.dataset.id));
        if (!c) return;
        const msg = 'Hola ' + c.cliente_nombre + ', te recordamos tu saldo pendiente en ' + (state.config.nombre_empresa || 'Ronda') + ' por ' + cop(c.saldo_pendiente) + '. ¡Gracias!';
        await api('open_whatsapp', c.cliente_telefono, msg);
      };
    });
  }

  // =========================================================================
  // 4. INVENTARIO
  // =========================================================================
  async function loadInventario() {
    const res = await api('get_inventario', '');
    if (!res.ok) return toast(res.error, 'error');
    state.alertasStock = res.alertas_stock || 0;
    window.RondaApp.updateBadges();
    renderInventarioView(res);
  }

  function renderInventarioView(data) {
    const host = document.getElementById('view-inventario');
    if (!host) return;
    const adm = data.es_admin;
    const prods = data.productos || [];

    host.innerHTML =
      '<div class="view-scroll">' +
        '<div class="view-header">' +
          '<h1 class="view-title">Inventario</h1>' +
          '<div class="view-actions">' +
            '<button type="button" class="r-btn r-btn-sm r-primary" id="iv-export-xlsx">' + window.rIcon('download', 'icon-sm') + '<span>Descargar Excel</span></button>' +
            '<button type="button" class="r-btn r-btn-sm" id="iv-export-csv" title="Descargar CSV">CSV</button>' +
            (adm ? (
              '<button type="button" class="r-btn r-btn-sm" id="iv-tpl">Plantilla bar</button>' +
              '<button type="button" class="r-btn r-btn-sm" id="iv-csv">' + window.rIcon('upload', 'icon-sm') + '<span>Importar Excel / CSV</span></button>' +
              '<button type="button" class="r-btn r-btn-sm" id="iv-cats">Categorías</button>' +
              '<button type="button" class="r-btn r-btn-sm" id="iv-combo">Nuevo combo</button>' +
              '<button type="button" class="r-btn r-btn-sm r-primary" id="iv-new">' + window.rIcon('plus', 'icon-sm') + '<span>Nuevo producto</span></button>'
            ) : '<span class="badge badge-neutral">Solo lectura (Cajero)</span>') +
          '</div>' +
        '</div>' +
        '<div class="subtabs">' +
          '<button type="button" class="subtab' + (state.invSubtab === 'productos' ? ' active' : '') + '" data-is="productos">Productos (' + prods.length + ')</button>' +
          '<button type="button" class="subtab' + (state.invSubtab === 'mermas' ? ' active' : '') + '" data-is="mermas">Mermas</button>' +
        '</div>' +
        (state.invSubtab === 'productos' ? (
          '<div class="toolbar-row"><input id="iv-search" class="r-input" style="max-width:360px;" placeholder="Buscar por código, nombre o categoría..." value="' + esc(state.invQuery) + '"></div>' +
          '<div class="table-card"><div class="table-scroll"><table class="r-table"><thead><tr><th>Código</th><th>Producto</th><th>Categoría</th><th>Unidad</th>' + (adm ? '<th class="num">Costo</th>' : '') + '<th class="num">Venta</th><th class="num">Stock</th><th class="num">Acciones</th></tr></thead><tbody>' +
          (prods.length ? prods.map((p) => {
            const st = stockBadgeInfo(p);
            return '<tr><td><code>' + esc(p.codigo || '—') + '</code></td>' +
              '<td><strong>' + esc(p.nombre) + '</strong>' + (p.es_combo ? ' <span class="badge badge-info">Combo</span>' : '') + '</td>' +
              '<td>' + esc(p.categoria) + '</td><td>' + esc(p.unidad_medida) + '</td>' +
              (adm ? '<td class="num">' + cop(p.precio_costo) + '</td>' : '') +
              '<td class="num"><strong>' + cop(p.precio_venta) + '</strong></td>' +
              '<td class="num"><span class="dot ' + st.cls + '"></span> ' + (p.es_combo ? 'Combo' : p.stock + ' / ' + p.stock_minimo) + '</td>' +
              '<td class="num"><div class="table-actions">' +
                '<button type="button" class="icon-btn iv-kardex" data-pid="' + p.id + '" title="Kardex">' + window.rIcon('clock', 'icon-sm') + '</button>' +
                (adm ? (
                  '<button type="button" class="icon-btn iv-edit" data-pid="' + p.id + '" title="Editar">' + window.rIcon('edit', 'icon-sm') + '</button>' +
                  '<button type="button" class="icon-btn iv-merma" data-pid="' + p.id + '" title="Merma">' + window.rIcon('alert', 'icon-sm') + '</button>' +
                  '<button type="button" class="icon-btn danger iv-del" data-pid="' + p.id + '" title="Eliminar">' + window.rIcon('trash', 'icon-sm') + '</button>'
                ) : '') +
              '</div></td></tr>';
          }).join('') : '<tr><td colspan="8" style="text-align:center;color:var(--r-muted);padding:32px;">Sin productos. Usa "Nuevo producto" o "Plantilla bar".</td></tr>') +
          '</tbody></table></div></div>'
        ) : '<div id="iv-mermas-wrap">Cargando mermas…</div>') +
      '</div>';

    host.querySelectorAll('[data-is]').forEach((b) => { b.onclick = () => { state.invSubtab = b.dataset.is; renderInventarioView(data); if (state.invSubtab === 'mermas') loadMermasTable(); }; });
    if (state.invSubtab === 'mermas') loadMermasTable();
    bindTableSearch(host, '#iv-search', 'invQuery', prods,
      (p) => [p.codigo, p.nombre, p.categoria],
      (count) => { host.querySelector('[data-is="productos"]').textContent = 'Productos (' + count + ')'; });
    const expXlsxBtn = document.getElementById('iv-export-xlsx');
    if (expXlsxBtn) {
      expXlsxBtn.onclick = async () => {
        const r = await api('export_inventario_excel', '');
        if (!r.cancelled) toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      };
    }
    const expCsvBtn = document.getElementById('iv-export-csv');
    if (expCsvBtn) {
      expCsvBtn.onclick = async () => {
        const r = await api('export_inventario_csv', '');
        if (!r.cancelled) toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      };
    }
    if (adm) {
      document.getElementById('iv-new').onclick = () => openProductoModal(null, data);
      document.getElementById('iv-cats').onclick = () => openCategoriasModal(data.categorias);
      document.getElementById('iv-combo').onclick = () => openComboModal(prods);
      document.getElementById('iv-tpl').onclick = async () => {
        if (!(await confirmModal({ title: 'Cargar plantilla Estanco / Bar', message: 'Se añadirán productos de ejemplo sin borrar los existentes.' }))) return;
        const r = await api('load_bar_template');
        toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        loadInventario();
      };
      document.getElementById('iv-csv').onclick = async () => {
        const r = await api('import_csv_dialog');
        if (!r.cancelled) { toast(r.mensaje || r.error, r.ok ? 'success' : 'error'); loadInventario(); }
      };
    }
    host.querySelectorAll('.iv-kardex').forEach((b) => {
      b.onclick = async () => {
        const p = prods.find((x) => x.id === Number(b.dataset.pid));
        const r = await api('get_kardex', Number(b.dataset.pid));
        if (!r.ok) return;
        openModal({
          title: 'Kardex — ' + (p ? p.nombre : ''),
          size: 'wide',
          bodyHtml: (r.movimientos && r.movimientos.length)
            ? '<table class="r-table"><thead><tr><th>Fecha</th><th>Tipo</th><th class="num">Cant.</th><th class="num">Antes</th><th class="num">Nuevo</th><th>Motivo</th></tr></thead><tbody>' +
              r.movimientos.map((m) => '<tr><td>' + esc(shortDate(m.fecha)) + '</td><td>' + esc(m.tipo) + '</td><td class="num">' + m.cantidad + '</td><td class="num">' + m.stock_anterior + '</td><td class="num"><strong>' + m.stock_nuevo + '</strong></td><td>' + esc(m.motivo) + '</td></tr>').join('') +
              '</tbody></table>'
            : '<p style="margin:0;color:var(--r-muted);">Sin movimientos registrados.</p>',
        });
      };
    });
    host.querySelectorAll('.iv-edit').forEach((b) => {
      b.onclick = () => {
        const p = prods.find((x) => x.id === Number(b.dataset.pid));
        if (p) openProductoModal(p, data);
      };
    });
    host.querySelectorAll('.iv-merma').forEach((b) => {
      b.onclick = () => {
        const p = prods.find((x) => x.id === Number(b.dataset.pid));
        if (!p) return;
        openModal({
          title: 'Registrar merma — ' + p.nombre,
          size: 'narrow',
          bodyHtml:
            '<div class="field-group"><label class="field-label" for="mr-c">Cantidad perdida en Principal sin lote</label><input id="mr-c" class="r-input" type="number" min="1" value="1"></div>' +
            '<div class="field-group"><label class="field-label" for="mr-m">Motivo</label><input id="mr-m" class="r-input" placeholder="Ej. Botella rota, vencido"></div>',
          footHtml: '<button type="button" class="r-btn" id="mr-x">Cancelar</button><button type="button" class="r-btn r-btn-danger" id="mr-ok">Descontar merma</button>',
          onMount: () => {
            document.getElementById('mr-x').onclick = closeModal;
            document.getElementById('mr-ok').onclick = async () => {
              const r = await api('register_merma', p.id, parseInt(document.getElementById('mr-c').value, 10) || 1, document.getElementById('mr-m').value.trim());
              toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
              if (r.ok) { closeModal(); loadInventario(); }
            };
          },
        });
      };
    });
    host.querySelectorAll('.iv-del').forEach((b) => {
      b.onclick = async () => {
        if (!(await confirmModal({ title: 'Eliminar producto', message: '¿Seguro deseas eliminar este producto del inventario?', danger: true }))) return;
        const r = await api('delete_producto', Number(b.dataset.pid));
        toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        loadInventario();
      };
    });
  }

  async function loadMermasTable() {
    const wrap = document.getElementById('iv-mermas-wrap');
    if (!wrap) return;
    const r = await api('get_mermas');
    const list = (r.ok && r.mermas) || [];
    wrap.innerHTML =
      '<div class="table-card"><div class="table-scroll"><table class="r-table"><thead><tr><th>Fecha</th><th>Producto</th><th class="num">Cantidad</th><th>Motivo</th><th>Usuario</th></tr></thead><tbody>' +
      (list.length ? list.map((m) => '<tr><td>' + esc(shortDate(m.fecha)) + '</td><td><strong>' + esc(m.producto) + '</strong></td><td class="num">' + m.cantidad + '</td><td>' + esc(m.motivo) + '</td><td>' + esc(m.usuario) + '</td></tr>').join('') : '<tr><td colspan="5" style="text-align:center;color:var(--r-muted);padding:24px;">Sin mermas registradas.</td></tr>') +
      '</tbody></table></div></div>';
  }

  function openProductoModal(prod, invData) {
    let imgRuta = prod ? (prod.imagen_ruta || '') : '';
    const cats = invData.categorias || [];
    const provs = invData.proveedores || [];
    openModal({
      title: prod ? 'Editar producto' : 'Nuevo producto',
      size: 'wide',
      bodyHtml:
        '<div class="form-grid-2">' +
          '<div class="field-group"><label class="field-label" for="pr-cod">Código / Barras</label><input id="pr-cod" class="r-input" value="' + esc(prod ? prod.codigo : '') + '"></div>' +
          '<div class="field-group"><label class="field-label" for="pr-nom">Nombre completo</label><input id="pr-nom" class="r-input" value="' + esc(prod ? prod.nombre : '') + '"></div>' +
        '</div>' +
        '<div class="form-grid-3">' +
          '<div class="field-group"><label class="field-label" for="pr-cat">Categoría</label><select id="pr-cat" class="r-select">' + cats.map((c) => '<option ' + (prod && prod.categoria === c.nombre ? 'selected' : '') + '>' + esc(c.nombre) + '</option>').join('') + '<option ' + (!cats.length ? 'selected' : '') + '>General</option></select></div>' +
          '<div class="field-group"><label class="field-label" for="pr-und">Unidad</label><input id="pr-und" class="r-input" value="' + esc(prod ? prod.unidad_medida : 'Unidad') + '"></div>' +
          '<div class="field-group"><label class="field-label" for="pr-prov">Proveedor</label><select id="pr-prov" class="r-select"><option value="">Sin asignar</option>' + provs.map((pr) => '<option value="' + pr.id + '">' + esc(pr.nombre) + '</option>').join('') + '</select></div>' +
        '</div>' +
        '<div class="form-grid-2">' +
          '<div class="field-group"><label class="field-label" for="pr-cost">Precio costo ($)</label><input id="pr-cost" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="' + formatCopDigits(prod ? Math.round(prod.precio_costo) : 0) + '"></div>' +
          '<div class="field-group"><label class="field-label" for="pr-sell">Precio venta ($)</label><input id="pr-sell" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" value="' + formatCopDigits(prod ? Math.round(prod.precio_venta) : '') + '"></div>' +
        '</div>' +
        '<div class="form-grid-2">' +
          '<div class="field-group"><label class="field-label" for="pr-st">Stock total (ajusta Principal sin lote)</label><input id="pr-st" class="r-input" type="number" value="' + (prod ? prod.stock : 0) + '"></div>' +
          '<div class="field-group"><label class="field-label" for="pr-min">Stock mínimo (alerta)</label><input id="pr-min" class="r-input" type="number" value="' + (prod ? prod.stock_minimo : 5) + '"></div>' +
        '</div>' +
        '<div style="display:flex;align-items:center;gap:10px;">' +
          '<button type="button" class="r-btn r-btn-sm" id="pr-pick-img">' + window.rIcon('image', 'icon-sm') + '<span>Elegir foto</span></button>' +
          '<span id="pr-img-lbl" style="font-size:12.5px;color:var(--r-muted);">' + esc(imgRuta ? imgRuta.split(/[\\/]/).pop() : 'Se usará ilustración limpia según categoría') + '</span>' +
        '</div>',
      footHtml: '<button type="button" class="r-btn" id="pr-c">Cancelar</button><button type="button" class="r-btn r-primary" id="pr-ok">Guardar</button>',
      onMount: () => {
        document.getElementById('pr-pick-img').onclick = async () => {
          const r = await api('pick_product_image');
          if (r.ok && r.path) { imgRuta = r.path; document.getElementById('pr-img-lbl').textContent = r.filename; }
        };
        document.getElementById('pr-c').onclick = closeModal;
        document.getElementById('pr-ok').onclick = async () => {
          const r = await api('save_producto', {
            id: prod ? prod.id : 0,
            codigo: document.getElementById('pr-cod').value.trim(),
            nombre: document.getElementById('pr-nom').value.trim(),
            categoria: document.getElementById('pr-cat').value,
            unidad_medida: document.getElementById('pr-und').value.trim(),
            proveedor_id: document.getElementById('pr-prov').value,
            precio_costo: numInput(document.getElementById('pr-cost').value),
            precio_venta: numInput(document.getElementById('pr-sell').value),
            stock: parseInt(document.getElementById('pr-st').value, 10) || 0,
            stock_minimo: parseInt(document.getElementById('pr-min').value, 10) || 0,
            imagen_ruta: imgRuta,
          });
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok) { closeModal(); loadInventario(); }
        };
      },
    });
  }

  function openCategoriasModal(cats) {
    openModal({
      title: 'Categorías',
      size: 'narrow',
      bodyHtml:
        '<div style="display:flex;gap:8px;"><input id="ct-new" class="r-input" placeholder="Nueva categoría"><button type="button" class="r-btn r-primary" id="ct-add">Añadir</button></div>' +
        '<div style="display:grid;gap:6px;">' + (cats || []).map((c) =>
          '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 12px;border:1px solid var(--r-line);border-radius:10px;">' +
          '<strong>' + esc(c.nombre) + '</strong>' +
          '<button type="button" class="icon-btn danger ct-del" data-cid="' + c.id + '">' + window.rIcon('trash', 'icon-sm') + '</button></div>'
        ).join('') + '</div>',
      onMount: (root) => {
        document.getElementById('ct-add').onclick = async () => {
          const r = await api('add_categoria', document.getElementById('ct-new').value.trim());
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok) { closeModal(); loadInventario(); }
        };
        root.querySelectorAll('.ct-del').forEach((b) => {
          b.onclick = async () => {
            await api('delete_categoria', Number(b.dataset.cid));
            closeModal(); loadInventario();
          };
        });
      },
    });
  }

  function openComboModal(prods) {
    const simpleProds = prods.filter((p) => !p.es_combo);
    const chosen = [];
    openModal({
      title: 'Nuevo combo / cubeta',
      size: 'wide',
      bodyHtml:
        '<div class="form-grid-2">' +
          '<div class="field-group"><label class="field-label" for="cb-nom">Nombre del combo</label><input id="cb-nom" class="r-input" placeholder="Ej. Cubeta 6 Club Colombia"></div>' +
          '<div class="field-group"><label class="field-label" for="cb-pre">Precio de venta ($)</label><input id="cb-pre" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" placeholder="32.000"></div>' +
        '</div>' +
        '<div style="display:flex;gap:8px;"><select id="cb-prod" class="r-select">' + simpleProds.map((p) => '<option value="' + p.id + '">' + esc(p.nombre) + '</option>').join('') + '</select>' +
        '<input id="cb-qty" type="number" min="1" value="6" class="r-input" style="max-width:90px;"><button type="button" class="r-btn" id="cb-add">Agregar</button></div>' +
        '<div id="cb-list" style="display:grid;gap:6px;"></div>',
      footHtml: '<button type="button" class="r-btn" id="cb-c">Cancelar</button><button type="button" class="r-btn r-primary" id="cb-ok">Crear combo</button>',
      onMount: () => {
        const render = () => {
          document.getElementById('cb-list').innerHTML = chosen.map((c, i) => '<div class="diff-box"><span>' + c.cantidad + '× ' + esc(c.nombre) + '</span><button type="button" class="icon-btn danger cb-rm" data-i="' + i + '">' + window.rIcon('x', 'icon-sm') + '</button></div>').join('');
          document.querySelectorAll('.cb-rm').forEach((b) => { b.onclick = () => { chosen.splice(Number(b.dataset.i), 1); render(); }; });
        };
        document.getElementById('cb-add').onclick = () => {
          const id = Number(document.getElementById('cb-prod').value);
          const p = simpleProds.find((x) => x.id === id);
          if (!p) return;
          const cantidad = Number(document.getElementById('cb-qty').value);
          if (!Number.isSafeInteger(cantidad) || cantidad < 1) return toast('Indica una cantidad entera positiva.', 'warning');
          const previo = chosen.find(c => c.id === id);
          if (previo) previo.cantidad += cantidad;
          else chosen.push({id, nombre:p.nombre, cantidad});
          render();
        };
        document.getElementById('cb-c').onclick = closeModal;
        document.getElementById('cb-ok').onclick = async event => {
          const button = event.currentTarget;
          if (button.disabled) return;
          button.disabled = true;
          const r = await api('create_combo', { nombre: document.getElementById('cb-nom').value.trim(), precio_venta: numInput(document.getElementById('cb-pre').value), componentes: chosen });
          button.disabled = false;
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok) { closeModal(); loadInventario(); }
        };
      },
    });
  }

  // =========================================================================
  // 5. HISTORIAL DE VENTAS
  // =========================================================================
  async function loadHistorial() {
    if (state.histFilter !== 'Fecha específica') state.histDate = '';
    else if (!state.histDate) {
      const now = new Date();
      state.histDate = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    }
    const res = await api('get_reportes', state.histFilter, state.histDate);
    if (!res.ok) return toast(res.error, 'error');
    renderHistorialView(res);
  }

  function renderHistorialView(data) {
    const host = document.getElementById('view-historial');
    if (!host) return;
    const r = data.resumen || {};
    const adm = data.es_admin;
    const ventas = data.ventas || [];

    host.innerHTML =
      '<div class="view-scroll">' +
        '<div class="view-header">' +
          '<h1 class="view-title">Historial</h1>' +
          '<div class="view-actions">' +
            '<button type="button" class="r-btn r-primary r-btn-sm" id="hs-productos">Desglose por producto</button>' +
            '<button type="button" class="r-btn r-btn-sm" id="hs-corte">Corte hoy</button>' +
            (adm ? (
              '<button type="button" class="r-btn r-btn-sm" id="hs-csv">CSV</button>' +
              '<button type="button" class="r-btn r-btn-sm" id="hs-pdf">PDF</button>' +
              '<button type="button" class="r-btn r-btn-sm" id="hs-bak">' + window.rIcon('database', 'icon-sm') + '<span>Respaldo BD</span></button>'
            ) : '') +
          '</div>' +
        '</div>' +
        '<div class="toolbar-row">' +
          '<div class="toolbar-group">' +
            '<select id="hs-filter" class="r-select" style="width:170px;">' +
              ['Hoy', 'Ayer', 'Esta semana', 'Este mes', 'Todo', 'Fecha específica'].map((f) => '<option ' + (state.histFilter === f ? 'selected' : '') + '>' + f + '</option>').join('') +
            '</select>' +
            (state.histFilter === 'Fecha específica' ? '<input id="hs-date" type="date" class="r-input" style="width:170px;" value="' + esc(state.histDate) + '">' : '') +
          '</div>' +
        '</div>' +
        '<div class="kpi-grid">' +
          '<div class="kpi-card"><div class="kpi-label">Total ingresos</div><div class="kpi-value">' + cop(r.total || 0) + '</div><div class="kpi-sub">' + (r.cant || 0) + ' líneas de venta</div></div>' +
          '<div class="kpi-card"><div class="kpi-label">Efectivo</div><div class="kpi-value">' + cop(r.efe || 0) + '</div><div class="kpi-sub">En caja</div></div>' +
          '<div class="kpi-card"><div class="kpi-label">Digital / Bancos</div><div class="kpi-value">' + cop(r.tra || 0) + '</div><div class="kpi-sub">Nequi, Daviplata, Datáfono</div></div>' +
          (adm ? '<div class="kpi-card"><div class="kpi-label">Utilidad estimada</div><div class="kpi-value">' + cop(r.utilidad || 0) + '</div><div class="kpi-sub">Según costos cargados</div></div>' : '') +
        '</div>' +
        '<div class="table-card"><div class="table-scroll"><table class="r-table"><thead><tr><th>Fecha</th><th>Ticket</th><th>Producto</th><th class="num">Cant.</th><th>Método</th><th>Cliente</th><th class="num">Total</th><th class="num">Acciones</th></tr></thead><tbody>' +
        (ventas.length ? ventas.map((v) =>
          '<tr><td>' + esc(shortDate(v.fecha)) + '</td><td><code>' + esc(v.ticket_grupo || '#' + v.id) + '</code></td>' +
          '<td><strong>' + esc(v.nombre) + '</strong>' + (v.es_cortesia ? ' <span class="badge badge-info">Cortesía</span>' : '') + '</td>' +
          '<td class="num">' + v.cantidad + '</td><td>' + esc(v.metodo_pago) + '</td><td>' + esc(v.cliente_nombre || v.mesa_nombre || '—') + '</td>' +
          '<td class="num"><strong>' + cop(v.total) + '</strong></td>' +
          '<td class="num"><div class="table-actions">' +
            '<button type="button" class="icon-btn hs-rep" data-vid="' + v.id + '" data-tg="' + esc(v.ticket_grupo) + '" title="Ver comprobante">' + window.rIcon('receipt', 'icon-sm') + '</button>' +
            (adm ? (
              '<button type="button" class="icon-btn hs-ret" data-vid="' + v.id + '" data-max="' + v.cantidad + '" title="Devolución parcial">' + window.rIcon('undo', 'icon-sm') + '</button>' +
              '<button type="button" class="icon-btn danger hs-void" data-vid="' + v.id + '" title="Anular venta">' + window.rIcon('trash', 'icon-sm') + '</button>'
            ) : '') +
          '</div></td></tr>'
        ).join('') : '<tr><td colspan="8" style="text-align:center;color:var(--r-muted);padding:32px;">Sin ventas para el filtro seleccionado.</td></tr>') +
        '</tbody></table></div></div>' +
      '</div>';

    document.getElementById('hs-filter').onchange = (e) => { state.histFilter = e.target.value; loadHistorial(); };
    const dt = document.getElementById('hs-date');
    if (dt) dt.onchange = () => { state.histDate = dt.value; loadHistorial(); };
    document.getElementById('hs-productos').onclick = async () => {
      const periodo = state.histDate || state.histFilter;
      const x = await api('get_desglose_productos', state.histFilter, state.histDate);
      if (!x.ok) return toast(x.error || 'No se pudo cargar el desglose', 'error');
      showTicketModal('Desglose por producto · ' + periodo, x.texto, x.whatsapp_dueno || '',
        'productos_' + periodo.replace(/ /g, '_') + '.pdf');
    };
    document.getElementById('hs-corte').onclick = async () => {
      const c = await api('get_corte_hoy_text');
      if (c.ok) showTicketModal('Corte de hoy', c.texto, c.whatsapp_dueno || '', 'corte_hoy.pdf');
    };
    if (adm) {
      document.getElementById('hs-csv').onclick = async () => { const x = await api('export_report_csv', state.histFilter, state.histDate); if (!x.cancelled) toast(x.mensaje || x.error, x.ok ? 'success' : 'error'); };
      document.getElementById('hs-pdf').onclick = async () => { const x = await api('export_report_pdf', state.histFilter, state.histDate); if (!x.cancelled) toast(x.mensaje || x.error, x.ok ? 'success' : 'error'); };
      document.getElementById('hs-bak').onclick = async () => { const x = await api('backup_db'); if (!x.cancelled) toast(x.mensaje || x.error, x.ok ? 'success' : 'error'); };
    }
    host.querySelectorAll('.hs-rep').forEach((b) => {
      b.onclick = async () => {
        const x = await api('reprint_sale_ticket', Number(b.dataset.vid), b.dataset.tg || '');
        if (x.ok) showTicketModal('Copia de comprobante', x.texto);
      };
    });
    host.querySelectorAll('.hs-ret').forEach((b) => {
      b.onclick = async () => {
        const v = await promptModal({ title: 'Devolución parcial', label: 'Unidades a devolver (máx ' + b.dataset.max + ')', value: '1', type: 'number', confirmLabel: 'Procesar' });
        if (!v) return;
        const x = await api('partial_return', Number(b.dataset.vid), parseInt(v, 10) || 1);
        toast(x.mensaje || x.error, x.ok ? 'success' : 'error');
        if (x.ok) loadHistorial();
      };
    });
    host.querySelectorAll('.hs-void').forEach((b) => {
      b.onclick = async () => {
        if (!(await confirmModal({ title: 'Anular venta', message: 'Se devolverán las unidades al inventario. ¿Continuar?', danger: true }))) return;
        const x = await api('void_sale', Number(b.dataset.vid));
        toast(x.mensaje || x.error, x.ok ? 'success' : 'error');
        if (x.ok) loadHistorial();
      };
    });
  }

  // =========================================================================
  // 6. PROVEEDORES Y COMPRAS (Unidad o Canasta/Caja)
  // =========================================================================
  async function loadProveedores() {
    const res = await api('get_proveedores', state.provQuery || '');
    if (!res.ok) return toast(res.error, 'error');
    renderProveedoresView(res);
  }

  function renderProveedoresView(data) {
    const host = document.getElementById('view-proveedores');
    if (!host) return;
    const adm = data.es_admin;
    const provs = data.proveedores || [];
    const compras = data.compras || [];

    host.innerHTML =
      '<div class="view-scroll">' +
        '<div class="view-header">' +
          '<h1 class="view-title">Proveedores</h1>' +
          '<div class="view-actions">' +
            (adm ? (
              '<button type="button" class="r-btn r-btn-sm" id="pv-compra">' + window.rIcon('box', 'icon-sm') + '<span>Registrar compra</span></button>' +
              '<button type="button" class="r-btn r-btn-sm r-primary" id="pv-new">' + window.rIcon('plus', 'icon-sm') + '<span>Nuevo proveedor</span></button>'
            ) : '') +
          '</div>' +
        '</div>' +
        '<div class="subtabs">' +
          '<button type="button" class="subtab' + (state.provSubtab === 'proveedores' ? ' active' : '') + '" data-ps="proveedores">Directorio (' + provs.length + ')</button>' +
          '<button type="button" class="subtab' + (state.provSubtab === 'compras' ? ' active' : '') + '" data-ps="compras">Historial de compras (' + compras.length + ')</button>' +
        '</div>' +
        (state.provSubtab === 'proveedores' ? (
          '<div class="table-card"><div class="table-scroll"><table class="r-table"><thead><tr><th>Proveedor</th><th>Contacto</th><th>Teléfono</th><th>Correo</th><th>Dirección</th><th class="num">Acciones</th></tr></thead><tbody>' +
          (provs.length ? provs.map((p) =>
            '<tr><td><strong>' + esc(p.nombre) + '</strong></td><td>' + esc(p.contacto || '—') + '</td><td>' + esc(p.telefono || '—') + '</td><td>' + esc(p.email || '—') + '</td><td>' + esc(p.direccion || '—') + '</td>' +
            '<td class="num"><div class="table-actions">' +
              (p.telefono ? '<button type="button" class="icon-btn pv-wa" data-tel="' + esc(p.telefono) + '" title="WhatsApp">' + window.rIcon('whatsapp', 'icon-sm') + '</button>' : '') +
              (adm ? '<button type="button" class="icon-btn pv-edit" data-id="' + p.id + '">' + window.rIcon('edit', 'icon-sm') + '</button><button type="button" class="icon-btn danger pv-del" data-id="' + p.id + '">' + window.rIcon('trash', 'icon-sm') + '</button>' : '') +
            '</div></td></tr>'
          ).join('') : '<tr><td colspan="6" style="text-align:center;color:var(--r-muted);padding:32px;">Aún no tienes proveedores registrados.</td></tr>') +
          '</tbody></table></div></div>'
        ) : (
          '<div class="table-card"><div class="table-scroll"><table class="r-table"><thead><tr><th>Fecha</th><th>Proveedor</th><th>Notas</th><th>Usuario</th><th class="num">Total</th><th class="num">Detalle</th></tr></thead><tbody>' +
          (compras.length ? compras.map((c) =>
            '<tr><td>' + esc(shortDate(c.fecha)) + '</td><td><strong>' + esc(c.proveedor) + '</strong>' + (c.forma ? '<br><small>' + esc(c.forma) + (c.saldo > 0 ? ' · Pendiente ' + cop(c.saldo) + ' · Vence ' + esc(c.vencimiento) : ' · Pagada') + '</small>' : '') + '</td><td>' + esc(c.notas || '—') + '</td><td>' + esc(c.usuario) + '</td><td class="num"><strong>' + cop(c.total) + '</strong></td>' +
            '<td class="num"><button type="button" class="r-btn r-btn-sm pv-det" data-id="' + c.id + '">Ver</button></td></tr>'
          ).join('') : '<tr><td colspan="6" style="text-align:center;color:var(--r-muted);padding:32px;">Sin compras registradas.</td></tr>') +
          '</tbody></table></div></div>'
        )) +
      '</div>';

    host.querySelectorAll('[data-ps]').forEach((b) => { b.onclick = () => { state.provSubtab = b.dataset.ps; renderProveedoresView(data); }; });
    if (adm) {
      document.getElementById('pv-new').onclick = () => openProveedorModal(null);
      document.getElementById('pv-compra').onclick = () => openCompraModal(data);
    }
    host.querySelectorAll('.pv-wa').forEach((b) => { b.onclick = () => api('open_whatsapp', b.dataset.tel, 'Hola, te escribo desde ' + (state.config.nombre_empresa || 'Ronda') + '.'); });
    host.querySelectorAll('.pv-edit').forEach((b) => {
      b.onclick = () => { const p = provs.find((x) => x.id === Number(b.dataset.id)); if (p) openProveedorModal(p); };
    });
    host.querySelectorAll('.pv-del').forEach((b) => {
      b.onclick = async () => {
        if (!(await confirmModal({ title: 'Eliminar proveedor', message: '¿Eliminar este proveedor?', danger: true }))) return;
        const r = await api('delete_proveedor', Number(b.dataset.id));
        toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        loadProveedores();
      };
    });
    host.querySelectorAll('.pv-det').forEach((b) => {
      b.onclick = async () => {
        const r = await api('get_compra_detail', Number(b.dataset.id));
        if (!r.ok) return;
        openModal({
          title: 'Detalle de compra #' + b.dataset.id,
          size: 'narrow',
          bodyHtml: '<table class="r-table"><thead><tr><th>Producto</th><th class="num">Unds</th><th class="num">Costo c/u</th><th class="num">Total</th></tr></thead><tbody>' +
            (r.items || []).map((i) => '<tr><td>' + esc(i.producto) + '</td><td class="num">' + i.cantidad + '</td><td class="num">' + cop(i.precio_unitario) + '</td><td class="num"><strong>' + cop(i.total) + '</strong></td></tr>').join('') +
            '</tbody></table>',
        });
      };
    });
  }

  function openProveedorModal(p) {
    openModal({
      title: p ? 'Editar proveedor' : 'Nuevo proveedor',
      size: 'narrow',
      bodyHtml:
        '<div class="field-group"><label class="field-label" for="pm-nom">Nombre / Distribuidora</label><input id="pm-nom" class="r-input" value="' + esc(p ? p.nombre : '') + '"></div>' +
        '<div class="form-grid-2">' +
          '<div class="field-group"><label class="field-label" for="pm-con">Contacto</label><input id="pm-con" class="r-input" value="' + esc(p ? p.contacto : '') + '"></div>' +
          '<div class="field-group"><label class="field-label" for="pm-tel">Teléfono</label><input id="pm-tel" class="r-input" value="' + esc(p ? p.telefono : '') + '"></div>' +
        '</div>' +
        '<div class="field-group"><label class="field-label" for="pm-em">Correo</label><input id="pm-em" class="r-input" value="' + esc(p ? p.email : '') + '"></div>' +
        '<div class="field-group"><label class="field-label" for="pm-dir">Dirección</label><input id="pm-dir" class="r-input" value="' + esc(p ? p.direccion : '') + '"></div>',
      footHtml: '<button type="button" class="r-btn" id="pm-c">Cancelar</button><button type="button" class="r-btn r-primary" id="pm-ok">Guardar</button>',
      onMount: () => {
        document.getElementById('pm-c').onclick = closeModal;
        document.getElementById('pm-ok').onclick = async () => {
          const r = await api('save_proveedor', {
            id: p ? p.id : 0,
            nombre: document.getElementById('pm-nom').value.trim(),
            contacto: document.getElementById('pm-con').value.trim(),
            telefono: document.getElementById('pm-tel').value.trim(),
            email: document.getElementById('pm-em').value.trim(),
            direccion: document.getElementById('pm-dir').value.trim(),
            notas: '',
          });
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok) { closeModal(); loadProveedores(); }
        };
      },
    });
  }

  async function openCompraModal(data) {
    const bodegas = await api('bodegas','catalogo');
    if (!bodegas.ok) return toast(bodegas.error,'error');
    if (!data.proveedores.length) return toast('Crea primero un proveedor', 'warning');
    const items = [];
    openModal({
      title: 'Registrar compra (Unidad o Canasta/Caja)',
      size: 'wide',
      bodyHtml:
        '<div class="form-grid-2">' +
          '<div class="field-group"><label class="field-label" for="cp-prov">Proveedor</label><select id="cp-prov" class="r-select">' + data.proveedores.map((p) => '<option value="' + p.id + '">' + esc(p.nombre) + '</option>').join('') + '</select></div>' +
          '<div class="field-group"><label class="field-label" for="cp-not">Factura / Notas</label><input id="cp-not" class="r-input" placeholder="Ej. Remisión 452"></div>' +
        '</div>' +
        '<div class="form-grid-3" style="align-items:end;">' +
          '<div class="field-group"><label class="field-label" for="cp-prod">Producto</label><select id="cp-prod" class="r-select">' + data.productos.filter((p) => !p.es_combo).map((p) => '<option value="' + p.id + '">' + esc(p.nombre) + '</option>').join('') + '</select></div>' +
          '<div class="form-grid-2"><div class="field-group"><label class="field-label" for="cp-cnt">Cant. cajas/und</label><input id="cp-cnt" type="number" min="1" value="1" class="r-input"></div><div class="field-group"><label class="field-label" for="cp-mul">Und × caja</label><input id="cp-mul" type="number" min="1" value="1" class="r-input"></div></div>' +
          '<div style="display:flex;gap:6px;"><input id="cp-cos" class="r-input" type="text" inputmode="numeric" autocomplete="off" data-money="1" placeholder="Costo total línea"><button type="button" class="r-btn" id="cp-add">Añadir</button></div>' +
        '</div>' +
        window.RondaBodegas.fields(bodegas.bodegas) +
        window.RondaDocs.paymentFields() +
        '<div id="cp-items" style="display:grid;gap:6px;"></div>' +
        '<div class="diff-box ok"><span>Total compra</span><strong id="cp-total">$0</strong></div>',
      footHtml: '<button type="button" class="r-btn" id="cp-c">Cancelar</button><button type="button" class="r-btn r-primary" id="cp-ok">Registrar ingreso de stock</button>',
      onMount: () => {
        const render = () => {
          const sum = items.reduce((a, x) => a + x.cantidad * x.precio_unitario, 0);
          document.getElementById('cp-total').textContent = cop(sum);
          window.RondaDocs.bindPayment(sum);
          window.RondaBodegas.lines(items);
          document.getElementById('cp-items').innerHTML = items.map((x, i) => '<div class="diff-box"><span>' + x.cantidad + ' und × ' + esc(x.nombre) + ' (' + cop(x.precio_unitario) + ' c/u)</span><button type="button" class="icon-btn danger cp-rm" data-i="' + i + '">' + window.rIcon('x', 'icon-sm') + '</button></div>').join('');
          document.querySelectorAll('.cp-rm').forEach((b) => { b.onclick = () => { items.splice(Number(b.dataset.i), 1); render(); }; });
        };
        render();
        document.getElementById('cp-add').onclick = () => {
          const pid = Number(document.getElementById('cp-prod').value);
          const p = data.productos.find((x) => x.id === pid);
          if (!p) return;
          const cnt = Math.max(1, parseInt(document.getElementById('cp-cnt').value, 10) || 1);
          const mul = Math.max(1, parseInt(document.getElementById('cp-mul').value, 10) || 1);
          const totalLine = numInput(document.getElementById('cp-cos').value);
          const unds = cnt * mul;
          items.push({ id: pid, nombre: p.nombre, cantidad: unds, precio_unitario: totalLine > 0 ? totalLine / unds : Number(p.precio_costo || 0) });
          render();
        };
        document.getElementById('cp-c').onclick = closeModal;
        document.getElementById('cp-ok').onclick = async () => {
          const guardar = document.getElementById('cp-ok');
          if (guardar.disabled) return;
          guardar.disabled = true;
          const r = await api('register_compra', { ...window.RondaDocs.payment(), ...window.RondaBodegas.receipt(items), proveedor_id: Number(document.getElementById('cp-prov').value), notas: document.getElementById('cp-not').value.trim(), items });
          guardar.disabled = false;
          toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
          if (r.ok) { closeModal(); loadProveedores(); }
        };
      },
    });
  }

  // =========================================================================
  // 7. ANALÍTICAS (Gráficos SVG GPU accesibles con hatch patterns)
  // =========================================================================
  async function loadAnaliticas() {
    const res = await api('get_analytics', state.analyticsFilter, state.analyticsDate);
    if (!res.ok) return toast(res.error, 'error');
    renderAnaliticasView(res);
  }

  function buildLineSvg(serie) {
    const W = 620, H = 250, padL = 74, padR = 20, padT = 22, padB = 34;
    const maxVal = Math.max(...serie.map((s) => s.total), 1);
    const niceMax = Math.ceil(maxVal / 10000) * 10000 || 10000;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const pts = serie.map((s, i) => {
      const x = serie.length === 1 ? padL + plotW / 2 : padL + (i / (serie.length - 1)) * plotW;
      const y = padT + plotH - (s.total / niceMax) * plotH;
      return { x, y, ...s };
    });
    const grid = [0, 0.25, 0.5, 0.75, 1].map((t) => {
      const y = padT + plotH - t * plotH;
      return '<line x1="' + padL + '" y1="' + y + '" x2="' + (W - padR) + '" y2="' + y + '" stroke="var(--r-line)" stroke-dasharray="' + (t === 0 ? 'none' : '4 4') + '"/>' +
        '<text x="' + (padL - 8) + '" y="' + (y + 4) + '" text-anchor="end" fill="var(--r-muted)" font-size="11" font-family="var(--r-font)">' + cop(niceMax * t) + '</text>';
    }).join('');
    const poly = pts.map((p) => p.x + ',' + p.y).join(' ');
    const area = pts.length > 1 ? 'M' + pts[0].x + ',' + (padT + plotH) + ' L' + pts.map((p) => p.x + ',' + p.y).join(' L') + ' L' + pts[pts.length - 1].x + ',' + (padT + plotH) + ' Z' : '';
    const dots = pts.map((p) =>
      '<circle cx="' + p.x + '" cy="' + p.y + '" r="5" fill="var(--r-gold)" stroke="var(--r-coal)" stroke-width="1.8"><title>' + esc(p.fecha) + ': ' + cop(p.total) + '</title></circle>' +
      '<text x="' + p.x + '" y="' + (H - 12) + '" text-anchor="middle" fill="var(--r-muted)" font-size="11">' + esc(p.label) + '</text>'
    ).join('');
    return '<svg class="chart-svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Ventas por día en pesos colombianos">' +
      '<defs><linearGradient id="rg-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#FFAD00" stop-opacity="0.32"/><stop offset="100%" stop-color="#FFAD00" stop-opacity="0.02"/></linearGradient></defs>' +
      grid +
      (area ? '<path d="' + area + '" fill="url(#rg-area)"/>' : '') +
      (pts.length > 1 ? '<polyline points="' + poly + '" fill="none" stroke="#EE9400" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>' : '') +
      dots + '</svg>';
  }

  function buildPaymentBarsSvg(metodos) {
    const active = metodos.filter((m) => m.total > 0);
    if (!active.length) return '';
    const W = 440, rowH = 38, H = Math.max(120, active.length * rowH + 28);
    const maxV = Math.max(...active.map((m) => m.total), 1);
    const patterns = ['solid', 'hatch1', 'hatch2', 'dots', 'hatch3', 'grid'];
    const colors = ['#FFAD00', '#2459A2', '#11683D', '#8A4800', '#535863', '#B4232B'];

    const defs =
      '<defs>' +
        '<pattern id="pt-hatch1" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" fill="#2459A2" opacity="0.2"/><line x1="0" y1="0" x2="0" y2="8" stroke="#2459A2" stroke-width="3"/></pattern>' +
        '<pattern id="pt-hatch2" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect width="8" height="8" fill="#11683D" opacity="0.22"/><line x1="0" y1="0" x2="0" y2="8" stroke="#11683D" stroke-width="3"/></pattern>' +
        '<pattern id="pt-dots" width="8" height="8" patternUnits="userSpaceOnUse"><rect width="8" height="8" fill="#8A4800" opacity="0.18"/><circle cx="4" cy="4" r="2" fill="#8A4800"/></pattern>' +
        '<pattern id="pt-hatch3" width="6" height="6" patternUnits="userSpaceOnUse"><rect width="6" height="6" fill="#535863" opacity="0.2"/><line x1="0" y1="3" x2="6" y2="3" stroke="#535863" stroke-width="2"/></pattern>' +
        '<pattern id="pt-grid" width="8" height="8" patternUnits="userSpaceOnUse"><rect width="8" height="8" fill="#B4232B" opacity="0.16"/><path d="M8 0H0V8" fill="none" stroke="#B4232B" stroke-width="1.6"/></pattern>' +
      '</defs>';

    const rows = active.map((m, i) => {
      const y = 14 + i * rowH;
      const bw = Math.max(8, (m.total / maxV) * 210);
      const fill = i === 0 ? colors[0] : 'url(#pt-' + patterns[i % patterns.length] + ')';
      return '<text x="0" y="' + (y + 18) + '" fill="var(--r-ink)" font-size="13" font-weight="650">' + esc(m.metodo) + '</text>' +
        '<rect x="115" y="' + (y + 4) + '" width="210" height="20" rx="6" fill="var(--r-soft)"/>' +
        '<rect x="115" y="' + (y + 4) + '" width="' + bw + '" height="20" rx="6" fill="' + fill + '" stroke="' + colors[i % colors.length] + '" stroke-width="1"/>' +
        '<text x="434" y="' + (y + 18) + '" text-anchor="end" fill="var(--r-ink)" font-size="12.5" font-weight="750">' + cop(m.total) + '</text>';
    }).join('');
    return '<svg class="chart-svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Ingresos por método de pago">' + defs + rows + '</svg>';
  }

  function renderAnaliticasView(data) {
    const host = document.getElementById('view-analiticas');
    if (!host) return;
    const r = data.resumen || {};
    const top = data.top || [];
    const maxTop = top.length ? Math.max(...top.map((t) => t.unidades), 1) : 1;

    host.innerHTML =
      '<div class="view-scroll">' +
        '<div class="view-header">' +
          '<h1 class="view-title">Analíticas</h1>' +
          '<div class="view-actions">' +
            '<span class="badge badge-neutral">Periodo: ' + esc(data.filtro) + ' · Moneda: COP ($)</span>' +
            '<select id="an-filter" class="r-select" style="width:160px;">' +
              ['Hoy', 'Ayer', 'Esta semana', 'Este mes', 'Todo'].map((f) => '<option ' + (state.analyticsFilter === f ? 'selected' : '') + '>' + f + '</option>').join('') +
            '</select>' +
          '</div>' +
        '</div>' +
        '<div class="kpi-grid">' +
          '<div class="kpi-card"><div class="kpi-label">Ingresos totales</div><div class="kpi-value">' + cop(r.total || 0) + '</div><div class="kpi-sub">' + (r.cant || 0) + ' registros</div></div>' +
          '<div class="kpi-card"><div class="kpi-label">Propinas</div><div class="kpi-value">' + cop(r.propinas || 0) + '</div></div>' +
          '<div class="kpi-card"><div class="kpi-label">Descuentos</div><div class="kpi-value">' + cop(r.descuentos || 0) + '</div></div>' +
          (data.es_admin ? '<div class="kpi-card"><div class="kpi-label">Utilidad estimada</div><div class="kpi-value">' + cop(r.utilidad || 0) + '</div></div>' : '') +
        '</div>' +
        (data.has_data ? (
          '<div class="charts-grid">' +
            '<div class="r-panel chart-card"><h3 class="chart-title">Evolución de ventas</h3><p class="chart-sub">Eje vertical en pesos colombianos desde $0</p>' + buildLineSvg(data.serie || []) + '</div>' +
            '<div class="r-panel chart-card"><h3 class="chart-title">Por método de pago</h3><p class="chart-sub">Etiquetas y tramas diferenciadas para accesibilidad</p>' + buildPaymentBarsSvg(data.metodos || []) + '</div>' +
          '</div>' +
          '<div class="r-panel chart-card"><h3 class="chart-title">Top 5 más vendidos (unidades)</h3><p class="chart-sub">Conteo entero de unidades salidas en el periodo</p>' +
            '<div class="top-list">' + top.map((t, i) =>
              '<div class="top-item"><span class="top-rank">' + (i + 1) + '</span><div><strong>' + esc(t.nombre) + '</strong><div class="top-bar-track"><div class="top-bar-fill" style="width:' + Math.round((t.unidades / maxTop) * 100) + '%"></div></div></div><strong>' + t.unidades + ' und</strong></div>'
            ).join('') + '</div></div>'
        ) : '<div class="r-panel chart-empty">' + window.rIcon('trend') + '<h3 style="margin:8px 0 4px;">Sin datos para este periodo</h3><p style="margin:0;">No hay ventas registradas en "' + esc(data.filtro) + '". Prueba seleccionando "Este mes" o "Todo".</p></div>') +
      '</div>';

    document.getElementById('an-filter').onchange = (e) => { state.analyticsFilter = e.target.value; loadAnaliticas(); };
  }

  // =========================================================================
  // 8. AJUSTES Y USUARIOS (Solo Administrador)
  // =========================================================================
  async function loadAjustes() {
    if (!esAdmin()) {
      document.getElementById('view-ajustes').innerHTML = '<div class="view-scroll"><div class="r-panel empty-state">' + window.rIcon('shield') + '<strong>Acceso restringido</strong><span>Solo un Administrador puede editar los ajustes y usuarios.</span></div></div>';
      return;
    }
    const res = await api('get_config_panel');
    if (!res.ok) return toast(res.error, 'error');
    renderAjustesView(res);
  }

  function renderAjustesView(data) {
    const host = document.getElementById('view-ajustes');
    if (!host) return;
    const c = data.config || {};
    const users = data.users || [];
    const printers = data.printers || [];
    const lic = data.licencia || {};

    host.innerHTML =
      '<div class="view-scroll">' +
        '<div class="view-header"><h1 class="view-title">Ajustes y usuarios</h1><span class="badge badge-neutral">Ronda v' + esc(data.version || '2.0.0') + '</span></div>' +
        '<div class="subtabs">' +
          '<button type="button" class="subtab' + (state.ajustesSubtab === 'negocio' ? ' active' : '') + '" data-as="negocio">Negocio e impresora</button>' +
          '<button type="button" class="subtab' + (state.ajustesSubtab === 'usuarios' ? ' active' : '') + '" data-as="usuarios">Usuarios (' + users.length + ')</button>' +
          '<button type="button" class="subtab' + (state.ajustesSubtab === 'sistema' ? ' active' : '') + '" data-as="sistema">Licencia y nube</button>' +
        '</div>' +
        (state.ajustesSubtab === 'negocio' ? (
          '<div class="r-panel" style="max-width:720px;display:flex;flex-direction:column;gap:14px;">' +
            '<div class="form-grid-2">' +
              '<div class="field-group"><label class="field-label" for="cf-nom">Nombre del negocio</label><input id="cf-nom" class="r-input" value="' + esc(c.nombre_empresa) + '"></div>' +
              '<div class="field-group"><label class="field-label" for="cf-pro">Propietario</label><input id="cf-pro" class="r-input" value="' + esc(c.propietario) + '"></div>' +
            '</div>' +
            '<div class="form-grid-2">' +
              '<div class="field-group"><label class="field-label" for="cf-tel">Teléfono local</label><input id="cf-tel" class="r-input" value="' + esc(c.telefono) + '"></div>' +
              '<div class="field-group"><label class="field-label" for="cf-wa">WhatsApp dueño (cierres)</label><input id="cf-wa" class="r-input" value="' + esc(c.whatsapp_dueno) + '"></div>' +
            '</div>' +
            '<div class="field-group"><label class="field-label" for="cf-dir">Dirección</label><input id="cf-dir" class="r-input" value="' + esc(c.direccion) + '"></div>' +
            '<div class="form-grid-3">' +
              '<div class="field-group"><label class="field-label" for="cf-pais">Régimen / País</label><select id="cf-pais" class="r-select">' + ['Colombia', 'Colombia (IVA 19%)', 'Colombia (Impoconsumo 8%)', 'Chile', 'México', 'Argentina'].map((p) => '<option ' + (c.pais_operacion === p ? 'selected' : '') + '>' + p + '</option>').join('') + '</select></div>' +
              '<div class="field-group"><label class="field-label" for="cf-tip">Propina sugerida (%)</label><input id="cf-tip" class="r-input" type="number" min="0" max="30" value="' + esc(c.propina_porcentaje) + '"></div>' +
              '<div class="field-group"><label class="field-label" for="cf-imp">Impresora térmica</label><select id="cf-imp" class="r-select"><option value="">Sin configurar</option>' + printers.map((pr) => '<option value="' + esc(pr) + '" ' + (c.impresora_ticket === pr ? 'selected' : '') + '>' + esc(pr) + '</option>').join('') + '</select></div>' +
            '</div>' +
            '<div class="field-group"><label class="field-label" for="cf-msg">Mensaje al pie del ticket</label><input id="cf-msg" class="r-input" value="' + esc(c.mensaje_ticket) + '"></div>' +
            '<div style="display:flex;gap:10px;justify-content:flex-end;">' +
              '<button type="button" class="r-btn" id="cf-test-pr">Probar impresora</button>' +
              '<button type="button" class="r-btn r-primary" id="cf-save">Guardar cambios</button>' +
            '</div>' +
          '</div>'
        ) : state.ajustesSubtab === 'usuarios' ? (
          '<div class="table-card" style="max-width:780px;"><div style="padding:14px 16px;border-bottom:1px solid var(--r-line);display:flex;justify-content:space-between;align-items:center;"><strong>Equipo con acceso</strong><button type="button" class="r-btn r-btn-sm r-primary" id="us-new">+ Nuevo usuario</button></div>' +
            '<table class="r-table"><thead><tr><th>Usuario</th><th>Nombre</th><th>Rol</th><th class="num">Acciones</th></tr></thead><tbody>' +
            users.map((u) => '<tr><td><code>' + esc(u.usuario) + '</code></td><td>' + esc(u.nombre) + '</td><td><select class="r-select us-role" data-uid="' + u.id + '" style="min-height:34px;width:150px;"><option ' + (u.rol === 'Administrador' ? 'selected' : '') + '>Administrador</option><option ' + (u.rol === 'Cajero' ? 'selected' : '') + '>Cajero</option><option ' + (u.rol === 'Mesero' ? 'selected' : '') + '>Mesero</option></select></td><td class="num"><div class="table-actions"><button type="button" class="r-btn r-btn-sm us-pw" data-uid="' + u.id + '">Clave</button><button type="button" class="icon-btn danger us-del" data-uid="' + u.id + '">' + window.rIcon('trash', 'icon-sm') + '</button></div></td></tr>').join('') +
            '</tbody></table></div>'
        ) : (
          (() => {
            const sb = data.sync || {};
            const sbOk = sb.estado === 'Sincronizado' || (sb.autenticado && sb.negocio_id);
            return '<div class="r-panel" style="max-width:720px;display:flex;flex-direction:column;gap:14px;">' +
              '<div id="aj-update-card" class="update-card"></div>' +
              '<div class="diff-box ' + (lic.acceso_permitido ? 'ok' : 'bad') + '"><span>Licencia: <strong>' + esc(lic.estado) + '</strong> · Plan ' + esc(lic.plan) + '</span><span>' + esc(lic.fecha_vence || 'Sin vencimiento') + '</span></div>' +
              '<div class="diff-box ' + (sbOk ? 'ok' : '') + '"><span>Sincronización nube (RLS): <strong>' + esc(sb.estado || 'No configurado') + '</strong>' + (sb.ultimo_intento ? ' · ' + esc(sb.ultimo_intento) : '') + '</span><span>' + esc(sb.negocio_id ? ('ID ' + String(sb.negocio_id).slice(0, 8)) : (sb.autenticado ? 'Sin negocio' : 'Local')) + '</span></div>' +
              (sb.ultimo_error ? '<div class="diff-box bad" style="font-size:12px;"><span>' + esc(sb.ultimo_error) + '</span></div>' : '') +
              '<div class="field-group"><label class="field-label" for="cf-sb-url">Supabase URL (opcional)</label><input id="cf-sb-url" class="r-input" placeholder="https://msfiyykybzxpurdwvlwv.supabase.co" value="' + esc(data.supabase_url || '') + '"></div>' +
              '<div class="field-group"><label class="field-label" for="cf-sb-key">Supabase Publishable Key (opcional)</label><input id="cf-sb-key" type="password" class="r-input" placeholder="sb_publishable_..." value="' + esc(data.supabase_key || '') + '"></div>' +
              '<div style="display:flex;gap:8px;justify-content:flex-end;">' +
                '<button type="button" class="r-btn" id="cf-test-sb">Probar conexión</button>' +
                '<button type="button" class="r-btn r-primary" id="cf-save-sb">Guardar nube</button>' +
              '</div>' +
              '<div style="border-top:1px solid var(--r-line);padding-top:14px;display:flex;flex-direction:column;gap:10px;">' +
                '<strong style="font-size:13px;">Sesión Supabase Auth (requerida con RLS activo)</strong>' +
                (sb.autenticado ? (
                  '<div class="diff-box ok"><span>Cuenta: <strong>' + esc(sb.email || 'Conectada') + '</strong>' + (sb.rol ? ' · ' + esc(sb.rol) : '') + '</span><button type="button" class="r-btn r-btn-sm" id="cf-sb-logout">Cerrar sesión nube</button></div>' +
                  '<div style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;">' +
                    '<button type="button" class="r-btn r-btn-sm" id="cf-sb-pull">Descargar de la nube</button>' +
                    '<button type="button" class="r-btn r-btn-sm r-primary" id="cf-sb-push">Sincronizar ahora</button>' +
                  '</div>'
                ) : (
                  '<div class="form-grid-2">' +
                    '<div class="field-group"><label class="field-label" for="cf-sb-email">Correo Auth</label><input id="cf-sb-email" type="email" class="r-input" placeholder="admin@tunegocio.com" value="' + esc(sb.email || '') + '"></div>' +
                    '<div class="field-group"><label class="field-label" for="cf-sb-pass">Contraseña Auth</label><input id="cf-sb-pass" type="password" class="r-input" placeholder="Tu contraseña de Supabase Auth"></div>' +
                  '</div>' +
                  '<div style="display:flex;justify-content:flex-end;">' +
                    '<button type="button" class="r-btn r-primary" id="cf-sb-login">Conectar cuenta nube</button>' +
                  '</div>'
                )) +
              '</div>' +
            '</div>';
          })()
        )) +
      '</div>';

    host.querySelectorAll('[data-as]').forEach((b) => { b.onclick = () => { state.ajustesSubtab = b.dataset.as; renderAjustesView(data); }; });
    if (state.ajustesSubtab === 'sistema' && window.RondaApp && window.RondaApp.refreshUpdateCard) {
      window.RondaApp.refreshUpdateCard();
    }
    const saveBtn = document.getElementById('cf-save');
    if (saveBtn) saveBtn.onclick = async () => {
      const r = await api('save_config', {
        nombre_empresa: document.getElementById('cf-nom').value.trim(),
        propietario: document.getElementById('cf-pro').value.trim(),
        telefono: document.getElementById('cf-tel').value.trim(),
        whatsapp_dueno: document.getElementById('cf-wa').value.trim(),
        direccion: document.getElementById('cf-dir').value.trim(),
        pais_operacion: document.getElementById('cf-pais').value,
        propina_porcentaje: numInput(document.getElementById('cf-tip').value),
        impresora_ticket: document.getElementById('cf-imp').value,
        mensaje_ticket: document.getElementById('cf-msg').value.trim(),
      });
      toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      if (r.ok && r.config) { state.config = r.config; window.RondaApp.syncBrandLabels(); }
    };
    const prBtn = document.getElementById('cf-test-pr');
    if (prBtn) prBtn.onclick = async () => {
      const r = await api('test_printer', document.getElementById('cf-imp').value);
      toast(r.mensaje || r.error, r.ok ? 'success' : 'warning');
    };
    const sbBtn = document.getElementById('cf-save-sb');
    if (sbBtn) sbBtn.onclick = async () => {
      const r = await api('save_config', { supabase_url: document.getElementById('cf-sb-url').value.trim(), supabase_key: document.getElementById('cf-sb-key').value.trim() });
      toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
    };
    const sbTestBtn = document.getElementById('cf-test-sb');
    if (sbTestBtn) sbTestBtn.onclick = async () => {
      const r = await api('supabase_test', document.getElementById('cf-sb-url').value.trim(), document.getElementById('cf-sb-key').value.trim());
      toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
    };
    const sbLoginBtn = document.getElementById('cf-sb-login');
    if (sbLoginBtn) sbLoginBtn.onclick = async () => {
      const urlVal = document.getElementById('cf-sb-url').value.trim();
      const keyVal = document.getElementById('cf-sb-key').value.trim();
      const emailVal = document.getElementById('cf-sb-email').value.trim();
      const passVal = document.getElementById('cf-sb-pass').value;
      if (urlVal && keyVal) {
        await api('save_config', { supabase_url: urlVal, supabase_key: keyVal });
      }
      const r = await api('supabase_sign_in', emailVal, passVal);
      toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      if (r.ok && r.config_panel) renderAjustesView(r.config_panel);
    };
    const sbLogoutBtn = document.getElementById('cf-sb-logout');
    if (sbLogoutBtn) sbLogoutBtn.onclick = async () => {
      const r = await api('supabase_sign_out');
      toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      if (r.ok && r.config_panel) renderAjustesView(r.config_panel);
    };
    const sbPushBtn = document.getElementById('cf-sb-push');
    if (sbPushBtn) sbPushBtn.onclick = async () => {
      sbPushBtn.disabled = true;
      const r = await api('sync_push_now');
      sbPushBtn.disabled = false;
      toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      if (r.config_panel) renderAjustesView(r.config_panel);
    };
    const sbPullBtn = document.getElementById('cf-sb-pull');
    if (sbPullBtn) sbPullBtn.onclick = async () => {
      sbPullBtn.disabled = true;
      const r = await api('sync_pull_now');
      sbPullBtn.disabled = false;
      toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      if (r.config_panel) renderAjustesView(r.config_panel);
    };
    const usNew = document.getElementById('us-new');
    if (usNew) usNew.onclick = () => {
      openModal({
        title: 'Nuevo usuario',
        size: 'narrow',
        bodyHtml:
          '<div class="field-group"><label class="field-label" for="nu-u">Usuario</label><input id="nu-u" class="r-input"></div>' +
          '<div class="field-group"><label class="field-label" for="nu-n">Nombre visible</label><input id="nu-n" class="r-input"></div>' +
          '<div class="field-group"><label class="field-label" for="nu-p">Clave (mín. 4)</label><input id="nu-p" type="password" class="r-input"></div>' +
          '<div class="field-group"><label class="field-label" for="nu-r">Rol</label><select id="nu-r" class="r-select"><option>Cajero</option><option>Mesero</option><option>Administrador</option></select></div>',
        footHtml: '<button type="button" class="r-btn" id="nu-c">Cancelar</button><button type="button" class="r-btn r-primary" id="nu-ok">Crear</button>',
        onMount: () => {
          document.getElementById('nu-c').onclick = closeModal;
          document.getElementById('nu-ok').onclick = async () => {
            const r = await api('create_user', document.getElementById('nu-u').value.trim(), document.getElementById('nu-p').value, document.getElementById('nu-r').value, document.getElementById('nu-n').value.trim());
            toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
            if (r.ok) { closeModal(); loadAjustes(); }
          };
        },
      });
    };
    host.querySelectorAll('.us-role').forEach((sel) => {
      sel.onchange = async () => {
        const r = await api('change_user_role', Number(sel.dataset.uid), sel.value);
        toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      };
    });
    host.querySelectorAll('.us-pw').forEach((b) => {
      b.onclick = async () => {
        const np = await promptModal({ title: 'Cambiar clave', label: 'Nueva contraseña (mín. 4 caracteres)', type: 'password' });
        if (!np) return;
        const r = await api('reset_user_password', Number(b.dataset.uid), np);
        toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
      };
    });
    host.querySelectorAll('.us-del').forEach((b) => {
      b.onclick = async () => {
        if (!(await confirmModal({ title: 'Eliminar usuario', message: '¿Eliminar este usuario?', danger: true }))) return;
        const r = await api('delete_user', Number(b.dataset.uid));
        toast(r.mensaje || r.error, r.ok ? 'success' : 'error');
        if (r.ok) loadAjustes();
      };
    });
  }

  window.RondaModules = {
    loadMesas,
    loadCaja,
    loadCreditos,
    loadInventario,
    loadHistorial,
    loadProveedores,
    loadAnaliticas,
    loadAjustes,
  };
})();
