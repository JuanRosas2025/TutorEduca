"""
0.11: la docente pone notas desde la app, y una docente de asignatura solo ve y toca SU asignatura en ese curso.
Lo importante: el servidor hace cumplir las reglas aunque el teléfono mande otra cosa.
"""

from __future__ import annotations

import unittest
from datetime import date

from services.notas import formato_nota, interpretar_nota

try:
    from pruebas.test_backend import HAY_API, BaseApi
except ImportError:                                    # se ejecuta desde la carpeta pruebas
    from test_backend import HAY_API, BaseApi          # type: ignore


class PruebasInterpretarNota(unittest.TestCase):
    def test_formas_habituales(self):
        for texto, esperado in (("5,5", 5.5), ("5.5", 5.5), ("55", 5.5), ("7", 7.0), ("70", 7.0), ("1", 1.0),
                                ("10", 1.0), (" 4,0 ", 4.0), ("6,46", 6.5), ("", None), ("   ", None)):
            with self.subTest(texto=texto):
                self.assertEqual(interpretar_nota(texto), esperado)

    def test_fuera_de_escala_o_no_numero(self):
        for texto in ("8", "0", "71", "0,5", "abc", "5,,5", "-4"):
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    interpretar_nota(texto)

    def test_formato(self):
        self.assertEqual(formato_nota(5.0), "5,0")
        self.assertEqual(formato_nota(6.5), "6,5")


class PruebasCompatibilidadTelefono(unittest.TestCase):
    def test_el_telefono_ignora_columnas_que_aun_no_conoce(self):
        """Si el servidor se actualiza antes que la app y manda columnas nuevas, la sincronización no se cae."""
        import tempfile
        from pathlib import Path
        from models.datos.local import BaseDatosLocal
        with tempfile.TemporaryDirectory() as carpeta:
            local = BaseDatosLocal(Path(carpeta) / "local.db")
            local._guardar_filas("colegios", [{"id": 99, "nombre": "Escuela Futura", "columna_de_la_version_2": "x"}],
                                 reemplazar=True)
            self.assertEqual(local.bd.valor("SELECT nombre FROM colegios WHERE id = 99"), "Escuela Futura")
            local.bd.cerrar()


@unittest.skipUnless(HAY_API, "FastAPI no está instalado")
class PruebasNotasYAsignaturas(BaseApi):
    """Colegio de demostración: Carolina es profesora jefe del curso 1. Pedro solo hace Lenguaje en ese curso."""

    def setUp(self):
        super().setUp()
        self.pedro = self.persona("pedro.lenguaje", "docente", 1)
        self.repo.bd.insertar("docentes_asignatura", {"curso_id": 1, "docente_id": self.pedro, "asignatura_id": "len"})
        self.hoy = date.today().isoformat()

    def nota(self, usuario, estudiante=2, asignatura="mat", valor=6.0, codigo=None, **extra):
        datos = {"codigo": codigo or f"prueba-{usuario}-{asignatura}-{estudiante}", "estudiante_id": estudiante,
                 "asignatura_id": asignatura, "nota": valor, "descripcion": "Prueba 1", "fecha": self.hoy, **extra}
        return self.cambio(usuario, "nota", datos)

    def notas_de(self, estudiante=2) -> list[dict]:
        return self.repo.bd.consultar("SELECT * FROM calificaciones WHERE estudiante_id = ?", (estudiante,))

    # --- Poner notas ----------------------------------------------------------------------------------------
    def test_profesora_jefe_pone_nota_de_cualquier_asignatura(self):
        antes = len(self.notas_de())
        self.assertEqual(self.nota("carolina.fuentes", asignatura="cie").status_code, 200)
        nueva = [n for n in self.notas_de() if n["codigo"] == "prueba-carolina.fuentes-cie-2"]
        self.assertEqual(len(self.notas_de()), antes + 1)
        self.assertEqual(float(nueva[0]["nota"]), 6.0)
        self.assertEqual(int(nueva[0]["registrado_por"]), 1)        # lo pone el servidor, no el teléfono

    def test_reenviar_la_misma_nota_no_la_duplica(self):
        self.nota("carolina.fuentes")
        antes = len(self.notas_de())
        self.assertEqual(self.nota("carolina.fuentes").status_code, 200)
        self.assertEqual(len(self.notas_de()), antes)

    def test_docente_de_asignatura_solo_su_asignatura(self):
        self.assertEqual(self.nota("pedro.lenguaje", asignatura="len").status_code, 200)
        self.assertEqual(self.nota("pedro.lenguaje", asignatura="mat").status_code, 403)

    def test_notas_invalidas(self):
        self.assertEqual(self.nota("carolina.fuentes", valor=7.5).status_code, 422)
        self.assertEqual(self.nota("carolina.fuentes", valor=0.9).status_code, 422)
        self.assertEqual(self.nota("carolina.fuentes", asignatura="zzz").status_code, 422)
        self.assertEqual(self.nota("carolina.fuentes", fecha="2999-01-01").status_code, 422)

    def test_otros_perfiles_y_otros_colegios_no_pueden(self):
        self.assertEqual(self.nota("sofia.morales").status_code, 403)
        self.assertEqual(self.nota("andres.morales").status_code, 403)
        b = self.colegio_b()
        self.assertEqual(self.nota("docente.b", estudiante=2).status_code, 403)
        self.assertEqual(self.nota("carolina.fuentes", estudiante=b["estudiante"]).status_code, 403)

    # --- Corregir y borrar ----------------------------------------------------------------------------------
    def test_corregir_y_borrar(self):
        self.nota("pedro.lenguaje", asignatura="len", codigo="len-1-sofia")
        self.assertEqual(self.cambio("pedro.lenguaje", "nota_cambio", {"codigo": "len-1-sofia", "nota": 4.5}).status_code, 200)
        self.assertEqual(float(self.repo.calificacion_por_codigo("len-1-sofia")["nota"]), 4.5)
        self.assertEqual(self.cambio("pedro.lenguaje", "nota_baja", {"codigo": "len-1-sofia"}).status_code, 200)
        self.assertIsNone(self.repo.calificacion_por_codigo("len-1-sofia"))

    def test_notas_antiguas_se_corrigen_por_su_id(self):
        """Las notas de antes de la 0.11 no tenían código: se identifican como «nota-<id>»."""
        antigua = self.repo.bd.consultar_uno("SELECT * FROM calificaciones WHERE estudiante_id = 2 AND "
                                             "asignatura_id = 'len' ORDER BY id")
        self.repo.bd.ejecutar("UPDATE calificaciones SET codigo = NULL WHERE id = ?", (antigua["id"],))
        codigo = f"nota-{antigua['id']}"
        self.assertEqual(self.cambio("pedro.lenguaje", "nota_cambio", {"codigo": codigo, "nota": 6.9}).status_code, 200)
        self.assertEqual(float(self.repo.calificacion_por_codigo(codigo)["nota"]), 6.9)

    def test_docente_de_asignatura_no_toca_notas_de_otra_asignatura(self):
        de_mate = self.repo.bd.consultar_uno("SELECT * FROM calificaciones WHERE estudiante_id = 2 AND asignatura_id = 'mat'")
        codigo = de_mate["codigo"] or f"nota-{de_mate['id']}"
        self.assertEqual(self.cambio("pedro.lenguaje", "nota_cambio", {"codigo": codigo, "nota": 1.0}).status_code, 403)
        self.assertEqual(self.cambio("pedro.lenguaje", "nota_baja", {"codigo": codigo}).status_code, 403)

    # --- Lo que ve cada docente -----------------------------------------------------------------------------
    def test_paquete_de_docente_de_asignatura_solo_trae_su_asignatura(self):
        r = self.cliente.get("/paquete", headers=self.cabeceras("pedro.lenguaje"))
        self.assertEqual(r.status_code, 200, r.text)
        paquete = r.json()
        self.assertEqual(paquete["curso_ids"], [1])
        self.assertTrue(paquete["calificaciones"])
        self.assertEqual({c["asignatura_id"] for c in paquete["calificaciones"]}, {"len"})
        temas_len = {t["id"] for t in paquete["temas"] if t["asignatura_id"] == "len"}
        self.assertTrue(all(i["tema_id"] in temas_len for i in paquete["intentos"]))
        self.assertTrue(all(r["tema_id"] in temas_len for r in paquete["refuerzos"]))
        self.assertEqual([(d["curso_id"], d["asignatura_id"]) for d in paquete["docentes_asignatura"]], [(1, "len")])

    def test_profesora_jefe_sigue_viendo_todo(self):
        paquete = self.cliente.get("/paquete", headers=self.cabeceras("carolina.fuentes")).json()
        self.assertGreater(len({c["asignatura_id"] for c in paquete["calificaciones"]}), 1)

    def test_lista_y_sabados_solo_profesor_jefe(self):
        r = self.cambio("pedro.lenguaje", "asistencia_dia", {"curso_id": 1, "fecha": self.hoy, "ausentes": [],
                                                             "justificados": []})
        self.assertEqual(r.status_code, 403)
        r = self.cambio("pedro.lenguaje", "curso_sabado", {"curso_id": 1, "clases_sabado": True})
        self.assertEqual(r.status_code, 403)

    def test_docente_de_asignatura_activa_solo_temas_de_su_asignatura(self):
        base = {"estudiante_id": 2, "activo": True, "mensaje": "", "fecha": ahora_texto()}
        r = self.cambio("pedro.lenguaje", "desbloqueo", dict(base, tema_id="len-sustantivos-adjetivos"))
        self.assertEqual(r.status_code, 200, r.text)
        r = self.cambio("pedro.lenguaje", "desbloqueo", dict(base, tema_id="mat-fracciones"))
        self.assertEqual(r.status_code, 403)

    def test_docente_de_asignatura_solo_da_de_baja_sus_eventos(self):
        hoy = date.today().isoformat()
        de_jefa = {"codigo": "evento-de-la-jefa", "curso_id": 1, "titulo": "Reunión", "tipo": "reunion",
                   "fecha_inicio": hoy, "fecha_fin": hoy, "hay_clases": True}
        self.assertEqual(self.cambio("carolina.fuentes", "evento", de_jefa).status_code, 200)
        self.assertEqual(self.cambio("pedro.lenguaje", "evento_baja", {"codigo": "evento-de-la-jefa"}).status_code, 403)
        propio = dict(de_jefa, codigo="evento-de-pedro", titulo="Prueba de Lenguaje", tipo="evaluacion")
        self.assertEqual(self.cambio("pedro.lenguaje", "evento", propio).status_code, 200)
        self.assertEqual(self.cambio("pedro.lenguaje", "evento_baja", {"codigo": "evento-de-pedro"}).status_code, 200)

    # --- Panel: asignar docentes de asignatura ----------------------------------------------------------------
    def test_panel_asigna_y_quita_docente_de_asignatura(self):
        self.persona("admin.uno", "admin", 1)
        cab = self.cabeceras("admin.uno")
        asignaturas = self.cliente.get("/admin/asignaturas", headers=cab).json()
        self.assertIn("cie", {a["id"] for a in asignaturas})
        r = self.cliente.post("/admin/cursos/1/docentes", json={"docente_id": self.pedro, "asignatura_id": "cie"},
                              headers=cab)
        self.assertEqual(r.status_code, 201, r.text)
        filas = {d["asignatura_id"]: d for d in r.json()["docentes_asignatura"]}
        self.assertEqual(set(filas), {"len", "cie"})
        repetida = self.cliente.post("/admin/cursos/1/docentes", json={"docente_id": self.pedro, "asignatura_id": "cie"},
                                     headers=cab)
        self.assertEqual(repetida.status_code, 422)
        jefe = self.cliente.post("/admin/cursos/1/docentes", json={"docente_id": 1, "asignatura_id": "cie"}, headers=cab)
        self.assertEqual(jefe.status_code, 422)                        # la jefa ya ve todo
        r = self.cliente.delete(f"/admin/cursos/1/docentes/{filas['cie']['id']}", headers=cab)
        self.assertEqual(r.status_code, 200)
        self.assertEqual([d["asignatura_id"] for d in r.json()["docentes_asignatura"]], ["len"])
        self.assertEqual(self.cliente.post("/admin/cursos/1/docentes", json={"docente_id": self.pedro,
                                           "asignatura_id": "cie"}, headers=self.cabeceras("pedro.lenguaje")).status_code,
                         403)

    def test_docente_de_asignatura_crea_temas_solo_de_su_asignatura_en_el_panel(self):
        from backend.materia import Materia
        from models.modelos import Docente
        pedro = Docente(id=self.pedro, correo="p", nombre="Pedro", colegio_id=1)
        materia = Materia(self.repo)
        self.assertIn(1, materia._cursos(pedro))
        from backend.permisos import ErrorPermiso
        with self.assertRaises(ErrorPermiso):
            materia._exigir_asignatura(pedro, 1, "mat")
        materia._exigir_asignatura(pedro, 1, "len")


def ahora_texto() -> str:
    from datetime import datetime
    from models.modelos import FORMATO_FECHA
    return datetime.now().strftime(FORMATO_FECHA)


if __name__ == "__main__":
    unittest.main()
