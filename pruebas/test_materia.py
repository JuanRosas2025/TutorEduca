"""
Materia de todas las asignaturas y temas propios de las docentes (editor del panel web).
Lo importante: un tema propio solo llega a su curso, la materia común no se edita, y nada inválido se guarda.
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models.contenido.materia import MateriaInvalida, cargar_materia, validar_pregunta, validar_tema  # noqa: E402
from pruebas.test_backend import HAY_API                                                             # noqa: E402
from pruebas.test_cuentas import BaseAdmin                                                           # noqa: E402

TEMA = {
    "titulo": "Los sustantivos colectivos", "nivel": "5° básico", "icono": "pen-line",
    "resumen": "Nombran un grupo de seres o cosas.",
    "contenido": ["Un sustantivo colectivo nombra un conjunto: jauría, cardumen, bosque."],
    "clave": "Singular, pero nombra muchos.", "error_comun": "", "consejo_apoderado": "",
    "ejemplos": [{"titulo": "Jauría", "enunciado": "¿Qué nombra «jauría»?", "pasos": ["jauría || grupo de perros"],
                  "resultado": "Un grupo de perros", "comprobacion": ""}],
    "preguntas": [
        {"tipo": "alternativas", "enunciado": "Un grupo de peces es un…", "alternativas": ["cardumen", "rebaño"],
         "respuesta": "cardumen", "pista": "", "explicacion": "Cardumen nombra un grupo de peces."},
        {"tipo": "verdadero_falso", "enunciado": "«Bosque» es colectivo.", "respuesta": "verdadero",
         "explicacion": "Nombra un conjunto de árboles."},
        {"tipo": "numerica", "enunciado": "¿Cuántas letras tiene «jauría»?", "respuesta": "6",
         "explicacion": "j-a-u-r-í-a."},
    ],
}


class PruebasValidacion(unittest.TestCase):
    def test_toda_la_materia_comun_es_valida_y_tiene_cuatro_asignaturas(self):
        temas = cargar_materia()
        self.assertEqual({a for a, _ in temas}, {"mat", "len", "cie", "his"})
        self.assertEqual(temas[0][0], "mat")                 # matemáticas primero (ids estables)
        self.assertEqual(len({t["id"] for _, t in temas}), len(temas))

    def test_tema_valido_y_verdadero_falso_normalizado(self):
        limpio = validar_tema(dict(TEMA, id="t1-abc"))
        self.assertEqual(limpio["preguntas"][1]["respuesta"], "Verdadero")
        self.assertEqual(limpio["preguntas"][1]["alternativas"], ["Verdadero", "Falso"])

    def test_junta_todos_los_errores_en_palabras_simples(self):
        malo = copy.deepcopy(TEMA)
        malo.update(id="t1-abc", titulo="", nivel="9° básico")
        malo["preguntas"][0]["respuesta"] = "ballena"
        malo["preguntas"][2]["respuesta"] = "seis"
        with self.assertRaises(MateriaInvalida) as caso:
            validar_tema(malo)
        texto = " ".join(caso.exception.errores)
        for parte in ("título", "nivel", "Pregunta 1", "Pregunta 3"):
            self.assertIn(parte, texto)

    def test_pocas_preguntas_o_respuesta_numerica_con_puntos(self):
        with self.assertRaises(MateriaInvalida):
            validar_tema(dict(TEMA, id="x", preguntas=TEMA["preguntas"][:2]))
        _, errores = validar_pregunta({"tipo": "numerica", "enunciado": "a", "respuesta": "32.000.000",
                                       "explicacion": "b"})
        self.assertTrue(errores)

    def test_icono_desconocido_usa_el_de_siempre(self):
        self.assertEqual(validar_tema(dict(TEMA, id="t1-a", icono="no-existe"))["icono"], "book-open")


@unittest.skipUnless(HAY_API, "FastAPI no está instalado")
class PruebasEditor(BaseAdmin):
    def crear_tema(self, usuario="carolina.fuentes", curso=None, asignatura="len", tema=None):
        return self.llamar("POST", "/materia", usuario, {"asignatura_id": asignatura,
                                                         "curso_id": curso or self.curso_de_carolina(),
                                                         "tema": tema or TEMA})

    def test_listar_trae_las_cuatro_asignaturas_y_sus_cursos(self):
        r = self.llamar("GET", "/materia", "carolina.fuentes")
        self.assertEqual(r.status_code, 200, r.text)
        datos = r.json()
        self.assertEqual({t["asignatura_id"] for t in datos["temas"]}, {"mat", "len", "cie", "his"})
        self.assertEqual([c["id"] for c in datos["cursos"]], [self.curso_de_carolina()])
        self.assertFalse(any(t["propio"] for t in datos["temas"]))

    def test_docente_crea_edita_y_archiva_un_tema_de_su_curso(self):
        r = self.crear_tema()
        self.assertEqual(r.status_code, 200, r.text)
        tema = r.json()
        self.assertTrue(tema["editable"])
        self.assertTrue(tema["id"].startswith(f"t{self.carolina}-"))
        cambiado = dict(TEMA, titulo="Colectivos (versión 2)")
        r2 = self.llamar("PUT", f"/materia/{tema['id']}", "carolina.fuentes", {"tema": cambiado})
        self.assertEqual(r2.json()["titulo"], "Colectivos (versión 2)")
        self.assertEqual(len(r2.json()["preguntas"]), 3)
        self.assertEqual(self.llamar("POST", f"/materia/{tema['id']}/archivar", "carolina.fuentes",
                                     {"activo": False}).json()["activo"], False)

    def test_tema_con_errores_no_se_guarda_y_devuelve_la_lista(self):
        malo = dict(TEMA, titulo="", preguntas=TEMA["preguntas"][:1])
        r = self.crear_tema(tema=malo)
        self.assertEqual(r.status_code, 422)
        self.assertGreaterEqual(len(r.json()["detail"]["errores"]), 2)
        self.assertFalse(any(t["propio"] for t in self.llamar("GET", "/materia", "carolina.fuentes").json()["temas"]))

    def test_la_materia_comun_no_se_edita_pero_se_copia(self):
        self.assertEqual(self.llamar("PUT", "/materia/len-acentuacion", "carolina.fuentes", {"tema": TEMA}).status_code,
                         403)
        copia = self.llamar("POST", "/materia/len-acentuacion/copiar", "carolina.fuentes",
                            {"curso_id": self.curso_de_carolina()})
        self.assertEqual(copia.status_code, 200, copia.text)
        self.assertTrue(copia.json()["titulo"].endswith("(copia)"))
        self.assertTrue(copia.json()["editable"])

    def test_no_crea_para_cursos_ajenos_ni_lo_ven_otros_colegios(self):
        self.assertEqual(self.crear_tema(curso=self.b["curso"]).status_code, 403)
        tema = self.crear_tema().json()
        self.assertEqual(self.llamar("GET", f"/materia/{tema['id']}", "docente.b").status_code, 403)
        self.assertEqual(self.llamar("PUT", f"/materia/{tema['id']}", "docente.b", {"tema": TEMA}).status_code, 403)
        self.assertEqual(self.llamar("GET", "/materia", "sofia.morales").status_code, 403)

    def test_el_admin_del_colegio_puede_editar_temas_de_sus_cursos(self):
        tema = self.crear_tema().json()
        self.assertEqual(self.llamar("PUT", f"/materia/{tema['id']}", "admin.a", {"tema": TEMA}).status_code, 200)
        self.assertEqual(self.llamar("PUT", f"/materia/{tema['id']}", "admin.b", {"tema": TEMA}).status_code, 403)

    def test_el_tema_propio_solo_llega_al_paquete_de_su_curso(self):
        tema = self.crear_tema().json()
        ids = lambda usuario: {t["id"] for t in self.paquete(usuario)["temas"]}          # noqa: E731
        self.assertIn(tema["id"], ids("sofia.morales"))
        self.assertIn(tema["id"], ids("carolina.fuentes"))
        self.assertIn(tema["id"], ids("andres.morales"))
        self.assertNotIn(tema["id"], ids("estudiante.b"))
        self.assertNotIn(tema["id"], ids("docente.b"))
        preguntas = [p for p in self.paquete("estudiante.b")["preguntas"] if p["tema_id"] == tema["id"]]
        self.assertEqual(preguntas, [])

    def test_un_estudiante_de_otro_curso_no_puede_registrar_pruebas_de_ese_tema(self):
        tema = self.crear_tema().json()
        datos = {"codigo": "intento-ajeno-001", "estudiante_id": self.b["estudiante"], "tema_id": tema["id"],
                 "correctas": 3, "total": 3, "realizado_en": "2026-12-06 10:00:00"}
        r = self.cliente.post("/cambios", json={"tipo": "intento", "datos": datos}, headers=self.cabeceras("estudiante.b"))
        self.assertEqual(r.status_code, 403, r.text)
        datos.update(codigo="intento-propio-001", estudiante_id=self.sofia)
        r = self.cliente.post("/cambios", json={"tipo": "intento", "datos": datos}, headers=self.cabeceras("sofia.morales"))
        self.assertEqual(r.status_code, 200, r.text)

    def paquete(self, usuario: str) -> dict:
        return self.cliente.get("/paquete", headers=self.cabeceras(usuario)).json()


class PruebasTelefono(unittest.TestCase):
    """El teléfono con la materia antigua (solo Matemáticas, sin verdadero o falso) se pone al día solo."""

    def setUp(self):
        import tempfile
        self.carpeta = Path(tempfile.mkdtemp())

    def tearDown(self):
        import shutil
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_base_antigua_se_actualiza_y_conserva_el_historial(self):
        from models.datos.local import BaseDatosLocal
        ruta = self.carpeta / "local.db"
        local = BaseDatosLocal(ruta)
        bd = local.bd
        bd.ejecutar("DELETE FROM temas WHERE asignatura_id <> 'mat'")
        bd.ejecutar("DROP TABLE preguntas")
        bd.ejecutar("CREATE TABLE preguntas (id INTEGER PRIMARY KEY, tema_id TEXT, orden INTEGER, enunciado TEXT, "
                    "tipo TEXT CHECK (tipo IN ('numerica', 'alternativas')), alternativas TEXT, respuesta TEXT, "
                    "pista TEXT, explicacion TEXT)")
        bd.ejecutar("INSERT INTO intentos (codigo, estudiante_id, tema_id, correctas, total, porcentaje, nota, "
                    "realizado_en, origen) VALUES ('viejo-1', 1, 'mat-fracciones', 4, 5, 80, 5.5, '2026-11-01 10:00:00', "
                    "'app')")
        bd.cerrar()
        local = BaseDatosLocal(ruta)
        self.assertEqual({t.asignatura_id for t in local.temas()}, {"mat", "len", "cie", "his"})
        vf = [p for p in local.preguntas("len-acentuacion") if p.tipo == "verdadero_falso"]
        self.assertTrue(vf)
        self.assertEqual(vf[0].alternativas, ["Verdadero", "Falso"])
        self.assertEqual(local.bd.valor("SELECT COUNT(*) FROM intentos WHERE codigo = 'viejo-1'", (), 0), 1)
        local.bd.cerrar()

    def test_verdadero_falso_se_corrige_como_alternativas(self):
        from models.modelos import Pregunta
        from services.evaluacion import CorrectorRespuestas
        p = Pregunta(1, "x", 1, "¿Es así?", "verdadero_falso", "", "Falso")
        corrector = CorrectorRespuestas()
        self.assertTrue(p.es_alternativas)
        self.assertTrue(corrector.es_correcta(p, "falso"))
        self.assertFalse(corrector.es_correcta(p, "Verdadero"))


if __name__ == "__main__":
    unittest.main()
