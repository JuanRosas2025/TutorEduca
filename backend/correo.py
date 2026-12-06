"""
Aviso por correo de las alertas del tutor (opcional).

Si no hay un servidor de correo configurado (TUTOR_SMTP_*), no hace nada y la alerta queda solo en el panel. Un fallo
al enviar nunca rompe el chat del estudiante: solo se registra. El correo lleva lo mínimo (sin el extracto): quien lo
recibe entra al panel, donde queda registro de quién abrió la alerta.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from backend.ajustes import Ajustes

registro = logging.getLogger("tutor.auditoria")


class EnviadorCorreo:
    def __init__(self, ajustes: Ajustes, fabrica_smtp=smtplib.SMTP):
        self.ajustes = ajustes
        self._fabrica = fabrica_smtp

    @property
    def activo(self) -> bool:
        return bool(self.ajustes.smtp_servidor and self.ajustes.smtp_remitente)

    def avisar_alerta(self, destinatarios: list[str], colegio: str, nivel: str, escalada: bool = False) -> bool:
        if not self.activo or not destinatarios:
            return False
        mensaje = EmailMessage()
        mensaje["From"] = self.ajustes.smtp_remitente
        mensaje["To"] = ", ".join(destinatarios)
        mensaje["Subject"] = ("[Tutor Educa] Alerta SIN CONFIRMAR" if escalada else "[Tutor Educa] Alerta para revisar")
        mensaje.set_content(
            f"Hay una alerta {'grave ' if nivel == 'grave' else ''}del tutor de IA en {colegio} que necesita la revisión "
            "de un adulto.\n\nEntra al panel de Tutor Educa, sección Alertas, y confirma con «Recibido». "
            "Esta alerta no es una acusación: una persona capacitada debe leer el extracto y decidir.\n"
            "Si hay un niño o niña en peligro, el colegio puede denunciar (Carabineros, PDI o Fiscalía) y el "
            "Fono Niños de Carabineros es el 147.")
        try:
            with self._fabrica(self.ajustes.smtp_servidor, self.ajustes.smtp_puerto, timeout=10) as smtp:
                smtp.starttls()
                if self.ajustes.smtp_usuario:
                    smtp.login(self.ajustes.smtp_usuario, self.ajustes.smtp_clave)
                smtp.send_message(mensaje)
            return True
        except Exception as error:          # noqa: BLE001  (un correo caído no puede tumbar el chat)
            registro.error("alerta: no se pudo enviar el correo (%s)", type(error).__name__)
            return False
