"""
Capa del recorrido de bienvenida: oscurece la pantalla menos el elemento que se explica (un «foco»), y muestra una
tarjeta con el texto y los botones Saltar, Anterior y Siguiente. Los pasos vienen de services/recorrido.py.
"""

from __future__ import annotations

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout

from views.componentes import Boton, Superficie, Texto
from views.estilo import Paleta, Tipografia, color


class CapaRecorrido(FloatLayout):
    """Se agrega sobre toda la ventana. Mientras está abierta, nada de abajo recibe toques."""

    es_recorrido = True        # el botón «atrás» de Android lo reconoce y lo cierra (como Saltar)

    def __init__(self, pasos, buscar_objetivo, al_mostrar_paso, al_terminar, acento=Paleta.AZUL, **kwargs):
        super().__init__(**kwargs)
        self.pasos, self.indice = list(pasos), 0
        self._buscar, self._al_mostrar, self._al_terminar = buscar_objetivo, al_mostrar_paso, al_terminar
        self.acento = acento
        self._tarjeta = None
        Window.bind(size=self._redibujar)

    # --- Abrir y cerrar ------------------------------------------------------------------------------
    def abrir(self) -> "CapaRecorrido":
        Window.add_widget(self)
        self._mostrar()
        return self

    def cerrar(self, *_):
        if self.parent is None:
            return
        Window.unbind(size=self._redibujar)
        if self.parent:
            self.parent.remove_widget(self)
        self._al_terminar()

    # --- Navegación ------------------------------------------------------------------------------------
    def siguiente(self, *_):
        if self.indice >= len(self.pasos) - 1:
            self.cerrar()
        else:
            self.indice += 1
            self._mostrar()

    def anterior(self, *_):
        if self.indice > 0:
            self.indice -= 1
            self._mostrar()

    def _mostrar(self) -> None:
        self._al_mostrar(self.pasos[self.indice])          # por ejemplo, abrir la pestaña que se explica
        Clock.schedule_once(self._redibujar, 0.12)        # espera a que la pantalla de abajo se acomode

    # --- Dibujo ------------------------------------------------------------------------------------------
    def _redibujar(self, *_):
        if self.parent is None:
            return
        paso = self.pasos[self.indice]
        objetivo = self._buscar(paso.objetivo) if paso.objetivo else None
        self.canvas.before.clear()
        foco = None
        if objetivo is not None and objetivo.get_root_window() is not None:
            x, y = objetivo.to_window(*objetivo.pos)
            margen = dp(6)
            foco = (x - margen, y - margen, objetivo.width + 2 * margen, objetivo.height + 2 * margen)
        ancho, alto = Window.size
        with self.canvas.before:
            Color(0.06, 0.09, 0.16, 0.66)
            if foco is None:
                Rectangle(pos=(0, 0), size=(ancho, alto))
            else:
                fx, fy, fw, fh = foco
                Rectangle(pos=(0, 0), size=(ancho, max(0, fy)))                       # abajo
                Rectangle(pos=(0, fy + fh), size=(ancho, max(0, alto - fy - fh)))     # arriba
                Rectangle(pos=(0, fy), size=(max(0, fx), fh))                         # izquierda
                Rectangle(pos=(fx + fw, fy), size=(max(0, ancho - fx - fw), fh))      # derecha
                Color(rgba=color("#FFFFFF"))
                Line(rounded_rectangle=(fx, fy, fw, fh, dp(12)), width=dp(1.6))
        self._dibujar_tarjeta(paso, foco)

    def _dibujar_tarjeta(self, paso, foco) -> None:
        if self._tarjeta is not None:
            self.remove_widget(self._tarjeta)
        ancho = min(Window.width - dp(32), dp(420))
        tarjeta = Superficie(size_hint=(None, None), width=ancho, padding=dp(18), spacing=dp(10))
        tarjeta.add_widget(Texto(f"Paso {self.indice + 1} de {len(self.pasos)}", tamano=12,
                                 color_texto=Paleta.TINTA_TENUE))
        tarjeta.add_widget(Texto(paso.titulo, tamano=17, fuente=Tipografia.SEMI))
        tarjeta.add_widget(Texto(paso.texto, tamano=14, color_texto=Paleta.TINTA_SUAVE))
        botones = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        ultimo = self.indice == len(self.pasos) - 1
        if not ultimo:
            botones.add_widget(Boton("Saltar", variante="fantasma", acento=self.acento, alto=44, tamano=14,
                                     al_presionar=self.cerrar))
        if self.indice > 0:
            botones.add_widget(Boton("Anterior", variante="contorno", acento=self.acento, alto=44, tamano=14,
                                     al_presionar=self.anterior))
        botones.add_widget(Boton("¡Listo!" if ultimo else "Siguiente", variante="primario", acento=self.acento,
                                 alto=44, tamano=14, al_presionar=self.siguiente))
        tarjeta.add_widget(botones)
        self.add_widget(tarjeta)
        self._tarjeta = tarjeta
        Clock.schedule_once(lambda _dt: self._ubicar_tarjeta(foco), 0)

    def _ubicar_tarjeta(self, foco) -> None:
        tarjeta = self._tarjeta
        if tarjeta is None:
            return
        tarjeta.x = (Window.width - tarjeta.width) / 2
        if foco is None:
            tarjeta.center_y = Window.height / 2
        else:
            fx, fy, fw, fh = foco
            if fy + fh / 2 < Window.height / 2:                       # el foco está abajo: tarjeta encima
                tarjeta.y = min(fy + fh + dp(16), Window.height - tarjeta.height - dp(16))
            else:                                                      # el foco está arriba: tarjeta debajo
                tarjeta.top = max(fy - dp(16), tarjeta.height + dp(16))

    # --- Bloquear los toques de abajo ------------------------------------------------------------------
    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True

    def on_touch_move(self, touch):
        super().on_touch_move(touch)
        return True

    def on_touch_up(self, touch):
        super().on_touch_up(touch)
        return True
