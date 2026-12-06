"""
Mini encuesta de opinión («Enviar mi opinión»). La respuesta llega al equipo por el servidor (no necesita cuenta).

Si no hay internet, queda guardada en el teléfono y se envía sola después. Lógica y validación: ``services/opinion.py`` y
``services/opinion_cliente.py`` (Python puro, con pruebas).
"""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.stacklayout import StackLayout

from models.modelos import Rol
from services import opinion
from services.version import VERSION_APP
from views.base_screen import FondoPapel, PantallaBase, crear_desplazable
from views.componentes import Boton, CajaNota, CampoTexto, Chip, Superficie, Texto
from views.dialogos import Dialogo
from views.estilo import Paleta, Tipografia
from views.navegacion import BarraSuperior

PERFIL_POR_ROL = {Rol.DOCENTE: "docente", Rol.APODERADO: "apoderado", Rol.ESTUDIANTE: "estudiante"}


def boton_opinion(app, acento) -> Boton:
    """El botón que lleva a la encuesta (se pone en cada perfil)."""
    return Boton("Enviar mi opinión", icono="message-circle", variante="contorno", acento=acento, alto=44, tamano=14,
                 al_presionar=lambda: app.ir_a("opinion"))


class PantallaOpinion(PantallaBase):
    def __init__(self, app, **kwargs):
        super().__init__(app, **kwargs)
        self._dibujar_de_nuevo = True
        self._enviando = False
        raiz = FondoPapel()
        self._zona_superior = BoxLayout(size_hint_y=None, height=dp(64))
        self._zona_contenido = BoxLayout()
        raiz.add_widget(self._zona_superior)
        raiz.add_widget(self._zona_contenido)
        self.add_widget(raiz)

    def preparar(self) -> None:
        """Cada vez que se entra se parte con una encuesta en blanco."""
        self._dibujar_de_nuevo = True
        self._enviando = False

    def actualizar(self) -> None:
        if not self._dibujar_de_nuevo or self.app.usuario is None:     # una sincronización no borra lo escrito
            return
        self._dibujar_de_nuevo = False
        self._zona_superior.clear_widgets()
        self._zona_superior.add_widget(BarraSuperior(self.app, "Tu opinión", "Mini encuesta · menos de 2 minutos",
                                                     acento=self.acento, volver=True, mostrar_salir=False))
        self._zona_contenido.clear_widgets()
        self._scroll, c = crear_desplazable()
        self._contenido(c)
        self._zona_contenido.add_widget(self._scroll)

    # ------------------------------------------------------------------
    def _contenido(self, c) -> None:
        acento = self.acento
        self._escalas: dict[str, int | None] = {clave: None for clave, _ in opinion.PREGUNTAS_ESCALA}
        self._fichas: dict[str, dict[int, Chip]] = {}
        self._campos: dict[str, CampoTexto] = {}

        c.add_widget(CajaNota("Cuéntanos qué piensas",
                              "Tu opinión llega directo al equipo que hace Tutor Educa. No necesitas cuenta. "
                              "Por favor, no escribas nombres de estudiantes ni otros datos personales.",
                              icono="message-circle", tinta=acento))
        for clave, pregunta in opinion.PREGUNTAS_ESCALA:
            tarjeta = Superficie(spacing=dp(10))
            tarjeta.add_widget(Texto(pregunta, tamano=15, fuente=Tipografia.SEMI))
            fila = StackLayout(orientation="lr-tb", size_hint_y=None, spacing=dp(8))
            fila.bind(minimum_height=fila.setter("height"))
            self._fichas[clave] = {}
            for valor in range(opinion.ESCALA_MIN, opinion.ESCALA_MAX + 1):
                chip = Chip(str(valor), acento=acento, al_presionar=lambda k=clave, v=valor: self._elegir(k, v))
                self._fichas[clave][valor] = chip
                fila.add_widget(chip)
            tarjeta.add_widget(fila)
            tarjeta.add_widget(Texto(opinion.ETIQUETA_ESCALA, tamano=12, color_texto=Paleta.TINTA_SUAVE))
            c.add_widget(tarjeta)

        for clave, pregunta, _maximo in opinion.PREGUNTAS_TEXTO:
            tarjeta = Superficie(spacing=dp(8))
            largo = clave != "quien"
            if largo:
                tarjeta.add_widget(Texto(pregunta, tamano=15, fuente=Tipografia.SEMI))
            if largo:
                campo = CampoTexto("Escribe aquí", multilinea=True, alto=96, acento=acento)
            else:
                campo = CampoTexto(pregunta, acento=acento)
            self._campos[clave] = campo
            tarjeta.add_widget(campo)
            c.add_widget(tarjeta)

        self._boton = Boton("Enviar mi opinión", icono="send", acento=acento, alto=50, al_presionar=self._enviar)
        c.add_widget(self._boton)
        if not self.app.opiniones.disponible:
            c.add_widget(Boton("Copiar mi opinión", icono="copy", variante="contorno", acento=acento, alto=44, tamano=14,
                               al_presionar=self._copiar))
            c.add_widget(Texto("Esta versión todavía no está conectada al servidor que recibe las opiniones: puedes "
                               "copiar tu opinión y enviarla por mensaje.", tamano=12, color_texto=Paleta.TINTA_TENUE))

    def _elegir(self, clave: str, valor: int) -> None:
        self._escalas[clave] = None if self._escalas[clave] == valor else valor      # tocar de nuevo la quita
        for numero, chip in self._fichas[clave].items():
            chip.seleccionado = numero == self._escalas[clave]

    # ------------------------------------------------------------------
    def _respuestas(self) -> dict:
        rol = self.app.usuario.rol if self.app.usuario else ""
        respuestas = {"perfil": PERFIL_POR_ROL.get(rol, "otro"), "version_app": VERSION_APP,
                      "plataforma": self._plataforma()}
        respuestas.update(self._escalas)
        respuestas.update({clave: campo.texto for clave, campo in self._campos.items()})
        return respuestas

    @staticmethod
    def _plataforma() -> str:
        from kivy.utils import platform
        return platform

    def _enviar(self) -> None:
        if self._enviando:
            return
        respuestas = self._respuestas()
        try:
            opinion.validar({**respuestas, "codigo": "0" * 8})        # avisa al tiro si falta responder algo
        except opinion.ErrorOpinion as error:
            self.app.notificador.mostrar(str(error), "aviso")
            return
        self._enviando = True
        self._boton.cambiar_texto("Enviando…")
        self.app.ejecutor_datos.enviar(lambda: self.app.opiniones.enviar(respuestas), self._tras_enviar,
                                       lambda _error: self._tras_enviar(None))

    def _tras_enviar(self, resultado) -> None:
        self._enviando = False
        if resultado is None:
            self.app.notificador.mostrar("No se pudo enviar. Intenta de nuevo.", "error")
            return
        if resultado.estado in ("enviada", "guardada"):
            self.app.notificador.mostrar(resultado.mensaje, "exito" if resultado.estado == "enviada" else "aviso")
            self._dibujar_de_nuevo = False
            self.app.volver()
        elif resultado.estado == "sin_servidor":
            self._copiar()
        else:
            self.app.notificador.mostrar(resultado.mensaje, "aviso")

    def _copiar(self) -> None:
        """Sin servidor: la opinión se arma como texto, se copia y se pide enviarla por mensaje."""
        from kivy.core.clipboard import Clipboard
        respuestas = self._respuestas()
        try:
            opinion.validar({**respuestas, "codigo": "0" * 8})
        except opinion.ErrorOpinion as error:
            self.app.notificador.mostrar(str(error), "aviso")
            return
        lineas = ["Opinión sobre Tutor Educa"]
        for clave, pregunta in opinion.PREGUNTAS_ESCALA:
            if respuestas.get(clave):
                lineas.append(f"{pregunta} {respuestas[clave]} de {opinion.ESCALA_MAX}")
        for clave, pregunta, _maximo in opinion.PREGUNTAS_TEXTO:
            texto = opinion.limpiar_texto(respuestas.get(clave), 1000)
            if texto:
                lineas.append(f"{pregunta}\n{texto}")
        Clipboard.copy("\n\n".join(lineas))
        Dialogo("Opinión copiada", "Tu opinión quedó copiada. Pégala en un mensaje y envíala a quien te entregó la app. "
                "¡Gracias por tomarte el tiempo!", icono="copy", tinta=self.acento,
                botones=[("Listo", None, "primario")]).open()
