"""
Compatibilidad con el APK.

KivyMD importa ``materialshapes`` (formas decorativas) y esta importa ``cairo`` (pycairo, una librería de dibujo
nativa) apenas se toca un botón. En el teléfono ``cairo`` no existe, y la app fallaba en CADA acción con
«ModuleNotFoundError: No module named 'cairo'».

Tutor Educa no usa los widgets que dibujan con cairo (formas, imágenes recortadas, indicador de carga animado),
así que basta un módulo ``cairo`` de mentira que permita importar. Si alguien intentara DIBUJAR con él, falla con
un mensaje claro. Si ``cairo`` de verdad está instalado (por ejemplo, en el computador), no se toca nada.

Hay que llamar a ``instalar_cairo_si_falta()`` ANTES de importar KivyMD (lo hace ``main.py``).
"""

from __future__ import annotations

import sys
import types


class MarcadorCairo:
    """Sirve como anotación de tipo, valor por defecto o clase base; si se intenta usar de verdad, avisa."""

    def __init__(self, *_args, **_kwargs):
        raise RuntimeError("Esta función necesita la librería «cairo», que no está disponible en este dispositivo.")


def _atributo_falso(nombre: str):
    if nombre.startswith("__"):                      # lo que Python pregunta por su cuenta (__path__, __file__...)
        raise AttributeError(nombre)
    return MarcadorCairo


def instalar_cairo_si_falta() -> bool:
    """Devuelve True si tuvo que instalar el módulo falso (es decir, si ``cairo`` no existe en este dispositivo)."""
    try:
        import cairo  # noqa: F401
        return False
    except ImportError:
        pass
    modulo = types.ModuleType("cairo")
    modulo.__dict__["__getattr__"] = _atributo_falso     # PEP 562: cualquier nombre (Context, FORMAT_ARGB32...) existe
    modulo.__dict__["__tutor_educa_falso__"] = True
    sys.modules["cairo"] = modulo
    return True
