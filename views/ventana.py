"""Opciones de la ventana de Kivy."""

from kivy.config import Config
from kivy.utils import platform

from services.compat_android import instalar_cairo_si_falta


def configurar_ventana() -> None:
    """Debe llamarse ANTES de crear la ventana (antes de importar kivy.core.window) y antes de importar KivyMD."""
    instalar_cairo_si_falta()          # en el APK no existe «cairo» y KivyMD lo pide al tocar un botón (ver el módulo)
    if platform not in ("android", "ios"):                       # en el celular se dejan las entradas táctiles de Kivy
        Config.set("input", "mouse", "mouse,multitouch_on_demand")  # sin puntos rojos al hacer clic derecho
    Config.set("kivy", "exit_on_escape", "0")                    # Esc / botón atrás lo maneja la app
    Config.set("graphics", "width", "412")                        # tamaño de celular Android típico
    Config.set("graphics", "height", "760")
