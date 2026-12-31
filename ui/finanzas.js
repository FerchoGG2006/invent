(function () {
  const { api, esc, cop, toast, openModal, closeModal, esAdmin } = window.Ronda;
  const host = document.getElementById('view-finanzas');
  const fecha = iso => iso.split('-').reverse().join('/');
  const moneda = n => Number.isInteger(n) ? cop(n) : n.toLocaleString('es-CO', {style:'currency',currency:'COP'});
  const fila = (titulo, monto) => `<div class="fin-line"><span>${titulo}</span><strong>${moneda(monto)}</strong></div>`;
  const boton = (id, texto) => `<button class="r-btn" type="button" id="fin-${id}">${texto}</button>`;
  let solicitud = 0;

  async function cargar(desde, hasta) {
    const usuario = window.Ronda.state.user;
    const turno = ++solicitud;
    const d = await api('get_finanzas', desde || null, hasta || null);
    if (turno !== solicitud || usuario !== window.Ronda.state.user || !esAdmin()) return;
    if (!d.ok) return toast(d.error, 'error');
    const margen = d.margen == null ? 'Sin ventas netas' : `Margen ${d.margen.toFixed(1).replace('.', ',')} %`;
    const categorias = Object.entries(d.categorias).sort((a,b) => b[1]-a[1]);
    const detalle = categorias.map(([nombre, suma]) =>
      `<div>${fila(esc(nombre), suma)}<div class="fin-track"><div style="width:${100*suma/d.gastos}%"></div></div></div>`).join('');
    const pendientes = d.deudas.map((r,i) =>
      `<div class="fin-line"><div>${esc(r.concepto)} <small class="${r.vencimiento<d.hoy?'fin-red':''}">${r.vencimiento<d.hoy?'Vencida':'Vence'} ${fecha(r.vencimiento)}</small></div>
       <strong>${moneda(r.saldo)}</strong><button class="r-btn" data-pago="${i}">Abonar</button></div>`).join('');
    host.innerHTML = `<div class="view-scroll fin-wrap">
      <div class="fin-line"><h1 class="view-title">Finanzas</h1>
        ${boton('deuda','Nueva deuda')}<button class="r-btn r-primary" id="fin-gasto">+ Registrar gasto</button></div>
      <form class="fin-filter">${boton('hoy','Hoy')}${boton('mes','Este mes')}
        <label>Desde <input class="r-input" type="date" name="desde" value="${d.desde}" required></label>
        <label>Hasta <input class="r-input" type="date" name="hasta" value="${d.hasta}" required></label>
        <button class="r-btn">Aplicar</button></form>
      <div class="fin-grid">
        <div class="r-panel fin-result"><span>Utilidad operativa estimada</span>
          <strong class="${d.utilidad<0?'fin-red':''}">${moneda(d.utilidad)}</strong><span>${margen}</span></div>
        <div class="r-panel"><span>Ventas netas</span><strong>${moneda(d.ventas)}</strong><small>Incluye ventas a crédito</small></div>
        <div class="r-panel"><span>Gastos operativos</span><strong>${moneda(d.gastos)}</strong><small>${categorias.length} categorías con gastos</small></div>
      </div>
      <div class="fin-cols">
        <section class="r-panel"><h2>Resultado del período</h2>
          ${fila('Ventas netas',d.ventas)}${fila('Costo de ventas y cortesías',-d.costo)}
          ${fila('Utilidad bruta',d.bruto)}${fila('Gastos operativos',-d.gastos)}${fila('Mermas',-d.mermas)}
          ${fila('Utilidad operativa',d.utilidad)}
          <small>Ventas después de descuentos, sin impuestos registrados, propinas ni domicilios. La utilidad se calcula antes del impuesto de renta.</small>
          ${d.sin_costo?`<small class="fin-red">${d.sin_costo} líneas de venta tienen costo cero. Revisa la rentabilidad.</small>`:''}
          ${d.estimadas?'<small>Las mermas sin costo histórico usan el costo actual.</small>':''}
        </section>
        <section class="r-panel"><h2>Gastos por categoría</h2>${detalle || '<p>Aún no hay gastos en este período.</p>'}
          ${d.egresos.length?`<details><summary>${d.egresos.length} egresos de caja sin clasificar</summary>
            <small>Clasifica solo gastos operativos. Los retiros no reducen la utilidad.</small>
            ${d.egresos.map((r,i)=>`<div class="fin-line"><span>${fecha(r.fecha)} · ${esc(r.descripcion||'Egreso')}</span><strong>${moneda(r.monto)}</strong>
            <button class="r-btn" data-egreso="${i}">Clasificar</button></div>`).join('')}</details>`:''}
        </section>
      </div>
      <section class="r-panel"><h2>Saldos actuales · ${fecha(d.hoy)}</h2>
        ${fila('Por cobrar a clientes',d.cobrar)}${fila('Por pagar',d.pagar)}
        <small>Estos saldos incluyen todos los períodos. Las compras a crédito se incluyen automáticamente. Usa Nueva deuda solo para otras obligaciones.</small>
        ${pendientes}</section>
      <section class="r-panel"><h2>Movimientos del período</h2>
        ${d.movimientos.map(r=>`<div class="fin-line"><span>${esc(r.concepto)}
          <small>${fecha(r.fecha)} · ${r.tipo} · ${esc(r.categoria)} · ${r.origen==='Egreso'?'Caja (clasificado)':r.origen}</small></span>
          <strong>${moneda(r.monto)}</strong></div>`).join('') || '<p>Sin gastos, deudas ni pagos registrados.</p>'}
      </section></div>`;
    const find = selector => host.querySelector(selector);
    find('.fin-filter').onsubmit = e => {
      e.preventDefault();
      cargar(e.target.desde.value, e.target.hasta.value);
    };
    find('#fin-hoy').onclick = () => cargar(d.hoy,d.hoy);
    find('#fin-mes').onclick = () => cargar();
    find('#fin-gasto').onclick = () => formulario(d,'Gasto');
    find('#fin-deuda').onclick = () => formulario(d,'Deuda');
    host.querySelectorAll('[data-pago]').forEach(b => b.onclick = () => formulario(d,'Pago',d.deudas[b.dataset.pago]));
    host.querySelectorAll('[data-egreso]').forEach(b => b.onclick = () => formulario(d,'Gasto',null,d.egresos[b.dataset.egreso]));
  }

  function formulario(d,tipo,deuda,egreso) {
    const gasto = tipo==='Gasto';
    const titulo = egreso?'Clasificar egreso':gasto?'Registrar gasto':deuda?'Abonar a deuda':'Registrar deuda';
    const opciones = (items) => items.map(x=>`<option>${esc(x)}</option>`).join('');
    openModal({title:titulo, bodyHtml:`<form class="fin-form">
      ${egreso?`<p>${esc(egreso.descripcion)} · ${moneda(egreso.monto)}<br>El efectivo ya salió de caja.</p>`:`
        ${deuda?`<p>${esc(deuda.concepto)} · Saldo ${moneda(deuda.saldo)}</p>`:
        `<label>${gasto?'Concepto':'Proveedor y referencia'}<input class="r-input" name="concepto" maxlength="200" required></label>`}
        <label>Monto (COP)<input class="r-input" name="monto" type="number" min="0.01" step="0.01" max="${deuda?deuda.saldo:999999999999}" required></label>
        <label>Fecha<input class="r-input" name="fecha" type="date" value="${d.hoy}" max="${d.hoy}" required></label>
        ${tipo==='Deuda'?'<small>Para obligaciones que aún no estén registradas. Las compras a crédito ya generan su propia deuda. Para gastos pendientes selecciona Registrar gasto y luego Crédito.</small>':`
        <label>Forma de pago<select class="r-input" name="origen" required>
          <option value="">Seleccionar…</option><option value="Externo">Fuera de caja</option>
          <option value="Caja">Efectivo del turno abierto</option>${gasto?'<option>Crédito</option>':''}
          ${deuda && d.egresos.length?'<option value="Egreso">Egreso ya registrado en el período</option>':''}</select></label>`}
        <label hidden>Vencimiento<input class="r-input" name="vencimiento" type="date"></label>
        <label hidden>Egreso<select class="r-input" name="movimiento_id">${d.egresos.map(e=>`<option value="${e.id}">${fecha(e.fecha)} · ${esc(e.descripcion)} · ${moneda(e.monto)}</option>`).join('')}</select></label>`}
      ${gasto?`<label>Categoría<select class="r-input" name="categoria" required><option value="">Seleccionar…</option>${opciones(d.opciones)}</select></label>`:''}
      <button class="r-btn r-primary">Guardar</button></form>`,
      onMount(root) {
        const form = root.querySelector('.fin-form');
        const f = form.elements;
        if (!egreso) {
          const actualizar = () => {
            const existente = f.origen?.value==='Egreso';
            const credito = tipo==='Deuda' || f.origen?.value==='Crédito';
            f.vencimiento.required = credito;
            f.vencimiento.parentElement.hidden = !credito;
            f.movimiento_id.parentElement.hidden = !existente;
            for (const campo of [f.fecha,f.monto]) {
              campo.disabled = existente;
              campo.parentElement.hidden = existente;
            }
          };
          if (f.origen) f.origen.onchange = actualizar;
          actualizar();
        }
        form.onsubmit = async e => {
          e.preventDefault();
          const btn = form.querySelector('button');
          if (btn.disabled) return;
          const datos = Object.fromEntries(new FormData(form));
          datos.tipo = tipo;
          if (egreso) Object.assign(datos,{origen:'Egreso',movimiento_id:egreso.id});
          if (deuda) datos.deuda_id = deuda.id;
          if (tipo==='Deuda') datos.origen = 'Crédito';
          btn.disabled = true;
          const res = await api('registrar_finanza', datos);
          btn.disabled = false;
          if (!res.ok) return toast(res.error,'error');
          if (form.isConnected) closeModal();
          toast('Movimiento guardado','success');
          await cargar(d.desde,d.hasta);
        };
      }
    });
  }
  window.loadFinanzas = () => cargar();
})();
