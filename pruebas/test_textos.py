"""Lenguaje inclusivo y cálculo de la recta de tendencia del gráfico (Python puro)."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from services.estadisticas import _pendiente, recta_tendencia  # noqa: E402
from services.textos import inclusivo  # noqa: E402


class PruebasInclusivo(unittest.TestCase):
    def test_corrige_avisos_antiguos_al_mostrarlos(self):
        viejo = ("Se liberó el tema «Potencias» para todo el curso. Los estudiantes pueden repasarlo desde su app, "
                 "incluso sin internet.\n\nMensaje de la docente: Repasen")
        nuevo = inclusivo(viejo)
        self.assertIn("Cada estudiante puede repasarlo", nuevo)
        self.assertIn("Mensaje docente: Repasen", nuevo)
        self.assertNotIn("la docente", nuevo)

    def test_no_toca_lo_que_escribio_una_persona(self):
        self.assertEqual(inclusivo("La profesora Ana pide traer la guía"), "La profesora Ana pide traer la guía")
        self.assertEqual(inclusivo(None), "")

    def test_las_pantallas_no_dicen_la_docente_ni_el_estudiante(self):
        """Textos visibles (no comentarios) sin «la docente» ni «el estudiante» fijos: la app no sabe el género."""
        patron = re.compile(r"""["'][^"'\n]*\b(la docente|el estudiante|los estudiantes)\b[^"'\n]*["']""", re.I)
        for archivo in list((RAIZ / "views").glob("*.py")) + [RAIZ / "services" / "ia" / "tutor_local.py",
                                                            RAIZ / "services" / "datos_app.py"]:
            for numero, linea in enumerate(archivo.read_text(encoding="utf-8").splitlines(), 1):
                codigo = linea.split("#")[0]
                if patron.search(codigo) and '"""' not in codigo:
                    self.fail(f"{archivo.name}:{numero}: {linea.strip()}")


class PruebasTendencia(unittest.TestCase):
    def test_recta(self):
        self.assertIsNone(recta_tendencia([5.0]))
        pendiente, origen = recta_tendencia([4.0, 5.0, 6.0])
        self.assertAlmostEqual(pendiente, 1.0)
        self.assertAlmostEqual(origen, 4.0)
        self.assertAlmostEqual(recta_tendencia([6.0, 5.0, 5.5, 4.0])[0], _pendiente([6.0, 5.0, 5.5, 4.0]))


if __name__ == "__main__":
    unittest.main()
