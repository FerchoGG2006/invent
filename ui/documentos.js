(function () {
  const { state, api, esc, cop, toast, openModal, closeModal, confirmModal, esAdmin } = window.Ronda;
  const byId = id => document.getElementById(id);
  const host = byId('view-documentos');
  const code = d => d.tipo + '-' + d.id;
  const date = iso => iso.split('-').reverse().join('/');
  const money = n => Number.isInteger(n) ? cop(n) : n.toLocaleString('es-CO',{style:'currency',currency:'COP'});
  let tab = 'COT';
  let sequence = 0;

  function paymentFields() {
    return `<div class="doc-payment">
      <label>Pago al proveedor<select class="r-select" id="dc-forma"><option>Contado</option><option>Crédito</option></select></label>
      <div class="form-grid-2" id="dc-plazo">
        <label>Anticipo (COP)<input class="r-input" id="dc-abono" type="number" min="0" step="0.01" value="0"></label>
        <label>Vencimiento del saldo<input class="r-input" id="dc-vence" type="date"></label>
      </div>
      <small id="dc-saldo" aria-live="polite"></small>
      <small>El pago inicial se registra fuera de la caja del turno.</small></div>`;
  }

  function payment() {
    return { forma:byId('dc-forma').value, anticipo:byId('dc-abono').value || '0', vencimiento:byId('dc-vence').value };
  }

  function bindPayment(total) {
    function update() {
      const p = payment();
      const credit = p.forma === 'Crédito';
      byId('dc-plazo').style.display = credit ? 'grid' : 'none';
      const saldo = total - Number(p.anticipo);
      byId('dc-saldo').textContent = credit ? (saldo > 0 && saldo <= total ?
        'Se creará una cuenta por pagar de ' + money(saldo) : 'Revisa el anticipo y el total de la compra.') : 'Compra pagada en su totalidad.';
    }
    byId('dc-forma').onchange = byId('dc-abono').oninput = update;
    update();
  }

  function lines(items, edit=false) {
    return items.map((i,k)=>`<div class="fin-line"><span>${esc(i.nombre)}
      <small>${i.cantidad} × ${money(i.precio_unitario)}</small></span>
      <strong>${money(i.subtotal)}</strong>${edit?`<button type="button" class="r-btn r-btn-sm" data-remove="${k}">Quitar</button>`:''}</div>`).join('');
  }

  async function create(hoy) {
    const oc = tab==='OC';
    const data = await api('get_inventario','');
    if (!data.ok) return toast(data.error,'error');
    if (oc && !data.proveedores.length) return toast('Primero crea un proveedor en Proveedores.','warning');
    const products = data.productos.filter(p=>!oc || !p.es_combo);
    if (!products.length) return toast('Agrega productos en Inventario.','warning');
    const items = [];
    const options = list => list.map(p=>`<option value="${p.id}">${esc(p.nombre)}${p.codigo?' · '+esc(p.codigo):''}</option>`).join('');
    openModal({title:oc?'Nueva orden de compra':'Nueva cotización',size:'wide',
      bodyHtml:`<form class="fin-form" id="dc-form">
        <div class="form-grid-2">${oc?`<label>Proveedor<select class="r-select" name="proveedor_id">${options(data.proveedores)}</select></label>`:
          '<label>Cliente<input class="r-input" name="cliente" required maxlength="180"></label>'}
          <label>${oc?'Entrega prevista':'Válida hasta'}<input class="r-input" required name="vencimiento" type="date" min="${hoy}" value="${hoy}"></label></div>
        <div class="doc-builder"><label>Producto<select class="r-select" id="dc-product">${options(products)}</select></label>
          <label>Unidades<input class="r-input" id="dc-qty" type="number" min="1" max="1000000" value="1"></label>
          <label>${oc?'Costo':'Precio'} unitario<input class="r-input" id="dc-price" type="number" min="0.01" step="0.01"></label>
          <button type="button" class="r-btn" id="dc-add">Añadir</button></div>
        <div id="dc-lines"></div><div class="diff-box ok"><span>Total</span><strong id="dc-total">$0</strong></div>
        <label>Observaciones<input class="r-input" name="notas" maxlength="1000"></label>
        <small>${oc?'El inventario y la deuda se registran al recibir el pedido.':'Los precios se conservan. No se reserva inventario.'}</small>
        <button class="r-btn r-primary" type="submit">Guardar ${oc?'orden':'cotización'}</button></form>`,
      onMount() {
        const product = () => products.find(p=>p.id===Number(byId('dc-product').value));
        function select() {
          byId('dc-price').value = Number(oc?product().precio_costo:product().precio_venta).toFixed(2);
        }
        function render() {
          byId('dc-lines').innerHTML = lines(items,true);
          byId('dc-lines').querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{items.splice(+b.dataset.remove,1);render();});
          byId('dc-total').textContent = money(items.reduce((a,b)=>a+b.subtotal,0));
        }
        select();
        byId('dc-product').onchange = select;
        byId('dc-add').onclick = () => {
          const p = product(), qty = byId('dc-qty'), price = byId('dc-price');
          if (!qty.reportValidity() || !price.reportValidity() || !+qty.value || !+price.value) return toast('Revisa la cantidad y el precio.','warning');
          items.push({id:p.id,nombre:p.nombre,cantidad:+qty.value,precio_unitario:+price.value,subtotal:qty.value*price.value});
          render();
          qty.value = 1;
        };
        byId('dc-form').onsubmit = async e => {
          e.preventDefault();
          const form = e.target, btn = form.querySelector('[type=submit]');
          if (btn.disabled) return;
          const payload = Object.fromEntries(new FormData(form));
          if (oc) payload.proveedor_id = +payload.proveedor_id;
          btn.disabled = true;
          const res = await api('documentos','crear',{...payload,tipo:oc?'OC':'COT',items});
          btn.disabled = false;
          if (!res.ok) return toast(res.error,'error');
          if (form.isConnected) closeModal();
          toast('Documento guardado','success');
          load();
        };
      }
    });
  }

  async function receive(doc) {
    const bodegas = await api('bodegas','catalogo');
    if (!bodegas.ok) return toast(bodegas.error,'error');
    openModal({title:'Recibir ' + code(doc), bodyHtml:`<div class="fin-form">
      <strong>${esc(doc.tercero)} · ${money(doc.total)}</strong>${lines(doc.items)}
      <label>Factura o referencia<input id="dc-ref" class="r-input" maxlength="180"></label>
      ${window.RondaBodegas.fields(bodegas.bodegas)}${paymentFields()}<button class="r-btn r-primary" id="dc-receive">Confirmar recepción completa</button></div>`,
      onMount() {
        bindPayment(doc.total);
        window.RondaBodegas.lines(doc.items);
        byId('dc-receive').onclick = async e => {
          const btn = e.currentTarget;
          btn.disabled = true;
          const r = await api('register_compra',{orden_id:doc.id,...window.RondaBodegas.receipt(doc.items),notas:byId('dc-ref').value,...payment()});
          btn.disabled = false;
          if (!r.ok) return toast(r.error,'error');
          if (btn.isConnected) closeModal();
          toast(r.mensaje,'success');
          load();
        };
      }
    });
  }

  async function load() {
    const user = state.user, request = ++sequence;
    const data = await api('documentos','listar');
    if (!esAdmin() || state.user!==user || request!==sequence) return;
    if (!data.ok) return toast(data.error,'error');
    const oc = tab==='OC', docs = data.docs.filter(d=>d.tipo===tab);
    const pending = docs.filter(d=>d.estado==='Pendiente');
    host.innerHTML = `<div class="view-scroll fin-wrap">
      <div class="fin-line"><h1 class="view-title">Documentos</h1><button id="dc-new" class="r-btn r-primary">+ Nueva ${oc?'orden de compra':'cotización'}</button></div>
      <div class="subtabs"><button data-tab="COT" class="subtab ${oc?'':'active'}">Cotizaciones</button><button data-tab="OC" class="subtab ${oc?'active':''}">Órdenes de compra</button></div>
      <div class="fin-line"><strong>${pending.length} pendientes · ${money(pending.reduce((s,d)=>s+d.total,0))}</strong>
      <input id="dc-search" class="r-input" type="search" aria-label="Buscar documentos" placeholder="Buscar por número o nombre"></div>
      <div id="dc-list"></div></div>`;
    host.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;load();});
    byId('dc-new').onclick = () => create(data.hoy);
    function render() {
      const q = byId('dc-search').value.toLowerCase().trim();
      const list = docs.filter(d=>(code(d)+' '+d.tercero).toLowerCase().includes(q));
      byId('dc-list').innerHTML = list.map((d,i)=>`<section class="r-panel">
        <div class="fin-line"><div><strong>${code(d)} · ${esc(d.tercero)}</strong>
          <small>${date(d.fecha)} · ${oc?'Entrega':'Vence'} ${date(d.vencimiento)}</small></div>
          <span class="${d.estado==='Vencida'?'fin-red':''}">${d.estado}${d.compra_id?' · Compra #'+d.compra_id:''}${d.ticket_grupo?' · Ticket '+esc(d.ticket_grupo):''}</span>
          <strong>${money(d.total)}</strong></div>
        <details><summary>Detalle (${d.items.length})</summary>${lines(d.items)}<small>${esc(d.notas)}</small></details>
        <div class="fin-line"><button class="r-btn r-btn-sm" data-pdf="${i}">Guardar PDF</button>
          ${d.estado==='Pendiente'?`<button class="r-btn r-btn-sm" data-cancel="${i}">Cancelar</button>
          <button class="r-btn r-primary r-btn-sm" data-process="${i}">${oc?'Recibir orden':'Cobrar'}</button>`:''}</div></section>`).join('') ||
          '<div class="r-panel">No hay documentos para mostrar.</div>';
      host.querySelectorAll('[data-pdf]').forEach(b=>b.onclick=async()=>{
        const r = await api('documentos','pdf',{id:list[b.dataset.pdf].id});
        toast(r.ok?'PDF guardado':r.error,r.ok?'success':'warning');
      });
      host.querySelectorAll('[data-cancel]').forEach(b=>b.onclick=async()=>{
        const d = list[b.dataset.cancel];
        if (!await confirmModal({title:'Cancelar '+code(d),message:'El documento se conservará en el historial y ya no se podrá procesar.',confirmLabel:'Cancelar documento',danger:true})) return;
        const r = await api('documentos','cancelar',{id:d.id});
        if (!r.ok) toast(r.error,'error');
        load();
      });
      host.querySelectorAll('[data-process]').forEach(b=>b.onclick=()=>{
        const d = list[b.dataset.process];
        if (oc) return receive(d);
        window.RondaPOS.openCheckoutModal({cotizacion:d.id,clienteNombre:d.tercero,
          items:d.items.map(i=>({...i,precio:i.precio_unitario})),onSuccess:load});
      });
    }
    byId('dc-search').oninput = render;
    render();
  }
  window.RondaDocs = {load,paymentFields,payment,bindPayment};
})();
