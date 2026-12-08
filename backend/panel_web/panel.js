/*
 * Panel web de Tutor Educa para administradores (superadmin y admin de colegio).
 *
 * Reglas de este archivo:
 *  - Todo texto que viene del servidor entra a la página como TEXTO (textContent), nunca como HTML.
 *  - La contraseña nunca se guarda; el token de acceso vive solo en memoria y el de renovación en sessionStorage
 *    (se borra al cerrar la pestaña). Tras 20 minutos sin actividad la sesión se cierra.
 *  - Las reglas de quién puede qué las hace cumplir el SERVIDOR; aquí solo se ocultan botones que no corresponden.
 */
"use strict";
(function () {
  const RAIZ = document.getElementById("app");
  const AVISOS = document.getElementById("aviso");
  const MODALES = document.getElementById("modales");
  const MINUTOS_INACTIVIDAD = 20;
  const LIMITE_PERSONAS = 1000;
  const CLAVE_SESION = "tutor_panel";
  const PERFILES = { estudiante: "Estudiante", docente: "Docente", apoderado: "Apoderado/a",
                     admin: "Administrador/a", superadmin: "Superadministrador/a" };

  const estado = { sesion: null, pagina: "personas", colegios: [], colegioId: null, cursos: [], personas: [],
                   docentes: [], filtros: { rol: "", buscar: "", curso: "" }, cargando: false, error: "",
                   errores: null, erroresDias: 30, erroresColegio: "", eventos: [], reloj: null, opiniones: null, alertas: null, contactos: null, iaEstado: null, admins: [], materia: null, editor: null,
                   eventosAnio: new Date().getFullYear() };

  // ======================================================================================================
  // Utilidades
  // ======================================================================================================
  function h(etiqueta, atributos, ...hijos) {
    const nodo = document.createElement(etiqueta);
    for (const [clave, valor] of Object.entries(atributos || {})) {
      if (valor === null || valor === undefined || valor === false) continue;
      if (clave === "clase") nodo.className = valor;
      else if (clave.startsWith("al")) nodo.addEventListener(clave.slice(2).toLowerCase(), valor);
      else if (valor === true) nodo.setAttribute(clave, "");
      else nodo.setAttribute(clave, String(valor));
    }
    for (const hijo of hijos.flat(Infinity)) {
      if (hijo === null || hijo === undefined || hijo === false) continue;
      nodo.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
    }
    return nodo;
  }

  const normalizar = (texto) => String(texto || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  function fechaCorta(texto) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(texto || "");
    return m ? `${m[3]}-${m[2]}-${m[1]}` : (texto || "");
  }

  function avisar(texto, tipo) {
    const caja = h("div", { clase: tipo || "" }, texto);
    AVISOS.append(caja);
    setTimeout(() => caja.remove(), tipo === "error" ? 9000 : 5000);
  }

  class ErrorPanel extends Error {
    constructor(mensaje, codigo) { super(mensaje); this.codigo = codigo || 0; }
  }

  function mensajeDeError(datos, codigo) {
    const detalle = datos && datos.detail;
    if (typeof detalle === "string") return detalle;
    if (detalle && typeof detalle.mensaje === "string") return detalle.mensaje;
    if (Array.isArray(detalle) && detalle.length) {
      const campo = (detalle[0].loc || []).slice(-1)[0];
      return `Revisa los datos${campo ? ` (campo «${campo}»)` : ""}: ${detalle[0].msg || "no son válidos"}.`;
    }
    if (codigo >= 500) return "El servidor tuvo un problema. Inténtalo de nuevo en un momento.";
    return "No se pudo completar la acción.";
  }

  // ======================================================================================================
  // Conexión con la API y sesión
  // ======================================================================================================
  async function pedir(metodo, ruta, cuerpo, opciones) {
    const { sinSesion = false, reintentar = true } = opciones || {};
    const cabeceras = { "Content-Type": "application/json" };
    if (!sinSesion && estado.sesion && estado.sesion.acceso) cabeceras.Authorization = `Bearer ${estado.sesion.acceso}`;
    let respuesta;
    try {
      respuesta = await fetch(ruta, { method: metodo, headers: cabeceras, cache: "no-store",
                                      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });
    } catch (e) {
      throw new ErrorPanel("No hay conexión con el servidor. Revisa tu internet e inténtalo de nuevo.", 0);
    }
    if (respuesta.status === 401 && !sinSesion && reintentar && estado.sesion && estado.sesion.renovacion) {
      if (await renovar()) return pedir(metodo, ruta, cuerpo, { sinSesion, reintentar: false });
      cerrarSesion("Tu sesión venció. Ingresa de nuevo.");
      throw new ErrorPanel("Tu sesión venció. Ingresa de nuevo.", 401);
    }
    let datos = null;
    try { datos = await respuesta.json(); } catch (e) { datos = null; }
    if (!respuesta.ok) {
      const fallo = new ErrorPanel(mensajeDeError(datos, respuesta.status), respuesta.status);
      fallo.errores = (datos && datos.detail && Array.isArray(datos.detail.errores)) ? datos.detail.errores : [];
      throw fallo;
    }
    return datos;
  }

  async function renovar() {
    try {
      const datos = await pedir("POST", "/renovar", { token_renovacion: estado.sesion.renovacion },
                                { sinSesion: true });
      estado.sesion.acceso = datos.token_acceso;
      return true;
    } catch (e) { return false; }
  }

  function guardarSesion() {
    try {
      sessionStorage.setItem(CLAVE_SESION, JSON.stringify({ renovacion: estado.sesion.renovacion,
                                                            usuario: estado.sesion.usuario }));
    } catch (e) { /* sin almacenamiento: la sesión dura hasta recargar */ }
  }

  function aceptarSesion(datos, activando) {
    const rol = datos.usuario.rol;
    if (rol !== "admin" && rol !== "superadmin" && rol !== "docente") {
      throw new ErrorPanel((activando ? "Tu cuenta quedó activada. " : "")
                           + "Este panel es para docentes y administradores: ingresa desde la app Tutor Educa.", 403);
    }
    estado.sesion = { acceso: datos.token_acceso, renovacion: datos.token_renovacion, usuario: datos.usuario };
    guardarSesion();
    reiniciarInactividad();
  }

  let temporizador = null;
  function reiniciarInactividad() {
    clearTimeout(temporizador);
    if (!estado.sesion) return;
    temporizador = setTimeout(() => cerrarSesion("Cerramos tu sesión por inactividad."),
                              MINUTOS_INACTIVIDAD * 60 * 1000);
  }

  function cerrarSesion(mensaje) {
    clearTimeout(temporizador);
    estado.sesion = null;
    estado.personas = []; estado.cursos = []; estado.docentes = []; estado.colegios = []; estado.colegioId = null;
    estado.errores = null; estado.erroresColegio = "";
    estado.filtros = { rol: "", buscar: "", curso: "" };
    try { sessionStorage.removeItem(CLAVE_SESION); } catch (e) { /* nada que borrar */ }
    MODALES.replaceChildren();
    vistaIngreso();
    if (mensaje) avisar(mensaje);
  }

  // ======================================================================================================
  // Ventanas (modales)
  // ======================================================================================================
  function modal(titulo, cuerpo, botones) {
    const anterior = document.activeElement;
    const id = `modal-${Math.random().toString(36).slice(2, 8)}`;
    const caja = h("div", { clase: "modal", role: "dialog", "aria-modal": "true", "aria-labelledby": id },
                   h("h2", { id }, titulo), cuerpo,
                   botones && botones.length ? h("div", { clase: "modal-botones" }, botones) : null);
    const fondo = h("div", { clase: "fondo-modal" }, caja);
    const cerrar = () => {
      document.removeEventListener("keydown", alTeclear);
      fondo.remove();
      if (anterior && anterior.focus) anterior.focus();
    };
    const alTeclear = (e) => { if (e.key === "Escape") cerrar(); };
    document.addEventListener("keydown", alTeclear);
    MODALES.append(fondo);
    const primero = caja.querySelector("input, select, textarea") || caja.querySelector("button");
    if (primero) primero.focus();
    return { cerrar, caja };
  }

  function botonCerrar(ventana, texto) {
    return h("button", { clase: "boton contorno", type: "button", alClick: () => ventana.cerrar() }, texto || "Cerrar");
  }

  /** Ventana con un formulario. ``alEnviar`` recibe (cerrar) y puede lanzar ErrorPanel para mostrar el motivo. */
  function ventanaFormulario(titulo, campos, textoEnviar, alEnviar) {
    const error = h("div", { clase: "error-formulario", role: "alert", hidden: true });
    const enviar = h("button", { clase: "boton", type: "submit" }, textoEnviar);
    const formulario = h("form", { clase: "formulario", novalidate: true }, campos, error, h("div", { clase: "modal-botones" }));
    const ventana = modal(titulo, formulario, []);
    const botones = formulario.querySelector(".modal-botones");
    botones.append(botonCerrar(ventana, "Cancelar"), enviar);
    formulario.addEventListener("submit", async (e) => {
      e.preventDefault();
      error.hidden = true;
      enviar.disabled = true;
      try {
        await alEnviar(ventana.cerrar);
      } catch (fallo) {
        error.textContent = fallo.message || "No se pudo completar la acción.";
        error.hidden = false;
      } finally {
        enviar.disabled = false;
      }
    });
    return ventana;
  }

  function confirmar(titulo, texto, textoBoton, alConfirmar, peligro) {
    const error = h("div", { clase: "error-formulario", role: "alert", hidden: true });
    const aceptar = h("button", { clase: peligro ? "boton peligro" : "boton", type: "button" }, textoBoton);
    const ventana = modal(titulo, h("div", { clase: "formulario" }, h("p", {}, texto), error), []);
    ventana.caja.querySelector(".formulario").append(h("div", { clase: "modal-botones" },
                                                       botonCerrar(ventana, "Cancelar"), aceptar));
    aceptar.addEventListener("click", async () => {
      aceptar.disabled = true; error.hidden = true;
      try { await alConfirmar(ventana.cerrar); }
      catch (fallo) { error.textContent = fallo.message; error.hidden = false; }
      finally { aceptar.disabled = false; }
    });
    return ventana;
  }

  // ======================================================================================================
  // Códigos de invitación
  // ======================================================================================================
  function nombreColegioActual() {
    const u = estado.sesion.usuario;
    if (u.rol === "admin") return u.colegio || "";
    const c = estado.colegios.find((x) => x.id === estado.colegioId);
    return c ? c.nombre : "";
  }

  function mensajeInvitacion(persona, codigo, vence, colegio) {
    const primero = String(persona.nombre || "").split(/\s+/)[0];
    const donde = persona.rol === "admin"
      ? `Entra a ${location.origin}/panel y toca «Tengo un código».`
      : "Abre la app y toca «Tengo un código».";
    return [`Hola ${primero}, te invitan a Tutor Educa${colegio ? ` (${colegio})` : ""}.`,
            `1) ${donde}`,
            `2) Escribe tu correo: ${persona.correo}`,
            `3) Escribe este código: ${codigo} (sirve una sola vez y vence el ${fechaCorta(vence)}).`,
            "4) Elige tu propia contraseña. Nadie más la conoce."].join("\n");
  }

  async function copiar(texto, areaTexto) {
    try {
      await navigator.clipboard.writeText(texto);
    } catch (e) {
      areaTexto.focus(); areaTexto.select();
      if (!document.execCommand || !document.execCommand("copy")) {
        avisar("No se pudo copiar solo: selecciona el texto y cópialo.", "error");
        return;
      }
    }
    avisar("Mensaje copiado. Pégalo en WhatsApp o en un correo.", "exito");
  }

  /** ``cuentas``: [{persona, codigo, vence_en}]. El código se muestra UNA vez; el servidor solo guarda su huella. */
  function mostrarCodigos(titulo, cuentas) {
    const colegio = nombreColegioActual();
    const bloques = cuentas.map(({ persona, codigo, vence_en: vence }) => {
      const mensaje = mensajeInvitacion(persona, codigo, vence, colegio);
      const area = h("textarea", { readonly: true, "aria-label": `Mensaje para ${persona.nombre}` }, mensaje);
      return h("div", { clase: "codigo-caja" },
               h("strong", {}, persona.nombre), h("span", { clase: "nota" }, persona.correo),
               h("div", { clase: "codigo" }, codigo),
               h("span", { clase: "nota" }, `Sirve una sola vez y vence el ${fechaCorta(vence)}.`),
               area,
               h("button", { clase: "boton chico", type: "button", alClick: () => copiar(mensaje, area) },
                 "Copiar mensaje"));
    });
    const ventana = modal(titulo, h("div", { clase: "formulario" },
      h("p", { clase: "advertencia" }, "Guarda o envía el código ahora: por seguridad no se vuelve a mostrar. "
        + "Si se pierde, genera uno nuevo."), bloques), []);
    ventana.caja.append(h("div", { clase: "modal-botones" }, botonCerrar(ventana, "Listo")));
    return ventana;
  }

  // ======================================================================================================
  // Ingreso
  // ======================================================================================================
  function campo(etiqueta, atributos, ayuda) {
    const entrada = h(atributos.tipo === "select" ? "select" : "input", { ...atributos, tipo: undefined,
                      type: atributos.tipo === "select" ? undefined : (atributos.tipo || "text") });
    return { nodo: h("label", {}, etiqueta, entrada, ayuda ? h("span", { clase: "ayuda" }, ayuda) : null), entrada };
  }

  function vistaIngreso() {
    let modo = "ingresar";
    const caja = h("div", { clase: "ingreso-tarjeta" });
    const dibujar = () => {
      const error = h("div", { clase: "error-formulario", role: "alert", hidden: true });
      const mostrarError = (texto) => { error.textContent = texto; error.hidden = false; };
      let formulario;
      if (modo === "ingresar") {
        const correo = campo("Correo", { id: "correo", type: "email", autocomplete: "username", required: true });
        const clave = campo("Contraseña", { id: "clave", type: "password", autocomplete: "current-password", required: true });
        const boton = h("button", { clase: "boton", type: "submit" }, "Ingresar");
        formulario = h("form", { clase: "formulario", novalidate: true }, correo.nodo, clave.nodo, error, boton);
        formulario.addEventListener("submit", async (e) => {
          e.preventDefault(); error.hidden = true; boton.disabled = true;
          try {
            if (!correo.entrada.value.trim() || !clave.entrada.value) throw new ErrorPanel("Escribe tu correo y tu contraseña.");
            const datos = await pedir("POST", "/login", { correo: correo.entrada.value.trim(), clave: clave.entrada.value },
                                      { sinSesion: true });
            aceptarSesion(datos);
            await arrancar();
          } catch (fallo) { mostrarError(fallo.message); } finally { boton.disabled = false; }
        });
      } else {
        const correo = campo("Correo", { id: "correo", type: "email", autocomplete: "username", required: true });
        const codigo = campo("Código de invitación", { id: "codigo", type: "text", autocomplete: "one-time-code",
                             autocapitalize: "characters", required: true }, "Ejemplo: ABCDE-FGHJK");
        const clave = campo("Elige tu contraseña", { id: "clave-nueva", type: "password", autocomplete: "new-password",
                            required: true }, "Al menos 10 caracteres, mezclando letras y números.");
        const repetir = campo("Repite la contraseña", { id: "clave-repetida", type: "password",
                              autocomplete: "new-password", required: true });
        const boton = h("button", { clase: "boton", type: "submit" }, "Activar mi cuenta");
        formulario = h("form", { clase: "formulario", novalidate: true }, correo.nodo, codigo.nodo, clave.nodo, repetir.nodo,
                       error, boton);
        formulario.addEventListener("submit", async (e) => {
          e.preventDefault(); error.hidden = true; boton.disabled = true;
          try {
            if (clave.entrada.value !== repetir.entrada.value) throw new ErrorPanel("Las dos contraseñas no coinciden.");
            const datos = await pedir("POST", "/activar", { correo: correo.entrada.value.trim(),
                                      codigo: codigo.entrada.value.trim(), clave: clave.entrada.value }, { sinSesion: true });
            aceptarSesion(datos, true);
            await arrancar();
          } catch (fallo) { mostrarError(fallo.message); } finally { boton.disabled = false; }
        });
      }
      const pestanas = h("div", { clase: "pestanas" },
        h("button", { clase: modo === "ingresar" ? "boton" : "boton contorno", type: "button",
                      alClick: () => { modo = "ingresar"; dibujar(); } }, "Ingresar"),
        h("button", { clase: modo === "codigo" ? "boton" : "boton contorno", type: "button",
                      alClick: () => { modo = "codigo"; dibujar(); } }, "Tengo un código"));
      caja.replaceChildren(
        h("div", { clase: "marca" }, h("div", { clase: "marca-icono", "aria-hidden": "true" }, "T"),
          h("div", {}, h("h1", {}, "Tutor Educa"), h("small", {}, "Panel de administración"))),
        pestanas, formulario);
      const primero = formulario.querySelector("input");
      if (primero) primero.focus();
    };
    dibujar();
    RAIZ.replaceChildren(h("div", { clase: "ingreso" }, caja));
  }

  // ======================================================================================================
  // Carga de datos y navegación
  // ======================================================================================================
  const esSuper = () => estado.sesion.usuario.rol === "superadmin";
  const esDocente = () => estado.sesion.usuario.rol === "docente";

  function consulta(parametros) {
    const p = new URLSearchParams();
    if (esSuper() && estado.colegioId !== null) p.set("colegio_id", estado.colegioId);
    for (const [clave, valor] of Object.entries(parametros || {})) p.set(clave, valor);
    const texto = p.toString();
    return texto ? `?${texto}` : "";
  }

  async function cargarColegios() {
    estado.colegios = await pedir("GET", "/admin/colegios");
    if (esSuper()) {
      const activos = estado.colegios.filter((c) => c.activo);
      if (!activos.some((c) => c.id === estado.colegioId)) estado.colegioId = activos.length ? activos[0].id : null;
    }
  }

  async function cargarPagina() {
    estado.error = "";
    if (estado.pagina === "materia") { estado.materia = await pedir("GET", "/materia"); return; }
    if (estado.pagina === "colegios") { await cargarColegios(); return; }
    if (estado.pagina === "errores") {
      const parametros = { dias: estado.erroresDias };
      if (esSuper() && estado.erroresColegio) parametros.colegio_id = estado.erroresColegio;
      const p = new URLSearchParams(parametros).toString();
      estado.errores = await pedir("GET", `/admin/errores?${p}`);
      return;
    }
    if (esSuper() && estado.colegioId === null) return;       // todavía no hay colegio donde trabajar
    if (estado.pagina === "personas") {
      [estado.cursos, estado.personas] = await Promise.all([
        pedir("GET", `/admin/cursos${consulta()}`),
        pedir("GET", `/admin/usuarios${consulta({ limite: LIMITE_PERSONAS })}`)]);
    } else if (estado.pagina === "opiniones") {
      estado.opiniones = await pedir("GET", "/admin/opiniones");
    } else if (estado.pagina === "alertas") {
      [estado.contactos, estado.admins, estado.iaEstado] = await Promise.all([
        pedir("GET", `/admin/alertas/contactos${consulta()}`),
        pedir("GET", `/admin/usuarios${consulta({ rol: "admin", limite: LIMITE_PERSONAS })}`),
        esSuper() ? pedir("GET", "/admin/ia") : Promise.resolve(null)]);
      // Solo los dos adultos designados pueden leer las alertas: para el resto la lista llega vacía y con un aviso.
      try { estado.alertas = await pedir("GET", `/admin/alertas${consulta()}`); }
      catch (e) { if (e.codigo === 403) estado.alertas = { prohibido: true, items: [], pendientes: 0 }; else throw e; }
    } else if (estado.pagina === "calendario") {
      [estado.cursos, estado.eventos, estado.reloj] = await Promise.all([
        pedir("GET", `/admin/cursos${consulta()}`),
        pedir("GET", `/admin/eventos${consulta({ anio: estado.eventosAnio })}`),
        pedir("GET", "/admin/servidor/hora")]);
    } else if (estado.pagina === "cursos") {
      [estado.cursos, estado.docentes, estado.asignaturas] = await Promise.all([
        pedir("GET", `/admin/cursos${consulta()}`),
        pedir("GET", `/admin/usuarios${consulta({ rol: "docente", limite: LIMITE_PERSONAS })}`),
        pedir("GET", "/admin/asignaturas")]);
    }
  }

  // Cada carga lleva un número: si la persona cambia de sección mientras otra todavía carga, la respuesta atrasada
  // se descarta y no pisa a la más nueva.
  let secuencia = 0;

  async function ir(pagina) {
    const mia = ++secuencia;
    estado.pagina = pagina;
    estado.editor = null;
    estado.cargando = true;
    estado.error = "";
    dibujar();
    let fallo = null;
    try { await cargarPagina(); } catch (e) { fallo = e; }
    if (mia !== secuencia || !estado.sesion) return;
    if (fallo) estado.error = fallo.message;
    estado.cargando = false;
    dibujar();
  }

  async function arrancar() {
    const mia = ++secuencia;
    estado.cargando = true;
    dibujar();
    let fallo = null;
    try {
      if (!esDocente()) await cargarColegios();         // las docentes solo usan la sección Materia
      if (mia === secuencia) {
        estado.pagina = esDocente() ? "materia" : (esSuper() && estado.colegioId === null ? "colegios" : "personas");
        await cargarPagina();
      }
    } catch (e) { fallo = e; }
    if (mia !== secuencia || !estado.sesion) return;
    if (fallo) estado.error = fallo.message;
    estado.cargando = false;
    dibujar();
  }

  // ======================================================================================================
  // Estructura de la página
  // ======================================================================================================
  function dibujar() {
    if (!estado.sesion) return;
    const u = estado.sesion.usuario;
    let paginas = [["personas", "Personas"], ["cursos", "Cursos"], ["materia", "Materia"], ["calendario", "Calendario"],
                   ["alertas", "Alertas"], ["errores", "Errores"]];
    if (esSuper()) paginas = paginas.filter(([clave]) => clave !== "materia").concat([["opiniones", "Opiniones"], ["colegios", "Colegios"]]);
    if (esDocente()) paginas = [["materia", "Materia"]];

    let selectorColegio = null;
    if (esSuper() && estado.pagina !== "colegios" && estado.pagina !== "errores") {
      const activos = estado.colegios.filter((c) => c.activo);
      selectorColegio = h("label", {}, "Colegio",
        h("select", { id: "colegio-activo", alChange: (e) => { estado.colegioId = Number(e.target.value); ir(estado.pagina); } },
          activos.map((c) => h("option", { value: c.id, selected: c.id === estado.colegioId }, c.nombre))));
    }

    const cabecera = h("header", { clase: "cabecera" },
      h("div", { clase: "marca" }, h("div", { clase: "marca-icono", "aria-hidden": "true" }, "T"),
        h("div", {}, h("strong", {}, "Tutor Educa"), h("small", {}, u.rol === "superadmin" ? "Plataforma" : (u.colegio || "Colegio")))),
      h("div", { clase: "quien" }, selectorColegio, h("span", {}, `${u.nombre} · ${PERFILES[u.rol]}`),
        h("button", { clase: "boton contorno chico", type: "button", id: "salir", alClick: () => cerrarSesion("Cerraste la sesión.") },
          "Salir")));
    const menu = h("nav", { clase: "menu", "aria-label": "Secciones" },
      paginas.map(([clave, texto]) => h("button", { type: "button", "data-pagina": clave,
                                          "aria-current": estado.pagina === clave ? "page" : null,
                                          alClick: () => ir(clave) }, texto)));
    let contenido;
    if (estado.cargando) contenido = h("p", { clase: "vacio" }, "Cargando…");
    else if (estado.error) contenido = h("div", { clase: "tarjeta" }, h("p", { clase: "error-formulario", role: "alert" }, estado.error));
    else if (estado.pagina === "materia") contenido = estado.editor ? vistaEditorTema() : vistaMateria();
    else if (estado.pagina === "colegios") contenido = vistaColegios();
    else if (estado.pagina === "errores") contenido = vistaErrores();
    else if (esSuper() && estado.colegioId === null && estado.pagina !== "errores")
      contenido = h("p", { clase: "vacio" }, "Aún no hay colegios activos. Crea uno en la sección Colegios.");
    else if (estado.pagina === "calendario") contenido = vistaCalendario();
    else if (estado.pagina === "opiniones") contenido = vistaOpiniones();
    else if (estado.pagina === "alertas") contenido = vistaAlertas();
    else contenido = estado.pagina === "cursos" ? vistaCursos() : vistaPersonas();
    RAIZ.replaceChildren(cabecera, menu, h("main", {}, contenido));
  }

  // ======================================================================================================
  // Personas
  // ======================================================================================================
  const estadoDe = (p) => !p.activo ? ["baja", "Desactivada"] : p.pendiente ? ["falta", "Falta activar"] : ["ok", "Activa"];

  function detalleDe(p) {
    const cursoPorId = new Map(estado.cursos.map((c) => [c.id, c]));
    const personaPorId = new Map(estado.personas.map((x) => [x.id, x]));
    if (p.rol === "estudiante") {
      const curso = cursoPorId.get(p.curso_id);
      const apoderado = personaPorId.get(p.apoderado_id);
      const k = p.consentimiento;
      const permiso = !k ? "Sin consentimiento registrado" : !k.uso ? "Apoderado no autorizó" :
        (k.ia ? `Autorizado con chat de IA (v${k.version})` : `Autorizado, sin chat de IA (v${k.version})`);
      return [curso ? curso.nombre : "Sin curso", h("small", {}, apoderado ? `Apoderado/a: ${apoderado.nombre}` : "Sin apoderado/a"),
              h("small", { clase: "consentimiento" }, permiso)];
    }
    if (p.rol === "docente") {
      const suyos = estado.cursos.filter((c) => c.docente_id === p.id).map((c) => c.nombre);
      return suyos.length ? suyos.join(", ") : "Sin cursos";
    }
    if (p.rol === "apoderado") {
      const hijos = estado.personas.filter((x) => x.rol === "estudiante" && x.apoderado_id === p.id).map((x) => x.nombre);
      return hijos.length ? hijos.join(", ") : "Sin estudiantes vinculados";
    }
    return "Administra el colegio";
  }

  function vistaPersonas() {
    const f = estado.filtros;
    const zona = h("div", {});
    const pintar = () => {
      const texto = normalizar(f.buscar);
      const lista = estado.personas.filter((p) =>
        (!f.rol || p.rol === f.rol) && (!f.curso || String(p.curso_id) === f.curso)
        && (!texto || normalizar(p.nombre).includes(texto) || normalizar(p.correo).includes(texto)));
      if (!lista.length) {
        zona.replaceChildren(h("p", { clase: "vacio" }, estado.personas.length
          ? "Ninguna persona coincide con los filtros." : "Todavía no hay personas en este colegio. Crea la primera con «Nueva persona»."));
        return;
      }
      zona.replaceChildren(
        h("table", { clase: "tabla" },
          h("thead", {}, h("tr", {}, ["Nombre", "Perfil", "Detalle", "Estado", "Acciones"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, lista.map(filaPersona))),
        estado.personas.length >= LIMITE_PERSONAS
          ? h("p", { clase: "nota" }, `Se muestran las primeras ${LIMITE_PERSONAS} personas: usa los filtros para acotar.`) : null);
    };
    const filtroRol = h("select", { id: "filtro-rol", alChange: (e) => { f.rol = e.target.value; pintar(); } },
      h("option", { value: "" }, "Todos los perfiles"),
      ["docente", "estudiante", "apoderado", "admin"].map((r) => h("option", { value: r, selected: f.rol === r }, PERFILES[r])));
    const filtroCurso = h("select", { id: "filtro-curso", alChange: (e) => { f.curso = e.target.value; pintar(); } },
      h("option", { value: "" }, "Todos los cursos"),
      estado.cursos.map((c) => h("option", { value: c.id, selected: f.curso === String(c.id) }, c.nombre)));
    const buscar = h("input", { id: "filtro-buscar", type: "search", placeholder: "Nombre o correo", value: f.buscar,
                                alInput: (e) => { f.buscar = e.target.value; pintar(); } });
    buscar.value = f.buscar;
    pintar();
    return h("div", { clase: "formulario" },
      h("div", { clase: "barra" }, h("h2", {}, "Personas"),
        h("button", { clase: "boton", type: "button", id: "nueva-persona", alClick: () => formularioPersona() }, "Nueva persona")),
      h("div", { clase: "filtros" }, h("label", {}, "Perfil", filtroRol), h("label", {}, "Curso", filtroCurso),
        h("label", {}, "Buscar", buscar)),
      zona);
  }

  function filaPersona(p) {
    const [clase, texto] = estadoDe(p);
    const yo = p.id === estado.sesion.usuario.id;
    const gestionable = esSuper() || p.rol !== "admin";
    const botones = [];
    if (gestionable) {
      botones.push(h("button", { clase: "boton contorno chico", type: "button", "data-accion": "editar",
                                 alClick: () => formularioEditarPersona(p) }, "Editar"));
      if (p.rol === "estudiante") botones.push(h("button", { clase: "boton contorno chico", type: "button",
                                 "data-accion": "consentimiento", alClick: () => formularioConsentimiento(p) }, "Consentimiento"));
      if (p.rol === "estudiante" && !esSuper()) {
        botones.push(h("button", { clase: "boton contorno chico", type: "button", "data-accion": "exportar-datos",
                                   alClick: () => exportarDatos(p) }, "Exportar datos"));
        botones.push(h("button", { clase: "boton contorno chico peligro", type: "button", "data-accion": "eliminar-datos",
                                   alClick: () => eliminarDatos(p) }, "Eliminar datos"));
      }
      if (p.activo && !yo) botones.push(h("button", { clase: "boton contorno chico", type: "button", "data-accion": "codigo",
                                                      alClick: () => pedirCodigoNuevo(p) }, "Código nuevo"));
      if (!yo) botones.push(p.activo
        ? h("button", { clase: "boton peligro chico", type: "button", "data-accion": "desactivar", alClick: () => desactivar(p) }, "Desactivar")
        : h("button", { clase: "boton contorno chico", type: "button", "data-accion": "reactivar", alClick: () => reactivar(p) }, "Reactivar"));
    }
    return h("tr", { "data-persona": p.id },
      h("td", { "data-etiqueta": "Nombre" }, h("strong", {}, p.nombre), h("small", {}, p.correo)),
      h("td", { "data-etiqueta": "Perfil" }, PERFILES[p.rol] || p.rol),
      h("td", { "data-etiqueta": "Detalle" }, detalleDe(p)),
      h("td", { "data-etiqueta": "Estado" }, h("span", { clase: `insignia ${clase}` }, texto)),
      h("td", { "data-etiqueta": "Acciones" }, h("div", { clase: "acciones" }, botones.length ? botones : "—")));
  }

  // Derechos sobre los datos: el colegio entrega una copia (acceso y portabilidad) o elimina (supresión).
  async function exportarDatos(p) {
    try {
      const datos = await pedir("GET", `/admin/usuarios/${p.id}/exportar`);
      const texto = JSON.stringify(datos, null, 2);
      estado.ultimaExportacion = texto;                       // las pruebas automáticas la revisan aquí
      if (window.URL && URL.createObjectURL) {
        const enlace = h("a", { href: URL.createObjectURL(new Blob([texto], { type: "application/json" })),
                                download: `datos-${p.nombre.replace(/[^A-Za-zÁÉÍÓÚáéíóúÑñ0-9]+/g, "-")}.json` });
        document.body.append(enlace);
        enlace.click();
        enlace.remove();
      }
      avisar("Se descargó el archivo con los datos. Entrégalo solo a la persona o a su apoderado/a.", "exito");
    } catch (fallo) { avisar(fallo.message, "error"); }
  }

  function eliminarDatos(p) {
    const nombre = h("input", { type: "text", id: "confirmar-nombre", autocomplete: "off" });
    const error = h("div", { clase: "error-formulario", role: "alert", hidden: true });
    const borrar = h("button", { clase: "boton peligro", type: "button", id: "confirmar-eliminar" }, "Eliminar para siempre");
    const ventana = modal(`Eliminar los datos de ${p.nombre}`, h("div", { clase: "formulario" },
      h("p", {}, "Se borran su cuenta, notas, asistencia, pruebas, repasos, avisos personales y consentimiento. "
        + "No se puede deshacer. Antes, exporta sus datos si la familia los quiere conservar."),
      h("p", { clase: "nota" }, "Las alertas del protocolo de seguridad no se borran desde aquí: el colegio decide qué hacer "
        + "con ellas con asesoría legal."),
      h("label", {}, "Para confirmar, escribe su nombre completo", nombre), error), []);
    ventana.caja.querySelector(".formulario").append(h("div", { clase: "modal-botones" }, botonCerrar(ventana, "Cancelar"), borrar));
    borrar.addEventListener("click", async () => {
      borrar.disabled = true; error.hidden = true;
      try {
        await pedir("POST", `/admin/usuarios/${p.id}/eliminar-datos`, { confirmacion: nombre.value });
        ventana.cerrar();
        avisar(`Se eliminaron los datos de ${p.nombre}.`, "exito");
        await ir("personas");
      } catch (fallo) { error.textContent = fallo.message; error.hidden = false; }
      finally { borrar.disabled = false; }
    });
  }

  function formularioConsentimiento(p) {
    const k = p.consentimiento || { uso: false, ia: false };
    const uso = h("input", { type: "checkbox", id: "permiso-uso", checked: k.uso });
    const ia = h("input", { type: "checkbox", id: "permiso-ia", checked: k.ia });
    uso.checked = k.uso; ia.checked = k.ia;
    const error = h("div", { clase: "error-formulario", role: "alert", hidden: true });
    const guardar = h("button", { clase: "boton", type: "button", id: "guardar-consentimiento" }, "Guardar");
    const ventana = modal(`Consentimiento de ${p.nombre}`, h("div", { clase: "formulario" },
      h("p", { clase: "nota" }, "Registra lo que firmó el apoderado o apoderada en el formulario de consentimiento. "
        + "Guarda el papel firmado: este registro dice quién lo anotó y cuándo."),
      h("label", { clase: "casilla" }, uso, " Autorizó el uso de la app"),
      h("label", { clase: "casilla" }, ia, " Autorizó el chat con el tutor de IA (incluye el protocolo de seguridad)"),
      error), []);
    ventana.caja.querySelector(".formulario").append(h("div", { clase: "modal-botones" }, botonCerrar(ventana, "Cancelar"), guardar));
    guardar.addEventListener("click", async () => {
      guardar.disabled = true; error.hidden = true;
      try {
        await pedir("PUT", `/admin/consentimientos/${p.id}`, { uso: uso.checked, ia: ia.checked });
        ventana.cerrar();
        avisar("Consentimiento registrado.", "exito");
        await ir("personas");
      } catch (fallo) { error.textContent = fallo.message; error.hidden = false; }
      finally { guardar.disabled = false; }
    });
    return ventana;
  }

  function pedirCodigoNuevo(p) {
    confirmar(`Código nuevo para ${p.nombre}`,
      "La contraseña actual de esta persona (si la tiene) dejará de servir y los códigos anteriores se anulan. "
      + "Se genera un código nuevo que tendrás que entregarle.", "Generar código", async (cerrar) => {
        const r = await pedir("POST", `/admin/usuarios/${p.id}/invitacion`);
        cerrar();
        mostrarCodigos("Código nuevo", [{ persona: r.usuario, codigo: r.codigo, vence_en: r.vence_en }]);
        await ir("personas");
      });
  }

  function desactivar(p) {
    confirmar(`Desactivar a ${p.nombre}`, "No podrá ingresar, pero no se borra nada: puedes reactivarla cuando quieras.",
      "Desactivar", async (cerrar) => {
        const r = await pedir("PATCH", `/admin/usuarios/${p.id}`, { activo: false });
        cerrar();
        if (r.advertencias && r.advertencias.length) {
          const v = modal("Revisa esto", h("div", { clase: "formulario" }, r.advertencias.map((t) => h("p", { clase: "advertencia" }, t))), []);
          v.caja.append(h("div", { clase: "modal-botones" }, botonCerrar(v, "Entendido")));
        } else avisar(`${p.nombre} quedó desactivada.`, "exito");
        await ir("personas");
      }, true);
  }

  async function reactivar(p) {
    try {
      await pedir("PATCH", `/admin/usuarios/${p.id}`, { activo: true });
      avisar(`${p.nombre} quedó activa de nuevo.`, "exito");
      await ir("personas");
    } catch (fallo) { avisar(fallo.message, "error"); }
  }

  /** Alta de una persona. ``fijo``: {rol, colegio} para abrirlo ya preparado (por ejemplo, desde Colegios). */
  function formularioPersona(fijo) {
    const roles = esSuper() ? ["docente", "estudiante", "apoderado", "admin"] : ["docente", "estudiante", "apoderado"];
    const rol = campo("Perfil", { id: "p-rol", tipo: "select", required: true });
    for (const r of roles) rol.entrada.append(h("option", { value: r, selected: (fijo && fijo.rol === r) }, PERFILES[r]));
    const nombre = campo("Nombre completo", { id: "p-nombre", required: true, autocomplete: "off" });
    const correo = campo("Correo", { id: "p-correo", type: "email", required: true, autocomplete: "off" });
    const cursoNombre = campo("Nombre del curso", { id: "p-curso-nombre", autocomplete: "off" }, "Ejemplo: 7° Básico B");
    const cursoNivel = campo("Nivel", { id: "p-curso-nivel", autocomplete: "off" }, "Ejemplo: 7° básico");
    const bloqueDocente = h("fieldset", { clase: "grupo" }, h("legend", {}, "Primer curso (opcional)"),
      h("div", { clase: "fila" }, cursoNombre.nodo, cursoNivel.nodo));
    const curso = campo("Curso", { id: "p-curso", tipo: "select" });
    curso.entrada.append(h("option", { value: "" }, "Elige un curso"));
    for (const c of estado.cursos) curso.entrada.append(h("option", { value: c.id }, c.nombre));
    const apCorreo = campo("Correo del apoderado/a", { id: "p-ap-correo", type: "email", autocomplete: "off" },
                           "Si ya tiene cuenta se vincula; si no, se crea.");
    const apNombre = campo("Nombre del apoderado/a", { id: "p-ap-nombre", autocomplete: "off" }, "Solo si aún no tiene cuenta.");
    const bloqueEstudiante = h("fieldset", { clase: "grupo" }, h("legend", {}, "Curso y apoderado/a"), curso.nodo,
      h("div", { clase: "fila" }, apCorreo.nodo, apNombre.nodo));
    const colegioNombre = fijo && fijo.colegio ? fijo.colegio.nombre : nombreColegioActual();
    const mostrar = () => {
      bloqueDocente.hidden = rol.entrada.value !== "docente";
      bloqueEstudiante.hidden = rol.entrada.value !== "estudiante";
    };
    rol.entrada.addEventListener("change", mostrar);
    if (fijo && fijo.rol) { rol.entrada.value = fijo.rol; if (fijo.bloquearRol) rol.entrada.disabled = true; }
    mostrar();
    ventanaFormulario("Nueva persona", [h("p", { clase: "nota" }, `Colegio: ${colegioNombre}`), rol.nodo,
      h("div", { clase: "fila" }, nombre.nodo, correo.nodo), bloqueDocente, bloqueEstudiante],
      "Crear y obtener código", async (cerrar) => {
        const cuerpo = { correo: correo.entrada.value.trim(), nombre: nombre.entrada.value.trim(), rol: rol.entrada.value };
        if (esSuper()) cuerpo.colegio_id = fijo && fijo.colegio ? fijo.colegio.id : estado.colegioId;
        if (cuerpo.rol === "docente" && (cursoNombre.entrada.value.trim() || cursoNivel.entrada.value.trim())) {
          if (!cursoNombre.entrada.value.trim() || !cursoNivel.entrada.value.trim())
            throw new ErrorPanel("Para crear el primer curso escribe su nombre y su nivel.");
          cuerpo.curso_nuevo = { nombre: cursoNombre.entrada.value.trim(), nivel: cursoNivel.entrada.value.trim() };
        }
        if (cuerpo.rol === "estudiante") {
          if (!curso.entrada.value) throw new ErrorPanel("Elige el curso del estudiante. Si no hay ninguno, crea primero un curso.");
          cuerpo.curso_id = Number(curso.entrada.value);
          if (apCorreo.entrada.value.trim()) {
            cuerpo.apoderado_correo = apCorreo.entrada.value.trim();
            if (apNombre.entrada.value.trim()) cuerpo.apoderado_nombre = apNombre.entrada.value.trim();
          }
        }
        const r = await pedir("POST", "/admin/usuarios", cuerpo);
        cerrar();
        const cuentas = [{ persona: r.usuario, codigo: r.codigo, vence_en: r.vence_en }];
        if (r.apoderado && r.apoderado.codigo)
          cuentas.push({ persona: r.apoderado.usuario, codigo: r.apoderado.codigo, vence_en: r.apoderado.vence_en });
        else if (r.apoderado && r.apoderado.existente)
          avisar(`Se vinculó a ${r.apoderado.usuario.nombre}, que ya tenía cuenta.`, "exito");
        mostrarCodigos("Cuenta creada", cuentas);
        if (estado.pagina !== "colegios") await ir(estado.pagina);
      });
  }

  function formularioEditarPersona(p) {
    const nombre = campo("Nombre completo", { id: "e-nombre", required: true, value: p.nombre, autocomplete: "off" });
    nombre.entrada.value = p.nombre;
    const partes = [nombre.nodo];
    let curso, apCorreo, apNombre, quitar;
    if (p.rol === "estudiante") {
      curso = campo("Curso", { id: "e-curso", tipo: "select" });
      for (const c of estado.cursos) curso.entrada.append(h("option", { value: c.id, selected: c.id === p.curso_id }, c.nombre));
      const actual = estado.personas.find((x) => x.id === p.apoderado_id);
      apCorreo = campo("Cambiar apoderado/a: correo", { id: "e-ap-correo", type: "email", autocomplete: "off" },
                       actual ? `Hoy: ${actual.nombre} (${actual.correo})` : "Hoy no tiene apoderado/a.");
      apNombre = campo("Nombre del nuevo apoderado/a", { id: "e-ap-nombre", autocomplete: "off" }, "Solo si aún no tiene cuenta.");
      quitar = h("input", { id: "e-quitar", type: "checkbox" });
      partes.push(curso.nodo, h("fieldset", { clase: "grupo" }, h("legend", {}, "Apoderado/a"),
        h("div", { clase: "fila" }, apCorreo.nodo, apNombre.nodo),
        actual ? h("label", { clase: "casilla" }, quitar, "Quitar al apoderado/a actual") : null));
    }
    ventanaFormulario(`Editar a ${p.nombre}`, partes, "Guardar cambios", async (cerrar) => {
      const nuevoNombre = nombre.entrada.value.trim();
      let r;
      if (p.rol === "estudiante") {
        const cuerpo = {};
        if (nuevoNombre !== p.nombre) cuerpo.nombre = nuevoNombre;
        if (Number(curso.entrada.value) !== p.curso_id) cuerpo.curso_id = Number(curso.entrada.value);
        if (apCorreo.entrada.value.trim()) {
          cuerpo.apoderado_correo = apCorreo.entrada.value.trim();
          if (apNombre.entrada.value.trim()) cuerpo.apoderado_nombre = apNombre.entrada.value.trim();
        } else if (quitar.checked) cuerpo.quitar_apoderado = true;
        if (!Object.keys(cuerpo).length) throw new ErrorPanel("No cambiaste nada.");
        r = await pedir("PATCH", `/admin/estudiantes/${p.id}`, cuerpo);
      } else {
        if (nuevoNombre === p.nombre) throw new ErrorPanel("No cambiaste nada.");
        r = await pedir("PATCH", `/admin/usuarios/${p.id}`, { nombre: nuevoNombre });
      }
      cerrar();
      avisar("Cambios guardados.", "exito");
      if (r.apoderado && r.apoderado.codigo)
        mostrarCodigos("Cuenta del apoderado/a", [{ persona: r.apoderado.usuario, codigo: r.apoderado.codigo, vence_en: r.apoderado.vence_en }]);
      await ir("personas");
    });
  }

  // ======================================================================================================
  // Cursos
  // ======================================================================================================
  function vistaCursos() {
    const activas = estado.docentes.filter((d) => d.activo);
    const cuerpo = estado.cursos.length
      ? h("table", { clase: "tabla" },
          h("thead", {}, h("tr", {}, ["Curso", "Nivel", "Año", "Profesor/a jefe", "Docentes de asignatura", "Estudiantes", "Sábados", "Acciones"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, estado.cursos.map((c) => h("tr", { "data-curso": c.id },
            h("td", { "data-etiqueta": "Curso" }, h("strong", {}, c.nombre)),
            h("td", { "data-etiqueta": "Nivel" }, c.nivel), h("td", { "data-etiqueta": "Año" }, c.anio),
            h("td", { "data-etiqueta": "Profesor/a jefe" }, c.docente),
            h("td", { "data-etiqueta": "Docentes de asignatura" }, (c.docentes_asignatura || []).length
              ? c.docentes_asignatura.map((d) => `${d.asignatura}: ${d.docente}`).join(" · ") : "—"),
            h("td", { "data-etiqueta": "Estudiantes" }, c.estudiantes),
            h("td", { "data-etiqueta": "Sábados" }, c.clases_sabado ? "Con clases" : "Sin clases"),
            h("td", { "data-etiqueta": "Acciones" }, h("button", { clase: "boton contorno chico", type: "button",
              "data-accion": "editar-curso", alClick: () => formularioCurso(c, activas) }, "Editar"), " ",
              h("button", { clase: "boton contorno chico", type: "button", "data-accion": "asignaturas-curso",
                alClick: () => formularioAsignaturas(c, activas) }, "Asignaturas"))))))
      : h("p", { clase: "vacio" }, "Todavía no hay cursos en este colegio.");
    return h("div", { clase: "formulario" },
      h("div", { clase: "barra" }, h("h2", {}, "Cursos"),
        h("button", { clase: "boton", type: "button", id: "nuevo-curso", alClick: () => formularioCurso(null, activas) }, "Nuevo curso")),
      cuerpo);
  }

  // Docentes de asignatura (0.11): hacen UNA asignatura en un curso y solo ven y ponen notas de esa asignatura.
  function formularioAsignaturas(curso, docentes) {
    const reabrir = async () => {
      await ir("cursos");
      const nuevo = estado.cursos.find((c) => c.id === curso.id);
      if (nuevo) formularioAsignaturas(nuevo, estado.docentes.filter((d) => d.activo));
    };
    const asignadas = curso.docentes_asignatura || [];
    let ventana = null;
    const lista = h("ul", { clase: "lista-simple", id: "lista-asignaturas" }, asignadas.length
      ? asignadas.map((d) => h("li", { "data-asignacion": d.id }, h("span", {}, `${d.asignatura}: ${d.docente}`), " ",
          h("button", { clase: "boton contorno chico", type: "button", "data-accion": "quitar-asignatura",
            alClick: async () => {
              try { await pedir("DELETE", `/admin/cursos/${curso.id}/docentes/${d.id}`); }
              catch (e) { avisar(e.message, "error"); return; }
              ventana.cerrar(); avisar("Asignación quitada.", "exito"); await reabrir();
            } }, "Quitar")))
      : h("li", {}, "Todavía no hay docentes de asignatura en este curso."));
    const asignatura = campo("Asignatura", { id: "da-asignatura", tipo: "select", required: true });
    for (const a of estado.asignaturas || []) asignatura.entrada.append(h("option", { value: a.id }, a.nombre));
    const docente = campo("Docente", { id: "da-docente", tipo: "select", required: true });
    for (const d of docentes.filter((d) => d.id !== curso.docente_id)) docente.entrada.append(h("option", { value: d.id }, d.nombre));
    ventana = ventanaFormulario(`Asignaturas de ${curso.nombre}`,
      [h("p", { clase: "ayuda" }, `${curso.docente} es profesor/a jefe y ve todas las asignaturas. Una docente de asignatura `
        + "solo ve y pone notas de su asignatura en este curso, y no pasa lista."),
       lista, h("div", { clase: "fila" }, asignatura.nodo, docente.nodo)],
      "Agregar",
      async (cerrar) => {
        if (!docente.entrada.value) throw new ErrorPanel("Primero crea la cuenta de la docente en Personas.");
        await pedir("POST", `/admin/cursos/${curso.id}/docentes`,
                    { docente_id: Number(docente.entrada.value), asignatura_id: asignatura.entrada.value });
        cerrar();
        avisar("Docente de asignatura agregada.", "exito");
        await reabrir();
      });
  }

  function formularioCurso(curso, docentes) {
    if (!docentes.length) {
      const v = modal("Primero una docente", h("p", {}, "Un curso necesita una docente a cargo. Crea la cuenta de la docente "
        + "en la sección Personas y vuelve aquí."), []);
      v.caja.append(h("div", { clase: "modal-botones" }, botonCerrar(v, "Entendido")));
      return;
    }
    const nombre = campo("Nombre del curso", { id: "c-nombre", required: true, autocomplete: "off" }, "Ejemplo: 7° Básico B");
    const nivel = campo("Nivel", { id: "c-nivel", required: true, autocomplete: "off" }, "Ejemplo: 7° básico");
    const docente = campo("Docente a cargo", { id: "c-docente", tipo: "select", required: true });
    for (const d of docentes) docente.entrada.append(h("option", { value: d.id, selected: curso && d.id === curso.docente_id }, d.nombre));
    if (curso) { nombre.entrada.value = curso.nombre; nivel.entrada.value = curso.nivel; }
    const sabado = h("input", { id: "c-sabado", type: "checkbox", checked: curso ? !!curso.clases_sabado : false });
    const casillaSabado = h("label", { clase: "casilla" }, sabado, "Este curso tiene clases los sábados",
      h("span", { clase: "ayuda" }, "Apagado: el sábado no se pasa lista. El domingo nunca hay clases."));
    ventanaFormulario(curso ? `Editar ${curso.nombre}` : "Nuevo curso",
      [h("div", { clase: "fila" }, nombre.nodo, nivel.nodo), docente.nodo, curso ? casillaSabado : null],
      curso ? "Guardar cambios" : "Crear curso",
      async (cerrar) => {
        const n = nombre.entrada.value.trim(), v = nivel.entrada.value.trim(), d = Number(docente.entrada.value);
        if (!n || !v) throw new ErrorPanel("Escribe el nombre y el nivel del curso.");
        if (curso) {
          const cuerpo = {};
          if (n !== curso.nombre) cuerpo.nombre = n;
          if (v !== curso.nivel) cuerpo.nivel = v;
          if (d !== curso.docente_id) cuerpo.docente_id = d;
          if (sabado.checked !== !!curso.clases_sabado) cuerpo.clases_sabado = sabado.checked;
          if (!Object.keys(cuerpo).length) throw new ErrorPanel("No cambiaste nada.");
          await pedir("PATCH", `/admin/cursos/${curso.id}`, cuerpo);
        } else {
          const cuerpo = { nombre: n, nivel: v, docente_id: d };
          if (esSuper()) cuerpo.colegio_id = estado.colegioId;
          await pedir("POST", "/admin/cursos", cuerpo);
        }
        cerrar();
        avisar(curso ? "Curso actualizado." : "Curso creado.", "exito");
        await ir("cursos");
      });
  }

  // ======================================================================================================
  // Calendario: feriados y eventos del colegio
  // ======================================================================================================
  const TIPOS_EVENTO = { feriado: "Feriado", sin_clases: "Sin clases", celebracion: "Celebración",
                         evaluacion: "Evaluación", reunion: "Reunión de apoderados", otro: "Otro" };
  const SIN_CLASES = new Set(["feriado", "sin_clases"]);

  function rangoDeFechas(e) {
    return e.fecha_inicio === e.fecha_fin ? fechaCorta(e.fecha_inicio) : `${fechaCorta(e.fecha_inicio)} al ${fechaCorta(e.fecha_fin)}`;
  }

  function vistaCalendario() {
    const anios = [estado.eventosAnio - 1, estado.eventosAnio, estado.eventosAnio + 1].filter((a, i, v) => v.indexOf(a) === i);
    const selector = h("select", { id: "eventos-anio", alChange: (e) => { estado.eventosAnio = Number(e.target.value); ir("calendario"); } },
      anios.map((a) => h("option", { value: a, selected: a === estado.eventosAnio }, String(a))));
    const cuerpo = estado.eventos.length
      ? h("table", { clase: "tabla" },
          h("thead", {}, h("tr", {}, ["Fecha", "Evento", "Tipo", "Curso", "Clases", "Acciones"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, estado.eventos.map((e) => h("tr", { "data-evento": e.id },
            h("td", { "data-etiqueta": "Fecha" }, rangoDeFechas(e)),
            h("td", { "data-etiqueta": "Evento" }, h("strong", {}, e.titulo), e.descripcion ? h("small", {}, e.descripcion) : null),
            h("td", { "data-etiqueta": "Tipo" }, e.tipo_nombre),
            h("td", { "data-etiqueta": "Curso" }, e.curso),
            h("td", { "data-etiqueta": "Clases" }, h("span", { clase: e.hay_clases ? "insignia ok" : "insignia falta" },
                                                    e.hay_clases ? "Hay clases" : "No hay clases")),
            h("td", { "data-etiqueta": "Acciones" }, h("button", { clase: "boton peligro chico", type: "button",
              "data-accion": "quitar-evento", alClick: () => quitarEvento(e) }, "Quitar"))))))
      : h("p", { clase: "vacio" }, `Todavía no hay eventos en ${estado.eventosAnio}. Carga los feriados de Chile o agrega uno.`);
    return h("div", { clase: "formulario" },
      bloqueReloj(),
      h("div", { clase: "barra" }, h("h2", {}, "Calendario del colegio"), selector,
        h("button", { clase: "boton contorno", type: "button", id: "cargar-feriados", alClick: cargarFeriados },
          `Cargar feriados de Chile ${estado.eventosAnio}`),
        h("button", { clase: "boton", type: "button", id: "nuevo-evento", alClick: () => formularioEvento() }, "Nuevo evento")),
      h("p", { clase: "nota" }, "Un feriado o un día «sin clases» no permite pasar lista y no cuenta en la asistencia. "
        + "Los feriados precargados hay que revisarlos cada año con la ley vigente: puedes quitar o agregar los que haga falta. "
        + "Las docentes agregan desde la app los eventos de sus propios cursos."),
      cuerpo);
  }

  // La hora que cree tener el servidor: si su reloj se atrasa (reinicio, corte de luz) no se registra asistencia.
  function bloqueReloj() {
    const r = estado.reloj;
    if (!r) return null;
    if (!r.atrasado) {
      return h("p", { clase: "nota", id: "reloj-servidor" }, "Hora del servidor: ", h("strong", {}, r.texto),
        h("span", { clase: "insignia ok" }, "Reloj en orden"));
    }
    return h("div", { clase: "error-formulario", id: "reloj-servidor" },
      h("p", {}, h("strong", {}, "El reloj del servidor parece atrasado. "),
        `Marca ${r.texto}, pero ya había visto una hora ${r.atraso} más tarde. Mientras tanto los profesores NO pueden `
        + "registrar asistencia (su lista queda guardada en el teléfono y se envía sola cuando se corrija)."),
      h("p", {}, "Corrige la hora del servidor (activa la sincronización automática de hora, NTP). Si la hora actual ya es "
        + "la correcta y la anterior era la equivocada, confírmalo aquí."),
      esSuper()
        ? h("button", { clase: "boton", type: "button", id: "confirmar-hora", alClick: confirmarHora }, "La hora actual es correcta")
        : h("p", { clase: "nota" }, "Solo el superadministrador puede confirmar la hora."));
  }

  function confirmarHora() {
    confirmar("¿La hora del servidor es la correcta?", "Confirma solo si ya revisaste que la hora que se muestra es la real. "
      + "Desde ese momento se vuelve a permitir registrar asistencia.", "Sí, es correcta", async (cerrar) => {
      await pedir("POST", "/admin/servidor/hora/confirmar");
      cerrar();
      avisar("Hora confirmada. Ya se puede registrar asistencia.", "exito");
      await ir("calendario");
    });
  }

  async function cargarFeriados() {
    try {
      const r = await pedir("POST", "/admin/eventos/feriados",
        esSuper() ? { anio: estado.eventosAnio, colegio_id: estado.colegioId } : { anio: estado.eventosAnio });
      avisar(r.creados ? `Se cargaron ${r.creados} feriados de ${r.anio}.` : `Los feriados de ${r.anio} ya estaban cargados.`, "exito");
      await ir("calendario");
    } catch (fallo) { avisar(fallo.message, "error"); }
  }

  function quitarEvento(e) {
    confirmar("¿Quitar este evento?", `«${e.titulo}» (${rangoDeFechas(e)}) dejará de verse en los calendarios y, `
      + "si era un día sin clases, se podrá pasar lista de nuevo.", "Quitar", async (cerrar) => {
      await pedir("DELETE", `/admin/eventos/${e.id}`);
      cerrar();
      avisar("Evento quitado.", "exito");
      await ir("calendario");
    }, true);
  }

  function formularioEvento() {
    const titulo = campo("Título", { id: "e-titulo", required: true, autocomplete: "off" }, "Ejemplo: Día del alumno");
    const tipo = campo("Tipo", { id: "e-tipo", tipo: "select", required: true });
    for (const [valor, nombre] of Object.entries(TIPOS_EVENTO)) tipo.entrada.append(h("option", { value: valor }, nombre));
    const curso = campo("Para", { id: "e-curso", tipo: "select" });
    curso.entrada.append(h("option", { value: "" }, "Todo el colegio"));
    for (const c of estado.cursos) curso.entrada.append(h("option", { value: c.id }, c.nombre));
    const desde = campo("Desde", { id: "e-desde", type: "date", required: true });
    const hasta = campo("Hasta (opcional)", { id: "e-hasta", type: "date" }, "Si dura un solo día, déjalo vacío.");
    const detalle = campo("Detalle (opcional)", { id: "e-detalle", autocomplete: "off" });
    const sinClases = h("input", { id: "e-sin-clases", type: "checkbox" });
    const casilla = h("label", { clase: "casilla" }, sinClases, "Ese día no hay clases");
    const alCambiarTipo = () => { sinClases.checked = SIN_CLASES.has(tipo.entrada.value); sinClases.disabled = SIN_CLASES.has(tipo.entrada.value); };
    tipo.entrada.value = "feriado";
    tipo.entrada.addEventListener("change", alCambiarTipo);
    alCambiarTipo();
    ventanaFormulario("Nuevo evento", [titulo.nodo, h("div", { clase: "fila" }, tipo.nodo, curso.nodo),
      h("div", { clase: "fila" }, desde.nodo, hasta.nodo), detalle.nodo, casilla], "Guardar evento", async (cerrar) => {
      if (!titulo.entrada.value.trim()) throw new ErrorPanel("Escribe el título del evento.");
      if (!desde.entrada.value) throw new ErrorPanel("Elige desde qué día es.");
      const cuerpo = { titulo: titulo.entrada.value.trim(), tipo: tipo.entrada.value, fecha_inicio: desde.entrada.value,
                       descripcion: detalle.entrada.value.trim(), hay_clases: !sinClases.checked };
      if (hasta.entrada.value) cuerpo.fecha_fin = hasta.entrada.value;
      if (curso.entrada.value) cuerpo.curso_id = Number(curso.entrada.value);
      if (esSuper()) cuerpo.colegio_id = estado.colegioId;
      await pedir("POST", "/admin/eventos", cuerpo);
      cerrar();
      avisar("Evento guardado.", "exito");
      await ir("calendario");
    });
  }

  // ======================================================================================================
  // Opiniones: resultados de la mini encuesta (solo el superadministrador)
  // ======================================================================================================
  const PERFILES_OPINION = { docente: "Docente", apoderado: "Apoderado", estudiante: "Estudiante", otro: "Otro" };

  // CSV para abrir en Excel o Google Sheets. Una celda que empieza con = + - @ se podría tomar como fórmula: se le antepone '.
  function aCsv(items) {
    const celda = (valor) => {
      let texto = valor === null || valor === undefined ? "" : String(valor).replace(/\r?\n/g, " ");
      if (/^[=+\-@]/.test(texto)) texto = "'" + texto;
      return `"${texto.replace(/"/g, '""')}"`;
    };
    const columnas = ["recibido_en", "perfil", "facil", "util", "gusto", "cambiar", "quien", "version_app", "plataforma"];
    const filas = items.map((i) => columnas.map((c) => celda(i[c])).join(","));
    return "\ufeff" + [columnas.join(","), ...filas].join("\r\n");
  }

  function descargarCsv() {
    const archivo = new Blob([aCsv(estado.opiniones.items)], { type: "text/csv;charset=utf-8" });
    const enlace = h("a", { href: URL.createObjectURL(archivo), download: "opiniones-tutor-educa.csv" });
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
  }

  function borrarOpinion(opinion) {
    confirmar("¿Borrar esta opinión?", "Se elimina para siempre (úsalo para quitar mensajes de prueba o basura).", "Borrar",
      async (cerrar) => {
        await pedir("DELETE", `/admin/opiniones/${opinion.id}`);
        cerrar();
        avisar("Opinión borrada.", "exito");
        await ir("opiniones");
      }, true);
  }

  function vistaOpiniones() {
    const datos = estado.opiniones;
    const r = datos.resumen;
    const promedio = (v) => (v === null || v === undefined ? "–" : Number(v).toFixed(1).replace(".", ",") + " de 5");
    const resumen = h("div", { clase: "resumen", id: "resumen-opiniones" },
      h("p", {}, h("strong", {}, String(r.total)), r.total === 1 ? " opinión recibida" : " opiniones recibidas"),
      h("p", {}, "Facilidad de uso (promedio): ", h("strong", {}, promedio(r.promedio_facil))),
      h("p", {}, "Utilidad en el colegio (promedio): ", h("strong", {}, promedio(r.promedio_util))),
      h("p", {}, "Por perfil: ", Object.entries(r.por_perfil).map(([k, n]) => `${PERFILES_OPINION[k] || k}: ${n}`).join(" · ") || "–"));
    const tabla = datos.items.length
      ? h("table", { clase: "tabla" },
          h("thead", {}, h("tr", {}, ["Fecha", "Perfil", "Fácil", "Útil", "Lo que gustó", "Qué cambiaría", "Quién", "Acciones"]
            .map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, datos.items.map((o) => h("tr", { "data-opinion": o.id },
            h("td", { "data-etiqueta": "Fecha" }, fechaCorta(o.recibido_en)),
            h("td", { "data-etiqueta": "Perfil" }, PERFILES_OPINION[o.perfil] || o.perfil),
            h("td", { "data-etiqueta": "Fácil" }, o.facil ?? "–"),
            h("td", { "data-etiqueta": "Útil" }, o.util ?? "–"),
            h("td", { "data-etiqueta": "Lo que gustó" }, o.gusto || "–"),
            h("td", { "data-etiqueta": "Qué cambiaría" }, o.cambiar || "–"),
            h("td", { "data-etiqueta": "Quién" }, o.quien || "–"),
            h("td", { "data-etiqueta": "Acciones" }, h("button", { clase: "boton peligro chico", type: "button",
              "data-accion": "borrar-opinion", alClick: () => borrarOpinion(o) }, "Borrar"))))))
      : h("p", { clase: "vacio" }, "Todavía no llega ninguna opinión.");
    return h("div", { clase: "formulario" },
      h("div", { clase: "barra" }, h("h2", {}, "Opiniones"),
        datos.items.length ? h("button", { clase: "boton contorno", type: "button", id: "descargar-opiniones",
          alClick: descargarCsv }, "Descargar CSV") : null),
      h("p", { clase: "nota" }, "Resultados de la mini encuesta que se envía desde la app (no pide cuenta). "
        + "Lo que escriben las personas se muestra como texto, nunca como código."),
      resumen, tabla);
  }

  // ======================================================================================================
  // Alertas del tutor de IA: contactos del colegio, bandeja y interruptor de la IA
  // ======================================================================================================
  const NIVELES_ALERTA = { grave: "Grave", revisar: "Para revisar" };

  function guardarContactos(principal, respaldo) {
    return async () => {
      const cuerpo = { principal_id: Number(principal.value), respaldo_id: Number(respaldo.value) };
      if (esSuper()) cuerpo.colegio_id = estado.colegioId;
      try {
        await pedir("PUT", "/admin/alertas/contactos", cuerpo);
        avisar("Contactos guardados.", "exito");
        await ir("alertas");
      } catch (fallo) { avisar(fallo.message, "error"); }
    };
  }

  async function cambiarInterruptor(apagar) {
    try {
      await pedir("POST", "/admin/ia/interruptor", { apagada: apagar });
      avisar(apagar ? "Tutor de IA apagado." : "Tutor de IA encendido.", "exito");
      await ir("alertas");
    } catch (fallo) { avisar(fallo.message, "error"); }
  }

  async function abrirAlerta(alerta) {
    let d;
    try { d = await pedir("GET", `/admin/alertas/${alerta.id}`); }
    catch (fallo) { avisar(fallo.message, "error"); return; }
    const ventana = modal(`Alerta del ${fechaCorta(d.creada_en)}`, h("div", { clase: "formulario", id: "detalle-alerta" },
      h("p", { clase: "nota" }, "Esto NO es una acusación: es una señal para que un adulto capacitado lo revise. Si no queda claro, "
        + "converse con el estudiante con tacto. La decisión de denunciar es del colegio (Carabineros, PDI o Fiscalía; "
        + "Fono Niños de Carabineros: 147)."),
      h("p", {}, h("strong", {}, "Lo que escribió: "), h("span", { id: "extracto-alerta" }, d.extracto || "—")),
      h("p", { clase: "nota" }, `Nivel: ${NIVELES_ALERTA[d.nivel] || d.nivel} · Detectada por: ${d.origen === "filtro" ? "filtro de seguridad" : "el tutor"}`
        + ` · Estudiante n.º ${d.estudiante_id}`),
      h("p", { clase: "nota" }, "Quién la abrió: " + (d.accesos.map((a) => `${a.nombre} (${a.accion === "recibido" ? "confirmó" : "abrió"}, ${a.en})`).join(" · ") || "—"))), []);
    const botones = h("div", { clase: "modal-botones" }, botonCerrar(ventana),
      d.recibida_en ? null : h("button", { clase: "boton", type: "button", id: "confirmar-alerta", alClick: async () => {
        try {
          await pedir("POST", `/admin/alertas/${alerta.id}/recibido`);
          ventana.cerrar();
          avisar("Alerta confirmada como recibida.", "exito");
          await ir("alertas");
        } catch (fallo) { avisar(fallo.message, "error"); }
      } }, "Recibido"));
    ventana.caja.querySelector(".formulario").append(botones);
  }

  function vistaAlertas() {
    const c = estado.contactos, datos = estado.alertas, ia = estado.iaEstado;
    const opciones = (actual) => [h("option", { value: "" }, "Elegir…"),
      estado.admins.filter((a) => a.activo).map((a) => h("option", { value: a.id, selected: actual && a.id === actual.usuario_id }, a.nombre))];
    const principal = h("select", { id: "contacto-principal" }, opciones(c.principal));
    const respaldo = h("select", { id: "contacto-respaldo" }, opciones(c.respaldo));
    const tarjetaContactos = h("div", { clase: "formulario", id: "contactos-alerta" },
      h("h3", {}, "Adultos que reciben las alertas"),
      h("p", { clase: "nota" }, c.completo ? "El colegio ya designó a sus dos contactos."
        : "Falta designar a los dos contactos. Es requisito para activar el chat de IA en producción."),
      h("label", {}, "Contacto principal (por ejemplo, encargado/a de convivencia)", principal),
      h("label", {}, "Contacto de respaldo (por ejemplo, dirección)", respaldo),
      h("button", { clase: "boton", type: "button", id: "guardar-contactos", alClick: () => guardarContactos(principal, respaldo)() }, "Guardar contactos"));
    let interruptor = null;
    if (ia) {
      interruptor = h("div", { clase: "resumen", id: "estado-ia" },
        h("p", {}, "Tutor de IA: ", h("strong", {}, ia.funcionando ? "funcionando" : "apagado o sin clave"),
          ` · modelo ${ia.modelo} · tope diario por persona: ${ia.cuota_diaria} · correo de alertas: ${ia.correo_configurado ? "sí" : "no"}`),
        h("button", { clase: ia.apagada_desde_panel ? "boton" : "boton peligro", type: "button", id: "interruptor-ia",
          alClick: () => cambiarInterruptor(!ia.apagada_desde_panel) }, ia.apagada_desde_panel ? "Encender el tutor de IA" : "Apagar el tutor de IA"));
    }
    let bandeja;
    if (datos.prohibido) {
      bandeja = h("p", { clase: "vacio", id: "alertas-restringidas" },
        "Solo los dos adultos designados por el colegio pueden ver las alertas.");
    } else if (!datos.items.length) {
      bandeja = h("p", { clase: "vacio" }, "No hay alertas. ¡Buenas noticias!");
    } else {
      bandeja = h("table", { clase: "tabla" },
        h("thead", {}, h("tr", {}, ["Fecha", "Nivel", "Estado", "Acciones"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, datos.items.map((a) => h("tr", { "data-alerta": a.id },
          h("td", { "data-etiqueta": "Fecha" }, a.creada_en),
          h("td", { "data-etiqueta": "Nivel" }, NIVELES_ALERTA[a.nivel] || a.nivel),
          h("td", { "data-etiqueta": "Estado" }, h("span", { clase: a.recibida ? "insignia ok" : "insignia falta" },
            a.recibida ? "Recibida" : (a.escalada ? "Sin confirmar (escalada)" : "Pendiente"))),
          h("td", { "data-etiqueta": "Acciones" }, h("button", { clase: "boton contorno chico", type: "button",
            "data-accion": "abrir-alerta", alClick: () => abrirAlerta(a) }, "Abrir"))))));
    }
    return h("div", { clase: "formulario" },
      h("div", { clase: "barra" }, h("h2", {}, "Alertas"),
        h("span", { id: "alertas-pendientes" }, datos.prohibido ? "" : `${datos.pendientes} pendiente${datos.pendientes === 1 ? "" : "s"}`)),
      h("p", { clase: "nota" }, "El tutor de IA avisa aquí cuando un estudiante cuenta algo que podría ser una vulneración de derechos. "
        + "Solo se guarda un extracto corto, y queda registro de quién abre cada alerta."),
      interruptor, tarjetaContactos, bandeja);
  }

  // ======================================================================================================
  // Materia: temas de refuerzo de todas las asignaturas y editor de temas propios de cada curso
  // ======================================================================================================
  const NIVELES = ["5° básico", "6° básico", "7° básico", "8° básico"];
  const TIPOS_PREGUNTA = { alternativas: "Alternativas", verdadero_falso: "Verdadero o falso", numerica: "Respuesta numérica" };

  const preguntaVacia = (tipo) => ({ tipo: tipo || "alternativas", enunciado: "", alternativas: ["", "", ""],
                                     respuesta: tipo === "verdadero_falso" ? "Verdadero" : "", pista: "", explicacion: "" });
  const ejemploVacio = () => ({ titulo: "", enunciado: "", pasos: [""], resultado: "", comprobacion: "" });

  function temaVacio() {
    const m = estado.materia;
    return { nuevo: true, editable: true, asignatura_id: m.asignaturas[0].id, curso_id: m.cursos.length ? m.cursos[0].id : null,
             titulo: "", nivel: NIVELES[0], icono: "book-open", resumen: "", contenido: [""], clave: "", error_comun: "",
             consejo_apoderado: "", ejemplos: [], preguntas: [preguntaVacia(), preguntaVacia("verdadero_falso"), preguntaVacia()] };
  }

  async function abrirTema(id) {
    try {
      const tema = await pedir("GET", `/materia/${encodeURIComponent(id)}`);
      estado.editor = { tema, errores: [], guardando: false };
      dibujar();
    } catch (fallo) { avisar(fallo.message, "error"); }
  }

  function nuevoTema() {
    if (!estado.materia.cursos.length) { avisar("No tienes cursos asignados: pide a tu colegio que te asigne uno.", "error"); return; }
    estado.editor = { tema: temaVacio(), errores: [], guardando: false };
    dibujar();
  }

  async function copiarTema(t) {
    const curso = estado.materia.cursos[0];
    if (!curso) { avisar("No tienes cursos asignados.", "error"); return; }
    try {
      const copia = await pedir("POST", `/materia/${encodeURIComponent(t.id)}/copiar`, { curso_id: curso.id });
      estado.materia = await pedir("GET", "/materia");
      estado.editor = { tema: copia, errores: [], guardando: false };
      avisar("Se creó una copia para tu curso: ajústala y guárdala.", "exito");
      dibujar();
    } catch (fallo) { avisar(fallo.message, "error"); }
  }

  // Un tema como archivo JSON: para respaldarlo o compartirlo con otro colegio, que lo importa como tema propio.
  async function exportarTema(t) {
    try {
      const tema = await pedir("GET", `/materia/${encodeURIComponent(t.id)}`);
      const limpio = {};
      for (const clave of ["asignatura_id", "titulo", "nivel", "icono", "resumen", "contenido", "clave", "error_comun",
                           "consejo_apoderado", "ejemplos", "preguntas"]) limpio[clave] = tema[clave];
      const texto = JSON.stringify({ tutor_educa_tema: 1, tema: limpio }, null, 2);
      if (window.URL && URL.createObjectURL) {
        const enlace = h("a", { href: URL.createObjectURL(new Blob([texto], { type: "application/json" })),
                                download: `tema-${t.titulo.replace(/[^A-Za-zÁÉÍÓÚáéíóúÑñ0-9]+/g, "-")}.json` });
        document.body.append(enlace); enlace.click(); enlace.remove();
      }
      avisar("Tema descargado como archivo JSON.", "exito");
    } catch (fallo) { avisar(fallo.message, "error"); }
  }

  function importarTema(entrada) {
    const archivo = entrada.files && entrada.files[0];
    if (!archivo) return;
    const lector = new FileReader();
    lector.onload = () => {
      entrada.value = "";
      let datos;
      try { datos = JSON.parse(lector.result); } catch (e) { avisar("El archivo no es un JSON válido.", "error"); return; }
      const tema = datos && (datos.tema || datos);
      if (!tema || typeof tema !== "object" || !Array.isArray(tema.preguntas)) {
        avisar("El archivo no tiene el formato de un tema de Tutor Educa.", "error"); return;
      }
      const m = estado.materia;
      const asignatura = m.asignaturas.some((a) => a.id === tema.asignatura_id) ? tema.asignatura_id : m.asignaturas[0].id;
      estado.editor = { tema: Object.assign(temaVacio(), tema, { nuevo: true, editable: true, asignatura_id: asignatura,
                                                                   curso_id: m.cursos[0].id, ejemplos: tema.ejemplos || [] }),
                        errores: [], guardando: false };
      avisar("Tema importado: revísalo, elige el curso y guárdalo.", "exito");
      dibujar();
    };
    lector.readAsText(archivo, "utf-8");
  }

  async function archivarTema(t) {
    try {
      await pedir("POST", `/materia/${encodeURIComponent(t.id)}/archivar`, { activo: !t.activo });
      avisar(t.activo ? "Tema archivado: ya no se ofrece a los estudiantes." : "Tema activo de nuevo.", "exito");
      await ir("materia");
    } catch (fallo) { avisar(fallo.message, "error"); }
  }

  function vistaMateria() {
    const m = estado.materia;
    const grupos = m.asignaturas.map((a) => [a, m.temas.filter((t) => t.asignatura_id === a.id)]).filter(([, t]) => t.length);
    return h("div", { clase: "formulario", id: "materia" },
      h("div", { clase: "barra" }, h("h2", {}, "Materia de refuerzo"),
        m.cursos.length ? h("div", { clase: "acciones" },
          h("label", { clase: "boton contorno", id: "importar-tema-etiqueta" }, "Importar JSON",
            h("input", { type: "file", accept: ".json,application/json", id: "importar-tema", hidden: true,
                         alChange: (ev) => importarTema(ev.target) })),
          h("button", { clase: "boton", type: "button", id: "nuevo-tema", alClick: nuevoTema }, "Nuevo tema")) : null),
      h("p", { clase: "nota" }, "La materia común viene con la app y se puede copiar para ajustarla. Los temas propios son de un "
        + "curso: solo los ven sus estudiantes y llegan a sus teléfonos al sincronizar."),
      grupos.map(([asignatura, temas]) => h("section", { "data-asignatura": asignatura.id },
        h("h3", {}, asignatura.nombre),
        h("table", { clase: "tabla" },
          h("thead", {}, h("tr", {}, ["Tema", "Nivel", "Curso", "Preguntas", "Acciones"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, temas.map((t) => h("tr", { "data-tema": t.id, clase: t.activo ? "" : "inactiva" },
            h("td", { "data-etiqueta": "Tema" }, t.titulo, t.activo ? null : h("small", {}, " (archivado)")),
            h("td", { "data-etiqueta": "Nivel" }, t.nivel),
            h("td", { "data-etiqueta": "Curso" }, t.propio ? t.curso : h("span", { clase: "insignia" }, "Materia común")),
            h("td", { "data-etiqueta": "Preguntas" }, String(t.preguntas)),
            h("td", { "data-etiqueta": "Acciones" }, h("div", { clase: "acciones" },
              h("button", { clase: "boton contorno chico", type: "button", "data-accion": "abrir-tema", alClick: () => abrirTema(t.id) },
                t.propio ? "Editar" : "Ver"),
              h("button", { clase: "boton contorno chico", type: "button", "data-accion": "exportar-tema",
                            alClick: () => exportarTema(t) }, "Exportar"),
              m.cursos.length ? h("button", { clase: "boton contorno chico", type: "button", "data-accion": "copiar-tema",
                                              alClick: () => copiarTema(t) }, "Copiar") : null,
              t.propio ? h("button", { clase: "boton contorno chico", type: "button", "data-accion": "archivar-tema",
                                       alClick: () => archivarTema(t) }, t.activo ? "Archivar" : "Reactivar") : null)))))))));
  }

  // --- Editor -------------------------------------------------------------------------------------
  function campoTema(etiqueta, valor, alCambiar, opciones) {
    const { area = false, filas = 3, max = null, bloqueado = false, id = null } = opciones || {};
    const control = area ? h("textarea", { rows: filas, maxlength: max, disabled: bloqueado, id })
                         : h("input", { type: "text", maxlength: max, disabled: bloqueado, id });
    control.value = valor || "";
    control.addEventListener("input", () => alCambiar(control.value));
    return h("label", {}, etiqueta, control);
  }

  function selectorTema(etiqueta, valor, opciones, alCambiar, bloqueado, id) {
    const control = h("select", { disabled: bloqueado, id },
      opciones.map(([v, texto]) => h("option", { value: v, selected: String(v) === String(valor) }, texto)));
    control.addEventListener("change", () => alCambiar(control.value));
    return h("label", {}, etiqueta, control);
  }

  function editorPregunta(t, p, i, bloqueado) {
    const quitar = bloqueado ? null : h("button", { clase: "boton contorno chico", type: "button", "data-accion": "quitar-pregunta",
      alClick: () => { t.preguntas.splice(i, 1); dibujar(); } }, "Quitar");
    let respuesta;
    if (p.tipo === "verdadero_falso") {
      respuesta = selectorTema("Respuesta correcta", p.respuesta, [["Verdadero", "Verdadero"], ["Falso", "Falso"]], (v) => { p.respuesta = v; }, bloqueado);
    } else if (p.tipo === "alternativas") {
      respuesta = h("div", {},
        campoTema("Alternativas (una por línea, entre 2 y 6)", (p.alternativas || []).join("\n"),
              (v) => { p.alternativas = v.split("\n"); }, { area: true, filas: 4, bloqueado }),
        campoTema("Respuesta correcta (cópiala igual que la alternativa)", p.respuesta, (v) => { p.respuesta = v; }, { bloqueado }));
    } else {
      respuesta = campoTema("Respuesta correcta (ej.: 12, -3, 0.75 o 5/6; varias válidas separadas con |)", p.respuesta,
                        (v) => { p.respuesta = v; }, { bloqueado });
    }
    return h("fieldset", { clase: "tarjeta", "data-pregunta": i },
      h("legend", {}, `Pregunta ${i + 1}`),
      selectorTema("Tipo", p.tipo, Object.entries(TIPOS_PREGUNTA), (v) => {
        p.tipo = v;
        if (v === "verdadero_falso" && !["Verdadero", "Falso"].includes(p.respuesta)) p.respuesta = "Verdadero";
        if (v === "alternativas" && !(p.alternativas || []).length) p.alternativas = ["", "", ""];
        dibujar();
      }, bloqueado),
      campoTema("Enunciado", p.enunciado, (v) => { p.enunciado = v; }, { area: true, filas: 2, max: 600, bloqueado }),
      respuesta,
      campoTema("Pista (opcional)", p.pista, (v) => { p.pista = v; }, { max: 400, bloqueado }),
      campoTema("Explicación (se muestra después de responder)", p.explicacion, (v) => { p.explicacion = v; }, { area: true, filas: 2, max: 800, bloqueado }),
      quitar);
  }

  function editorEjemplo(t, e, i, bloqueado) {
    return h("fieldset", { clase: "tarjeta", "data-ejemplo": i },
      h("legend", {}, `Ejemplo resuelto ${i + 1}`),
      campoTema("Título", e.titulo, (v) => { e.titulo = v; }, { max: 300, bloqueado }),
      campoTema("Enunciado", e.enunciado, (v) => { e.enunciado = v; }, { area: true, filas: 2, max: 600, bloqueado }),
      campoTema("Pasos (uno por línea; si quieres, explica cada paso después de «||»)", (e.pasos || []).join("\n"),
            (v) => { e.pasos = v.split("\n"); }, { area: true, filas: 4, bloqueado }),
      campoTema("Resultado", e.resultado, (v) => { e.resultado = v; }, { max: 300, bloqueado }),
      campoTema("Cómo comprobarlo (opcional)", e.comprobacion, (v) => { e.comprobacion = v; }, { max: 400, bloqueado }),
      bloqueado ? null : h("button", { clase: "boton contorno chico", type: "button",
        alClick: () => { t.ejemplos.splice(i, 1); dibujar(); } }, "Quitar ejemplo"));
  }

  async function guardarTema() {
    const ed = estado.editor, t = ed.tema;
    const cuerpo = { titulo: t.titulo, nivel: t.nivel, icono: t.icono, resumen: t.resumen,
                     contenido: (Array.isArray(t.contenido) ? t.contenido.join("\n\n") : t.contenido),
                     clave: t.clave, error_comun: t.error_comun, consejo_apoderado: t.consejo_apoderado,
                     ejemplos: t.ejemplos, preguntas: t.preguntas };
    ed.guardando = true; ed.errores = []; dibujar();
    try {
      const guardado = t.nuevo
        ? await pedir("POST", "/materia", { asignatura_id: t.asignatura_id, curso_id: Number(t.curso_id), tema: cuerpo })
        : await pedir("PUT", `/materia/${encodeURIComponent(t.id)}`, { curso_id: Number(t.curso_id), tema: cuerpo });
      avisar(`Tema «${guardado.titulo}» guardado. Llegará a los teléfonos del curso al sincronizar.`, "exito");
      await ir("materia");
    } catch (fallo) {
      ed.guardando = false;
      ed.errores = fallo.errores && fallo.errores.length ? fallo.errores : [fallo.message];
      dibujar();
      const caja = document.getElementById("errores-tema");
      if (caja && caja.scrollIntoView) caja.scrollIntoView({ block: "start" });
    }
  }

  function vistaEditorTema() {
    const ed = estado.editor, t = ed.tema, m = estado.materia, bloqueado = !t.editable;
    const contenido = Array.isArray(t.contenido) ? t.contenido.join("\n\n") : (t.contenido || "");
    const iconos = (m.iconos || ["book-open"]).includes(t.icono) ? m.iconos : [t.icono, ...(m.iconos || [])];
    return h("div", { clase: "formulario", id: "editor-tema" },
      h("div", { clase: "barra" }, h("h2", {}, t.nuevo ? "Nuevo tema" : (bloqueado ? t.titulo : `Editar: ${t.titulo}`)),
        h("button", { clase: "boton contorno", type: "button", id: "volver-materia", alClick: () => ir("materia") }, "Volver")),
      bloqueado ? h("p", { clase: "nota" }, "Este tema es de la materia común: puedes leerlo y copiarlo a tu curso para ajustarlo.",
                    " ", h("button", { clase: "boton chico", type: "button", alClick: () => copiarTema(t) }, "Copiar a mi curso")) : null,
      ed.errores.length ? h("div", { clase: "error-formulario", role: "alert", id: "errores-tema" },
        h("strong", {}, "No se guardó. Revisa:"), h("ul", {}, ed.errores.map((e) => h("li", {}, e)))) : null,
      h("fieldset", { clase: "tarjeta" }, h("legend", {}, "El tema"),
        t.nuevo ? selectorTema("Asignatura", t.asignatura_id, m.asignaturas.map((a) => [a.id, a.nombre]), (v) => { t.asignatura_id = v; }, false, "tema-asignatura") : null,
        bloqueado ? null : selectorTema("Curso", t.curso_id, m.cursos.map((c) => [c.id, c.nombre]), (v) => { t.curso_id = v; }, false, "tema-curso"),
        campoTema("Título", t.titulo, (v) => { t.titulo = v; }, { max: 80, bloqueado, id: "tema-titulo" }),
        selectorTema("Nivel", t.nivel, NIVELES.map((n) => [n, n]), (v) => { t.nivel = v; }, bloqueado),
        selectorTema("Ícono", t.icono, iconos.map((i) => [i, i]), (v) => { t.icono = v; }, bloqueado),
        campoTema("Resumen (una o dos oraciones)", t.resumen, (v) => { t.resumen = v; }, { area: true, filas: 2, max: 500, bloqueado, id: "tema-resumen" }),
        campoTema("Explicación (deja una línea en blanco entre párrafos)", contenido, (v) => { t.contenido = v; },
              { area: true, filas: 8, bloqueado, id: "tema-contenido" }),
        campoTema("La clave (la idea más importante)", t.clave, (v) => { t.clave = v; }, { max: 400, bloqueado }),
        campoTema("Error común (opcional)", t.error_comun, (v) => { t.error_comun = v; }, { area: true, filas: 2, max: 500, bloqueado }),
        campoTema("Consejo para la familia (opcional)", t.consejo_apoderado, (v) => { t.consejo_apoderado = v; }, { area: true, filas: 2, max: 500, bloqueado })),
      h("h3", {}, "Ejemplos resueltos (opcional, hasta 5)"),
      t.ejemplos.map((e, i) => editorEjemplo(t, e, i, bloqueado)),
      bloqueado || t.ejemplos.length >= 5 ? null : h("button", { clase: "boton contorno chico", type: "button", id: "agregar-ejemplo",
        alClick: () => { t.ejemplos.push(ejemploVacio()); dibujar(); } }, "Agregar ejemplo"),
      h("h3", {}, "Preguntas de práctica (entre 3 y 15)"),
      t.preguntas.map((p, i) => editorPregunta(t, p, i, bloqueado)),
      bloqueado || t.preguntas.length >= 15 ? null : h("button", { clase: "boton contorno chico", type: "button", id: "agregar-pregunta",
        alClick: () => { t.preguntas.push(preguntaVacia()); dibujar(); } }, "Agregar pregunta"),
      bloqueado ? null : h("div", { clase: "modal-botones" },
        h("button", { clase: "boton contorno", type: "button", alClick: () => ir("materia") }, "Cancelar"),
        h("button", { clase: "boton", type: "button", id: "guardar-tema", disabled: ed.guardando, alClick: guardarTema },
          ed.guardando ? "Guardando…" : "Guardar tema")));
  }

  // ======================================================================================================
  // Errores de la app
  // ======================================================================================================
  function vistaErrores() {
    const datos = estado.errores || { total: 0, grupos: [], dias: estado.erroresDias };
    const dias = h("select", { id: "errores-dias", alChange: (e) => { estado.erroresDias = Number(e.target.value); ir("errores"); } },
      [7, 30, 90].map((d) => h("option", { value: d, selected: d === estado.erroresDias }, `Últimos ${d} días`)));
    let colegio = null;
    if (esSuper()) {
      colegio = h("label", {}, "Colegio",
        h("select", { id: "errores-colegio", alChange: (e) => { estado.erroresColegio = e.target.value; ir("errores"); } },
          h("option", { value: "" }, "Todos los colegios"),
          estado.colegios.map((c) => h("option", { value: c.id, selected: String(c.id) === estado.erroresColegio }, c.nombre))));
    }
    const cuerpo = datos.grupos.length
      ? h("table", { clase: "tabla" },
          h("thead", {}, h("tr", {}, ["Error", "Dónde", "Veces", "Última vez", "Versión", "Detalle"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, datos.grupos.map((g) => h("tr", { "data-error": g.huella },
            h("td", { "data-etiqueta": "Error" }, h("strong", {}, g.tipo), h("small", {}, g.mensaje || "—")),
            h("td", { "data-etiqueta": "Dónde" }, g.pantalla || "—"),
            h("td", { "data-etiqueta": "Veces" }, h("span", { clase: g.veces > 5 ? "insignia falta" : "insignia ok" }, g.veces)),
            h("td", { "data-etiqueta": "Última vez" }, g.ultima_vez),
            h("td", { "data-etiqueta": "Versión" }, `${g.version || "—"} · ${g.plataforma || "—"}`),
            h("td", { "data-etiqueta": "Detalle" }, h("button", { clase: "boton contorno chico", type: "button",
              "data-accion": "ver-error", alClick: () => detalleError(g) }, "Ver"))))))
      : h("p", { clase: "vacio" }, "No hay errores registrados en este período. ¡Buenas noticias!");
    return h("div", { clase: "formulario" },
      h("div", { clase: "barra" }, h("h2", {}, "Errores de la app"),
        h("div", { clase: "filtros" }, colegio, h("label", {}, "Período", dias))),
      h("p", { clase: "nota" }, `${datos.total} ${datos.total === 1 ? "error" : "errores"} en ${datos.grupos.length} `
        + `${datos.grupos.length === 1 ? "causa distinta" : "causas distintas"}. Se agrupan por causa (mismo error en el mismo lugar). `
        + "No incluyen nombres, correos ni contraseñas, y se borran a los 90 días."),
      cuerpo);
  }

  function detalleError(g) {
    const ventana = modal(`${g.tipo}`, h("div", { clase: "formulario" },
      h("p", {}, g.mensaje || "Sin mensaje."),
      h("p", { clase: "nota" }, `Pantalla: ${g.pantalla || "—"} · Versión: ${g.version || "—"} · Plataforma: ${g.plataforma || "—"}`),
      h("p", { clase: "nota" }, `Primera vez: ${g.primera_vez} · Última vez: ${g.ultima_vez} · Veces: ${g.veces}`),
      g.traza ? h("pre", { clase: "traza", tabindex: "0", "aria-label": "Traza del error" }, g.traza)
              : h("p", { clase: "nota" }, "Este registro no tiene traza: la app se cerró sin avisar (cierre inesperado).")), []);
    ventana.caja.append(h("div", { clase: "modal-botones" }, botonCerrar(ventana, "Cerrar")));
  }

  // ======================================================================================================
  // Colegios (solo superadmin)
  // ======================================================================================================
  function vistaColegios() {
    const cuerpo = estado.colegios.length
      ? h("table", { clase: "tabla" },
          h("thead", {}, h("tr", {}, ["Colegio", "Estado", "Acciones"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, estado.colegios.map((c) => h("tr", { "data-colegio": c.id },
            h("td", { "data-etiqueta": "Colegio" }, h("strong", {}, c.nombre)),
            h("td", { "data-etiqueta": "Estado" }, h("span", { clase: `insignia ${c.activo ? "ok" : "baja"}` }, c.activo ? "Activo" : "Suspendido")),
            h("td", { "data-etiqueta": "Acciones" }, h("div", { clase: "acciones" },
              h("button", { clase: "boton contorno chico", type: "button", "data-accion": "renombrar", alClick: () => formularioColegio(c) }, "Renombrar"),
              c.activo ? h("button", { clase: "boton contorno chico", type: "button", "data-accion": "crear-admin",
                alClick: () => formularioPersona({ rol: "admin", bloquearRol: true, colegio: c }) }, "Crear administrador/a") : null,
              h("button", { clase: c.activo ? "boton peligro chico" : "boton contorno chico", type: "button",
                "data-accion": c.activo ? "suspender" : "reactivar-colegio", alClick: () => cambiarEstadoColegio(c) },
                c.activo ? "Suspender" : "Reactivar")))))))
      : h("p", { clase: "vacio" }, "Todavía no hay colegios. Crea el primero.");
    return h("div", { clase: "formulario" },
      h("div", { clase: "barra" }, h("h2", {}, "Colegios"),
        h("button", { clase: "boton", type: "button", id: "nuevo-colegio", alClick: () => formularioColegio(null) }, "Nuevo colegio")),
      cuerpo);
  }

  function formularioColegio(colegio) {
    const nombre = campo("Nombre del colegio", { id: "col-nombre", required: true, autocomplete: "off" });
    if (colegio) nombre.entrada.value = colegio.nombre;
    ventanaFormulario(colegio ? "Renombrar colegio" : "Nuevo colegio", [nombre.nodo], colegio ? "Guardar" : "Crear colegio",
      async (cerrar) => {
        const texto = nombre.entrada.value.trim();
        if (colegio) await pedir("PATCH", `/admin/colegios/${colegio.id}`, { nombre: texto });
        else await pedir("POST", "/admin/colegios", { nombre: texto });
        cerrar();
        avisar(colegio ? "Nombre actualizado." : "Colegio creado. Ahora crea su administrador/a.", "exito");
        await ir("colegios");
      });
  }

  function cambiarEstadoColegio(c) {
    const suspender = c.activo;
    confirmar(suspender ? `Suspender ${c.nombre}` : `Reactivar ${c.nombre}`,
      suspender ? "Nadie de este colegio podrá ingresar a la app ni al panel hasta que lo reactives. No se borra nada."
                : "Las personas de este colegio podrán ingresar de nuevo.",
      suspender ? "Suspender" : "Reactivar", async (cerrar) => {
        await pedir("PATCH", `/admin/colegios/${c.id}`, { activo: !suspender });
        cerrar();
        avisar(suspender ? "Colegio suspendido." : "Colegio reactivado.", "exito");
        await ir("colegios");
      }, suspender);
  }

  // ======================================================================================================
  // Inicio
  // ======================================================================================================
  async function iniciar() {
    for (const evento of ["click", "keydown", "touchstart"]) document.addEventListener(evento, reiniciarInactividad, { passive: true });
    let guardado = null;
    try { guardado = JSON.parse(sessionStorage.getItem(CLAVE_SESION) || "null"); } catch (e) { guardado = null; }
    if (guardado && guardado.renovacion && guardado.usuario
        && (guardado.usuario.rol === "admin" || guardado.usuario.rol === "superadmin")) {
      estado.sesion = { acceso: null, renovacion: guardado.renovacion, usuario: guardado.usuario };
      if (await renovar()) { reiniciarInactividad(); await arrancar(); return; }
      estado.sesion = null;
      try { sessionStorage.removeItem(CLAVE_SESION); } catch (e) { /* nada */ }
    }
    vistaIngreso();
  }

  iniciar();
})();
