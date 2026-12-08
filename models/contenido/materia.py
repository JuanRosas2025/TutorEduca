"""
La materia de Tutor Educa: temas, ejemplos resueltos y preguntas de práctica, de todas las asignaturas.

La materia común vive en archivos JSON (``models/contenido/materia/<asignatura>.json``), uno por asignatura, para que
se pueda revisar y corregir sin tocar código. Las docentes crean temas propios desde el panel web; esos viven en la
base de datos del servidor y llegan a los teléfonos de sus cursos al sincronizar.

La misma validación (``validar_tema``) se usa para los archivos JSON y para lo que llega del panel: un tema mal escrito
no entra nunca a la app.

Formato de un tema (las claves con * son obligatorias):

    {
      "id"*: "len-sustantivos",              (minúsculas, números y guiones; lo genera el servidor en temas propios)
      "titulo"*: "El sustantivo",
      "nivel"*: "5° básico",                 (5° a 8° básico)
      "icono": "book-open",
      "resumen"*: "...",
      "contenido"*: ["párrafo 1", "párrafo 2"],
      "clave": "la idea más importante",
      "error_comun": "...",
      "consejo_apoderado": "...",
      "ejemplos": [{"titulo"*, "enunciado"*, "pasos"*: ["paso || explicación"], "resultado"*, "comprobacion"}],
      "preguntas"*: [                        (de 3 a 15)
        {"tipo": "alternativas", "enunciado", "alternativas": ["a", "b", "c"], "respuesta": "b", "pista", "explicacion"},
        {"tipo": "verdadero_falso", "enunciado", "respuesta": "Verdadero", "pista", "explicacion"},
        {"tipo": "numerica", "enunciado", "respuesta": "0.75", "pista", "explicacion"}
      ]
    }

Respuestas numéricas en formato estricto: ``0.75``, ``5/6``, ``-3``, ``32000``; varias válidas separadas con ``|``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

CARPETA = Path(__file__).resolve().parent / "materia"

NIVELES = ("5° básico", "6° básico", "7° básico", "8° básico")
TIPOS = ("alternativas", "verdadero_falso", "numerica")
VERDADERO_FALSO = ("Verdadero", "Falso")
ICONO_POR_DEFECTO = "book-open"
MIN_PREGUNTAS, MAX_PREGUNTAS = 3, 15
MAX_EJEMPLOS = 5

_NUMERO = re.compile(r"^-?(\d+(\.\d+)?|\d+/\d+)$")
_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_LARGOS = {"titulo": 80, "resumen": 500, "clave": 400, "error_comun": 500, "consejo_apoderado": 500,
           "enunciado": 600, "pista": 400, "explicacion": 800, "resultado": 300, "comprobacion": 400}


class MateriaInvalida(ValueError):
    """El tema tiene errores. ``errores`` es la lista completa, en palabras para la docente."""

    def __init__(self, errores: list[str]):
        super().__init__("; ".join(errores))
        self.errores = errores


_ICONOS: set[str] | None = None


def iconos_disponibles() -> set[str]:
    """Nombres de íconos de la fuente Lucide que trae la app (los demás no se podrían dibujar)."""
    global _ICONOS
    if _ICONOS is None:
        archivo = Path(__file__).resolve().parents[2] / "fonts" / "lucide-codepoints.json"
        try:
            _ICONOS = set(json.loads(archivo.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            _ICONOS = set()
    return _ICONOS


def _icono_valido(nombre: str) -> str:
    disponibles = iconos_disponibles()
    return nombre if nombre and (not disponibles or nombre in disponibles) else ICONO_POR_DEFECTO


def _texto(valor) -> str:
    return valor.strip() if isinstance(valor, str) else ""


def _revisar_largo(errores: list[str], donde: str, campo: str, valor: str) -> None:
    maximo = _LARGOS.get(campo)
    if maximo and len(valor) > maximo:
        errores.append(f"{donde}: «{campo}» es muy largo (máximo {maximo} letras).")


def validar_pregunta(pregunta: dict, donde: str = "Pregunta") -> tuple[dict, list[str]]:
    """Devuelve la pregunta limpia y la lista de errores (vacía si está bien)."""
    errores: list[str] = []
    tipo = _texto(pregunta.get("tipo")) or "alternativas"
    limpia = {"tipo": tipo, "enunciado": _texto(pregunta.get("enunciado")), "alternativas": [],
              "respuesta": _texto(pregunta.get("respuesta")), "pista": _texto(pregunta.get("pista")),
              "explicacion": _texto(pregunta.get("explicacion"))}
    if tipo not in TIPOS:
        errores.append(f"{donde}: el tipo debe ser alternativas, verdadero_falso o numerica.")
    if not limpia["enunciado"]:
        errores.append(f"{donde}: falta el enunciado.")
    if not limpia["explicacion"]:
        errores.append(f"{donde}: falta la explicación (se muestra después de responder).")
    for campo in ("enunciado", "pista", "explicacion"):
        _revisar_largo(errores, donde, campo, limpia[campo])

    if tipo == "alternativas":
        alternativas = [_texto(a) for a in (pregunta.get("alternativas") or []) if _texto(a)]
        limpia["alternativas"] = alternativas
        if not 2 <= len(alternativas) <= 6:
            errores.append(f"{donde}: debe tener entre 2 y 6 alternativas.")
        if len({a.lower() for a in alternativas}) != len(alternativas):
            errores.append(f"{donde}: hay alternativas repetidas.")
        if any("|" in a for a in alternativas):
            errores.append(f"{donde}: las alternativas no pueden llevar el signo «|».")
        if limpia["respuesta"] not in alternativas:
            errores.append(f"{donde}: la respuesta correcta debe ser idéntica a una de las alternativas.")
    elif tipo == "verdadero_falso":
        limpia["alternativas"] = list(VERDADERO_FALSO)
        respuesta = limpia["respuesta"].capitalize()
        if respuesta not in VERDADERO_FALSO:
            errores.append(f"{donde}: la respuesta debe ser Verdadero o Falso.")
        limpia["respuesta"] = respuesta
    elif tipo == "numerica":
        respuestas = [r.strip() for r in limpia["respuesta"].split("|") if r.strip()]
        if not respuestas or not all(_NUMERO.match(r) for r in respuestas):
            errores.append(f"{donde}: la respuesta numérica debe escribirse como 12, -3, 0.75 o 5/6 (sin puntos de "
                           "miles; varias respuestas válidas se separan con «|»).")
    return limpia, errores


def validar_tema(tema: dict, exigir_id: bool = True) -> dict:
    """Revisa y limpia un tema completo. Lanza ``MateriaInvalida`` con todos los errores juntos."""
    errores: list[str] = []
    contenido = tema.get("contenido")
    if isinstance(contenido, str):
        contenido = [p for p in re.split(r"\n\s*\n", contenido)]
    limpio = {
        "id": _texto(tema.get("id")), "titulo": _texto(tema.get("titulo")), "nivel": _texto(tema.get("nivel")),
        "icono": _icono_valido(_texto(tema.get("icono"))), "resumen": _texto(tema.get("resumen")),
        "contenido": [_texto(p) for p in (contenido or []) if _texto(p)],
        "clave": _texto(tema.get("clave")), "error_comun": _texto(tema.get("error_comun")),
        "consejo_apoderado": _texto(tema.get("consejo_apoderado")), "ejemplos": [], "preguntas": [],
    }
    if exigir_id and not _ID.match(limpio["id"]):
        errores.append("El identificador del tema solo puede tener minúsculas, números y guiones.")
    if not limpio["titulo"]:
        errores.append("Falta el título del tema.")
    if limpio["nivel"] not in NIVELES:
        errores.append("El nivel debe ser 5°, 6°, 7° u 8° básico.")
    if not limpio["resumen"]:
        errores.append("Falta el resumen del tema.")
    if not limpio["contenido"]:
        errores.append("Falta la explicación del tema (al menos un párrafo).")
    if any(len(p) > 2000 for p in limpio["contenido"]):
        errores.append("Un párrafo de la explicación es muy largo (máximo 2000 letras): divídelo en dos.")
    for campo in ("titulo", "resumen", "clave", "error_comun", "consejo_apoderado"):
        _revisar_largo(errores, "Tema", campo, limpio[campo])

    ejemplos = tema.get("ejemplos") or []
    if len(ejemplos) > MAX_EJEMPLOS:
        errores.append(f"Puede haber como máximo {MAX_EJEMPLOS} ejemplos resueltos.")
    for n, ejemplo in enumerate(ejemplos[:MAX_EJEMPLOS], start=1):
        pasos = ejemplo.get("pasos") or []
        if isinstance(pasos, str):
            pasos = pasos.splitlines()
        limpio_ej = {"titulo": _texto(ejemplo.get("titulo")), "enunciado": _texto(ejemplo.get("enunciado")),
                     "pasos": [_texto(p) for p in pasos if _texto(p)], "resultado": _texto(ejemplo.get("resultado")),
                     "comprobacion": _texto(ejemplo.get("comprobacion"))}
        for campo in ("titulo", "enunciado", "resultado"):
            if not limpio_ej[campo]:
                errores.append(f"Ejemplo {n}: falta «{campo}».")
            _revisar_largo(errores, f"Ejemplo {n}", campo, limpio_ej[campo])
        if not limpio_ej["pasos"]:
            errores.append(f"Ejemplo {n}: debe tener al menos un paso.")
        limpio["ejemplos"].append(limpio_ej)

    preguntas = tema.get("preguntas") or []
    if not MIN_PREGUNTAS <= len(preguntas) <= MAX_PREGUNTAS:
        errores.append(f"El tema debe tener entre {MIN_PREGUNTAS} y {MAX_PREGUNTAS} preguntas.")
    for n, pregunta in enumerate(preguntas[:MAX_PREGUNTAS], start=1):
        limpia, errores_p = validar_pregunta(pregunta, f"Pregunta {n}")
        errores += errores_p
        limpio["preguntas"].append(limpia)
    if errores:
        raise MateriaInvalida(errores)
    return limpio


def cargar_materia(carpeta: Path = CARPETA) -> list[tuple[str, dict]]:
    """Lee todos los JSON de la materia común: [(asignatura_id, tema), ...], en el orden de cada archivo."""
    temas: list[tuple[str, dict]] = []
    vistos: set[str] = set()
    # Matemáticas primero: así sus ejemplos y preguntas conservan los mismos números de siempre.
    for archivo in sorted(carpeta.glob("*.json"), key=lambda f: (f.name != "matematicas.json", f.name)):
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        asignatura = datos["asignatura_id"]
        for tema in datos["temas"]:
            try:
                limpio = validar_tema(tema)
            except MateriaInvalida as error:
                raise MateriaInvalida([f"{archivo.name} › {tema.get('id', '?')}: {e}" for e in error.errores]) from None
            if limpio["id"] in vistos:
                raise MateriaInvalida([f"{archivo.name}: el tema «{limpio['id']}» está repetido."])
            vistos.add(limpio["id"])
            temas.append((asignatura, limpio))
    return temas


def a_filas(asignatura_id: str, tema: dict, orden: int, id_ejemplo: int, id_pregunta: int,
            extra: dict | None = None) -> tuple[dict, list[dict], list[dict]]:
    """Convierte un tema validado en filas de las tablas temas, ejemplos y preguntas."""
    fila_tema = {"id": tema["id"], "asignatura_id": asignatura_id, "titulo": tema["titulo"], "nivel": tema["nivel"],
                 "orden": orden, "icono": tema["icono"], "resumen": tema["resumen"],
                 "contenido": "\n\n".join(tema["contenido"]), "clave": tema["clave"],
                 "error_comun": tema["error_comun"], "consejo_apoderado": tema["consejo_apoderado"], **(extra or {})}
    ejemplos = [{"id": id_ejemplo + n, "tema_id": tema["id"], "orden": n, "titulo": e["titulo"],
                 "enunciado": e["enunciado"], "pasos": "\n".join(e["pasos"]), "resultado": e["resultado"],
                 "comprobacion": e["comprobacion"]} for n, e in enumerate(tema["ejemplos"], start=1)]
    preguntas = [{"id": id_pregunta + n, "tema_id": tema["id"], "orden": n, "enunciado": p["enunciado"],
                  "tipo": p["tipo"], "alternativas": "|".join(p["alternativas"]), "respuesta": p["respuesta"],
                  "pista": p["pista"], "explicacion": p["explicacion"]} for n, p in enumerate(tema["preguntas"], start=1)]
    return fila_tema, ejemplos, preguntas


def desde_filas(tema: dict, ejemplos: list[dict], preguntas: list[dict]) -> dict:
    """Lo inverso de ``a_filas``: arma el tema completo para editarlo en el panel o exportarlo."""
    return {"id": tema["id"], "asignatura_id": tema["asignatura_id"], "titulo": tema["titulo"], "nivel": tema["nivel"],
            "icono": tema["icono"], "resumen": tema["resumen"],
            "contenido": [p for p in re.split(r"\n\s*\n", tema["contenido"] or "") if p.strip()],
            "clave": tema["clave"] or "", "error_comun": tema["error_comun"] or "",
            "consejo_apoderado": tema["consejo_apoderado"] or "",
            "ejemplos": [{"titulo": e["titulo"], "enunciado": e["enunciado"],
                          "pasos": [p for p in (e["pasos"] or "").split("\n") if p.strip()],
                          "resultado": e["resultado"], "comprobacion": e["comprobacion"] or ""}
                         for e in sorted(ejemplos, key=lambda e: e["orden"])],
            "preguntas": [{"tipo": p["tipo"], "enunciado": p["enunciado"],
                           "alternativas": [a for a in (p["alternativas"] or "").split("|") if a.strip()]
                           if p["tipo"] == "alternativas" else [],
                           "respuesta": p["respuesta"], "pista": p["pista"] or "", "explicacion": p["explicacion"] or ""}
                          for p in sorted(preguntas, key=lambda p: p["orden"])]}
