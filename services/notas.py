"""
Notas que pone la docente desde la app (0.11). Python puro: se prueba sin Kivy.

Se aceptan las formas en que se suele escribir una nota en Chile: «5,5», «5.5», «55» (sin coma) y «7».
"""

from __future__ import annotations

MINIMA, MAXIMA = 1.0, 7.0


def interpretar_nota(texto: str) -> float | None:
    """``None`` si está vacío (estudiante sin nota en esa evaluación). Lanza ``ValueError`` con un mensaje simple
    si no es una nota válida."""
    limpio = (texto or "").strip().replace(",", ".")
    if not limpio:
        return None
    try:
        if "." in limpio:
            valor = float(limpio)
        else:
            entero = int(limpio)
            valor = entero / 10 if 10 <= entero <= 70 else float(entero)    # «55» = 5,5 · «7» = 7,0
    except ValueError:
        raise ValueError(f"«{texto.strip()}» no es una nota. Escríbela como 5,5 o 55.") from None
    valor = round(valor, 1)
    if not MINIMA <= valor <= MAXIMA:
        raise ValueError(f"«{texto.strip()}» está fuera de la escala (1,0 a 7,0).")
    return valor


def formato_nota(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")
