"""
Alertas del tutor de IA por una posible vulneración de derechos, y sus contactos por colegio.

Propuesta de diseño (validar con un encargado de convivencia y con el DAEM o un abogado): la alerta no es una
acusación, solo pide que un adulto designado la revise. La decisión de denunciar es del colegio, no de la app.

- Cada colegio designa 2 contactos (principal y respaldo) ANTES de activar el chat de IA en producción.
- Solo esos dos adultos pueden leer el extracto; cada vez que alguien abre una alerta queda registro.
- Se guarda solo un extracto corto (nunca la conversación completa).
- Si nadie confirma con «Recibido» en pocas horas, la alerta se marca como escalada y se avisa al contacto de respaldo.
"""

from __future__ import annotations

from backend.permisos import ErrorDatos, ErrorPermiso
from models.modelos import FORMATO_FECHA, Rol, Usuario
from services import calendario

ROLES_CONTACTO = (Rol.ADMIN,)       # leen las alertas desde el panel web, que es solo para administradores


class Alertas:
    def __init__(self, repo, servicio_ia):
        self.repo, self.ia = repo, servicio_ia

    def _ahora(self) -> str:
        return calendario.ahora_chile(self.repo.ahora_utc()).strftime(FORMATO_FECHA)

    def _colegio(self, actor: Usuario, colegio_id: int | None) -> int:
        if actor.rol == Rol.SUPERADMIN:
            if colegio_id is None:
                raise ErrorDatos("Indica el colegio (colegio_id).")
            return int(colegio_id)
        if actor.colegio_id is None:
            raise ErrorPermiso("Tu cuenta no está asignada a un colegio.")
        if colegio_id is not None and int(colegio_id) != int(actor.colegio_id):
            raise ErrorPermiso("Solo puedes ver tu colegio.")
        return int(actor.colegio_id)

    # --- Contactos ---------------------------------------------------------------------------------
    def ver_contactos(self, actor: Usuario, colegio_id: int | None = None) -> dict:
        colegio = self._colegio(actor, colegio_id)
        contactos = self.repo.contactos_alerta(colegio)
        por_orden = {int(c["orden"]): {"usuario_id": int(c["usuario_id"]), "nombre": c["nombre"], "correo": c["correo"]}
                     for c in contactos}
        return {"colegio_id": colegio, "principal": por_orden.get(1), "respaldo": por_orden.get(2),
                "completo": len(por_orden) == 2}

    def fijar_contactos(self, actor: Usuario, colegio_id: int | None, principal_id: int, respaldo_id: int) -> dict:
        if actor.rol not in Rol.ADMINISTRATIVOS:
            raise ErrorPermiso("Solo un administrador puede designar a los contactos.")
        colegio = self._colegio(actor, colegio_id)
        if int(principal_id) == int(respaldo_id):
            raise ErrorDatos("El contacto principal y el de respaldo deben ser dos personas distintas.")
        for usuario_id in (principal_id, respaldo_id):
            fila = self.repo.usuario_por_id(int(usuario_id))
            if fila is None or fila.get("colegio_id") is None or int(fila["colegio_id"]) != colegio \
                    or fila["rol"] not in ROLES_CONTACTO or not int(fila.get("activo", 1)):
                raise ErrorDatos("Los contactos deben ser administradores activos de este colegio (por ejemplo, la dirección y el encargado de convivencia).")
        self.repo.fijar_contactos_alerta(colegio, int(principal_id), int(respaldo_id))
        return self.ver_contactos(actor, colegio)

    # --- Alertas -----------------------------------------------------------------------------------
    def _puede_leer(self, actor: Usuario, colegio: int) -> bool:
        contactos = self.repo.contactos_alerta(colegio)
        if contactos:
            return actor.id in {int(c["usuario_id"]) for c in contactos}
        # Si el colegio aún no designó contactos, su administrador no puede quedar sin ver lo que llegó.
        return actor.rol == Rol.ADMIN and actor.colegio_id is not None and int(actor.colegio_id) == colegio

    def _exigir_lectura(self, actor: Usuario, colegio: int) -> None:
        if not self._puede_leer(actor, colegio):
            raise ErrorPermiso("Solo los dos adultos designados por el colegio pueden ver las alertas.")

    def listar(self, actor: Usuario, colegio_id: int | None = None) -> dict:
        colegio = self._colegio(actor, colegio_id)
        self._exigir_lectura(actor, colegio)
        self.ia.escalar_alertas(self.repo, colegio)
        items = [{"id": int(f["id"]), "nivel": f["nivel"], "origen": f["origen"], "creada_en": str(f["creada_en"]),
                  "recibida": f["recibida_en"] is not None, "recibida_en": f["recibida_en"] and str(f["recibida_en"]),
                  "escalada": f["escalada_en"] is not None and f["recibida_en"] is None} for f in self.repo.listar_alertas_ia(colegio)]
        return {"colegio_id": colegio, "pendientes": sum(1 for i in items if not i["recibida"]), "items": items}

    def abrir(self, actor: Usuario, alerta_id: int) -> dict:
        fila = self.repo.alerta_ia(alerta_id)
        if fila is None:
            raise ErrorDatos("Esa alerta no existe.")
        colegio = int(fila["colegio_id"])
        self._exigir_lectura(actor, colegio)
        self.repo.registrar_acceso_alerta(alerta_id, actor.id, "abrio", self._ahora())
        return {"id": int(fila["id"]), "nivel": fila["nivel"], "origen": fila["origen"], "creada_en": str(fila["creada_en"]),
                "extracto": fila["extracto"] or "", "estudiante_id": int(fila["usuario_id"]),
                "recibida_en": fila["recibida_en"] and str(fila["recibida_en"]),
                "accesos": [{"nombre": a["nombre"], "accion": a["accion"], "en": str(a["en"])}
                            for a in self.repo.accesos_alerta_ia(alerta_id)]}

    def confirmar(self, actor: Usuario, alerta_id: int) -> dict:
        fila = self.repo.alerta_ia(alerta_id)
        if fila is None:
            raise ErrorDatos("Esa alerta no existe.")
        self._exigir_lectura(actor, int(fila["colegio_id"]))
        if fila["recibida_en"] is None:
            ahora = self._ahora()
            self.repo.confirmar_alerta_ia(alerta_id, actor.id, ahora)
            self.repo.registrar_acceso_alerta(alerta_id, actor.id, "recibido", ahora)
        return {"ok": True}


def registrar_consentimiento(repo, actor: Usuario, estudiante_id: int, uso: bool, ia: bool) -> dict:
    """El administrador del colegio registra lo que el apoderado firmó (en papel durante el piloto).
    Sin la casilla «uso» no se puede marcar «ia»: el chat es una parte de la app."""
    from services.tutor_seguridad import VERSION_DOCUMENTOS
    if actor.rol not in Rol.ADMINISTRATIVOS:
        raise ErrorPermiso("Solo un administrador puede registrar consentimientos.")
    fila = repo.usuario_por_id(int(estudiante_id))
    if fila is None or fila["rol"] != Rol.ESTUDIANTE:
        raise ErrorDatos("Esa cuenta no es de un estudiante.")
    if actor.rol != Rol.SUPERADMIN and (fila.get("colegio_id") is None or int(fila["colegio_id"]) != int(actor.colegio_id)):
        raise ErrorPermiso("Solo puedes registrar consentimientos de tu colegio.")
    if ia and not uso:
        raise ErrorDatos("Para autorizar el chat de IA, el apoderado debe autorizar también el uso de la app.")
    ahora = calendario.ahora_chile(repo.ahora_utc()).strftime(FORMATO_FECHA)
    repo.fijar_consentimiento(int(estudiante_id), uso, ia, VERSION_DOCUMENTOS, actor.id, ahora)
    return {"estudiante_id": int(estudiante_id), "uso": bool(uso), "ia": bool(ia), "version": VERSION_DOCUMENTOS,
            "registrado_en": ahora}
