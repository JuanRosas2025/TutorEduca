"""
Lenguaje inclusivo en los textos que arma la app (Python puro, sin Kivy).

La app no sabe el género de cada persona, así que los textos que escribe sola no usan «la docente» ni «el estudiante»:
usan el nombre de la persona o una forma neutra («tu docente», «cada estudiante»).

Los avisos ya guardados con la redacción antigua se corrigen AL MOSTRARLOS (``inclusivo``): así el cambio también
alcanza a lo que se escribió antes, sin tocar la base de datos. Solo se cambian frases que generaba la propia app,
nunca lo que una persona escribió a mano.
"""

from __future__ import annotations

# Frases antiguas que generaba la app -> su versión inclusiva.
_ANTIGUAS = (
    ("Mensaje de la docente:", "Mensaje docente:"),
    ("Los estudiantes pueden repasarlo desde su app", "Cada estudiante puede repasarlo desde su app"),
    ("La docente avisó:", "Aviso:"),
)


def inclusivo(texto: str | None) -> str:
    """Reescribe las frases antiguas generadas por la app. El resto del texto queda igual."""
    resultado = texto or ""
    for antigua, nueva in _ANTIGUAS:
        resultado = resultado.replace(antigua, nueva)
    return resultado
