(function () {
  const {state, api, toast, esc, esAdmin, confirmModal, openModal, closeModal} = window.Ronda;
  const host = document.getElementById('view-movil');
  async function salesPanel(box, active) {
    const {cop, showTicketModal} = window.Ronda;
    const current = () => active() && box.isConnected;
    const call = (action, data={}) => api('ventas_remotas', action, data);
    const status = await call('estado');
    if (!current()) return;
    if (!status.ok) { box.textContent = status.error; return; }
    const find = s => box.querySelector(s);
    const stamp = v => new Date(v).toLocaleString('es-CO');
    if (!status.visor) {
      const linked = status.vinculada;
      const pending = status.frase;
      box.innerHTML = `<h2>Compartir con otro PC y el celular</h2>
        <p>${linked ? (status.resumen?'Ventas y resumen móvil compartidos.':'Solo se comparten ventas.') :
          pending ? 'Compara esta frase por teléfono con la persona que recibirá las ventas. Solo debe aceptar si coincide.' :
          'Permite consultar el historial de ventas de esta caja desde un PC autorizado. No se incluyen datos de clientes.'}</p>
        ${pending ? '<h2>'+esc(pending)+'</h2><p>Esperando aprobación · Solicitud válida por 24 horas</p>' : ''}
        <div class="fin-line">
          <button class="r-btn r-primary" id="sales-share">${linked?'Enviar ahora':pending?'Verificar aprobación':'Compartir ventas'}</button>
          ${linked&&!status.resumen?'<button class="r-btn" id="sales-enable">Compartir resumen móvil</button>':''}
          ${linked||pending?'<button class="r-btn" id="sales-stop">'+(linked?'Dejar de compartir':'Cancelar solicitud')+'</button>':''}
        </div>${status.ultimo_resumen?'<small>Resumen móvil confirmado · '+stamp(status.ultimo_resumen*1000)+'</small>':''}
        <small>${esc(status.aviso || (linked && status.enviado ? 'Último envío · '+stamp(status.enviado*1000) : ''))}</small>`;
      if (pending) {
        const currentButton = find('#sales-share');
        setTimeout(() => {
          if (current() && currentButton.isConnected && !currentButton.disabled &&
              !document.getElementById('active-modal-backdrop')) salesPanel(box,active);
        }, 10000);
      }
      const run = async action => {
        if (!current()) return;
        box.querySelectorAll('button').forEach(b=>b.disabled=true);
        const r = await call(action);
        if (!current()) return;
        if (!r.ok) toast(r.error || 'No se confirmó el cambio.', 'error');
        await salesPanel(box,active);
      };
      const requestAccess = async () => {
        if (await confirmModal({title:'Compartir ventas y resumen móvil',
          message:'El PC autorizado podrá consultar el historial de ventas de '+state.config.nombre_empresa+
            '. La cuenta vinculada también podrá ver ventas recientes, utilidad, gastos, saldos, inventario y bodegas desde el celular. Puedes dejar de compartir en cualquier momento.',
          confirmLabel:'Compartir'})) await run('solicitar_panel');
      };
      find('#sales-share').onclick = linked||pending ? ()=>run('enviar') : requestAccess;
      if (find('#sales-enable')) find('#sales-enable').onclick=requestAccess;
      if (find('#sales-stop')) find('#sales-stop').onclick = async () => {
        if (await confirmModal({title:'Dejar de compartir',message:'El otro PC y la cuenta vinculada perderán el acceso compartido. Las ventas de la caja se conservarán.',confirmLabel:'Confirmar'})) await run('revocar');
      };
      return;
    }
    const now = new Date();
    const today = new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
    box.innerHTML = `<h2>${esc(status.visor)} · Solo lectura</h2>
      <div class="fin-filter">
        <label>Consultar por<select class="r-select" id="sales-mode"><option value="dia">Fecha</option><option value="turno">Turno</option></select></label>
        <input style="max-width:190px" id="sales-date" class="r-input" aria-label="Fecha de ventas" type="date" value="${today}">
        <input style="max-width:140px" id="sales-shift" class="r-input" aria-label="Número de turno" type="number" min="1" value="1" hidden>
        <button class="r-btn r-primary" id="sales-refresh">Actualizar</button>
      </div><div id="sales-result" aria-live="polite"></div>`;
    const result=find('#sales-result'), day=find('#sales-date'), shift=find('#sales-shift'), mode=find('#sales-mode');
    let seq=0;
    const retry = id => setTimeout(() => {
      if (current() && seq===id && !document.getElementById('active-modal-backdrop')) refresh();
    }, 10000);
    async function refresh() {
      const id=++seq, byDay=mode.value==='dia';
      day.hidden=!byDay;
      shift.hidden=byDay;
      const value=byDay?day.value:shift.value;
      if (!value || (!byDay && !(Number.isInteger(+value) && +value>0))) {
        result.textContent='Selecciona una fecha o un turno válido.';return;
      }
      result.textContent='Consultando…';
      const r=await call('consultar',{[mode.value]:value});
      if (!current() || seq!==id) return;
      if (!r.ok) {result.textContent=r.error; return;}
      if (!r.vinculada) {
        result.innerHTML='<p>En la otra caja, abre Panel móvil y pulsa Compartir ventas. Luego pulsa Actualizar aquí.</p>';
        if (!r.solicitudes?.length) retry(id);
        for (const request of r.solicitudes||[]) {
          const row=document.createElement('div');
          row.className='fin-line';
          row.innerHTML='<strong>'+esc(request.frase)+'</strong><button class="r-btn r-primary">Aceptar</button>';
          row.querySelector('button').onclick=async () => {
            if (!await confirmModal({title:'Confirmar caja',message:'Acepta solo si la otra caja muestra la misma frase que ves aquí. '+request.frase,confirmLabel:'Coincide, aceptar'})) return;
            if (!current() || seq!==id) return;
            const a=await call('aceptar',{id:request.id});
            if (!current()) return;
            if (!a.ok) toast(a.error,'error');
            refresh();
          };
          result.append(row);
        }
        return;
      }
      if (!r.actualizado) {result.textContent='Caja vinculada. Esperando el primer envío.';retry(id);return;}
      const rows=r.lineas;
      setTimeout(() => {
        if (current() && seq===id && !document.getElementById('active-modal-backdrop') &&
            !box.contains(document.activeElement)) refresh();
      }, 60000);
      result.innerHTML='<p>Último envío recibido · '+esc(stamp(r.actualizado))+'</p>';
      if (!rows.length) {result.insertAdjacentHTML('beforeend','<p>Sin ventas recibidas para esta selección.</p>');return;}
      const total=rows.reduce((sum,x)=>sum+Number(x.total),0);
      result.insertAdjacentHTML('beforeend',`<div class="fin-line"><strong>Total ${cop(total)} · ${rows.length} líneas</strong>
        <button class="r-btn" id="sales-detail">Desglose por producto</button></div>
        <div class="table-scroll" style="max-height:360px"><table class="r-table"><thead><tr><th>Fecha</th><th>Turno</th><th>Producto</th><th>Cant.</th><th>Pago</th><th>Total</th></tr></thead>
        <tbody>${rows.map(x=>'<tr><td>'+esc(x.fecha)+'</td><td>'+esc(x.turno??'—')+'</td><td>'+esc(x.nombre)+'</td><td>'+esc(x.cantidad)+'</td><td>'+esc(x.cortesia?'Cortesía':x.metodo)+'</td><td>'+cop(x.total)+'</td></tr>').join('')}</tbody></table></div>`);
      find('#sales-detail').onclick=()=>showTicketModal('Desglose · '+r.empresa,r.texto,null,'ventas_'+mode.value+'_'+value+'.pdf');
    }
    mode.onchange=day.onchange=shift.onchange=find('#sales-refresh').onclick=refresh;
    refresh();
  }
  window.loadPanelMovil = async function () {
    const user = state.user;
    const current = () => esAdmin() && user===state.user && state.activeView==='movil';
    const status = await api('panel_movil','estado');
    if(!current())return;
    if(!status.ok)return toast(status.error,'error');
    host.innerHTML = `<div class="view-scroll fin-wrap"><h1 class="view-title">Panel móvil</h1>
      <section class="r-panel"><h2>Acceso con correo y contraseña</h2>
        <p>Abre <strong>ronda-panel.expo.app</strong> en el celular. Inicia sesión con tu cuenta de nube y elige el negocio.</p></section>
      <section class="r-panel" id="sales-panel"></section>
      <section class="r-panel"><h2>Acceso temporal opcional</h2>
        <p>Escanea el QR con la cámara de tu teléfono. Podrás consultar ventas, rentabilidad, inventario y lotes durante 7 días.</p>
        <div class="fin-line"><strong>${status.active?'Enlace generado':'Sin enlace activo'}</strong>
        <button class="r-btn r-primary" id="pm-qr">${status.active?'Renovar QR':'Generar QR'}</button>
        ${status.active||status.pending?'<button id="pm-off" class="r-btn">Revocar acceso</button>':''}</div>
        <small>Este enlace es independiente de las ventas compartidas entre computadores. El enlace es privado. Cualquier persona que lo tenga podrá consultar los datos hasta que venza o lo revoques.</small>
      </section>
      <section class="r-panel"><h2>Envíos al celular</h2>
        <div class="fin-line"><span>${status.sent?'Último envío confirmado · '+new Date(status.sent*1000).toLocaleString('es-CO'):'Sin envíos confirmados'}</span>
        <button class="r-btn" id="pm-send">Sincronizar ahora</button></div>
        <p class="fin-red" role="status">${esc(status.error || (status.pending?'Envío pendiente. Se reintentará automáticamente.':''))}</p>
        <small>Ronda comprueba los cambios cada 30 segundos mientras está abierta. Si se interrumpe la conexión, el teléfono mostrará el último resumen recibido. El panel es de solo lectura y no reemplaza la copia de seguridad.</small>
      </section></div>`;
    salesPanel(host.querySelector('#sales-panel'),current);
    async function act(action) {
      if(action!=='enviar' && (status.active||status.pending)){
        if(!await confirmModal({title:action==='revocar'?'Revocar acceso':'Renovar QR',message:'El enlace anterior dejará de funcionar al confirmar el cambio en Supabase.',confirmLabel:'Continuar'}))return;
      }
      if(!current())return;
      const buttons=host.querySelectorAll('button');
      buttons.forEach(b=>b.disabled=true);
      const result=await api('panel_movil',action);
      buttons.forEach(b=>b.disabled=false);
      if(!current())return;
      await window.loadPanelMovil();
      if(!current())return;
      if(!result.ok)return toast(result.error,'error',6500);
      if(action!=='vincular')return toast(action==='revocar'?'Acceso revocado':'Envío confirmado','success');
      openModal({title:'Escanea para abrir el panel',bodyHtml:`<div class="fin-form">
        <img src="${esc(result.qr)}" alt="QR privado de consulta" style="width:min(100%,300px);margin:auto;background:white">
        <label>Enlace privado · 7 días<input class="r-input" readonly id="pm-link" value="${esc(result.link)}"></label>
        <button class="r-btn r-primary" id="pm-copy">Copiar enlace</button><button class="r-btn" id="pm-close">Listo</button></div>`,
        onMount(root){
          root.querySelector('#pm-close').onclick=closeModal;
          root.querySelector('#pm-copy').onclick=async()=>{
            const input=root.querySelector('#pm-link');
            input.select();
            try{await navigator.clipboard.writeText(input.value);toast('Enlace copiado','success');}
            catch{toast('Pulsa Ctrl+C para copiar el enlace seleccionado.','info');}
          };
        }});
    }
    host.querySelector('#pm-qr').onclick=()=>act('vincular');
    host.querySelector('#pm-send').onclick=()=>act('enviar');
    const off=host.querySelector('#pm-off');
    if(off)off.onclick=()=>act('revocar');
  };
})();
