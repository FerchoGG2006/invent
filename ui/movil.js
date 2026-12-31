(function () {
  const {state, api, toast, esc, esAdmin, confirmModal, openModal, closeModal} = window.Ronda;
  const host = document.getElementById('view-movil');
  window.loadPanelMovil = async function () {
    const user = state.user;
    const current = () => esAdmin() && user===state.user && state.activeView==='movil';
    const status = await api('panel_movil','estado');
    if(!current())return;
    if(!status.ok)return toast(status.error,'error');
    host.innerHTML = `<div class="view-scroll fin-wrap"><h1 class="view-title">Panel móvil</h1>
      <section class="r-panel"><h2>Consulta ${esc(state.config.nombre_empresa)} desde el celular</h2>
        <p>Escanea el QR con la cámara de tu teléfono. Podrás consultar ventas, rentabilidad, inventario y lotes durante 7 días.</p>
        <div class="fin-line"><strong>${status.active?'Enlace generado':'Sin enlace activo'}</strong>
        <button class="r-btn r-primary" id="pm-qr">${status.active?'Renovar QR':'Generar QR'}</button>
        ${status.active||status.pending?'<button id="pm-off" class="r-btn">Revocar acceso</button>':''}</div>
        <small>El enlace es privado. Cualquier persona que lo tenga podrá consultar los datos hasta que venza o lo revoques.</small>
      </section>
      <section class="r-panel"><h2>Sincronización con Supabase</h2>
        <div class="fin-line"><span>${status.sent?'Último envío confirmado · '+new Date(status.sent*1000).toLocaleString('es-CO'):'Sin envíos confirmados'}</span>
        <button class="r-btn" id="pm-send">Sincronizar ahora</button></div>
        <p class="fin-red" role="status">${esc(status.error || (status.pending?'Envío pendiente. Se reintentará automáticamente.':''))}</p>
        <small>Ronda comprueba los cambios cada 30 segundos mientras está abierta. Si se interrumpe la conexión, el teléfono mostrará el último resumen recibido. El panel es de solo lectura y no reemplaza la copia de seguridad.</small>
      </section></div>`;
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
