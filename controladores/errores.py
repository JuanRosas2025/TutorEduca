"""
Errores de la interfaz: se registran (ver services/registro_errores.py) y la app sigue funcionando.

Un error dentro de un botón o de una pantalla, por defecto, cierra la app sin explicación. Aquí se guarda qué
lo causó, se avisa a la persona con un mensaje amable y se sigue. Si la app falla en bucle, se deja que se
cierre: seguir solo empeoraría las cosas.
"""

from __future__ import annotations

from kivy.base import ExceptionHandler, ExceptionManager
from kivy.clock import Clock

from services.registro_errores import texto_diagnostico

MENSAJE = "Algo salió mal. Ya quedó registrado y puedes seguir usando la app."


class ManejadorErrores(ExceptionHandler):
    def __init__(self, app):
        super().__init__()
        self.app = app

    def handle_exception(self, inst):
        registro = self.app.registro_errores
        try:
            guardado = registro.registrar(type(inst), inst, inst.__traceback__)
            if registro.en_bucle():
                return ExceptionManager.RAISE          # falla una y otra vez: que se cierre
            if guardado is not None and self._diagnostico():
                Clock.schedule_once(lambda _dt: self._mostrar_detalle(guardado), 0)
            else:
                notificador = getattr(self.app, "notificador", None)
                if notificador is not None:
                    notificador.mostrar(MENSAJE, "error")
        except Exception:                              # el manejador nunca debe provocar otro error
            return ExceptionManager.RAISE
        return ExceptionManager.PASS

    def _diagnostico(self) -> bool:
        configuracion = getattr(self.app, "configuracion", None)
        return bool(getattr(getattr(configuracion, "app", None), "diagnostico", False))

    def _mostrar_detalle(self, registro: dict) -> None:
        """Modo diagnóstico: en vez de un aviso que desaparece, una ventana con el detalle técnico para copiar y
        enviar al equipo. No lleva datos personales (sale del registro ya limpiado). Falla en silencio."""
        try:
            from kivy.core.clipboard import Clipboard
            from kivy.metrics import dp
            from views.componentes import Columna, Texto
            from views.dialogos import Dialogo
            from views.estilo import Paleta

            detalle = texto_diagnostico(registro)
            contenido = Columna(spacing=dp(8))
            contenido.add_widget(Texto(detalle, tamano=12, color_texto=Paleta.TINTA, interlineado=1.2))

            def copiar():
                Clipboard.copy(detalle)
                notificador = getattr(self.app, "notificador", None)
                if notificador is not None:
                    notificador.mostrar("Detalle copiado.", "exito")
                return False

            Dialogo("Algo salió mal", MENSAJE + " Este es el detalle técnico (no incluye datos personales):",
                    contenido=contenido, icono="triangle-alert", tinta=Paleta.ROJO,
                    botones=[("Cerrar", None, "contorno"), ("Copiar detalle", copiar, "primario", "copy")]).open()
        except Exception:
            notificador = getattr(self.app, "notificador", None)
            if notificador is not None:
                notificador.mostrar(MENSAJE, "error")
