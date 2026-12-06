"""Pruebas del arranque seguro: si la app falla al iniciar, el error se muestra y se guarda en vez de cerrarse sola."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from views import arranque_seguro as arranque  # noqa: E402


class PruebasArranqueSeguro(unittest.TestCase):
    def test_si_la_app_falla_al_iniciar_se_muestra_y_se_guarda_el_error(self):
        mostrados = []

        def app_rota():
            raise ModuleNotFoundError("No module named 'libreria_que_falta'")

        with tempfile.TemporaryDirectory() as carpeta:
            arranque.iniciar(crear_app=app_rota, mostrar=mostrados.append, carpeta=Path(carpeta))
            guardado = (Path(carpeta) / arranque.ARCHIVO_ERROR).read_text(encoding="utf-8")
        self.assertEqual(len(mostrados), 1)
        for texto in (mostrados[0], guardado):
            self.assertIn("libreria_que_falta", texto)
            self.assertIn("ModuleNotFoundError", texto)
            self.assertIn("Python " + sys.version.split()[0], texto)
            self.assertIn("Tutor Educa", texto)

    def test_el_error_puede_ocurrir_al_correr_la_app(self):
        class AppQueFallaAlCorrer:
            def run(self):
                raise RuntimeError("falló en build")
        mostrados = []
        with tempfile.TemporaryDirectory() as carpeta:
            arranque.iniciar(crear_app=AppQueFallaAlCorrer, mostrar=mostrados.append, carpeta=Path(carpeta))
        self.assertIn("falló en build", mostrados[0])

    def test_una_app_que_funciona_no_muestra_nada(self):
        corrio, mostrados = [], []

        class AppSana:
            def run(self):
                corrio.append(True)
        arranque.iniciar(crear_app=AppSana, mostrar=mostrados.append)
        self.assertEqual((corrio, mostrados), ([True], []))

    def test_cerrar_la_app_a_proposito_no_es_un_error(self):
        class AppQueSeCierra:
            def run(self):
                raise SystemExit(0)
        mostrados = []
        with self.assertRaises(SystemExit):
            arranque.iniciar(crear_app=AppQueSeCierra, mostrar=mostrados.append)
        self.assertEqual(mostrados, [])

    def test_si_no_se_puede_mostrar_la_pantalla_no_se_cae_peor(self):
        def app_rota():
            raise ValueError("x")

        def pantalla_rota(_texto):
            raise RuntimeError("sin ventana")
        with tempfile.TemporaryDirectory() as carpeta:
            arranque.iniciar(crear_app=app_rota, mostrar=pantalla_rota, carpeta=Path(carpeta))   # no lanza nada


if __name__ == "__main__":
    unittest.main()
