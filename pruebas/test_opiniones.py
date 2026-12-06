"""
Pruebas de la mini encuesta de opinión y de la conexión cifrada a MySQL.

- La encuesta es PÚBLICA (la puede responder quien solo prueba la app), así que se prueba que no se pueda abusar:
  validación estricta, límites por IP y en total, tope de opiniones guardadas y que repetir un envío no duplica.
- Solo el superadministrador puede leerlas o borrarlas.
- Sin internet, la opinión queda en el teléfono y se envía sola después.
"""

from __future__ import annotations

import shutil
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))

from services import opinion  # noqa: E402
from test_backend import HAY_API, BaseApi  # noqa: E402

if HAY_API:
    import uvicorn  # noqa: E402

    from backend.ajustes import Ajustes, AjustesInvalidos  # noqa: E402
    from backend.app import crear_app  # noqa: E402
    from services.configuracion import Configuracion  # noqa: E402
    from services.opinion_cliente import (ErrorEnvio, ServicioOpiniones,  # noqa: E402
                                          url_de_opiniones)


def carga(**cambios) -> dict:
    base = {"codigo": "a1b2c3d4e5f6a7b8", "perfil": "docente", "version_app": "0.1.0", "plataforma": "android",
            "facil": 4, "util": 5, "gusto": "Me gustó el calendario.", "cambiar": "Más colores.", "quien": ""}
    base.update(cambios)
    return base


# ======================================================================================================
class PruebasLogica(unittest.TestCase):
    def test_limpiar_texto(self):
        self.assertEqual(opinion.limpiar_texto("  hola   mundo  ", 50), "hola mundo")
        self.assertEqual(opinion.limpiar_texto("a\x00b\x07c\u200bd", 50), "abcd")          # sin caracteres de control
        self.assertEqual(opinion.limpiar_texto("uno\r\n\n\n\n\ndos", 50), "uno\n\ndos")      # saltos de línea, ordenados
        self.assertEqual(opinion.limpiar_texto(None, 50), "")
        largo = opinion.limpiar_texto("x" * 500, 100)
        self.assertEqual((len(largo), largo[-1]), (100, "…"))

    def test_una_opinion_correcta(self):
        limpia = opinion.validar(carga(codigo=" A1B2C3D4E5F6A7B8 "))
        self.assertEqual((limpia["codigo"], limpia["perfil"], limpia["facil"], limpia["util"]), ("a1b2c3d4e5f6a7b8", "docente", 4, 5))

    def test_solo_con_una_escala_o_un_comentario_alcanza(self):
        opinion.validar(carga(facil=None, util=3, gusto="", cambiar=""))
        opinion.validar(carga(facil=None, util=None, gusto="", cambiar="Más rápido"))

    def test_lo_que_no_sirve_se_rechaza(self):
        casos = [carga(codigo="corto"), carga(codigo="ZZZZZZZZ"), carga(facil=0), carga(facil=6), carga(util=True),
                 carga(util="3"), carga(facil=None, util=None, gusto="", cambiar="", quien="Ana, Colegio X")]
        for malo in casos:
            with self.assertRaises(opinion.ErrorOpinion, msg=malo):
                opinion.validar(malo)
        with self.assertRaises(opinion.ErrorOpinion):
            opinion.validar("no es un diccionario")

    def test_perfil_desconocido_pasa_a_otro(self):
        self.assertEqual(opinion.validar(carga(perfil="director"))["perfil"], "otro")
        self.assertEqual(opinion.validar(carga(perfil=None))["perfil"], "otro")

    def test_resumen(self):
        filas = [{"perfil": "docente", "facil": 4, "util": 5}, {"perfil": "docente", "facil": 5, "util": None},
                 {"perfil": "apoderado", "facil": None, "util": 3}]
        r = opinion.resumen(filas)
        self.assertEqual((r["total"], r["promedio_facil"], r["promedio_util"], r["por_perfil"]),
                         (3, 4.5, 4.0, {"docente": 2, "apoderado": 1}))
        self.assertEqual(opinion.resumen([])["promedio_facil"], None)


# ======================================================================================================
@unittest.skipUnless(HAY_API, "FastAPI no está instalado")
class PruebasServidor(BaseApi):
    def enviar(self, **cambios):
        return self.cliente.post("/opiniones", json=carga(**cambios))

    def super_(self):
        self.persona("super.opin", "superadmin", None)
        return self.cabeceras("super.opin")

    def test_se_puede_enviar_sin_cuenta(self):
        r = self.enviar()
        self.assertEqual((r.status_code, r.json()), (201, {"ok": True, "nueva": True}))
        fila = self.repo.listar_opiniones()[0]
        self.assertEqual((fila["perfil"], fila["facil"], fila["util"], fila["gusto"]), ("docente", 4, 5, "Me gustó el calendario."))
        self.assertTrue(str(fila["recibido_en"]).startswith(time.strftime("%Y")))          # la hora la pone el servidor

    def test_repetir_el_envio_no_duplica(self):
        self.enviar()
        r = self.enviar()
        self.assertEqual((r.status_code, r.json()["nueva"]), (201, False))
        self.assertEqual(self.repo.contar_opiniones(), 1)

    def test_lo_invalido_se_rechaza(self):
        self.assertEqual(self.enviar(codigo="x").status_code, 422)
        self.assertEqual(self.enviar(facil=9).status_code, 422)
        self.assertEqual(self.enviar(facil=None, util=None, gusto="", cambiar="").status_code, 422)
        self.assertEqual(self.enviar(gusto="x" * 1300).status_code, 422)                    # pasa del máximo del formato
        self.assertEqual(self.cliente.post("/opiniones", json={**carga(), "admin": True}).status_code, 422)   # campo desconocido
        self.assertEqual(self.repo.contar_opiniones(), 0)

    def test_los_textos_largos_se_cortan_y_se_limpian(self):
        self.enviar(gusto="y" * 1100, cambiar="a\x00b", quien="  Ana   Pérez  ")
        fila = self.repo.listar_opiniones()[0]
        self.assertEqual((len(fila["gusto"]), fila["gusto"][-1]), (1000, "…"))
        self.assertEqual((fila["cambiar"], fila["quien"]), ("ab", "Ana Pérez"))

    def test_limite_por_persona(self):
        for n in range(8):
            self.assertEqual(self.enviar(codigo=f"aaaaaaa{n}1234567").status_code, 201)
        r = self.enviar(codigo="bbbbbbbb12345678")
        self.assertEqual(r.status_code, 429)
        self.assertIn("Retry-After", r.headers)
        self.assertEqual(self.repo.contar_opiniones(), 8)

    def test_el_buzon_tiene_tope(self):
        self.repo.MAX_OPINIONES = 2
        self.enviar(codigo="aaaaaaaa00000001")
        self.enviar(codigo="aaaaaaaa00000002")
        self.assertEqual(self.enviar(codigo="aaaaaaaa00000003").status_code, 503)
        self.assertEqual(self.repo.contar_opiniones(), 2)

    def test_solo_el_superadministrador_las_lee(self):
        self.enviar()
        self.assertEqual(self.cliente.get("/admin/opiniones").status_code, 401)
        self.persona("admin.opin", "admin", 1)
        for perfil in ("carolina.fuentes", "andres.morales", "sofia.morales", "admin.opin"):
            self.assertEqual(self.cliente.get("/admin/opiniones", headers=self.cabeceras(perfil)).status_code, 403, perfil)
        r = self.cliente.get("/admin/opiniones", headers=self.super_())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["resumen"]["total"], r.json()["items"][0]["gusto"]), (1, "Me gustó el calendario."))

    def test_orden_y_resumen_para_el_panel(self):
        self.enviar(codigo="aaaaaaaa00000001", perfil="docente", facil=4, util=5)
        self.enviar(codigo="aaaaaaaa00000002", perfil="apoderado", facil=2, util=None)
        datos = self.cliente.get("/admin/opiniones", headers=self.super_()).json()
        self.assertEqual(datos["resumen"], {"total": 2, "promedio_facil": 3.0, "promedio_util": 5.0,
                                            "por_perfil": {"docente": 1, "apoderado": 1}})
        self.assertEqual([i["codigo"] for i in datos["items"]], ["aaaaaaaa00000002", "aaaaaaaa00000001"])    # la más nueva primero

    def test_borrar_una_opinion(self):
        self.enviar()
        cabecera = self.super_()
        opinion_id = self.repo.listar_opiniones()[0]["id"]
        self.assertEqual(self.cliente.delete(f"/admin/opiniones/{opinion_id}", headers=self.cabeceras("carolina.fuentes")).status_code, 403)
        self.assertEqual(self.cliente.delete(f"/admin/opiniones/{opinion_id}", headers=cabecera).status_code, 200)
        self.assertEqual(self.cliente.delete(f"/admin/opiniones/{opinion_id}", headers=cabecera).status_code, 404)
        self.assertEqual(self.repo.contar_opiniones(), 0)


# ======================================================================================================
class PruebasConfiguracion(unittest.TestCase):
    def config(self, app_url="", motor="demo", url=""):
        c = Configuracion()
        c.app.opiniones_url, c.servidor.motor, c.servidor.url = app_url, motor, url
        return c

    @unittest.skipUnless(HAY_API, "FastAPI no está instalado")
    def test_a_donde_se_envia(self):
        self.assertEqual(url_de_opiniones(self.config("https://api.colegio.cl/")), "https://api.colegio.cl")
        self.assertEqual(url_de_opiniones(self.config(motor="http", url="https://api.colegio.cl")), "https://api.colegio.cl")
        self.assertEqual(url_de_opiniones(self.config("https://a.cl", motor="http", url="https://b.cl")), "https://a.cl")
        self.assertEqual(url_de_opiniones(self.config()), "")                                # demostración sin servidor
        self.assertEqual(url_de_opiniones(self.config("http://api.colegio.cl")), "")        # http hacia internet no se acepta
        self.assertEqual(url_de_opiniones(self.config("http://127.0.0.1:8000")), "http://127.0.0.1:8000")   # desarrollo
        self.assertEqual(url_de_opiniones(self.config("esto no es una dirección")), "")


# ======================================================================================================
def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(HAY_API, "FastAPI no está instalado")
class PruebasClienteReal(unittest.TestCase):
    """El cliente de la app hablando de verdad (HTTP por la red local) con el servidor. Cada prueba levanta su propio
    servidor en un puerto nuevo; «el servidor está caído» es simplemente un puerto donde todavía no hay nadie."""

    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.tmp = Path(tempfile.mkdtemp())
        self.app = crear_app(Ajustes(carpeta_datos=self.carpeta).validado())
        self.puerto = _puerto_libre()
        self.url = f"http://127.0.0.1:{self.puerto}"
        self.servidor = None
        self.servicio = ServicioOpiniones(self.tmp, self.url)

    def tearDown(self):
        self.parar()
        self.app.state.gestor.servidor.bd.cerrar()
        shutil.rmtree(self.carpeta, ignore_errors=True)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def arrancar(self):
        self.servidor = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=self.puerto, log_level="error"))
        self.hilo = threading.Thread(target=self.servidor.run, daemon=True)
        self.hilo.start()
        for _ in range(200):
            if self.servidor.started:
                return
            time.sleep(0.05)
        raise RuntimeError("el servidor de prueba no arrancó")

    def parar(self):
        if self.servidor is not None:
            self.servidor.should_exit = True
            self.hilo.join(5)
            self.servidor = None

    def respuestas(self, **cambios):
        base = {"perfil": "docente", "version_app": "0.1.0", "plataforma": "android", "facil": 5, "util": 4,
                "gusto": "Todo", "cambiar": "", "quien": ""}
        base.update(cambios)
        return base

    def en_servidor(self) -> int:
        return self.app.state.gestor.servidor.contar_opiniones()

    def test_sin_conexion_queda_guardada_y_se_envia_sola_despues(self):
        r = self.servicio.enviar(self.respuestas(gusto="Sin internet"))
        self.assertEqual(r.estado, "guardada")
        self.assertEqual(len(self.servicio.cola), 1)
        self.assertEqual(self.servicio.reintentar_pendientes(), 0)            # sigue sin conexión: no pierde nada
        self.assertEqual(len(self.servicio.cola), 1)
        self.arrancar()
        self.assertEqual(self.servicio.reintentar_pendientes(), 1)
        self.assertEqual((len(self.servicio.cola), self.en_servidor()), (0, 1))
        self.assertEqual(self.servicio.reintentar_pendientes(), 0)

    def test_enviar_con_conexion(self):
        self.arrancar()
        r = self.servicio.enviar(self.respuestas())
        self.assertEqual((r.estado, len(self.servicio.cola), self.en_servidor()), ("enviada", 0, 1))

    def test_el_mismo_codigo_enviado_dos_veces_no_duplica(self):
        self.arrancar()
        self.servicio.enviar(self.respuestas(codigo="aaaaaaaa11111111"))
        self.servicio.enviar(self.respuestas(codigo="aaaaaaaa11111111"))
        self.assertEqual(self.en_servidor(), 1)

    def test_lo_que_el_servidor_rechaza_no_se_guarda_para_reintentar(self):
        carga_mala = opinion.validar({**self.respuestas(), "codigo": "bbbbbbbb22222222"})
        self.servicio.cola.agregar(carga_mala)
        self.servicio._enviar = mock.Mock(side_effect=ErrorEnvio("el servidor no la quiere", permanente=True))
        self.assertEqual(self.servicio.reintentar_pendientes(), 0)
        self.assertEqual(len(self.servicio.cola), 0)                          # no sirve guardarla: se descarta

    def test_responder_vacio_o_mal_no_llega_al_servidor(self):
        self.arrancar()
        r = self.servicio.enviar(self.respuestas(facil=None, util=None, gusto=""))
        self.assertEqual((r.estado, self.en_servidor(), len(self.servicio.cola)), ("invalida", 0, 0))

    def test_sin_servidor_configurado(self):
        r = ServicioOpiniones(self.tmp, "").enviar(self.respuestas())
        self.assertEqual(r.estado, "sin_servidor")
        self.assertFalse(ServicioOpiniones(self.tmp, "").disponible)

    def test_la_cola_tiene_tope_y_aguanta_un_archivo_roto(self):
        for n in range(30):
            self.servicio.cola.agregar({"codigo": f"{n:08x}"})
        self.assertEqual(len(self.servicio.cola), 20)
        self.servicio.cola.ruta.write_text("{ esto no es json", encoding="utf-8")
        self.assertEqual(len(self.servicio.cola), 0)
        self.servicio.cola.agregar({"codigo": "00000001"})
        self.assertEqual(len(self.servicio.cola), 1)


# ======================================================================================================
@unittest.skipUnless(HAY_API, "FastAPI no está instalado")
class PruebasConexionCifrada(unittest.TestCase):
    """Base de datos administrada en la nube: la conexión va cifrada y se verifica el certificado."""

    def conectar(self, **extra):
        usados = {}

        class Conexion:
            pass

        def conectar(**parametros):
            usados.update(parametros)
            return Conexion()

        falso = types.SimpleNamespace(connect=conectar, MySQLError=type("MySQLError", (Exception,), {}),
                                      cursors=types.SimpleNamespace(DictCursor=object))
        from models.datos.conexiones import ConexionMySQL
        with mock.patch.dict(sys.modules, {"pymysql": falso}):
            ConexionMySQL("db.ejemplo.rds.amazonaws.com", 3306, "tutor_api", "clave", "tutor_educa", **extra)
        return usados

    def test_con_certificado_se_cifra_y_se_verifica(self):
        p = self.conectar(ssl_ca="/certificados/global-bundle.pem")
        self.assertEqual((p["ssl_ca"], p["ssl_verify_cert"], p["ssl_verify_identity"]),
                         ("/certificados/global-bundle.pem", True, True))

    def test_sin_certificado_todo_sigue_igual(self):
        p = self.conectar()
        self.assertNotIn("ssl_ca", p)
        self.assertNotIn("ssl_verify_cert", p)

    def entorno(self, **extra):
        env = {"TUTOR_ENTORNO": "produccion", "TUTOR_JWT_SECRETO": "s" * 40, "TUTOR_DB_CLAVE": "clave-larga-123",
               "TUTOR_DB_HOST": "db.ejemplo.rds.amazonaws.com", "TUTOR_DB_USUARIO": "tutor_api"}
        env.update(extra)
        return Ajustes.desde_entorno(env)

    def test_los_ajustes_leen_el_certificado(self):
        with tempfile.NamedTemporaryFile(suffix=".pem") as archivo:
            ajustes = self.entorno(TUTOR_DB_SSL_CA=archivo.name)
            self.assertEqual(ajustes.bd.ssl_ca, archivo.name)
        self.assertEqual(ajustes.bd.host, "db.ejemplo.rds.amazonaws.com")

    def test_un_certificado_que_no_existe_es_un_error_claro(self):
        with self.assertRaises(AjustesInvalidos) as cm:
            self.entorno(TUTOR_DB_SSL_CA="/no/existe.pem")
        self.assertIn("TUTOR_DB_SSL_CA", str(cm.exception))

    def test_no_se_acepta_el_usuario_administrador_de_la_base(self):
        for usuario in ("root", "dbmasteruser"):
            with self.assertRaises(AjustesInvalidos, msg=usuario):
                self.entorno(TUTOR_DB_USUARIO=usuario)


if __name__ == "__main__":
    unittest.main()
