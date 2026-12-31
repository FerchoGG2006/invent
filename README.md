# 📦 Sistema POS - Control de Inventario y Ventas

¡Bienvenido al manual de uso de tu nuevo sistema de ventas e inventario! Este programa ha sido diseñado para que sea súper fácil de usar, rápido y muy seguro. No necesitas saber nada de programación ni tecnicismos para operarlo.

Aquí tienes una guía sencilla para que empieces a sacarle el máximo provecho en tu negocio.

---

## 🚀 ¿Cómo empezar a usar el programa?

Solo necesitas hacer doble clic en el archivo **`InventarioPOS.exe`** en tu computadora. 

> 💡 **Nota sobre actualizaciones**: Cada vez que se abra el programa y tengas conexión a internet, el sistema buscará si hay una versión más nueva. Si existe, te aparecerá un aviso en pantalla y podrás actualizar el programa a la última versión con un solo clic. ¡Sin complicaciones!

---

## 🛠️ Guía Paso a Paso para el Día a Día

### 1. Configuración Inicial (Solo la primera vez)
Al abrir el programa por primera vez, el sistema te pedirá los datos de tu negocio:
* Nombre del negocio, teléfono, dirección y un mensaje bonito que saldrá en la parte inferior de tus recibos/tickets.
* Selecciona tu país para ajustar la configuración de impuestos local.
* Crea tu primer usuario **Administrador** y escribe una contraseña segura que recuerdes. ¡No la compartas!

---

### 2. Configurar tu Inventario (Tus Productos)
Antes de vender, debes registrar los productos que tienes disponibles.
1. Ve a la pestaña **📦 Inventario**.
2. Haz clic en **Agregar Producto** (o en el botón con el ícono correspondiente).
3. Llena los datos básicos:
   * **Código**: Puede ser un código de barras (usando tu lector) o uno corto inventado por ti (ej: `SHAMP01`).
   * **Nombre**: El nombre del producto o servicio (ej: `Corte de Cabello`, `Cera para Barba`).
   * **Precios**: Escribe cuánto te cuesta a ti comprarlo (**Costo**) y a cuánto lo vendes al público (**Venta**). El programa calculará automáticamente tu porcentaje de ganancia.
   * **Stock (Cantidad)**: Cuántas unidades tienes físicamente en este momento.
   * **Stock Mínimo (Alerta)**: Si configuras esto en `3`, el sistema te avisará con una alerta visual cuando te queden 3 unidades o menos de ese producto para que no te quedes desabastecido.
   * **Imagen**: Puedes subir una foto del producto para identificarlo visualmente.

---

### 3. Abrir Caja (Al iniciar tu jornada)
Es importante que el sistema sepa cuánto dinero tienes al abrir el negocio para dar el cambio (sencillo).
1. Ve a la pestaña **💵 Caja**.
2. Registra el **Monto de Apertura** (por ejemplo, si empiezas el día con `$50,000` en efectivo para dar cambio).
3. A partir de ese momento, todas las ventas en efectivo se sumarán automáticamente a tu caja.
4. Si necesitas sacar dinero para pagar algo (ej: comprar bolsas o papelería), usa el botón **Registrar Salida de Dinero** para mantener tus cuentas claras.

---

### 4. Realizar una Venta (Punto de Venta / POS)
¡La parte principal! Cuando llegue un cliente a pagar:
1. Ve a la pestaña **🛒 Punto de Venta**.
2. Busca el producto escribiendo su nombre o pasando el lector por el código de barras.
3. Haz doble clic sobre el producto o presiona "Agregar" para sumarlo al carrito.
4. En el carrito puedes:
   * Cambiar la cantidad de unidades.
   * Aplicar un **Descuento** en dinero si quieres hacer una oferta.
   * Marcarlo como **Cortesía** (el precio será $0 y te pedirá escribir quién autorizó el regalo).
5. Escribe el nombre del cliente si deseas que su nombre aparezca en el ticket.
6. Elige cómo te va a pagar: **Efectivo** o **Transferencia**.
7. Haz clic en **Cobrar y Generar Ticket**. El sistema:
   * Descontará automáticamente los productos vendidos de tu inventario.
   * Abrirá el cajón monedero (si tienes uno conectado).
   * Imprimirá el ticket térmico en tu impresora configurada.

---

### 5. Reportes y Cierre de Caja (Al finalizar el día)
Para saber cómo va tu negocio y retirar las ganancias de forma segura:
1. Ve a la pestaña **📊 Historial de Ventas**.
2. **Corte de Caja**: Haz clic en este botón para ver un resumen rápido de cuánto se vendió hoy en efectivo, cuánto en transferencia y cuál fue tu **Ganancia Real (Utilidad)** restando lo que te costaron los productos. Puedes imprimir este reporte o copiarlo al portapapeles.
3. **Anular Ventas**: Si te equivocaste en una venta, puedes seleccionarla en la lista y hacer clic en **Anular Venta**. El dinero se restará del reporte y los productos volverán automáticamente al inventario.
4. **Ver Copia de Ticket**: Si un cliente te pide copia de su recibo anterior, búscalo en la lista y presiona **Ver/Imprimir Ticket**.
5. **Respaldar DB**: ¡Súper Importante! Haz clic en este botón al menos una vez a la semana para guardar una copia de seguridad de toda tu información en una memoria USB o en otra carpeta. Si tu computadora se daña, no perderás tus datos.

---

### 6. ☁️ Sincronización en la Nube y Panel Web (Desde cualquier lugar)
Si activas la conexión a la nube en la configuración, obtendrás superpoderes para tu negocio:
* **Sincronización Automática**: El sistema de escritorio sube tus productos y ventas a internet de forma segura cada 30 segundos. Verás un indicador arriba que dice `☁️ Nube OK` para saber que todo está al día.
* **Funciona sin internet**: Si tu internet falla, el programa de escritorio sigue registrando ventas de forma normal. Cuando vuelva la conexión, subirá todo lo acumulado automáticamente sin que hagas nada.
* **🌐 Tu Página Web de Administración**: Ahora puedes ver cómo va tu barbería desde tu teléfono móvil o laptop desde tu hogar o viaje, abriendo el Panel Web:
  * **Estadísticas Visuales**: Mira gráficos sencillos de cuánto dinero vas ganando, cuáles son los métodos de pago preferidos y qué productos se venden más.
  * **Inventario al Instante**: Conoce cuántos productos te quedan y cuáles tienen alerta de bajo stock para hacer las compras a tiempo.
  * **Acceso Seguro**: Tu panel está protegido por contraseña para que solo tú o las personas autorizadas puedan ver las ganancias.

---


## ❓ Preguntas Frecuentes (FAQ)

#### ¿Qué hago si me sale un aviso de "Alerta de Stock"?
Significa que algunos de tus productos se están agotando. Ve a la pestaña de inventario, busca los que tienen el aviso rojo 🚨 y haz un pedido a tus proveedores para reabastecerlos.

#### ¿Cómo cambio los datos de mi negocio o la impresora?
En la pestaña de **Historial de Ventas**, haz clic en el botón de **⚙️ Configuración**. Allí podrás modificar el nombre, dirección, mensaje de pie de página y seleccionar cuál de las impresoras conectadas a tu computadora imprimirá los tickets de venta.

#### ¿Puedo borrar todos los datos de prueba que ingresé?
Sí. En la pestaña de **Historial de Ventas** tienes un botón llamado **Vaciar Sistema**. Te pedirá confirmación de seguridad y borrará las ventas y productos de prueba para que dejes el sistema limpio y listo para trabajar en serio.

---
*Manual actualizado para la versión 1.0.0. Desarrollado con 💙 para facilitarte el control de tu negocio.*

## Finanzas · Ronda 2.5.0

En la aplicación de escritorio, entra como administrador y abre **Finanzas**. Selecciona **Hoy**, **Este mes** o un intervalo de fechas. Los saldos por cobrar y por pagar siempre corresponden al día actual.

- **Registrar gasto** permite indicar la categoría, el concepto y el origen del pago. Si el dinero sale del efectivo del turno, selecciona **Efectivo del turno abierto**. Si ya lo registraste en Caja, busca el egreso en **Gastos por categoría** y clasifícalo una sola vez.
- Para un gasto pendiente, selecciona **Crédito** e indica el vencimiento. El gasto se reconoce en la fecha indicada. Los abonos posteriores reducen la deuda sin descontar el gasto de nuevo.
- Desde la versión 2.6, las compras a crédito crean una deuda por el saldo. El costo de la mercancía se descuenta al venderla.
- La utilidad operativa estimada resta a las ventas netas el costo histórico de los productos vendidos y cortesías, las mermas y los gastos clasificados. Excluye impuestos registrados, propinas y domicilios. Las mermas anteriores a la actualización se estiman al costo actual.
- En las devoluciones parciales se prorratean los descuentos, propinas, impuestos, domicilios y pagos. Si el importe supera el saldo del fiado, revisa los abonos antes de procesar la devolución.
- Los movimientos financieros se guardan en la base local del negocio. Inclúyela en tus copias de seguridad. No se sincronizan con Supabase.

## Documentos y compras · Ronda 2.6.0

Entra como administrador en la aplicación de escritorio.

- **Proveedores → Registrar compra**. Selecciona Contado o Crédito. Para crédito, indica el anticipo y la fecha de vencimiento. El saldo aparece en Finanzas, donde puedes abonar. Los pagos iniciales se consideran externos al turno. El historial de compras muestra el saldo actualizado.
- **Documentos → Cotizaciones**. Elige cliente, fecha de vigencia, artículos y precios. Descarga el PDF o pulsa Cobrar para registrar la venta. Solo se descuenta inventario al confirmar el cobro. Si vence, crea una nueva cotización.
- **Documentos → Órdenes de compra**. Selecciona proveedor, fecha de entrega y artículos. Al recibir la orden completa, indica la referencia y el pago. Para una entrega distinta, cancela la orden pendiente y registra lo recibido como compra directa.
- Puedes cancelar documentos pendientes sin afectar inventario ni saldos. Las cotizaciones y órdenes se guardan localmente. Las compras anteriores no generan deudas retroactivas. No dupliques las deudas automáticas con Nueva deuda.

## Inventario avanzado · Ronda 2.7.0

Entra como administrador y abre **Bodegas**. Las existencias anteriores quedan en Principal sin lote. El inventario general sigue mostrando el total físico, incluidos los vencidos. El valor a costo usa el costo actual del producto.

1. Crea una bodega. En la fila del producto, pulsa **Gestionar** para asignar lote y vencimiento a unidades existentes o trasladarlas a otra bodega. El traslado conserva el lote y no cambia el total.
2. Al registrar una compra o recibir una orden, elige la bodega y despliega **Lotes y vencimientos por producto**. Si la compra directa incluye varios lotes de un mismo producto, añade una línea por lote.
3. Selecciona **Cambiar bodega de venta** para elegir el origen de todos los cobros locales, incluidas mesas y cotizaciones. Se despachan primero las unidades con vencimiento más cercano. Se permite vender hasta el día de vencimiento inclusive. Las devoluciones de ventas nuevas regresan al origen. Las anteriores regresan a Principal sin lote.
4. Filtra por producto, código, lote, stock bajo, vencidos o próximos 30 días. En **Gestionar**, el conteo reemplaza el saldo físico del origen seleccionado. La merma descuenta unidades y registra su costo en Finanzas. Los ajustes del inventario general afectan Principal sin lote.
5. El historial de Bodegas muestra los últimos 300 movimientos. La distribución, lotes e historial son locales. Supabase no replica ese detalle. Usa copias completas de la base local para conservarlo y evita vender desde varios equipos sobre el mismo inventario.

## Panel móvil · Ronda 2.8.0

En Windows, entra como administrador y abre **Panel móvil → Generar QR**. Escanea el código desde el celular. El enlace da acceso de lectura durante siete días. Renovarlo reemplaza el anterior. Para bloquearlo, pulsa **Revocar acceso** y comprueba que el escritorio confirme la operación. El navegador consulta los cambios cada 30 segundos mientras la pestaña está visible.

El panel muestra las ventas netas, gastos y utilidad estimada de los últimos 1, 7 o 30 días, saldos, turnos abiertos, las últimas 60 líneas de venta y la distribución de inventario por lotes. Usa el calendario del punto de venta. No incluye datos de contacto ni credenciales. Las ventas recientes muestran el importe cobrado por línea, que puede incluir propinas, impuestos y domicilios.

- La base SQLite de cada negocio sigue siendo la fuente de los datos. El panel recibe un resumen de solo lectura. No sirve para restaurar la base ni editar existencias desde el celular.
- El equipo consulta los cambios cada 30 segundos. Al fallar la conexión conserva el envío pendiente y reintenta con espera progresiva hasta cinco minutos. La próxima lectura incluye correcciones, anulaciones y devoluciones. Los envíos anteriores no reemplazan versiones nuevas.
- Los vínculos de escritura son específicos del equipo, usuario de Windows y negocio. Las claves se protegen con DPAPI fuera de la base de datos. Un equipo nuevo necesita vinculación previa o una sesión de administrador autorizada en el proyecto de Ronda. No compartas los enlaces ni los códigos QR.
- Sin conexión, los cambios de acceso se hacen efectivos solo al restablecer la comunicación. Al cerrar el escritorio se conserva la última información publicada, con la hora de envío.
