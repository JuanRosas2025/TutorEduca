"""
Arranque seguro: si la app falla al iniciar, en vez de cerrarse sola muestra el error en pantalla.

Cuando la app se cierra antes de abrir (por ejemplo, por una librería que no es compatible con el teléfono) no hay
ningún mensaje: solo se ve que «se cae». Aquí se atrapa ese error, se guarda en un archivo y se muestra en una pantalla
sencilla (solo Kivy, sin KivyMD ni nada de la app, para que funcione aunque lo que falló sea justamente eso), con un
botón para copiarlo y poder enviarlo al equipo.

No cubre los cierres que ocurren antes de que arranque Python (esos solo se ven con ``adb logcat``).
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

ARCHIVO_ERROR = "error_de_arranque.txt"
ENCABEZADO = ("La app no pudo iniciar. Copia este detalle y envíalo al equipo de Tutor Educa "
              "(no incluye datos personales).")


def _plataforma() -> str:
    try:
        from kivy.utils import platform
        return platform
    except Exception:            # noqa: BLE001  (si ni Kivy carga, igual se informa lo demás)
        return "desconocida"


def texto_del_error(detalle: str) -> str:
    """El informe completo: versión de Python y de la app, plataforma y el error."""
    try:
        from services.version import VERSION_APP
    except Exception:            # noqa: BLE001
        VERSION_APP = "?"
    return (f"Tutor Educa {VERSION_APP} · Python {sys.version.split()[0]} · {_plataforma()}\n\n{detalle.strip()}\n")


def guardar_error(texto: str, carpeta: Path | None = None) -> Path | None:
    """Deja el informe en un archivo (para poder recuperarlo después). Si no se puede, no pasa nada."""
    try:
        if carpeta is None:
            from kivy.app import App
            carpeta = Path(App().user_data_dir)
        carpeta.mkdir(parents=True, exist_ok=True)
        archivo = carpeta / ARCHIVO_ERROR
        archivo.write_text(texto, encoding="utf-8")
        return archivo
    except Exception:            # noqa: BLE001
        return None


def mostrar_en_pantalla(texto: str) -> None:
    """Pantalla mínima con el error (solo Kivy básico)."""
    from kivy.app import App
    from kivy.clock import Clock
    from kivy.core.clipboard import Clipboard
    from kivy.metrics import dp
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.button import Button
    from kivy.uix.label import Label
    from kivy.uix.textinput import TextInput

    class PantallaDeError(App):
        title = "Tutor Educa"

        def build(self):
            raiz = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
            aviso = Label(text=ENCABEZADO, size_hint_y=None, height=dp(70), halign="left", valign="middle")
            aviso.bind(size=lambda w, _t: setattr(w, "text_size", (w.width, None)))
            caja = TextInput(text=texto, readonly=True, font_size=dp(12))
            # Al poner el texto el cursor queda al final y la vista se corre hacia abajo: se vuelve al principio.
            Clock.schedule_once(lambda _dt: (setattr(caja, "cursor", (0, 0)), setattr(caja, "scroll_y", 0)), 0.2)
            copiar = Button(text="Copiar detalle", size_hint_y=None, height=dp(52))

            def al_copiar(_boton):
                Clipboard.copy(texto)
                copiar.text = "¡Copiado!"
            copiar.bind(on_release=al_copiar)
            for widget in (aviso, caja, copiar):
                raiz.add_widget(widget)
            return raiz

    PantallaDeError().run()


def iniciar(crear_app=None, mostrar=mostrar_en_pantalla, carpeta: Path | None = None) -> None:
    """Arranca la app. ``crear_app`` y ``mostrar`` existen para poder probarlo."""
    try:
        if crear_app is None:
            from aplicacion import TutorEducaApp as crear_app          # se importa AQUÍ para atrapar sus errores
        crear_app().run()
    except (SystemExit, KeyboardInterrupt):
        raise
    except BaseException:                                              # noqa: BLE001
        texto = texto_del_error(traceback.format_exc())
        print(texto, file=sys.stderr)                                  # también al registro del teléfono (logcat)
        guardar_error(texto, carpeta)
        try:
            mostrar(texto)
        except Exception:                                              # noqa: BLE001
            print("No se pudo mostrar la pantalla de error.", file=sys.stderr)
