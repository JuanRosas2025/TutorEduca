"""
Poner notas (0.11): la docente elige asignatura y evaluación, y escribe la nota de cada estudiante del curso.

- Profesor jefe: cualquier asignatura. Docente de asignatura: solo la suya (las reglas también las aplica el servidor).
- Se aceptan «5,5», «5.5» o «55». Quien no tiene nota se deja en blanco.
- Funciona sin internet: las notas quedan en el teléfono y se envían solas al volver la conexión.
- Para corregir o borrar una nota: ficha del estudiante → Notas por asignatura.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.stacklayout import StackLayout

from models.modelos import EscalaNotas
from services.notas import formato_nota, interpretar_nota
from views.base_screen import FondoPapel, PantallaBase, crear_desplazable
from views.componentes import Boton, CampoTexto, Chip, Columna, Fila, Superficie, Texto
from views.dialogos import Dialogo
from views.estilo import Paleta, Tipografia, color
from views.navegacion import BarraSuperior

CENTRO = {"center_y": 0.5}
CARACTERES_NOTA = set("0123456789,.")


def leer_fecha(texto: str, hoy: date) -> str:
    """«07-12-2026», «7/12/2026», «2026-12-07» o «7-12» (este año) → «2026-12-07». Lanza ValueError."""
    limpio = texto.strip().replace("/", "-").replace(".", "-")
    for formato in ("%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(limpio, formato).date().isoformat()
        except ValueError:
            pass
    try:
        return datetime.strptime(f"{limpio}-{hoy.year}", "%d-%m-%Y").date().isoformat()
    except ValueError:
        raise ValueError("Escribe la fecha así: 07-12-2026.") from None


class PantallaNotas(PantallaBase):
    ACENTO = Paleta.PIZARRA

    def __init__(self, app, **kwargs):
        super().__init__(app, **kwargs)
        self.curso_id = None
        self.asignatura_id = None
        self._dibujar_de_nuevo = True
        self._filas: list[tuple[int, str, CampoTexto, Texto]] = []
        raiz = FondoPapel()
        self._zona_superior = BoxLayout(size_hint_y=None, height=dp(64))
        self._zona_contenido = BoxLayout()
        raiz.add_widget(self._zona_superior)
        raiz.add_widget(self._zona_contenido)
        self.add_widget(raiz)

    def preparar(self, curso_id=None, asignatura_id=None) -> None:
        self.curso_id, self.asignatura_id = curso_id, asignatura_id
        self._dibujar_de_nuevo = True

    def _curso(self):
        return next((c for c in self.app.datos.cursos_docente() if c.id == self.curso_id), None)

    def actualizar(self) -> None:
        # Una sincronización no debe borrar lo que la docente está escribiendo: solo se dibuja al entrar.
        if not self._dibujar_de_nuevo or self.app.usuario is None:
            return
        curso = self._curso()
        if curso is None:
            return
        self._dibujar_de_nuevo = False
        asignaturas = self.app.datos.asignaturas_del_curso(curso)
        if self.asignatura_id not in {a.id for a in asignaturas}:
            self.asignatura_id = asignaturas[0].id if asignaturas else None
        self._zona_superior.clear_widgets()
        self._zona_superior.add_widget(BarraSuperior(self.app, "Poner notas", curso.nombre, acento=self.ACENTO,
                                                     volver=True, mostrar_salir=False))
        self._zona_contenido.clear_widgets()
        scroll, c = crear_desplazable()
        self._contenido(c, curso, asignaturas)
        self._zona_contenido.add_widget(scroll)

    # ------------------------------------------------------------------------------------------------------
    def _contenido(self, c, curso, asignaturas) -> None:
        prueba = Superficie(spacing=dp(10))
        prueba.add_widget(Texto("La evaluación", tamano=16, fuente=Tipografia.SEMI))
        if len(asignaturas) > 1:
            self._chips = {}
            caja = StackLayout(orientation="lr-tb", size_hint_y=None, spacing=dp(8))
            caja.bind(minimum_height=caja.setter("height"))
            for asignatura in asignaturas:
                chip = Chip(asignatura.nombre, seleccionado=asignatura.id == self.asignatura_id, acento=self.ACENTO,
                            icono=asignatura.icono, al_presionar=lambda a=asignatura.id: self._elegir_asignatura(a))
                self._chips[asignatura.id] = chip
                caja.add_widget(chip)
            prueba.add_widget(caja)
        elif asignaturas:
            prueba.add_widget(Texto(f"Asignatura: {asignaturas[0].nombre}", tamano=14, fuente=Tipografia.MEDIA))
        self._descripcion = CampoTexto("Nombre de la evaluación (ej.: Prueba 1)", icono="pencil", acento=self.ACENTO)
        prueba.add_widget(self._descripcion)
        self._fecha = CampoTexto("Fecha (día-mes-año)", texto=self.app.datos.hoy().strftime("%d-%m-%Y"),
                                 acento=self.ACENTO)
        prueba.add_widget(self._fecha)
        prueba.add_widget(Texto("Escribe la nota así: 5,5 o 55. Deja en blanco a quien no rindió. Funciona sin "
                                "internet: se envían solas cuando vuelva la señal.", tamano=12.5,
                                color_texto=Paleta.TINTA_SUAVE))
        c.add_widget(prueba)

        lista = Superficie(spacing=dp(6), padding=(dp(16), dp(12), dp(28), dp(12)))   # margen: la barra no tapa la nota
        lista.add_widget(Texto("Notas del curso", tamano=16, fuente=Tipografia.SEMI))
        self._filas = []
        fichas = sorted(self.app.datos.fichas_curso(curso.id), key=lambda f: f.estudiante.nombre.lower())
        for ficha in fichas:
            fila = Fila(spacing=dp(8))
            fila.add_widget(Texto(ficha.estudiante.nombre, tamano=14, fuente=Tipografia.MEDIA, pos_hint=CENTRO))
            campo = CampoTexto("Nota", acento=self.ACENTO, size_hint_x=None, width=dp(84))
            campo.entrada.input_filter = lambda texto, _d: "".join(ch for ch in texto if ch in CARACTERES_NOTA)
            campo.entrada.input_type = "number"
            leida = Texto("–", tamano=16, fuente=Tipografia.SEMI, alinear="right", size_hint_x=None, width=dp(40),
                          color_texto=Paleta.TINTA_TENUE, pos_hint=CENTRO)
            campo.entrada.bind(text=lambda _i, _t, cam=campo, lei=leida: self._revisar(cam, lei))
            fila.add_widget(campo)
            fila.add_widget(leida)
            lista.add_widget(fila)
            self._filas.append((ficha.estudiante.id, ficha.estudiante.nombre, campo, leida))
        if not fichas:
            lista.add_widget(Texto("Este curso todavía no tiene estudiantes.", tamano=13.5,
                                   color_texto=Paleta.TINTA_SUAVE))
        c.add_widget(lista)
        c.add_widget(Boton("Guardar notas", icono="save", acento=self.ACENTO, al_presionar=self._guardar))

    def _elegir_asignatura(self, asignatura_id: str) -> None:
        self.asignatura_id = asignatura_id
        for clave, chip in self._chips.items():
            chip.seleccionado = clave == asignatura_id

    @staticmethod
    def _revisar(campo: CampoTexto, leida: Texto) -> None:
        try:
            valor = interpretar_nota(campo.texto)
        except ValueError:
            leida.cambiar("¿?")
            leida.color = color(Paleta.ROJO)
            return
        if valor is None:
            leida.cambiar("–")
            leida.color = color(Paleta.TINTA_TENUE)
            return
        leida.cambiar(formato_nota(valor))
        leida.color = color(Paleta.POR_CATEGORIA_NOTA[EscalaNotas.categoria(valor)][0])

    # ------------------------------------------------------------------------------------------------------
    def _guardar(self) -> None:
        aviso = self.app.notificador.mostrar
        descripcion = self._descripcion.texto.strip()
        if not descripcion:
            aviso("Escribe el nombre de la evaluación (por ejemplo, «Prueba 1»).", "aviso")
            return
        hoy = self.app.datos.hoy()
        try:
            fecha = leer_fecha(self._fecha.texto, hoy)
        except ValueError as error:
            aviso(str(error), "aviso")
            return
        if fecha > hoy.isoformat():
            aviso("La fecha no puede ser futura.", "aviso")
            return
        if fecha < (hoy - timedelta(days=400)).isoformat():
            aviso("Esa fecha es de hace más de un año: revísala.", "aviso")
            return
        notas, errores = {}, []
        for estudiante_id, nombre, campo, _leida in self._filas:
            try:
                valor = interpretar_nota(campo.texto)
            except ValueError:
                errores.append(nombre)
                continue
            if valor is not None:
                notas[estudiante_id] = valor
        if errores:
            aviso(f"Revisa la nota de {', '.join(errores[:3])}{' y otros' if len(errores) > 3 else ''}.", "aviso")
            return
        if not notas:
            aviso("No escribiste ninguna nota.", "aviso")
            return
        asignatura = self.app.datos.asignatura(self.asignatura_id)
        faltan = len(self._filas) - len(notas)
        detalle = f"{len(notas)} {'nota' if len(notas) == 1 else 'notas'} de {asignatura.nombre if asignatura else ''} " \
                  f"«{descripcion}», con fecha {datetime.fromisoformat(fecha).strftime('%d-%m-%Y')}."
        if faltan:
            detalle += f" {faltan} {'estudiante queda' if faltan == 1 else 'estudiantes quedan'} sin nota."

        def confirmar():
            motivo = self.app.datos.poner_notas(self.curso_id, self.asignatura_id, descripcion, fecha, notas)
            if motivo:
                aviso(motivo, "error")
                return False
            aviso(f"Se guardaron {len(notas)} {'nota' if len(notas) == 1 else 'notas'}. "
                  "Las familias las verán al sincronizar.", "exito")
            self.app.volver()
            return True

        Dialogo("¿Guardar las notas?", detalle + " Podrás corregirlas desde la ficha de cada estudiante.",
                icono="save", tinta=self.ACENTO,
                botones=[("Revisar", None, "contorno"), ("Guardar", confirmar, "primario")]).open()


def abrir_notas_de_asignatura(app, ficha, curso, asignatura, al_cambiar) -> None:
    """Ficha del estudiante → una asignatura: ver sus notas, corregirlas o borrarlas, y agregar una."""
    datos = app.datos
    editable = curso is not None and datos._curso_propio(curso.id) is not None \
        and (curso.es_jefatura or asignatura.id in curso.solo_asignaturas)
    contenido = Columna(spacing=dp(8))
    notas = sorted((c for c in ficha.calificaciones if c.asignatura_id == asignatura.id), key=lambda c: (c.fecha, c.id))
    dialogo = {}
    if not notas:
        contenido.add_widget(Texto("Todavía no tiene notas en esta asignatura.", tamano=13.5,
                                   color_texto=Paleta.TINTA_SUAVE))
    for calificacion in notas:
        fecha = datetime.fromisoformat(calificacion.fecha).strftime("%d-%m-%Y") if calificacion.fecha else ""
        texto = f"{formato_nota(calificacion.nota)}  ·  {calificacion.descripcion or 'Evaluación'}" + \
                (f"  ·  {fecha}" if fecha else "")
        if editable:
            contenido.add_widget(Boton(texto, icono="pencil", variante="contorno", acento=Paleta.PIZARRA, alto=44,
                                       tamano=13.5, al_presionar=lambda cal=calificacion: (
                                           dialogo["v"].dismiss(), _editar_nota(app, cal, curso, al_cambiar))))
        else:
            contenido.add_widget(Texto(texto, tamano=14))
    botones = [("Cerrar", None, "contorno")]
    if editable:
        botones.append(("Agregar nota", lambda: (_nueva_nota(app, ficha, curso, asignatura, al_cambiar), True)[1],
                        "primario"))
    dialogo["v"] = Dialogo(f"{asignatura.nombre} · {ficha.estudiante.primer_nombre}",
                           "Toca una nota para corregirla o borrarla." if editable and notas else "",
                           contenido=contenido, icono=asignatura.icono, tinta=Paleta.PIZARRA, botones=botones)
    dialogo["v"].open()


def _campos_nota(nota: str = "", descripcion: str = "") -> tuple[Columna, CampoTexto, CampoTexto]:
    contenido = Columna(spacing=dp(10))
    campo_nota = CampoTexto("Nota (ej.: 5,5)", texto=nota, acento=Paleta.PIZARRA)
    campo_nota.entrada.input_filter = lambda texto, _d: "".join(ch for ch in texto if ch in CARACTERES_NOTA)
    campo_nota.entrada.input_type = "number"
    campo_desc = CampoTexto("Nombre de la evaluación", texto=descripcion, acento=Paleta.PIZARRA)
    contenido.add_widget(campo_nota)
    contenido.add_widget(campo_desc)
    return contenido, campo_nota, campo_desc


def _leer(app, campo_nota: CampoTexto, campo_desc: CampoTexto):
    try:
        valor = interpretar_nota(campo_nota.texto)
    except ValueError as error:
        app.notificador.mostrar(str(error), "aviso")
        return None
    if valor is None or not campo_desc.texto.strip():
        app.notificador.mostrar("Escribe la nota y el nombre de la evaluación.", "aviso")
        return None
    return valor


def _editar_nota(app, calificacion, curso, al_cambiar) -> None:
    contenido, campo_nota, campo_desc = _campos_nota(formato_nota(calificacion.nota), calificacion.descripcion)

    def guardar():
        valor = _leer(app, campo_nota, campo_desc)
        if valor is None:
            return False
        motivo = app.datos.corregir_nota(calificacion, curso, valor, campo_desc.texto)
        app.notificador.mostrar(motivo or "Nota corregida.", "error" if motivo else "exito")
        al_cambiar()
        return not motivo

    def borrar():
        def confirmar():
            motivo = app.datos.borrar_nota(calificacion, curso)
            app.notificador.mostrar(motivo or "Nota borrada.", "error" if motivo else "exito")
            al_cambiar()
            return True
        Dialogo("¿Borrar esta nota?", f"{formato_nota(calificacion.nota)} · {calificacion.descripcion}. "
                "No se puede deshacer.", icono="trash-2", tinta=Paleta.ROJO,
                botones=[("Cancelar", None, "contorno"), ("Borrar", confirmar, "peligro")]).open()
        return True

    Dialogo("Corregir nota", "", contenido=contenido, icono="pencil", tinta=Paleta.PIZARRA,
            botones=[("Borrar", borrar, "peligro"), ("Cancelar", None, "contorno"), ("Guardar", guardar, "primario")]).open()


def _nueva_nota(app, ficha, curso, asignatura, al_cambiar) -> None:
    contenido, campo_nota, campo_desc = _campos_nota()

    def guardar():
        valor = _leer(app, campo_nota, campo_desc)
        if valor is None:
            return False
        motivo = app.datos.poner_notas(curso.id, asignatura.id, campo_desc.texto, app.datos.hoy().isoformat(),
                                       {ficha.estudiante.id: valor})
        app.notificador.mostrar(motivo or "Nota guardada.", "error" if motivo else "exito")
        al_cambiar()
        return not motivo

    Dialogo(f"Nueva nota de {asignatura.nombre}", f"Para {ficha.estudiante.nombre}, con fecha de hoy.",
            contenido=contenido, icono="plus", tinta=Paleta.PIZARRA,
            botones=[("Cancelar", None, "contorno"), ("Guardar", guardar, "primario")]).open()
