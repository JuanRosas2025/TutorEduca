"""Pruebas de la revisión previa del servidor y de que la base de producción se crea completa desde el inicio."""

from __future__ import annotations

import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import VERSION
from backend.ajustes import Ajustes
from backend.revisar import AVISO, FALLA, OK, revisar
from herramientas.generar_sql_mysql import generar
from models.datos.esquema import TABLAS
from models.datos.servidor import GestorServidor
from services.version import VERSION_APP

RAIZ = Path(__file__).resolve().parent.parent


class PruebasRevisar(unittest.TestCase):
    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.ajustes = Ajustes(carpeta_datos=self.carpeta).validado()
        self.gestor = GestorServidor(self.ajustes.bd, self.carpeta).inicializar()
        self.repo = self.gestor.servidor

    def tearDown(self):
        self.repo.bd.cerrar()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def niveles(self):
        return {t: n for n, t in revisar(self.ajustes, self.repo)}

    def test_una_base_completa_no_falla_por_tablas(self):
        resultado = revisar(self.ajustes, self.repo)
        self.assertTrue(any(n == OK and "todas las tablas" in t for n, t in resultado))
        self.assertFalse([t for n, t in resultado if n == FALLA and "Faltan tablas" in t])

    def test_si_falta_una_tabla_falla_y_dice_como_arreglarlo(self):
        self.repo.bd.ejecutar("DROP TABLE alertas_ia_accesos")
        fallas = [t for n, t in revisar(self.ajustes, self.repo) if n == FALLA]
        self.assertTrue(any("alertas_ia_accesos" in t and "tutor_educa_produccion.sql" in t for t in fallas), fallas)

    def test_avisa_si_no_hay_superadmin_ni_clave_ni_correo_y_pide_los_pasos_manuales(self):
        textos = " ".join(t for _, t in revisar(self.ajustes, self.repo))
        self.assertIn("DESARROLLO", textos)
        self.assertIn("TUTOR_IA_API_KEY", textos)
        self.assertIn("TUTOR_SMTP", textos)
        self.assertIn("AWS Budgets", textos)
        self.assertIn("restauración", textos)

    def test_avisa_si_el_modelo_es_caro(self):
        self.ajustes.ia_api_key, self.ajustes.ia_modelo = "x", "claude-sonnet-5-5"
        self.assertTrue(any(n == AVISO and "más caro" in t for n, t in revisar(self.ajustes, self.repo)))


class PruebasBaseCompleta(unittest.TestCase):
    """Sin migraciones: la base de producción trae TODAS las tablas del servidor y sus columnas."""

    def test_el_sql_de_produccion_trae_todo_y_no_borra_nada(self):
        sql = generar(produccion=True)
        for tabla in TABLAS:
            if tabla.solo_local:
                continue
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {tabla.nombre} ", sql, tabla.nombre)
            bloque = sql.split(f"CREATE TABLE IF NOT EXISTS {tabla.nombre} ")[1].split(") ENGINE")[0]
            for columna in tabla.nombres_columnas:
                self.assertRegex(bloque, rf"(^|\s){columna} ", f"{tabla.nombre}.{columna}")
        self.assertNotRegex(sql, r"DROP\s+TABLE")
        self.assertNotIn("INSERT INTO usuarios", sql)             # sin cuentas de prueba

    def test_el_archivo_entregado_esta_al_dia_con_el_esquema(self):
        entregado = (RAIZ / "database" / "tutor_educa_produccion.sql").read_text(encoding="utf-8")
        quitar = lambda t: re.sub(r"-- Generado el .*", "", t)          # noqa: E731
        self.assertEqual(quitar(entregado), quitar(generar(produccion=True)),
                         "Regenera con: python herramientas/generar_sql_mysql.py --produccion")

    def test_no_quedan_migraciones(self):
        self.assertEqual(list((RAIZ / "database").glob("migracion_*.sql")), [])

    def test_build_tools_fijo_en_cada_perfil(self):
        """Sin versión fija, buildozer pide la build-tools más nueva (a veces una rc que no existe) y falla."""
        spec = (RAIZ / "buildozer.spec").read_text(encoding="utf-8")
        for perfil in spec.split("[app@")[0:1] + spec.split("[app@")[1:]:
            if "android.api" in perfil:
                self.assertRegex(perfil, r"android\.build_tools_version = \d+\.\d+\.\d+\n")

    def test_versiones_coinciden(self):
        self.assertEqual(VERSION, VERSION_APP)
        self.assertTrue(VERSION.startswith("0.9"))


if __name__ == "__main__":
    unittest.main()
