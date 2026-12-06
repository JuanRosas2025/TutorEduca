"""
Envío de la mini encuesta desde la app (Python puro con ``urllib``, igual que el resto de la app).

No necesita cuenta: sirve también a quien solo está probando la versión de demostración. Si no hay internet, la opinión
queda guardada en un archivo del teléfono y se envía sola la próxima vez (sin duplicarse: cada opinión lleva un código
y el servidor ignora los repetidos).
"""

from __future__ import annotations

import json
import socket
import ssl
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from models.datos.servidor_http import validar_url
from services import opinion
from services.ia.proveedores import contextos_ssl

MAX_PENDIENTES = 20
ARCHIVO_PENDIENTES = "opiniones_pendientes.json"


class ErrorEnvio(Exception):
    """No se pudo enviar. ``permanente``: el servidor la rechazó (no sirve reintentar). Si no, es falta de conexión."""

    def __init__(self, mensaje: str, permanente: bool = False):
        super().__init__(mensaje)
        self.permanente = permanente


def url_de_opiniones(configuracion) -> str:
    """A dónde se envían las opiniones: ``app.opiniones_url`` o, si no hay, la del servidor del colegio (motor http)."""
    url = (getattr(configuracion.app, "opiniones_url", "") or "").strip()
    if not url and configuracion.servidor.motor == "http":
        url = (configuracion.servidor.url or "").strip()
    if not url:
        return ""
    try:
        return validar_url(url)
    except ValueError:
        return ""


def nuevo_codigo() -> str:
    return uuid.uuid4().hex


def _detalle(error: urllib.error.HTTPError) -> str:
    try:
        detalle = json.loads(error.read().decode("utf-8")).get("detail")
    except (ValueError, OSError):
        detalle = None
    return detalle if isinstance(detalle, str) else ""


def enviar_al_servidor(url_base: str, carga: dict, tiempo: int = 8) -> None:
    """Un POST a ``/opiniones``. Lanza ``ErrorEnvio`` si no se pudo."""
    solicitud = urllib.request.Request(url_base + "/opiniones", data=json.dumps(carga).encode("utf-8"), method="POST",
                                       headers={"content-type": "application/json", "accept": "application/json"})
    contextos = contextos_ssl() if url_base.startswith("https") else [None]
    for numero, contexto in enumerate(contextos, start=1):
        try:
            with urllib.request.urlopen(solicitud, timeout=tiempo, context=contexto):
                return
        except urllib.error.HTTPError as error:
            detalle = _detalle(error)
            if error.code == 429:
                raise ErrorEnvio(detalle or "Enviaste varias opiniones seguidas. Intenta de nuevo más tarde.") from error
            if error.code in (400, 413, 422):
                raise ErrorEnvio(detalle or "El servidor no aceptó la opinión.", permanente=True) from error
            raise ErrorEnvio(detalle or "El servidor no está disponible ahora.") from error
        except urllib.error.URLError as error:
            if isinstance(getattr(error, "reason", None), ssl.SSLError) and numero < len(contextos):
                continue                    # se prueba con los certificados de «certifi» (pasa en Android)
            raise ErrorEnvio("Sin conexión con el servidor.") from error
        except (socket.timeout, TimeoutError, OSError, ValueError) as error:
            raise ErrorEnvio("Sin conexión con el servidor.") from error
    raise ErrorEnvio("Sin conexión con el servidor.")


@dataclass
class ResultadoEnvio:
    estado: str        # "enviada" | "guardada" (sin conexión: se enviará sola) | "invalida" | "sin_servidor"
    mensaje: str = ""


class ColaOpiniones:
    """Las opiniones que no se pudieron enviar, guardadas en un archivo JSON del teléfono."""

    def __init__(self, carpeta: Path):
        self.ruta = Path(carpeta) / ARCHIVO_PENDIENTES

    def todas(self) -> list[dict]:
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [d for d in datos if isinstance(d, dict)] if isinstance(datos, list) else []

    def _guardar(self, lista: list[dict]) -> None:
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self.ruta.write_text(json.dumps(lista, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def agregar(self, carga: dict) -> None:
        lista = [d for d in self.todas() if d.get("codigo") != carga["codigo"]] + [carga]
        self._guardar(lista[-MAX_PENDIENTES:])

    def quitar(self, codigo: str) -> None:
        self._guardar([d for d in self.todas() if d.get("codigo") != codigo])

    def __len__(self) -> int:
        return len(self.todas())


class ServicioOpiniones:
    def __init__(self, carpeta: Path, url: str, enviar=enviar_al_servidor):
        self.url = url
        self.cola = ColaOpiniones(carpeta)
        self._enviar = enviar          # se puede cambiar en las pruebas

    @property
    def disponible(self) -> bool:
        return bool(self.url)

    def enviar(self, respuestas: dict) -> ResultadoEnvio:
        """``respuestas`` trae las claves de ``services/opinion.py`` (más perfil, versión y plataforma)."""
        try:
            carga = opinion.validar({**respuestas, "codigo": respuestas.get("codigo") or nuevo_codigo()})
        except opinion.ErrorOpinion as error:
            return ResultadoEnvio("invalida", str(error))
        if not self.disponible:
            return ResultadoEnvio("sin_servidor", "Todavía no hay un servidor para recibir opiniones en esta versión.")
        try:
            self._enviar(self.url, carga)
        except ErrorEnvio as error:
            if error.permanente:
                return ResultadoEnvio("invalida", str(error))
            self.cola.agregar(carga)
            return ResultadoEnvio("guardada", "No hay conexión ahora: tu opinión quedó guardada y se enviará sola.")
        return ResultadoEnvio("enviada", "¡Gracias! Tu opinión llegó al equipo.")

    def reintentar_pendientes(self) -> int:
        """Envía las guardadas. Devuelve cuántas se enviaron. Se detiene en el primer fallo de conexión."""
        enviadas = 0
        for carga in self.cola.todas():
            try:
                self._enviar(self.url, carga)
            except ErrorEnvio as error:
                if error.permanente:
                    self.cola.quitar(carga.get("codigo", ""))      # el servidor no la quiere: no sirve guardarla
                    continue
                break
            self.cola.quitar(carga["codigo"])
            enviadas += 1
        return enviadas
