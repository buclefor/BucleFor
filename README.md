# Plantilla de app iPhone

Cada cambio en `main` compila la app en GitHub Actions y publica el `.ipa` como Release.

**Descarga directa (siempre la última versión):**
https://github.com/buclefor/BucleFor/releases/latest/download/CodigoNeo.ipa

## Qué cambiar para una app nueva

- `app.json`: nombre, nombre visible, identificador (`bundleId`), versión e iOS mínimo. En `infoPlist` puedes añadir claves extra del Info.plist (por ejemplo permisos de cámara).
- `icon.png`: un único icono de 1024×1024 px. El workflow genera todos los tamaños.
- `Sources/`: el código Swift (SwiftUI). Debe haber un `@main`.
- `Resources/` (opcional): imágenes, sonidos u otros archivos que se copian dentro de la app.

Si cambias `name` en `app.json`, el enlace de descarga cambia a `.../download/<name>.ipa`.
