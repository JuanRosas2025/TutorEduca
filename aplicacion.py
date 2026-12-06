"""Tutor Educa: la aplicación. Solo arma la app (views/, services/, models/). La arranca main.py (con arranque seguro)."""
from views.ventana import configurar_ventana
configurar_ventana()  # va ANTES de importar el resto de Kivy (y de KivyMD)

from kivymd.app import MDApp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from controladores import ConexionApp, ConstruccionApp, NavegacionApp, SesionApp


class TutorEducaApp(ConstruccionApp, ConexionApp, SesionApp, NavegacionApp, MDApp):
    en_linea = BooleanProperty(False)            # el servidor del colegio responde
    internet = BooleanProperty(False)            # hay internet para el tutor IA
    sincronizando = BooleanProperty(False)
    conexion_revisada = BooleanProperty(False)   # ya se hizo la primera revisión
    pendientes = NumericProperty(0)              # cambios guardados que faltan por enviar
    descripcion_servidor = StringProperty("")

