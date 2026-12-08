"""Privacidad en el teléfono y en el servidor: borrar datos de un teléfono compartido, registros acotados."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from models.datos.local import BaseDatosLocal  # noqa: E402
from pruebas.test_backend import HAY_API  # noqa: E402
from pruebas.test_cuentas import BaseAdmin  # noqa: E402


class PruebasTelefonoCompartido(unittest.TestCase):
    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.local = BaseDatosLocal(self.carpeta / "local.db")
        bd = self.local.bd
        bd.insertar("colegios", {"id": 1, "nombre": "Escuela", "activo": 1})
        bd.insertar("usuarios", {"id": 7, "correo": "a@b.cl", "nombre": "Ana", "rol": "estudiante",
                                 "clave_hash": "x", "activo": 1, "colegio_id": 1})
        bd.insertar("temas", {"id": "t1-propio", "asignatura_id": "len", "titulo": "Propio", "nivel": "5° básico",
                              "orden": 99, "icono": "book-open", "resumen": "r", "contenido": "c", "clave": "",
                              "error_comun": "", "consejo_apoderado": "", "curso_id": 3})
        self.local.guardar_preferencia("usuario.7.aviso_tutor", "1")
        self.local.guardar_preferencia("tamano_texto", "grande")

    def tearDown(self):
        self.local.bd.cerrar()
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_borra_personas_y_temas_propios_pero_deja_la_materia_comun(self):
        self.local.borrar_datos_personales()
        bd = self.local.bd
        self.assertEqual(bd.valor("SELECT COUNT(*) FROM usuarios", (), 0), 0)
        self.assertEqual(bd.valor("SELECT COUNT(*) FROM colegios", (), 0), 0)
        self.assertEqual(bd.valor("SELECT COUNT(*) FROM temas WHERE curso_id IS NOT NULL", (), 0), 0)
        self.assertGreater(len(self.local.temas()), 10)
        self.assertIsNone(self.local.preferencia("usuario.7.aviso_tutor"))
        self.assertEqual(self.local.preferencia("tamano_texto"), "grande")

    def test_no_borra_si_hay_cambios_sin_enviar(self):
        self.local.cantidad_pendientes = lambda: 2
        with self.assertRaises(ValueError):
            self.local.borrar_datos_personales()
        self.assertEqual(self.local.bd.valor("SELECT COUNT(*) FROM usuarios", (), 0), 1)

    def test_borra_todas_las_tablas_de_personas_del_esquema(self):
        """Si alguien agrega una tabla de datos de personas al teléfono, debe sumarla a TABLAS_PERSONALES."""
        from models.datos.esquema import TABLAS
        no_personales = {"asignaturas", "temas", "ejemplos", "preguntas", "cola_sincronizacion", "preferencias"}
        del_telefono = {t.nombre for t in TABLAS if not getattr(t, "solo_servidor", False)}
        self.assertEqual(del_telefono - no_personales, set(BaseDatosLocal.TABLAS_PERSONALES))


class PruebasRegistros(unittest.TestCase):
    def test_cada_servicio_rota_sus_registros(self):
        for archivo in ("backend/docker-compose.lightsail.yml", "backend/docker-compose.yml", "docker-compose.yml"):
            servicios = yaml.safe_load((RAIZ / archivo).read_text(encoding="utf-8"))["services"]
            for nombre, servicio in servicios.items():
                opciones = (servicio.get("logging") or {}).get("options", {})
                self.assertEqual((opciones.get("max-size"), opciones.get("max-file")), ("10m", "3"), f"{archivo}:{nombre}")


@unittest.skipUnless(HAY_API, "FastAPI no está instalado")
class PruebasDerechos(BaseAdmin):
    def nombre(self, usuario_id):
        return self.repo.usuario_por_id(usuario_id)["nombre"]

    def test_exportar_trae_sus_datos_sin_alertas_ni_codigos(self):
        r = self.llamar("GET", f"/admin/usuarios/{self.sofia}/exportar", "admin.a")
        self.assertEqual(r.status_code, 200, r.text)
        datos = r.json()
        self.assertEqual(datos["persona"]["nombre"], self.nombre(self.sofia))
        for clave in ("calificaciones", "intentos", "asistencia", "refuerzos"):
            self.assertIn(clave, datos)
        self.assertTrue(datos["calificaciones"])
        self.assertNotIn("alertas_ia", datos)
        self.assertNotIn("invitaciones", datos)
        self.assertNotIn("clave_hash", r.text)

    def test_solo_el_admin_de_su_colegio(self):
        for usuario in ("carolina.fuentes", "admin.b", "andres.morales", "super"):
            self.assertEqual(self.llamar("GET", f"/admin/usuarios/{self.sofia}/exportar", usuario).status_code, 403,
                             usuario)
        self.assertEqual(self.llamar("GET", f"/admin/usuarios/{self.carolina}/exportar", "admin.a").status_code, 422)

    def test_eliminar_pide_el_nombre_y_borra_todo_menos_las_alertas(self):
        self.repo.bd.insertar("alertas_ia", {"colegio_id": 1, "usuario_id": self.sofia, "nivel": "grave",
                                             "origen": "filtro", "extracto": "x", "creada_en": "2026-12-01 10:00:00"})
        mal = self.llamar("POST", f"/admin/usuarios/{self.sofia}/eliminar-datos", "admin.a", {"confirmacion": "Otra"})
        self.assertEqual(mal.status_code, 422)
        nombre = self.nombre(self.sofia)
        ok = self.llamar("POST", f"/admin/usuarios/{self.sofia}/eliminar-datos", "admin.a", {"confirmacion": nombre})
        self.assertEqual(ok.status_code, 200, ok.text)
        bd = self.repo.bd
        self.assertIsNone(self.repo.usuario_por_id(self.sofia))
        for tabla, columna in (("calificaciones", "estudiante_id"), ("intentos", "estudiante_id"),
                               ("asistencia", "estudiante_id"), ("estudiantes", "usuario_id")):
            self.assertEqual(bd.valor(f"SELECT COUNT(*) FROM {tabla} WHERE {columna} = ?", (self.sofia,), 0), 0, tabla)
        self.assertEqual(bd.valor("SELECT COUNT(*) FROM alertas_ia WHERE usuario_id = ?", (self.sofia,), 0), 1)

    def test_otro_colegio_no_puede_eliminar(self):
        r = self.llamar("POST", f"/admin/usuarios/{self.sofia}/eliminar-datos", "admin.b",
                        {"confirmacion": self.nombre(self.sofia)})
        self.assertEqual(r.status_code, 403)
        self.assertIsNotNone(self.repo.usuario_por_id(self.sofia))


if __name__ == "__main__":
    unittest.main()
