"""
Recorre TODAS las pestañas de los tres perfiles (docente, apoderado y estudiante) con la app real, sin abrir ventana,
y avisa si alguna falla. Sirve para detectar, antes de compilar el APK, una pantalla que se rompe al abrirla.

    xvfb-run -a python herramientas/recorrer_pestanas.py

Para simular el teléfono (sin NumPy, Matplotlib ni cairo), se puede bloquear esos módulos con un ``sitecustomize.py``.
"""

from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "herramientas"))
import capturar_pantallas as cp  # noqa: E402

cp.CARPETA = Path(tempfile.mkdtemp(prefix="pestanas_"))


class AppPestanas(cp.AppCapturas):
    def _guion(self):
        resultados: list[tuple[str, str, str]] = []

        def barrer(rol: str, pantalla: str):
            def hacer():
                p = self.gestor.get_screen(pantalla)
                for clave, *_ in p.PESTANAS:
                    try:
                        p.cambiar_pestana(clave)
                        resultados.append((rol, clave, "ok"))
                    except Exception as error:      # noqa: BLE001
                        resultados.append((rol, clave, f"FALLO {type(error).__name__}: {error}"))
                        traceback.print_exc()
            return hacer

        def informe():
            for r in resultados:
                print("[pestañas]", *r)
            fallos = sum(1 for r in resultados if r[2] != "ok")
            print(f"[pestañas] total {len(resultados)}, fallos: {fallos}")
            if fallos:
                sys.exit(1)

        return [("A", lambda: None, 3.0),
                (None, lambda: self.ingresar("carolina.fuentes"), 4.0), (None, barrer("docente", "docente"), 2.0),
                (None, lambda: self.ingresar("andres.morales"), 4.0), (None, barrer("apoderado", "apoderado"), 2.0),
                (None, lambda: self.ingresar("camila.perez"), 4.0), (None, barrer("estudiante", "estudiante"), 2.0),
                (None, informe, 0.5)]


if __name__ == "__main__":
    AppPestanas().run()
