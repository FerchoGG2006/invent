(function () {
  const {api, state, esAdmin, cop, esc, toast, openModal, closeModal} = window.Ronda;
  const host = document.getElementById('view-bodegas');
  const get = id => document.getElementById(id);
  const date = iso => iso ? iso.split('-').reverse().join('/') : '—';
  const options = rows => rows.map(b=>`<option value="${b.id}">${esc(b.nombre)}</option>`).join('');
  const sum = (rows,fn=r=>r.cantidad) => rows.reduce((a,b)=>a+fn(b),0);
  let request = 0;

  function fields(bodegas) {
    return `<div class="doc-payment"><label>Bodega de recepción<select id="bg-recepcion" class="r-select">${options(bodegas)}</select></label>
      <details><summary>Lotes y vencimientos por producto</summary><div id="bg-lineas"></div></details></div>`;
  }
  function lines(items) {
    const box = get('bg-lineas');
    box.innerHTML = items.map((it,i)=>`<div class="bg-entry">
      <span>${esc(it.nombre)} × ${it.cantidad}</span>
      <label>Lote<input class="r-input" maxlength="60" value="${esc(it.lote||'')}" data-line="${i}" data-field="lote"></label>
      <label>Vencimiento<input type="date" class="r-input" value="${esc(it.vence||'')}" data-line="${i}" data-field="vence"></label></div>`).join('') || 'Añade un producto para registrar su lote.';
    box.oninput = e => {
      const {line,field} = e.target.dataset;
      if (items[line]) items[line][field] = e.target.value;
    };
  }
  function receipt(items) {
    return {bodega_id:+get('bg-recepcion').value,lotes:items.map(it=>({lote:it.lote||'',vence:it.vence||''}))};
  }

  async function load(filters={}) {
    const user = state.user, turn = ++request;
    const d = await api('bodegas','listar');
    if (turn!==request || user!==state.user || !esAdmin()) return;
    if (!d.ok) return toast(d.error,'error');
    const active = d.bodegas.find(b=>b.activa);
    const name = id => esc(d.bodegas.find(b=>b.id===id)?.nombre || '—');
    const days = r => r.vence ? (Date.parse(r.vence)-Date.parse(d.hoy))/86400000 : Infinity;
    const status = r => days(r)<0?'Vencido':days(r)<=30?'Por vencer':r.lote?'Vigente':'Sin lote';
    const filter = () => ({bid:get('bg-id').value,query:get('bg-query').value,group:get('bg-group').value});
    host.innerHTML = `<div class="view-scroll fin-wrap">
      <div class="fin-line"><h1 class="view-title">Bodegas y lotes</h1>
        <button class="r-btn" id="bg-refresh">Actualizar</button><button class="r-btn r-primary" id="bg-new">+ Nueva bodega</button></div>
      <div class="r-panel fin-line"><div><strong>Ventas y mesas · ${name(active.id)}</strong>
        <small>Se vende primero el lote que vence antes. Los vencidos quedan bloqueados.</small></div>
        <button id="bg-active" class="r-btn" ${d.bodegas.length===1?'disabled':''}>Cambiar bodega de venta</button></div>
      <div class="bg-filter"><label>Existencias en<select class="r-select" id="bg-id"><option value="">Todas las bodegas</option>${options(d.bodegas)}</select></label>
        <label>Buscar<input class="r-input" id="bg-query" type="search" placeholder="Producto, código o lote"></label>
        <label>Mostrar<select class="r-select" id="bg-group"><option value="">Con existencias</option><option>Por vencer</option><option>Vencido</option><option>Sin lote</option><option>Stock bajo</option><option>Historial</option></select></label></div>
      <div class="fin-grid" id="bg-totals"></div>
      <div class="r-panel" id="bg-body"></div></div>`;
    get('bg-id').value = filters.bid || '';
    get('bg-query').value = filters.query || '';
    get('bg-group').value = filters.group || '';
    function render() {
      const {bid,query,group} = filter();
      const match = value => value.toLowerCase().includes(query.trim().toLowerCase());
      const scoped = d.stock.filter(r=>(!bid || r.bodega_id===+bid) && match([r.nombre,r.codigo,r.lote].join(' ')));
      const low = group==='Stock bajo';
      const all = scoped.slice();
      if (low && bid && +bid!==1) {
        const present = new Set(scoped.map(r=>r.producto_id));
        for (const r of d.stock) {
          if (r.bodega_id===1 && !r.lote && !present.has(r.producto_id) && match([r.nombre,r.codigo].join(' '))) {
            all.push({...r,bodega_id:+bid,cantidad:0});
          }
        }
      }
      const expiring = all.filter(r=>status(r)==='Por vencer');
      const expired = all.filter(r=>status(r)==='Vencido');
      get('bg-totals').innerHTML = `<div class="r-panel fin-result">Inventario a costo<strong>${cop(sum(all,r=>r.cantidad*r.precio_costo))}</strong>${sum(all)} unidades físicas</div>
        <div class="r-panel">Vencen en 30 días<strong>${sum(expiring)}</strong><small>Incluye el día de hoy</small></div>
        <div class="r-panel">Unidades vencidas<strong class="${sum(expired)?'fin-red':''}">${sum(expired)}</strong><small>Excluidas de la venta</small></div>`;
      const history = group==='Historial';
      const totals = new Map();
      all.forEach(r=>totals.set(r.producto_id,(totals.get(r.producto_id)||0)+(days(r)>=0?r.cantidad:0)));
      const rows = history ? d.historial.filter(r=>(!bid || [+r.origen,+r.destino].includes(+bid)) && match([r.producto,r.lote,r.motivo].join(' '))) :
        all.filter(r=>low ? (r.cantidad || !totals.get(r.producto_id)) && totals.get(r.producto_id)<=r.stock_minimo : r.cantidad>0 && (!group || status(r)===group));
      const head = history ? ['Fecha','Movimiento','Producto','Lote','Origen','Destino','Unidades','Responsable'] :
        ['Producto','Bodega','Lote','Vencimiento','Unidades','Acciones'];
      const body = rows.map((r,i)=>history?`<tr><td>${esc(r.fecha)}</td><td>${esc(r.tipo)}<small>${esc(r.motivo)}</small></td>
        <td>${esc(r.producto)}</td><td>${esc(r.lote||'—')}</td><td>${name(r.origen)}</td><td>${name(r.destino)}</td><td>${r.cantidad}</td><td>${esc(r.responsable||'#'+r.usuario_id)}</td></tr>`:
        `<tr><td><strong>${esc(r.nombre)}</strong><small>${esc(r.codigo)}${low?' · Mín. '+r.stock_minimo:''}</small></td>
        <td>${name(r.bodega_id)}</td><td>${esc(r.lote||'Sin lote')}</td><td>${date(r.vence)}
        ${r.vence?`<small class="${days(r)<0?'fin-red':''}">${status(r)}</small>`:''}</td><td><strong>${r.cantidad}</strong></td>
        <td>${r.cantidad || r.bodega_id===1 ? `<button class="r-btn r-btn-sm" data-move="${i}">Gestionar</button>` : 'Sin saldo'}</td></tr>`).join('');
      get('bg-body').innerHTML = `<h2>${history?'Últimos 300 movimientos':low?'Existencias bajo el mínimo':'Existencias por lote'}</h2>
        <small>${history?'Traslados, asignaciones, recepciones, conteos, ventas, devoluciones y mermas.':'Elige Gestionar para trasladar, asignar lote, registrar merma o ajustar el conteo.'}</small>
        ${rows.length?`<div class="bg-scroll"><table class="r-table"><thead><tr>${head.map(t=>`<th>${t}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`:'<p>Sin resultados para estos filtros.</p>'}`;
      host.querySelectorAll('[data-move]').forEach(b=>b.onclick=()=>move(rows[b.dataset.move]));
    }
    async function save(action,data,btn) {
      if (btn.disabled) return;
      btn.disabled = true;
      const res = await api('bodegas',action,data);
      btn.disabled = false;
      if (!res.ok) return toast(res.error,'error');
      if (!btn.isConnected) return;
      closeModal();
      toast('Cambio guardado','success');
      await load(filter());
    }
    function form(title,inner,submit,handler) {
      openModal({title,bodyHtml:`<form class="fin-form" id="bg-form">${inner}<button class="r-btn r-primary">${submit}</button></form>`,
        onMount(root) {
          const f = root.querySelector('form');
          f.onsubmit = e => {e.preventDefault();handler(Object.fromEntries(new FormData(f)),f.querySelector('button'));};
        }});
    }
    function move(r) {
      const others = d.bodegas.filter(b=>b.id!==r.bodega_id);
      form('Gestionar existencias',`<strong>${esc(r.nombre)} · ${name(r.bodega_id)} · ${esc(r.lote||'Sin lote')}</strong>
        <small>${r.cantidad} unidades físicas en este origen</small>
        <label>Operación<select class="r-select" id="bg-action" name="accion">
        ${others.length && r.cantidad?'<option value="trasladar">Trasladar a otra bodega</option>':''}
        ${!r.lote && r.cantidad?'<option value="asignar">Asignar lote</option>':''}
        ${r.cantidad?'<option value="merma">Registrar merma</option>':''}<option value="conteo">Ajustar por conteo físico</option></select></label>
        <div class="fin-form" id="bg-extra"></div><label><span id="bg-label"></span><input class="r-input" type="number" id="bg-qty" name="cantidad" required></label>
        <label>Motivo o referencia<input class="r-input" maxlength="200" name="motivo" id="bg-note"></label>`,
        'Confirmar', (v,btn)=>save(v.accion,{...v,producto_id:r.producto_id,bodega_id:r.bodega_id,lote:r.lote,vence:r.vence,
          esperado:r.cantidad,cantidad:+v.cantidad,destino:+v.destino||null},btn));
      const update = () => {
        const action=get('bg-action').value, count=action==='conteo';
        get('bg-extra').innerHTML = action==='trasladar'?`<label>Destino<select class="r-select" name="destino">${options(others)}</select></label>`:
          action==='asignar'?'<label>Código de lote<input class="r-input" name="nuevo_lote" maxlength="60" required></label><label>Vencimiento opcional<input class="r-input" name="nueva_fecha" type="date"></label>':
          `<small>${count?'Reemplaza el saldo de este origen. No registra un gasto.':'Descuenta unidades y registra el costo en Finanzas.'}</small>`;
        get('bg-label').textContent = count?'Nuevo saldo físico':'Unidades';
        Object.assign(get('bg-qty'),{min:count?0:1,max:count?100000000:r.cantidad,value:count?r.cantidad:1});
        get('bg-note').required = count || action==='merma';
      };
      get('bg-action').onchange=update;
      update();
    }
    get('bg-new').onclick=()=>form('Nueva bodega','<label>Nombre<input name="nombre" class="r-input" required maxlength="60"></label>','Crear bodega',(v,b)=>save('crear',v,b));
    get('bg-active').onclick=()=>form('Bodega de venta',`<label>Descontar ventas y mesas de<select class="r-select" name="id">${options(d.bodegas.filter(b=>!b.activa))}</select></label>
      <small>Se aplicará a los próximos cobros, incluidas las mesas abiertas.</small>`,'Cambiar bodega',(v,b)=>save('activar',{bodega_id:+v.id},b));
    get('bg-refresh').onclick=()=>load(filter());
    get('bg-query').oninput=render;
    get('bg-id').onchange=get('bg-group').onchange=render;
    render();
  }
  window.RondaBodegas = {load,fields,lines,receipt};
})();
