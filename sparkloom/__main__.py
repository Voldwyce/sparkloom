import sys

try:
    from .cli import main
except ModuleNotFoundError as e:   # p. ej. `python -m sparkloom` con el Python del sistema, sin numpy ni pillow
    sys.exit(f"Falta el módulo {e.name}: este Python no tiene las dependencias de Sparkloom. Usa el lanzador "
             "`sparkloom` o `.venv\\Scripts\\python -m sparkloom` (se instalan con scripts\\setup.ps1).")

sys.exit(main())
