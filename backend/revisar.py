"""
Revisión previa del servidor: dice, antes de abrirlo a colegios reales, qué está listo y qué falta.

    python -m backend.revisar                 (usa las mismas variables de entorno que el servidor)
    docker compose exec api python -m backend.revisar

Termina con código 1 si hay algún «FALLA» (no abrir a personas todavía). Los «AVISO» no bloquean, pero conviene
resolverlos. Los «MANUAL» son cosas que ningún programa puede comprobar por ti (límites de gasto, respaldos...).
"""

from __future__ import annotations

import sys

from backend import VERSION
from backend.ajustes import Ajustes, AjustesInvalidos
from models.datos.conexiones import ErrorConexion
from models.datos.esquema import TABLAS, columnas_existentes
from models.datos.servidor import GestorServidor

OK, AVISO, FALLA, MANUAL = "OK", "AVISO", "FALLA", "MANUAL"


def revisar(ajustes: Ajustes, repo) -> list[tuple[str, str]]:
    """Devuelve [(nivel, texto)]. ``repo`` es el repositorio del servidor ya abierto."""
    r: list[tuple[str, str]] = []
    r.append((OK if ajustes.es_produccion else AVISO,
              "Modo producción." if ajustes.es_produccion else "Está en modo DESARROLLO: no usar con datos reales."))
    if ajustes.es_produccion and ajustes.bd.motor == "mysql":
        r.append((OK if ajustes.bd.ssl_ca else AVISO,
                  "La conexión a la base está cifrada (TUTOR_DB_SSL_CA)." if ajustes.bd.ssl_ca
                  else "La conexión a la base NO está cifrada (falta TUTOR_DB_SSL_CA, necesaria con la base administrada)."))
    r.append((OK, f"Conectó con la base de datos ({repo.nombre})."))

    # Cada tabla y columna del esquema debe existir: no hay migraciones, la base se crea completa desde el inicio.
    faltantes = []
    for tabla in TABLAS:
        if tabla.solo_local:
            continue
        try:
            existentes = columnas_existentes(repo.bd, tabla.nombre)
        except Exception:                                    # noqa: BLE001  (tabla inexistente)
            existentes = set()
        faltantes += [f"{tabla.nombre}.{c}" for c in tabla.nombres_columnas if c not in existentes]
    if faltantes:
        r.append((FALLA, "Faltan tablas o columnas en la base: " + ", ".join(faltantes[:8])
                  + (" …" if len(faltantes) > 8 else "") + ". Crea la base desde cero con database/tutor_educa_produccion.sql."))
    else:
        r.append((OK, "La base tiene todas las tablas y columnas de la versión " + VERSION + "."))

    super_ = int(repo.bd.valor("SELECT COUNT(*) FROM usuarios WHERE rol = 'superadmin' AND activo = 1", (), 0)) if not faltantes else 0
    r.append((OK if super_ else FALLA, f"Superadministradores activos: {super_}." + ("" if super_ else
              " Crea uno con: python -m backend.crear_usuario superadmin CORREO \"Nombre\" --invitacion")))
    colegios = [c for c in repo.colegios() if int(c.get("activo", 1))] if not faltantes else []
    r.append((OK if colegios else AVISO, f"Colegios activos: {len(colegios)}."))

    if ajustes.ia_api_key:
        r.append((OK, f"IA activada con el modelo {ajustes.ia_modelo}; {ajustes.ia_cuota_diaria} mensajes por persona al día."))
        if "haiku-4" in ajustes.ia_modelo or "sonnet" in ajustes.ia_modelo or "opus" in ajustes.ia_modelo:
            r.append((AVISO, f"El modelo {ajustes.ia_modelo} es mucho más caro que Haiku 5.5: revisa el costo antes del piloto."))
    else:
        r.append((AVISO, "No hay clave de IA (TUTOR_IA_API_KEY): el tutor responderá con el modo de respaldo."))
    if not ajustes.ia_activada:
        r.append((AVISO, "La IA está apagada por TUTOR_IA_ACTIVADA=0."))
    for colegio in colegios:
        n = len(repo.contactos_alerta(int(colegio["id"])))
        if ajustes.ia_api_key and ajustes.exigir_contactos_ia:
            r.append((OK if n == 2 else AVISO, f"{colegio['nombre']}: {n} de 2 contactos de alerta" +
                      ("." if n == 2 else " (sin ellos el chat de IA no funciona para ese colegio; panel > Alertas).")))
    r.append((OK if ajustes.smtp_servidor and ajustes.smtp_remitente else AVISO,
              "Correo de alertas configurado." if ajustes.smtp_servidor and ajustes.smtp_remitente else
              "Sin correo de alertas (TUTOR_SMTP_*): las alertas solo se ven en el panel; alguien debe revisarlo a diario."))
    r.append((OK if ajustes.panel_activo else AVISO, "Panel web activo." if ajustes.panel_activo else "El panel web está apagado."))
    r.append((MANUAL, "Límite de gasto y alertas al 50/80/100 % en la consola de Anthropic y en AWS Budgets."))
    r.append((MANUAL, "Probar una restauración de un respaldo de la base (Lightsail > tu base > Snapshots)."))
    r.append((MANUAL, "Cerrar el puerto 22 (SSH) a tu IP y confirmar que 3306 no está abierto a internet."))
    r.append((MANUAL, "APK con \"diagnostico\": false y la URL del servidor en config.json."))
    return r


def main() -> int:
    try:
        ajustes = Ajustes.desde_entorno()
    except AjustesInvalidos as error:
        print(f"[{FALLA}] Configuración inválida: {error}")
        return 1
    ajustes.carpeta_datos.mkdir(parents=True, exist_ok=True)
    try:
        gestor = GestorServidor(ajustes.bd, ajustes.carpeta_datos).inicializar()
    except ErrorConexion as error:
        print(f"[{FALLA}] No se pudo abrir la base de datos: {error}")
        return 1
    if gestor.servidor is None:
        print(f"[{FALLA}] No se pudo abrir la base de datos: {gestor.diagnostico}")
        return 1
    resultados = revisar(ajustes, gestor.servidor)
    for nivel, texto in resultados:
        print(f"[{nivel:6}] {texto}")
    fallas = sum(1 for n, _ in resultados if n == FALLA)
    avisos = sum(1 for n, _ in resultados if n == AVISO)
    print(f"\nTutor Educa {VERSION}: {fallas} falla(s), {avisos} aviso(s).")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
