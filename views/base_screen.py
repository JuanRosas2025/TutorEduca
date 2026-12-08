"""
Clases base de las pantallas.

- ``PantallaBase``: toda pantalla conoce a la app (servicios, usuario, navegación).
- ``PantallaConPestanas``: pantallas de inicio de cada perfil, con barra
  superior, contenido desplazable y barra de pestañas inferior. Cada pestaña
  es un método ``pestana_<clave>(columna)`` que llena la columna.
"""

from __future__ import annotations

from kivy.clock import Clock
from kivy.effects.scroll import ScrollEffect
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivymd.uix.screen import MDScreen

from views.componentes import Columna
from services.recorrido import VERSION_RECORRIDO, clave_recorrido, pasos_de
from views.estilo import Paleta, Tipografia, color
from views.recorrido import CapaRecorrido
from views.navegacion import BarraInferior, BarraSuperior


def ajustes_de_desplazamiento() -> dict:
    """
    Cuándo un toque es «desplazar» y cuándo es «tocar un botón». Los valores de Kivy (55 ms y 20 sp) están pensados
    para un mouse: en un celular, un dedo que empieza a arrastrar sobre un botón casi nunca recorre esa distancia en
    tan poco tiempo, el toque se le entrega al botón y la pantalla ya no se mueve. Se usa lo mismo que Android
    (8 dp de tolerancia) y un poco más de tiempo para decidir.
    """
    return {"scroll_timeout": 200, "scroll_distance": dp(8)}


class DesplazableConRecarga(ScrollView):
    """
    ScrollView con «arrastrar hacia abajo para actualizar»: si el contenido ya está arriba del todo y el dedo baja
    más de ``DISTANCIA``, al soltar llama a ``al_recargar``. ``avance`` (0 a 1) sirve para mostrar un indicador.
    """

    DISTANCIA = dp(90)

    def __init__(self, al_recargar=None, al_avanzar=None, **kwargs):
        super().__init__(**kwargs)
        self.al_recargar, self.al_avanzar = al_recargar, al_avanzar
        self._inicio_y = None

    def _arriba(self) -> bool:
        return self.scroll_y >= 0.999 or (self.children and self.children[0].height <= self.height)

    def on_touch_down(self, touch):
        if self.al_recargar and self.collide_point(*touch.pos) and self._arriba() and not touch.is_mouse_scrolling:
            self._inicio_y = touch.y
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self._inicio_y is not None and self.al_avanzar:
            self.al_avanzar(max(0.0, min(1.0, (self._inicio_y - touch.y) / self.DISTANCIA)))
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self._inicio_y is not None:
            tirado = self._inicio_y - touch.y
            self._inicio_y = None
            if self.al_avanzar:
                self.al_avanzar(0.0)
            if tirado >= self.DISTANCIA and self._arriba():
                Clock.schedule_once(lambda _dt: self.al_recargar(), 0)
        return super().on_touch_up(touch)


def crear_desplazable(padding=None, spacing=None, al_recargar=None, al_avanzar=None) -> tuple[ScrollView, Columna]:
    """Crea un ScrollView vertical con una columna adentro que crece con su contenido."""
    scroll = DesplazableConRecarga(al_recargar=al_recargar, al_avanzar=al_avanzar, do_scroll_x=False, bar_width=dp(4), bar_color=color(Paleta.TINTA_TENUE, 0.5),
                        bar_inactive_color=color(Paleta.TINTA_TENUE, 0.15), effect_cls=ScrollEffect,
                        scroll_type=["bars", "content"], **ajustes_de_desplazamiento())
    columna = Columna(padding=padding if padding is not None else (dp(16), dp(16), dp(16), dp(28)),
                      spacing=spacing if spacing is not None else dp(14))
    scroll.add_widget(columna)
    return scroll, columna


class FondoPapel(BoxLayout):
    """Contenedor vertical con el color de fondo "papel"."""

    def __init__(self, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(rgba=color(Paleta.PAPEL))
            self._fondo = Rectangle()
        self.bind(pos=self._dibujar, size=self._dibujar)

    def _dibujar(self, *_):
        self._fondo.pos, self._fondo.size = self.pos, self.size


class PantallaBase(MDScreen):
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app

    @property
    def usuario(self):
        return self.app.usuario

    @property
    def acento(self) -> str:
        if self.app.usuario is None:
            return Paleta.AZUL
        return Paleta.POR_ROL[self.app.usuario.rol][0]

    def preparar(self, **parametros) -> None:
        """Recibe los datos con que se abre la pantalla (por ejemplo, qué tema mostrar)."""

    def on_pre_enter(self, *args):
        self.actualizar()

    def actualizar(self) -> None:
        """Vuelve a dibujar la pantalla con datos frescos."""

    def al_cambiar_datos(self) -> None:
        """La app avisa que hubo sincronización o cambió la conexión."""
        self.actualizar()


class PantallaConPestanas(PantallaBase):
    PESTANAS: list[tuple[str, str, str]] = []
    ACENTO = Paleta.AZUL

    def __init__(self, app, **kwargs):
        super().__init__(app, **kwargs)
        self.pestana = self.PESTANAS[0][0]
        self._posiciones: dict[str, float] = {}
        self._scroll = None
        self._pestana_dibujada = None
        raiz = FondoPapel()
        self._zona_superior = BoxLayout(size_hint_y=None, height=dp(64))
        self._zona_contenido = BoxLayout()
        self.barra_inferior = BarraInferior(self.PESTANAS, self.ACENTO, self.cambiar_pestana)
        for widget in (self._zona_superior, self._zona_contenido, self.barra_inferior):
            raiz.add_widget(widget)
        self.add_widget(raiz)

    # Cada perfil define su título y subtítulo
    def titulo(self) -> str:
        return ""

    def con_colegio(self, texto: str) -> str:
        """Agrega el colegio al subtítulo («7° Básico B · Colegio San Andrés») para que cada persona confirme el suyo."""
        colegio = self.app.datos.colegio_nombre()
        return f"{texto} · {colegio}" if colegio else texto

    def subtitulo(self) -> str:
        return ""

    def reiniciar(self) -> None:
        """Se llama al iniciar sesión: vuelve a la primera pestaña."""
        self.pestana = self.PESTANAS[0][0]
        self._posiciones.clear()
        self._scroll = None

    def actualizar(self) -> None:
        if self.app.usuario is None:
            return
        self._zona_superior.clear_widgets()
        self._barra_superior = BarraSuperior(self.app, self.titulo(), self.subtitulo(), acento=self.ACENTO,
                                             al_ayuda=self.iniciar_recorrido)
        self._zona_superior.add_widget(self._barra_superior)
        self.dibujar_pestana(conservar_posicion=True)
        if not self._recorrido_visto() and self._recorrido is None:
            Clock.schedule_once(lambda _dt: None if self._recorrido_visto() else self.iniciar_recorrido(), 0.6)

    # --- Recorrido de bienvenida (la primera vez; se repite con «?») -------------------------------------
    _recorrido = None

    def _recorrido_visto(self) -> bool:
        usuario = self.app.usuario
        return usuario is None or self.app.local.preferencia(clave_recorrido(usuario.id)) == VERSION_RECORRIDO

    def iniciar_recorrido(self, *_) -> None:
        if self.app.usuario is None or self._recorrido is not None or self.manager is None \
                or self.manager.current_screen is not self:
            return
        pasos = pasos_de(self.app.usuario.rol)
        if not pasos:
            return
        inicial = self.pestana
        self._recorrido = CapaRecorrido(pasos, self._objetivo_recorrido, self._mostrar_paso,
                                        lambda: self._terminar_recorrido(inicial), acento=self.ACENTO).abrir()

    def _objetivo_recorrido(self, objetivo: str):
        barra = getattr(self, "_barra_superior", None)
        if objetivo == "ayuda":
            return barra.boton_ayuda if barra else None
        if objetivo == "conexion":
            return barra.pildora if barra else None
        if objetivo.startswith("pestana:"):
            return self.barra_inferior.botones.get(objetivo.split(":", 1)[1])
        return None

    def _mostrar_paso(self, paso) -> None:
        if paso.pestana and paso.pestana != self.pestana and paso.pestana in self.barra_inferior.botones:
            self.cambiar_pestana(paso.pestana)

    def _terminar_recorrido(self, pestana_inicial: str) -> None:
        self._recorrido = None
        if self.app.usuario is not None:
            self.app.local.guardar_preferencia(clave_recorrido(self.app.usuario.id), VERSION_RECORRIDO)
        if self.pestana != pestana_inicial:
            self.cambiar_pestana(pestana_inicial)

    def dibujar_pestana(self, conservar_posicion: bool = True) -> None:
        if self._scroll is not None and self._pestana_dibujada:
            self._posiciones[self._pestana_dibujada] = self._scroll.scroll_y
        self._zona_contenido.clear_widgets()
        indicador = Label(text="Suelta para actualizar", font_name=Tipografia.MEDIA, font_size="13sp",
                          color=color(self.ACENTO), size_hint=(None, None), size=(dp(220), dp(26)),
                          pos_hint={"center_x": 0.5, "top": 0.995}, opacity=0)

        def avanzar(fraccion: float) -> None:
            indicador.opacity = fraccion
            indicador.text = "Suelta para actualizar" if fraccion >= 1 else "Desliza para actualizar"

        scroll, columna = crear_desplazable(al_recargar=self.app.recargar, al_avanzar=avanzar)
        getattr(self, f"pestana_{self.pestana}")(columna)
        capa = FloatLayout()
        scroll.pos_hint = {"x": 0, "y": 0}          # sin esto, FloatLayout lo deja en (0, 0) de la ventana
        capa.add_widget(scroll)
        capa.add_widget(indicador)
        self._zona_contenido.add_widget(capa)
        self._scroll, self._pestana_dibujada = scroll, self.pestana
        if conservar_posicion and self.pestana in self._posiciones:
            posicion = self._posiciones[self.pestana]
            Clock.schedule_once(lambda _dt: setattr(scroll, "scroll_y", posicion), 0.05)
        self.barra_inferior.activar(self.pestana)
        self.actualizar_insignias()

    def actualizar_insignias(self) -> None:
        """Las subclases pueden mostrar contadores en las pestañas."""

    def cambiar_pestana(self, clave: str) -> None:
        if self._scroll is not None and self._pestana_dibujada:
            self._posiciones[self._pestana_dibujada] = self._scroll.scroll_y
        self.pestana = clave
        self.dibujar_pestana(conservar_posicion=False)
