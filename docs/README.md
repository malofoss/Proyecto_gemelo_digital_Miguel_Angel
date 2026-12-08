# Documentación del gemelo digital de la Kawasaki Z400

Entregables del capítulo 7 de la guía, versionados con el código. Cada documento sigue su plantilla de la guía (anexos 10.1–10.4).

| # | Entregable (guía, tabla 7.1) | Documento | Criterio de la rúbrica |
|---|---|---|---|
| 1 | Concepto de operación (CONOPS) con OV-1 | [01_CONOPS.md](01_CONOPS.md) | A1 |
| 2 | Especificación de requisitos (39) con trazabilidad | [02_especificacion_requisitos.md](02_especificacion_requisitos.md) | A2 |
| 3 | Documento de diseño | [03_documento_diseno.md](03_documento_diseno.md) | A3 |
| 4 | Especificación de interfaces y catálogo de tags | [04_especificacion_interfaces.md](04_especificacion_interfaces.md) · `datos/tags.json` | A4 |
| 5 | Maqueta digital | [05_maqueta_digital.md](05_maqueta_digital.md) · `datos/maqueta.json` · `static/modelos/` | A5 |
| 6 | Fichas de modelo | [06_fichas_modelo.md](06_fichas_modelo.md) | A6 |
| 7 | Código y despliegue | [../README.md](../README.md) · `docker-compose.yml` · `servicios/` · `gemelo_z400/` | A7 |
| 8 | Matriz de verificación e informe de pruebas | [07_verificacion_y_pruebas.md](07_verificacion_y_pruebas.md) · `tests/` | A8 |
| 9 | Plan de sostenimiento | [08_plan_sostenimiento.md](08_plan_sostenimiento.md) | A8 |
| — | Trabajo futuro (líneas futuras de la memoria) | [10_trabajo_futuro.md](10_trabajo_futuro.md) | B4 |

## Figuras

| Figura | Fichero | Documento |
|---|---|---|
| Figura 1. OV-1 | `figuras/ov1.svg` (y `.png`) | CONOPS §4 |
| Figura 2. Arquitectura por capas | `figuras/arquitectura.svg` (y `.png`) | Diseño §4.1 |
| Figura 3. Árbol de la maqueta | (texto) | Maqueta §1 |

## Condiciones mínimas (rúbrica) y dónde se cumplen

| Condición | Evidencia | Estado |
|---|---|---|
| Flujo de datos real y automático, con calidad del dato y marca temporal | OwnTracks/simulador → conector (V/Q/K, UTC) → bus → gemelo | ✅ con el simulador · ⏳ primera salida real |
| Al menos un modelo validado contra datos reales con métrica declarada | MOD-001: procedimiento de calibración y validación con repostajes (MAE km/L) | ⏳ **falta registrar repostajes reales** |
| Un servicio que entrega valor a un usuario identificado | Mantenimiento predictivo y recomendación al propietario | ✅ |
| Despliegue reproducible en otra máquina | `docker compose up -d --build` | ✅ portátil y segunda máquina |
| Decisiones documentadas y trazadas | CONOPS → REQ → componente → prueba (docs 01, 02, 03 y 07) | ✅ |

## Bibliografía

- Cossalter, V. (2006). *Motorcycle Dynamics* (2.ª ed.). Lulu.
- Guía para la construcción de un gemelo digital. Asignatura de Gemelos Digitales, Universidad Intercontinental de la Empresa.
- Heywood, J. B. (2018). *Internal Combustion Engine Fundamentals* (2.ª ed.). McGraw-Hill.
- Kritzinger, W., Karner, M., Traar, G., Henjes, J. y Sihn, W. (2018). Digital Twin in manufacturing: A categorical literature review and classification. *IFAC-PapersOnLine, 51*(11), 1016-1022.
- OASIS (2014). *MQTT Version 3.1.1*. OASIS Standard.
- OwnTracks. *Booklet: JSON message format*. https://owntracks.org/booklet/
- Singh, V. y Willcox, K. E. (2018). Engineering Design with Digital Thread. *AIAA Journal, 56*(11), 4515-4528.
- U.S. Department of Defense (1994). *MIL-STD-498: Software Development and Documentation*.
- Modelo 3D «Z1000 2014», EmanuelRestrepoVelez, Sketchfab, licencia CC BY 4.0.
- Datos de rutas: © colaboradores de OpenStreetMap (ODbL), vía OSRM; altitud: Open-Meteo Elevation API.
