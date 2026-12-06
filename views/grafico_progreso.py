"""
Gráfico de progreso dibujado con Kivy (sin NumPy ni Matplotlib, que el APK no lleva).

Arriba: la nota de cada prueba, la línea del 4,0 y la recta de tendencia. Abajo: cuánto tardó cada prueba.
Muestra las últimas 10 pruebas para que se lea bien en un celular. Los cálculos vienen de services/estadisticas.py.
"""

from __future__ import annotations

from kivy.core.text import Label as EtiquetaCore
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.widget import Widget

from services.estadisticas import ordenar_cronologico, recta_tendencia
from views.estilo import Paleta, Tipografia, color

MAXIMO_PRUEBAS = 10


class GraficoProgreso(Widget):
    def __init__(self, intentos: list, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(300))
        super().__init__(**kwargs)
        ordenados = ordenar_cronologico(intentos)[-MAXIMO_PRUEBAS:]
        self.notas = [float(i.nota) for i in ordenados]
        self.segundos = [float(i.duracion_seg or 0) for i in ordenados]
        self.etiquetas = [i.fecha_legible[:5] for i in ordenados]
        self.bind(pos=self._dibujar, size=self._dibujar)

    # ------------------------------------------------------------------
    @staticmethod
    def _texto(texto: str, tamano: float = 10.5, tinta: str = Paleta.TINTA_TENUE):
        etiqueta = EtiquetaCore(text=texto, font_name=Tipografia.NORMAL, font_size=sp(tamano), color=color(tinta))
        etiqueta.refresh()
        return etiqueta.texture

    def _escribir(self, texto: str, x: float, y: float, tamano: float = 10.5, tinta: str = Paleta.TINTA_TENUE,
                  centrado: bool = True) -> None:
        textura = self._texto(texto, tamano, tinta)
        ancho, alto = textura.size
        Color(1, 1, 1, 1)
        Rectangle(texture=textura, size=(ancho, alto), pos=(x - ancho / 2 if centrado else x, y))

    def _dibujar(self, *_):
        self.canvas.clear()
        n = len(self.notas)
        if not n or self.width < dp(100):
            return
        izquierda, derecha = self.x + dp(30), self.right - dp(10)
        abajo_barras, alto_barras = self.y + dp(22), self.height * 0.28
        abajo_notas = abajo_barras + alto_barras + dp(26)
        alto_notas = self.top - dp(22) - abajo_notas
        paso = (derecha - izquierda) / n
        xs = [izquierda + paso * (i + 0.5) for i in range(n)]

        def y_nota(nota: float) -> float:
            return abajo_notas + (min(max(nota, 1.0), 7.0) - 1.0) / 6.0 * alto_notas

        with self.canvas:
            # Rejilla y escala 1 a 7
            for nota in range(1, 8):
                Color(rgba=color(Paleta.LINEA))
                Line(points=[izquierda, y_nota(nota), derecha, y_nota(nota)], width=1)
                self._escribir(str(nota), self.x + dp(4), y_nota(nota) - dp(7), centrado=False)
            # Nota 4,0 (aprobación), punteada
            Color(rgba=color(Paleta.AMBAR, 0.9))
            Line(points=[izquierda, y_nota(4.0), derecha, y_nota(4.0)], width=1, dash_length=6, dash_offset=4)
            # Tendencia
            recta = recta_tendencia(self.notas)
            if recta:
                pendiente, origen = recta
                Color(rgba=color(Paleta.TINTA_TENUE))
                Line(points=[xs[0], y_nota(origen), xs[-1], y_nota(origen + pendiente * (n - 1))], width=1,
                     dash_length=3, dash_offset=3)
            # Notas
            Color(rgba=color(Paleta.AZUL))
            if n >= 2:
                Line(points=[v for i in range(n) for v in (xs[i], y_nota(self.notas[i]))], width=dp(1.4))
            radio = dp(4)
            for i in range(n):
                Color(rgba=color(Paleta.AZUL))
                Ellipse(pos=(xs[i] - radio, y_nota(self.notas[i]) - radio), size=(radio * 2, radio * 2))
                self._escribir(f"{self.notas[i]:.1f}".replace(".", ","), xs[i], y_nota(self.notas[i]) + dp(5),
                               tamano=9.5, tinta=Paleta.AZUL)
            self._escribir("Nota de cada prueba (línea amarilla: 4,0)", izquierda, self.top - dp(16), tamano=10.5,
                           tinta=Paleta.TINTA_SUAVE, centrado=False)

            # Duración de cada prueba
            mayor = max(self.segundos) or 1.0
            ancho_barra = min(paso * 0.55, dp(28))
            self._escribir("Segundos por prueba", izquierda, abajo_barras + alto_barras + dp(6), tamano=10.5,
                           tinta=Paleta.TINTA_SUAVE, centrado=False)
            for i in range(n):
                alto = self.segundos[i] / mayor * (alto_barras - dp(14))
                Color(rgba=color(Paleta.VERDE))
                Rectangle(pos=(xs[i] - ancho_barra / 2, abajo_barras), size=(ancho_barra, alto))
                valor = f"{self.segundos[i]:.0f}" if self.segundos[i] else "-"
                self._escribir(valor, xs[i], abajo_barras + alto + dp(1), tamano=9)
                self._escribir(self.etiquetas[i], xs[i], self.y + dp(4), tamano=9)
