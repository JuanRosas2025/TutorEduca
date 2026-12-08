"""Inicio y cierre de sesión."""

from __future__ import annotations

from kivy.uix.screenmanager import FadeTransition

from views.dialogos import Dialogo
from views.estilo import Paleta


class SesionApp:
    """Parte de TutorEducaApp que maneja la sesión del usuario."""

    def iniciar_sesion(self, resultado) -> None:
        self.usuario = resultado.usuario
        self.datos.iniciar_sesion(self.usuario)
        self.tutor_ia.olvidar_conversaciones()
        self._historial.clear()
        pantalla = self.gestor.get_screen(self.usuario.PANTALLA_INICIO)
        pantalla.reiniciar()
        self.gestor.transition = FadeTransition(duration=0.25)
        self.gestor.current = self.usuario.PANTALLA_INICIO
        self.pendientes = self.local.cantidad_pendientes()
        self.notificador.mostrar(resultado.mensaje, "exito" if resultado.en_linea else "aviso",
                                    duracion=2.5 if resultado.en_linea else 5)

    def cerrar_sesion(self) -> None:
        if self.pendientes:
            texto = (f"Hay {self.pendientes} cambio(s) sin enviar. Quedan guardados en este dispositivo y se "
                        "enviarán la próxima vez que haya conexión.")
        else:
            texto = "Podrás volver a entrar cuando quieras."
        tinta = Paleta.POR_ROL[self.usuario.rol][0] if self.usuario else Paleta.AZUL
        botones = [("Cancelar", None, "contorno"), ("Cerrar sesión", self._cerrar_sesion, "primario")]
        if self.gestor_servidor.usa_backend and not self.pendientes:
            # Teléfono compartido: con el servidor, los datos vuelven a bajar al ingresar de nuevo.
            texto += ("\n\nSi este teléfono lo usan otras personas, puedes borrar tus datos de él. Para volver a "
                      "entrar necesitarás internet.")
            botones.insert(1, ("Cerrar y borrar mis datos", self._cerrar_y_borrar, "peligro"))
        Dialogo("¿Cerrar sesión?", texto, botones=botones, icono="log-out", tinta=tinta).open()

    def _cerrar_y_borrar(self) -> None:
        try:
            self.local.borrar_datos_personales()
        except ValueError as error:
            self.notificador.mostrar(str(error), "error", duracion=5)
            return
        self._cerrar_sesion()
        self.notificador.mostrar("Sesión cerrada y datos borrados de este teléfono.", "exito")

    def _cerrar_sesion(self) -> None:
        self.usuario = None
        self.gestor_servidor.cerrar_sesion()
        self.datos.cerrar_sesion()
        self.tutor_ia.olvidar_conversaciones()
        self._historial.clear()
        self.gestor.transition = FadeTransition(duration=0.25)
        self.gestor.current = "ingreso"
