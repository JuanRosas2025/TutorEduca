"""
Revisión automática del código: nombres que se usan sin haberlos importado o definido.

Un error así NO se ve al abrir la app: solo explota cuando alguien toca esa pantalla (por ejemplo, un botón agregado
sin importar ``Boton`` rompía la pestaña Notas del estudiante). Esta prueba lo detecta antes de compilar el APK.
Necesita ``pyflakes`` (pip install pyflakes); si no está instalado, se omite.
"""

from __future__ import annotations

import unittest
from pathlib import Path

try:
    from pyflakes.api import check
    from pyflakes.reporter import Reporter
except ImportError:                      # pragma: no cover
    check = None

RAIZ = Path(__file__).resolve().parents[1]
IGNORAR = {".buildozer", "node_modules", "__pycache__", "capturas", "datos_locales", "bin"}


class _Informe:
    def __init__(self):
        self.problemas: list[str] = []

    def unexpectedError(self, nombre, mensaje):
        self.problemas.append(f"{nombre}: {mensaje}")

    def syntaxError(self, nombre, mensaje, linea, columna, texto):
        self.problemas.append(f"{nombre}:{linea}: error de sintaxis: {mensaje}")

    def flake(self, mensaje):
        texto = str(mensaje)
        if "undefined name" in texto or "undefined local" in texto:
            self.problemas.append(texto)


@unittest.skipIf(check is None, "pyflakes no está instalado")
class PruebasCodigo(unittest.TestCase):
    def test_no_hay_nombres_sin_definir(self):
        informe = _Informe()
        archivos = [p for p in RAIZ.rglob("*.py") if not (IGNORAR & set(p.relative_to(RAIZ).parts))]
        self.assertGreater(len(archivos), 50)
        for archivo in archivos:
            check(archivo.read_text(encoding="utf-8"), str(archivo.relative_to(RAIZ)), informe)
        self.assertEqual(informe.problemas, [], "\n".join(informe.problemas))


if __name__ == "__main__":
    unittest.main()
