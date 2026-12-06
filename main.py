"""Tutor Educa: punto de entrada. Arranca la app; si algo falla al iniciar, muestra el error en pantalla."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from views.arranque_seguro import iniciar

if __name__ == "__main__":
    iniciar()
