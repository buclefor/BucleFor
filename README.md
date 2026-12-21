# Apps de iPhone

Cada cambio en `main` compila **todas** las apps de `apps/` en GitHub Actions y publica sus `.ipa` juntos en una Release.

**Descargas directas (siempre la última versión):**

- CodigoNeo: https://github.com/buclefor/BucleFor/releases/latest/download/CodigoNeo.ipa
- Pixel Grove (demo RPG pixelado): https://github.com/buclefor/BucleFor/releases/latest/download/PixelGrove.ipa
- Farbound (antes Hex Isles; islas hexagonales): https://github.com/buclefor/BucleFor/releases/latest/download/HexIsles.ipa

## Añadir una app nueva

Crea una carpeta `apps/<Nombre>/` con:

- `app.json`: nombre, nombre visible, identificador (`bundleId`, distinto en cada app), versión e iOS mínimo. En `infoPlist` puedes añadir claves extra del Info.plist (por ejemplo permisos de cámara).
- `icon.png`: un único icono de 1024×1024 px. El workflow genera todos los tamaños.
- `Sources/`: el código Swift (SwiftUI). Debe haber un `@main`.
- `Resources/` (opcional): imágenes, sonidos u otros archivos que se copian dentro de la app.

El enlace de descarga es `.../releases/latest/download/<name>.ipa`, con el `name` de su `app.json`.
