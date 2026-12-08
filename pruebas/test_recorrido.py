"""Recorrido de bienvenida: cubre todas las pestañas de cada perfil, se borra con los datos personales y se
salta en las capturas automáticas."""

import ast
import unittest
from pathlib import Path

from services.recorrido import PASOS, VERSION_RECORRIDO, clave_recorrido, pasos_de

RAIZ = Path(__file__).resolve().parent.parent


def _pestanas_de(archivo: str) -> list[str]:
    """Lee PESTANAS = [("clave", ...), ...] de la pantalla sin importar Kivy."""
    arbol = ast.parse((RAIZ / "views" / archivo).read_text(encoding="utf-8"))
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Assign) and any(getattr(t, "id", "") == "PESTANAS" for t in nodo.targets):
            return [elt.elts[0].value for elt in nodo.value.elts]
    raise AssertionError(f"{archivo} sin PESTANAS")


class PruebasRecorrido(unittest.TestCase):
    PANTALLAS = {"estudiante": "estudiante_screen.py", "apoderado": "apoderado_screen.py",
                 "docente": "docente_screen.py"}

    def test_cada_perfil_recorre_todas_sus_pestanas_en_orden(self):
        for rol, archivo in self.PANTALLAS.items():
            with self.subTest(rol=rol):
                explicadas = [p.pestana for p in pasos_de(rol) if p.pestana]
                self.assertEqual(explicadas, _pestanas_de(archivo))

    def test_empieza_con_bienvenida_y_termina_mostrando_como_repetir(self):
        for rol, pasos in PASOS.items():
            with self.subTest(rol=rol):
                self.assertIsNone(pasos[0].objetivo)
                self.assertEqual(pasos[-1].objetivo, "ayuda")
                self.assertIn("conexion", [p.objetivo for p in pasos])

    def test_objetivos_validos_y_textos_cortos(self):
        for rol, pasos in PASOS.items():
            for paso in pasos:
                with self.subTest(rol=rol, titulo=paso.titulo):
                    self.assertTrue(paso.objetivo is None or paso.objetivo in ("ayuda", "conexion")
                                    or paso.objetivo.startswith("pestana:"))
                    self.assertTrue(paso.titulo.strip() and paso.texto.strip())
                    self.assertLessEqual(len(paso.texto), 230, "texto largo: no cabe en la tarjeta con letra grande")

    def test_rol_desconocido_sin_pasos(self):
        self.assertEqual(pasos_de("admin"), ())

    def test_clave_se_borra_con_cerrar_y_borrar_mis_datos(self):
        self.assertEqual(clave_recorrido(7), "usuario.7.recorrido")
        self.assertTrue(clave_recorrido(7).startswith("usuario."))
        self.assertTrue(VERSION_RECORRIDO)

    def test_las_capturas_automaticas_no_muestran_el_recorrido(self):
        texto = (RAIZ / "herramientas" / "capturar_pantallas.py").read_text(encoding="utf-8")
        self.assertIn("MOSTRAR_RECORRIDO = False", texto)


if __name__ == "__main__":
    unittest.main()
