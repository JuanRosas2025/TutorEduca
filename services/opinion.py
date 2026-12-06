"""
Mini encuesta de opinión (Python puro, sin Kivy): preguntas, validación y limpieza.

La usan la app (para armar lo que se envía) y el servidor (para volver a validarlo: nunca se confía en lo que manda
un teléfono). No pide cuenta ni datos personales: el nombre y el colegio son opcionales y escritos por la persona.
"""

from __future__ import annotations

import re
import unicodedata

PERFILES = ("docente", "apoderado", "estudiante", "otro")
ESCALA_MIN, ESCALA_MAX = 1, 5
ETIQUETA_ESCALA = "1 = nada · 5 = muchísimo"

# (clave, pregunta)
PREGUNTAS_ESCALA = (
    ("facil", "¿Qué tan fácil te pareció usarla?"),
    ("util", "¿Qué tan útil crees que sería en tu colegio?"),
)
# (clave, pregunta, máximo de caracteres)
PREGUNTAS_TEXTO = (
    ("gusto", "¿Qué fue lo que más te gustó?", 1000),
    ("cambiar", "¿Qué cambiarías o qué le falta?", 1000),
    ("quien", "Tu nombre y colegio (opcional)", 120),
)
MAX_VERSION, MAX_PLATAFORMA = 20, 20
PATRON_CODIGO = re.compile(r"^[0-9a-f]{8,40}$")


class ErrorOpinion(ValueError):
    """La opinión no sirve para enviarse. El mensaje está escrito para mostrarse tal cual."""


def limpiar_texto(texto, maximo: int) -> str:
    """Quita caracteres de control (deja saltos de línea), ordena los espacios y corta con «…» si se pasa."""
    if texto is None:
        return ""
    texto = unicodedata.normalize("NFC", str(texto))
    texto = "".join(c for c in texto if c in "\n\t" or unicodedata.category(c)[0] != "C")
    lineas = [" ".join(linea.split()) for linea in texto.replace("\r", "").split("\n")]
    texto = "\n".join(lineas).strip()
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto if len(texto) <= maximo else texto[:maximo - 1].rstrip() + "…"


def _escala(valor, nombre: str):
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool) or not isinstance(valor, int) or not ESCALA_MIN <= valor <= ESCALA_MAX:
        raise ErrorOpinion(f"«{nombre}» debe ser un número del {ESCALA_MIN} al {ESCALA_MAX}.")
    return valor


def validar(datos: dict) -> dict:
    """Devuelve la opinión limpia o lanza ``ErrorOpinion``. Se usa igual en la app y en el servidor."""
    if not isinstance(datos, dict):
        raise ErrorOpinion("La opinión no tiene el formato correcto.")
    codigo = str(datos.get("codigo") or "").strip().lower()
    if not PATRON_CODIGO.match(codigo):
        raise ErrorOpinion("La opinión no tiene un código válido.")
    perfil = str(datos.get("perfil") or "otro").strip().lower()
    if perfil not in PERFILES:
        perfil = "otro"
    limpia = {"codigo": codigo, "perfil": perfil,
              "version_app": limpiar_texto(datos.get("version_app"), MAX_VERSION),
              "plataforma": limpiar_texto(datos.get("plataforma"), MAX_PLATAFORMA)}
    for clave, _pregunta in PREGUNTAS_ESCALA:
        limpia[clave] = _escala(datos.get(clave), clave)
    for clave, _pregunta, maximo in PREGUNTAS_TEXTO:
        limpia[clave] = limpiar_texto(datos.get(clave), maximo)
    if all(limpia[c] is None for c, _ in PREGUNTAS_ESCALA) and not any(limpia[c] for c, _p, _m in PREGUNTAS_TEXTO[:2]):
        raise ErrorOpinion("Responde al menos una pregunta antes de enviar.")
    return limpia


def promedio(valores) -> float | None:
    """Promedio con un decimal de las respuestas que existen (None si no hay ninguna)."""
    validos = [v for v in valores if v is not None]
    return round(sum(validos) / len(validos), 1) if validos else None


def resumen(filas: list[dict]) -> dict:
    """Totales y promedios de una lista de opiniones (lo que muestra el panel)."""
    por_perfil: dict[str, int] = {}
    for fila in filas:
        por_perfil[fila["perfil"]] = por_perfil.get(fila["perfil"], 0) + 1
    return {"total": len(filas), "promedio_facil": promedio(f["facil"] for f in filas),
            "promedio_util": promedio(f["util"] for f in filas), "por_perfil": por_perfil}
