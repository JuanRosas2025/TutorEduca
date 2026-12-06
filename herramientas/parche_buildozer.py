"""Hace que Buildozer respete android.build_tools_version y nunca elija una versión de prueba (rc) de build-tools.

Buildozer 1.6.0 ignora esa opción del buildozer.spec y siempre baja la build-tools más nueva que aparezca en la lista;
cuando Google publica una «rc» (por ejemplo 38.0.0rc1), su sdkmanager no la encuentra y la compilación falla con
«Aidl not found». Este parche se aplica en GitHub Actions justo después de instalar Buildozer.
"""
import pathlib
import sys

import buildozer.targets.android as android

archivo = pathlib.Path(android.__file__)
codigo = archivo.read_text(encoding="utf-8")
if "TUTOR_EDUCA_PARCHE" in codigo:
    print("El parche ya estaba aplicado.")
    sys.exit(0)

cambios = [
    ("            build_tools_versions.append(parse(version))",
     "            if not parse(version).is_prerelease:  # TUTOR_EDUCA_PARCHE: nunca una rc\n"
     "                build_tools_versions.append(parse(version))"),
    ("        latest_v_build_tools = sorted(available_v_build_tools)[-1]",
     "        fija = self.buildozer.config.getdefault('app', 'android.build_tools_version', '')  # TUTOR_EDUCA_PARCHE\n"
     "        latest_v_build_tools = parse(fija) if fija else sorted(available_v_build_tools)[-1]"),
]
for viejo, nuevo in cambios:
    if codigo.count(viejo) != 1:
        sys.exit(f"No pude aplicar el parche: cambió el código de Buildozer ({viejo.strip()[:50]}...). "
                 "Fija la versión de buildozer en el workflow.")
    codigo = codigo.replace(viejo, nuevo)
archivo.write_text(codigo, encoding="utf-8")
print(f"Parche aplicado en {archivo}")
