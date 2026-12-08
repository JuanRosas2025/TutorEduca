"""
Recorrido de bienvenida: la primera vez que alguien entra, la app le muestra dónde está cada cosa, paso a paso.
Se puede saltar en cualquier momento y repetir con el botón «?» de la barra de arriba.

Python puro (sin Kivy): aquí solo están los pasos de cada perfil; la capa que los dibuja está en views/recorrido.py.
Cada paso apunta a algo de la pantalla:
    "pestana:<clave>"   una pestaña de la barra de abajo (el recorrido también la abre, para que se vea su contenido)
    "ayuda"             el botón «?» de arriba (para repetir el recorrido)
    "conexion"          la píldora «En línea / Sin conexión»
    None                sin objetivo: una tarjeta al centro (bienvenida o cierre)
"""

from __future__ import annotations

from dataclasses import dataclass

VERSION_RECORRIDO = "1"           # si se cambian los pasos de forma importante, súbela: se vuelve a mostrar a todos


@dataclass(frozen=True)
class Paso:
    objetivo: str | None
    titulo: str
    texto: str

    @property
    def pestana(self) -> str | None:
        return self.objetivo.split(":", 1)[1] if self.objetivo and self.objetivo.startswith("pestana:") else None


_FINAL = Paso("ayuda", "¿Quieres verlo otra vez?",
              "Toca este botón cuando quieras repetir el recorrido. ¡Listo, ya puedes empezar!")
_CONEXION = Paso("conexion", "Con o sin internet",
                 "Aquí ves si hay conexión. Sin internet la app sigue funcionando con lo guardado y envía tus cambios "
                 "cuando vuelve la señal. Para actualizar, desliza la pantalla hacia abajo.")

PASOS: dict[str, tuple[Paso, ...]] = {
    "estudiante": (
        Paso(None, "¡Bienvenida o bienvenido a Tutor Educa!",
             "Te mostramos en un minuto dónde está cada cosa. Puedes saltar el recorrido cuando quieras."),
        Paso("pestana:inicio", "Inicio",
             "Aquí aparecen los temas que tu docente te activó para repasar y lo que te toca hacer hoy."),
        Paso("pestana:notas", "Notas", "Tus notas de cada asignatura y tu promedio."),
        Paso("pestana:calendario", "Calendario", "Pruebas, feriados y actividades del curso."),
        Paso("pestana:progreso", "Progreso", "Cómo te ha ido en las pruebas de práctica y si vas mejorando."),
        Paso("pestana:tutor", "Tutor IA",
             "Un tutor con inteligencia artificial para resolver dudas de lo que estás estudiando. Recuerda: no "
             "compartas información personal."),
        _CONEXION,
        _FINAL,
    ),
    "apoderado": (
        Paso(None, "Bienvenida o bienvenido a Tutor Educa",
             "Le mostramos en un minuto dónde está cada cosa para acompañar a su estudiante. Puede saltar el "
             "recorrido cuando quiera."),
        Paso("pestana:resumen", "Resumen", "Notas, asistencia y lo más importante de su estudiante, de un vistazo."),
        Paso("pestana:calendario", "Calendario", "Pruebas, reuniones, feriados y actividades del curso."),
        Paso("pestana:refuerzos", "Refuerzos",
             "Los temas que la escuela activó para repasar, con ideas simples para ayudar en casa."),
        Paso("pestana:avisos", "Avisos",
             "Los mensajes del curso y del colegio. Toque «Recibido» para avisar que los leyó."),
        Paso("pestana:asistente", "Asistente",
             "Un asistente con inteligencia artificial para dudas sobre cómo acompañar el estudio."),
        _CONEXION,
        _FINAL,
    ),
    "docente": (
        Paso(None, "Bienvenida o bienvenido a Tutor Educa",
             "En un minuto le mostramos dónde está cada cosa. Puede saltar el recorrido cuando quiera."),
        Paso("pestana:curso", "Mi curso",
             "Quién necesita refuerzo, los promedios y la ficha de cada estudiante. Aquí también está «Poner notas». "
             "Si tiene más de un curso, lo cambia arriba de esta pestaña."),
        Paso("pestana:asistencia", "Asistencia", "Pase lista marcando solo a quien faltó. Funciona sin internet."),
        Paso("pestana:temas", "Temas",
             "Active temas de repaso para un estudiante o para un grupo. Sus propios temas los crea en el panel web, "
             "sección Materia."),
        Paso("pestana:avisos", "Avisos", "Envíe avisos a las familias y vea quién marcó «Recibido»."),
        _CONEXION,
        _FINAL,
    ),
}


def pasos_de(rol: str) -> tuple[Paso, ...]:
    return PASOS.get(rol, ())


def clave_recorrido(usuario_id: int) -> str:
    """Preferencia del teléfono con la versión del recorrido que la persona ya vio («usuario.» = se borra con
    «Cerrar y borrar mis datos»)."""
    return f"usuario.{int(usuario_id)}.recorrido"
