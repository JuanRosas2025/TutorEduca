"""
Revisa que los archivos de despliegue (Docker, Caddy, .env de ejemplo) sean coherentes entre sí.

Un error aquí no se ve hasta que alguien instala el servidor: por ejemplo, el .env de ejemplo pedía una variable con un
nombre y el docker-compose esperaba otra, y la instalación fallaba con «Falta MYSQL_PASSWORD».
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:                      # pragma: no cover
    yaml = None

BACKEND = Path(__file__).resolve().parents[1] / "backend"
COMPOSES = ("docker-compose.yml", "docker-compose.lightsail.yml")


def _variables_de_entorno_del_ejemplo() -> set[str]:
    texto = (BACKEND / ".env.ejemplo").read_text(encoding="utf-8")
    return set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", texto, flags=re.MULTILINE))


def _referencias(compose: Path) -> set[str]:
    return set(re.findall(r"\$\{([A-Z][A-Z0-9_]+)", compose.read_text(encoding="utf-8")))


@unittest.skipIf(yaml is None, "PyYAML no está instalado")
class PruebasDespliegue(unittest.TestCase):
    def test_todo_lo_que_pide_el_compose_esta_en_el_env_de_ejemplo(self):
        ejemplo = _variables_de_entorno_del_ejemplo()
        for nombre in COMPOSES:
            faltan = _referencias(BACKEND / nombre) - ejemplo
            self.assertEqual(faltan, set(), f"{nombre} usa variables que .env.ejemplo no explica: {faltan}")

    def test_las_variables_que_la_api_recibe_existen_en_los_ajustes(self):
        """Si el compose le pasa a la API una variable con un nombre que el código no lee, se ignora en silencio."""
        conocidas = set(re.findall(r"TUTOR_[A-Z_]+", (BACKEND / "ajustes.py").read_text(encoding="utf-8")))
        for nombre in COMPOSES:
            api = yaml.safe_load((BACKEND / nombre).read_text(encoding="utf-8"))["services"]["api"]
            entregadas = {k for k in api["environment"] if k.startswith("TUTOR_")}
            self.assertEqual(entregadas - conocidas, set(), f"{nombre}: variables que el servidor no lee")

    def test_solo_caddy_se_ve_desde_internet(self):
        for nombre in COMPOSES:
            servicios = yaml.safe_load((BACKEND / nombre).read_text(encoding="utf-8"))["services"]
            publicados = {k for k, v in servicios.items() if v.get("ports")}
            self.assertEqual(publicados, {"caddy"}, nombre)
            self.assertEqual(servicios["caddy"]["ports"], ["80:80", "443:443"])
            self.assertEqual(servicios["api"]["networks"], ["interna"], f"{nombre}: la API no debe estar en la red pública")

    def test_la_version_con_base_administrada_no_trae_base_propia_y_cifra_la_conexion(self):
        compose = yaml.safe_load((BACKEND / "docker-compose.lightsail.yml").read_text(encoding="utf-8"))
        self.assertEqual(set(compose["services"]), {"caddy", "api"})
        api = compose["services"]["api"]
        self.assertEqual(api["environment"]["TUTOR_DB_SSL_CA"], "/certificados/global-bundle.pem")
        self.assertTrue(any(v.startswith("./certificados:/certificados") for v in api["volumes"]))
        self.assertEqual(api["environment"]["TUTOR_ENTORNO"], "produccion")
        texto = (BACKEND / "docker-compose.lightsail.yml").read_text(encoding="utf-8")
        for obligatoria in ("TUTOR_JWT_SECRETO", "TUTOR_DB_HOST", "TUTOR_DB_CLAVE", "TUTOR_DOMINIO"):
            self.assertIn("${" + obligatoria + ":?", texto, f"{obligatoria} debe ser obligatoria (con mensaje de error claro)")

    def test_la_guia_nombra_los_archivos_y_comandos_que_existen(self):
        guia = (BACKEND / "LIGHTSAIL.md").read_text(encoding="utf-8")
        for archivo in ("docker-compose.lightsail.yml", ".env.ejemplo", "Caddyfile"):
            self.assertTrue((BACKEND / archivo).exists(), archivo)
        self.assertIn("backend/docker-compose.lightsail.yml", guia)
        for modulo in ("backend.crear_colegio", "backend.crear_usuario"):
            self.assertIn(modulo, guia)
            self.assertTrue((BACKEND / (modulo.split(".")[1] + ".py")).exists(), modulo)
        self.assertTrue((BACKEND.parent / "database" / "tutor_educa_produccion.sql").exists())
        self.assertIn("tutor_api", guia)
        # Con «mysql -p < archivo.sql» la contraseña se lee del propio archivo y falla con «Access denied»: no debe volver.
        self.assertNotIn("< /d/tutor_educa_produccion.sql", guia)
        self.assertIn("source /d/tutor_educa_produccion.sql", guia)

    def test_el_caddyfile_usa_el_dominio_del_compose(self):
        self.assertIn("{$TUTOR_DOMINIO}", (BACKEND / "Caddyfile").read_text(encoding="utf-8"))

    def test_los_certificados_no_se_suben_a_git(self):
        gitignore = (BACKEND.parent / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("backend/certificados/*.pem", gitignore)
        self.assertIn(".env", gitignore)


if __name__ == "__main__":
    unittest.main()
