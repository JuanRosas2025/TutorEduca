"""
Carga un COLEGIO DE DEMOSTRACIÓN en el servidor real, para que docentes lo prueben con datos inventados.

- Crea «Escuela Demo Tutor Educa»: un curso (7° Básico B) con 8 estudiantes ficticios, sus notas, asistencia, refuerzos,
  pruebas de práctica, avisos y eventos; una profesora jefe, un docente de asignatura (Lenguaje) y 3 apoderados.
- Es un colegio APARTE: nadie de este colegio ve datos de otro colegio, ni al revés.
- Todas las cuentas usan UNA contraseña nueva y al azar (se muestra al final). No es la de la demo del repositorio.
- Los correos terminan en @demo.tutoreduca.cl: no existen, a esas direcciones nunca se envía nada.

En el servidor (desde la carpeta de siempre), sin reconstruir nada:

    tutor exec -T api python - < backend/cargar_demo.py                       (contraseña al azar)
    tutor exec -T api python - --clave CLAVE-FACIL < backend/cargar_demo.py   (la contraseña que elijas)

Cambiar la contraseña de todas las cuentas de la demo ya cargada:

    tutor exec -T api python - --cambiar-clave CLAVE-FACIL < backend/cargar_demo.py

Cuando termine la prueba, se suspende el colegio (nadie de él puede ingresar):

    tutor exec api python -m backend.crear_colegio --listar
    tutor exec api python -m backend.crear_colegio --suspender ID
"""

from __future__ import annotations

import secrets
import string
import sys
from datetime import date

from models.contenido.datos_iniciales import DatosIniciales  # noqa: E402

NOMBRE_COLEGIO = "Escuela Demo Tutor Educa"
DOMINIO = DatosIniciales.DOMINIO_SERVIDOR          # la app muestra estas cuentas en «Ver cuentas de prueba»
# Tablas del colegio, en orden (primero las que otras referencian). La materia común ya está en el servidor.
TABLAS = ("colegios", "usuarios", "cursos", "estudiantes", "calificaciones", "refuerzos", "intentos", "avisos",
          "avisos_leidos", "asistencia_dias", "asistencia", "eventos")
DOCENTE_ASIGNATURA = DatosIniciales.DOCENTE_ASIGNATURA           # hace solo Lenguaje en el curso


def clave_al_azar() -> str:
    """Fácil de dictar o escribir en un teléfono: 4 letras, guion y 4 números (ej.: «Kmtr-4821»)."""
    letras = "".join(secrets.choice("bcdfghjkmnpqrstvwxyz") for _ in range(4))
    return letras.capitalize() + "-" + "".join(secrets.choice(string.digits) for _ in range(4))


def cargar(repo, clave: str, hoy: date | None = None) -> dict:
    from models.datos.esquema import TABLAS_POR_NOMBRE, columnas_existentes
    from models.modelos import ahora_iso
    from services import calendario
    from services.seguridad import GestorClaves
    from services.tutor_seguridad import VERSION_DOCUMENTOS

    bd = repo.bd
    if bd.consultar_uno("SELECT id FROM colegios WHERE nombre = ?", (NOMBRE_COLEGIO,)):
        raise RuntimeError(f"Ya existe «{NOMBRE_COLEGIO}». Si quieres otra, suspende o renombra la anterior.")
    datos = DatosIniciales(hoy).todo()
    hash_clave = GestorClaves.generar_hash(clave)
    nuevos: dict[str, dict] = {t: {} for t in TABLAS}           # id de la demo → id nuevo en el servidor
    cuentas = []

    def referida(columna) -> str | None:
        ref = getattr(columna, "referencia", None)
        return ref.split("(")[0] if ref else None

    with bd.transaccion():
        for tabla in TABLAS:
            definicion = TABLAS_POR_NOMBRE[tabla]
            existentes = columnas_existentes(bd, tabla)
            for fila in datos.get(tabla, []):
                original = dict(fila)
                fila = dict(fila)
                viejo_id = fila.get("id")
                for columna in definicion.columnas:
                    destino = referida(columna)
                    valor = fila.get(columna.nombre)
                    if destino in nuevos and valor is not None:
                        fila[columna.nombre] = nuevos[destino][valor]
                if tabla == "colegios":
                    fila.update(nombre=NOMBRE_COLEGIO, creado_en=ahora_iso())
                elif tabla == "usuarios":
                    fila["correo"] = fila["correo"].split("@")[0] + "@" + DOMINIO
                    fila["clave_hash"] = hash_clave
                    fila["colegio_id"] = nuevos["colegios"][1]
                    cuentas.append((fila["rol"], fila["nombre"], fila["correo"]))
                elif tabla == "cursos":
                    fila["colegio_id"] = nuevos["colegios"][1]
                elif tabla == "eventos":
                    fila["colegio_id"] = nuevos["colegios"][1]
                if fila.get("codigo"):
                    if tabla == "eventos" and fila.get("tipo") == "feriado":
                        fila["codigo"] = calendario.codigo_feriado(nuevos["colegios"][1], fila["fecha_inicio"])
                    else:
                        fila["codigo"] = f"demo{nuevos['colegios'][1]}-{fila['codigo']}"
                autoincremental = any(c.nombre == "id" and c.tipo == "pk" for c in definicion.columnas)
                if autoincremental:
                    fila.pop("id", None)
                fila = {k: v for k, v in fila.items() if k in existentes}
                nuevo_id = bd.insertar(tabla, fila)
                if autoincremental:
                    nuevos[tabla][viejo_id] = int(nuevo_id)
                elif tabla == "estudiantes":            # su clave es usuario_id: id de la demo → id nuevo
                    nuevos[tabla][original["usuario_id"]] = fila["usuario_id"]

        colegio = nuevos["colegios"][1]
        curso = nuevos["cursos"][1]
        jefa = nuevos["usuarios"][DatosIniciales.DOCENTE[0]]
        # Docente de asignatura (0.11): solo Lenguaje en este curso.
        usuario, nombre, asignatura = DOCENTE_ASIGNATURA
        correo = f"{usuario}@{DOMINIO}"
        pedro = int(bd.insertar("usuarios", {"correo": correo, "nombre": nombre, "rol": "docente",
                                             "clave_hash": hash_clave, "activo": 1, "creado_en": ahora_iso(),
                                             "colegio_id": colegio}))
        bd.insertar("docentes_asignatura", {"curso_id": curso, "docente_id": pedro, "asignatura_id": asignatura})
        cuentas.append(("docente", f"{nombre} (solo Lenguaje)", correo))
        # Estudiantes ficticios: se marca el permiso de uso y del tutor para poder mostrar el chat.
        if "consentimientos" in TABLAS_POR_NOMBRE:
            ahora = ahora_iso()
            for estudiante_id in nuevos["estudiantes"].values():
                bd.insertar("consentimientos", {"estudiante_id": estudiante_id, "uso": 1, "ia": 1,
                                                "version": VERSION_DOCUMENTOS, "registrado_por": jefa,
                                                "registrado_en": ahora})
    return {"colegio_id": colegio, "curso_id": curso, "cuentas": cuentas}


def cambiar_clave(repo, clave: str) -> int:
    """Pone la misma contraseña a todas las cuentas de la demo (solo las de @demo.tutoreduca.cl)."""
    from services.seguridad import GestorClaves
    hash_clave = GestorClaves.generar_hash(clave)
    filas = repo.bd.consultar("SELECT id FROM usuarios WHERE correo LIKE ?", (f"%@{DOMINIO}",))
    with repo.bd.transaccion():
        for fila in filas:
            repo.bd.ejecutar("UPDATE usuarios SET clave_hash = ? WHERE id = ?", (hash_clave, fila["id"]))
    return len(filas)


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Colegio de demostración de Tutor Educa.")
    parser.add_argument("--clave", help="contraseña para todas las cuentas (si no, una al azar)")
    parser.add_argument("--cambiar-clave", metavar="CLAVE", help="cambia la contraseña de la demo ya cargada")
    opciones = parser.parse_args()
    from services.validaciones import validar_clave_nueva
    for elegida in (opciones.clave, opciones.cambiar_clave):
        if elegida is not None:
            try:
                validar_clave_nueva(elegida)
            except ValueError as error:
                print(f"Esa contraseña no sirve: {error}")
                return 1
    from backend.ajustes import Ajustes, AjustesInvalidos
    from models.datos.servidor import GestorServidor
    try:
        ajustes = Ajustes.desde_entorno()
    except AjustesInvalidos as error:
        print(f"Configuración inválida: {error}")
        return 1
    gestor = GestorServidor(ajustes.bd, ajustes.carpeta_datos).inicializar()
    if gestor.servidor is None:
        print(f"No se pudo conectar a la base de datos. {gestor.diagnostico}")
        return 1
    if opciones.cambiar_clave:
        cambiadas = cambiar_clave(gestor.servidor, opciones.cambiar_clave)
        print(f"Listo: {cambiadas} cuentas de la demo ahora usan la contraseña {opciones.cambiar_clave}" if cambiadas
              else "No hay cuentas de la demo: primero cárgala (sin --cambiar-clave).")
        return 0 if cambiadas else 1
    clave = opciones.clave or clave_al_azar()
    try:
        resultado = cargar(gestor.servidor, clave)
    except Exception as error:                     # todo o nada: si algo falla, no queda nada a medias
        print(f"No se cargó nada: {error}")
        return 1
    orden = {"docente": 0, "estudiante": 1, "apoderado": 2}
    print(f"\nListo: «{NOMBRE_COLEGIO}» (colegio {resultado['colegio_id']}).")
    print(f"Contraseña de TODAS las cuentas: {clave}\n")
    for rol, nombre, correo in sorted(resultado["cuentas"], key=lambda c: (orden.get(c[0], 9), c[1])):
        print(f"  {rol:<11} {nombre:<32} {correo}")
    print(f"\nPara cerrarlo después:  tutor exec api python -m backend.crear_colegio --suspender {resultado['colegio_id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
