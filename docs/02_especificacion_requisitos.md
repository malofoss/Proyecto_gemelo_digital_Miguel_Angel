# Especificación de requisitos · Gemelo digital de la Kawasaki Z400

Versión 1.0 · 08/12/2026 · Autor: Miguel Ángel Lorenzo Fossati

## 1. Alcance

- **Identificación**: sistema "Gemelo Z400", versión 0.2.0 del repositorio.
- **Visión del sistema**: gemelo de nivel 3 de una motocicleta, alimentado por el GPS del móvil del piloto. Recomienda el mantenimiento al propietario (CONOPS §1).
- **Visión del documento**: 39 requisitos activos (y 5 retirados, que conservan su número), verificables y derivados de las capacidades del CONOPS, con su método de verificación y el componente que los cumple. La sección 5 da la trazabilidad completa.

## 2. Documentos de referencia

1. *Guía para la construcción de un gemelo digital*, asignatura de Gemelos Digitales, UIE (cap. 4 y anexo 10.1).
2. `01_CONOPS.md`, concepto de operación del gemelo Z400.
3. Formato de mensajes de OwnTracks (`_type: location`), documentación pública del proyecto OwnTracks.
4. MIL-STD-498, *Software Requirements Specification* (estructura simplificada por la guía).

## 3. Diagrama de contexto (interfaces externas)

```
 iPhone (OwnTracks) ──MQTT owntracks/# ó HTTP POST /owntracks──▶ ┌─────────────┐ ──web :8501──▶ Propietario
 Simulador ──────────MQTT uie/miguel/z400/telemetry─────────────▶ │ Gemelo Z400 │ ◀──repostajes y
 OSRM / Open-Meteo ──HTTPS (solo al generar rutas GPX)───────────▶ └─────────────┘    mantenimientos
```

## 4. Requisitos

Método de verificación: **D** demostración, **T** test, **A** análisis, **I** inspección. Lugar: **Des** entorno de desarrollo (con el simulador), **Act** con el activo real, **Ope** en operación. Componentes: CON conector, GEM servicio del gemelo, MOD modelos (`gemelo_z400`), SIM simulador, APP dashboard, BRK broker, INF infraestructura (Compose, scripts).

Estado: *Propuesto*, *Aprobado*, *Verificado* (con su prueba superada; ver `07_verificacion_y_pruebas.md`) o *Retirado*. Los valores pendientes se marcan **TBD**.

### 4.1 Interfaces externas

| ID | Requisito | Prior. | Origen | Verif. | Lugar | Comp. | Estado |
|---|---|---|---|---|---|---|---|
| REQ-0001 | *Retirado: la conexión del GPS del móvil queda como trabajo futuro (TF-01).* | — | — | — | — | — | Retirado |
| REQ-0002 | El conector recibirá posiciones en formato OwnTracks por HTTP (`POST /owntracks`), solas o en lista, y rechazará con 401 las peticiones sin las credenciales configuradas. | Imprescindible | OPE-01 | T | Des | CON | Verificado |
| REQ-0003 | El conector recibirá la telemetría del simulador en `uie/<usuario>/z400/telemetry` con el mismo contrato que OwnTracks. | Imprescindible | PLA-03 | T | Des | CON, SIM | Verificado |

### 4.2 Datos y calidad del dato

| ID | Requisito | Prior. | Origen | Verif. | Lugar | Comp. | Estado |
|---|---|---|---|---|---|---|---|
| REQ-0010 | El conector guardará cada mensaje recibido, sin modificar, en el lago de datos (JSONL, un fichero por día UTC) antes de procesarlo, aunque no sea JSON válido. | Imprescindible | PLA-01 | T | Des | CON | Verificado |
| REQ-0011 | Cada valor almacenado en el histórico incluirá el valor (V), la calidad de comunicación (Q), la coherencia (K), la marca temporal de la medida en UTC ISO 8601 con milisegundos y la hora de recepción. | Imprescindible | MON-02 | I, T | Des | CON | Verificado |
| REQ-0012 | El conector asignará Q=1 a los datos que lleguen con más de 120 s de retraso respecto a su marca temporal. | Imprescindible | MON-02 | T | Des | CON | Verificado |
| REQ-0013 | El conector asignará K=30 (K=40) a los valores por encima (por debajo) del rango del catálogo de tags con un margen del 10 %, y K=1 a los campos ausentes. | Imprescindible | MON-02 | T | Des | CON | Verificado |
| REQ-0014 | El conector asignará K=20 a la latitud y la longitud cuando la precisión horizontal sea peor que 50 m. | Imprescindible | MON-02 | T | Des | CON | Verificado |
| REQ-0015 | El conector asignará K=50 a una posición que implique más de 250 km/h desde la última posición válida y a toda muestra con marca temporal más de 5 min en el futuro. | Imprescindible | MON-02 | T | Des | CON | Verificado |
| REQ-0016 | El histórico no duplicará una muestra con la misma marca temporal, tag y fuente; el lago conservará todos los mensajes recibidos. | Imprescindible | PLA-01 | T | Des | CON | Verificado |
| REQ-0017 | El conector publicará cada muestra normalizada en `uie/<usuario>/z400/tags` en menos de 1 s desde su recepción. | Imprescindible | MON-01 | T | Des | CON | Verificado |
| REQ-0018 | El conector ofrecerá el histórico por API REST filtrable por tag (con comodín), intervalo de medida e intervalo de recepción, con la envoltura `{estado, mensaje, datos, errores}`. | Imprescindible | PLA-01 | T | Des | CON | Verificado |

### 4.3 Capacidades funcionales del gemelo

| ID | Requisito | Prior. | Origen | Verif. | Lugar | Comp. | Estado |
|---|---|---|---|---|---|---|---|
| REQ-0020 | El gemelo dará un viaje por cerrado cuando pasen más de 10 min entre posiciones o no reciba posiciones durante `GEMELO_CIERRE_S` segundos (600 por defecto), y descartará como viaje los tramos de menos de 0,3 km o de menos de 10 posiciones válidas. | Imprescindible | OPE-01 | T | Des | GEM | Verificado |
| REQ-0021 | *Retirado: incluido en REQ-0020.* | — | — | — | — | — | Retirado |
| REQ-0022 | El gemelo calculará la distancia de cada viaje con un error menor del 2 % respecto a la longitud de la ruta recorrida. | Imprescindible | OPE-01 | T | Des | GEM | Verificado |
| REQ-0023 | El gemelo estimará los litros de cada viaje aplicando el modelo físico al perfil de velocidad y pendiente medido. Sobre un perfil exacto, el resultado coincidirá con la simulación con un error menor del 3 %. | Imprescindible | OPE-02 | T | Des | MOD | Verificado |
| REQ-0024 | El gemelo calculará el odómetro estimado como la última lectura del cuadro más los km GPS de los viajes **de la moto real** posteriores a esa lectura. Los viajes del simulador se mostrarán marcados como simulados y no contarán para el odómetro, el desgaste ni la validación. | Imprescindible | OPE-01 | T | Des | GEM | Verificado |
| REQ-0025 | Al arrancar, el gemelo recuperará del histórico del conector las muestras recibidas después de la última que procesó y cerrará los viajes que resulten. | Imprescindible | PLA-04 | T | Des | GEM | Verificado |
| REQ-0026 | El gemelo usará solo posiciones con K=0. Las de Q=1 (diferidas) sí se usarán. | Imprescindible | MON-02 | T | Des | GEM | Verificado |

### 4.4 Modelos

| ID | Requisito | Prior. | Origen | Verif. | Lugar | Comp. | Estado |
|---|---|---|---|---|---|---|---|
| REQ-0030 | El modelo de dinámica y consumo calibrado reproducirá en la ruta de referencia el consumo medio del cuadro (20,8 km/L) con un error de ±0,1 km/L. | Imprescindible | OPE-02 | T | Des | MOD | Verificado |
| REQ-0031 | El modelo de consumo se calibrará con la primera mitad de los intervalos entre repostajes llenos y se validará con la segunda. La métrica declarada es el MAE en km/L y el objetivo es un MAE < 1,5 km/L (**TBD**, se revisará con los primeros datos). | Imprescindible | OPE-02 | A | Act | MOD, GEM | Aprobado (pendiente de datos) |
| REQ-0032 | El modelo de dinámica predecirá la duración de un viaje por una ruta conocida con un error menor del 10 %. La métrica declarada es el MAE en minutos. | Deseable | OPE-03 | A | Des | MOD | Verificado (Des) |
| REQ-0033 | El gemelo calculará el factor de uso de neumáticos, frenos y cadena como media ponderada por km de los viajes GPS de la moto real (no simulados), a partir de 20 km acumulados. Por debajo usará el factor de referencia 1,0. | Imprescindible | SOS-01 | T | Des | GEM, MOD | Verificado |
| REQ-0034 | El gemelo marcará como anómalo un intervalo de repostaje cuyo consumo real supere en más de un 15 % al previsto y activará el modo de fallo FM-07. | Deseable | SOS-04 | T | Des | MOD | Verificado |
| REQ-0035 | *Retirado: es un entregable de documentación (fichas de modelo), no un requisito del sistema.* | — | — | — | — | — | Retirado |

### 4.5 Servicio de recomendación y alertas

| ID | Requisito | Prior. | Origen | Verif. | Lugar | Comp. | Estado |
|---|---|---|---|---|---|---|---|
| REQ-0040 | El gemelo publicará la recomendación principal en el tag `GD.Z400.recomendacion` (`.../gd/recomendacion`, retenido) cada vez que recalcule el estado y al arrancar. | Imprescindible | SOS-02 | T | Des | GEM | Verificado |
| REQ-0041 | Cada recomendación incluirá la acción, el modo de fallo FMECA, el elemento de la maqueta y los datos en que se basa. | Imprescindible | SOS-02 | I, T | Des | GEM, MOD | Verificado |
| REQ-0042 | El gemelo publicará una alerta en `.../gd/alerta` en menos de 2 s por cada valor con K≠0 que reciba. | Imprescindible | MON-02 | T | Des | GEM | Verificado |
| REQ-0043 | Las recomendaciones se ordenarán por nivel (cambiar, atención, información), después por vencimiento en menos de 30 días y después por NPR. | Imprescindible | SOS-02 | T | Des | MOD | Verificado |
| REQ-0044 | El gemelo volverá a calcular el estado en menos de 10 s cuando cambien `estado_moto.json`, `repostajes.csv` o la ficha técnica, y al menos una vez por hora. | Imprescindible | SOS-03 | D | Des | GEM | Verificado |

### 4.6 Interfaz humano-máquina

| ID | Requisito | Prior. | Origen | Verif. | Lugar | Comp. | Estado |
|---|---|---|---|---|---|---|---|
| REQ-0050 | El dashboard mostrará en una única aplicación web el estado y las recomendaciones, los viajes, los repostajes, la simulación de rutas con su comparación de escenarios (en una misma pestaña) y la vista 3D. | Imprescindible | SOS-01, MON-01, OPE-03, OPE-04 | D | Des | APP | Verificado |
| REQ-0051 | El dashboard permitirá registrar mantenimientos y repostajes. (El formulario de lecturas del cuadro se retiró el 08/12/2026: los km y el consumo de referencia se editan en `datos/estado_moto.json`.) | Imprescindible | SOS-03, OPE-02 | D | Des | APP | Verificado |
| REQ-0052 | Si los servicios no responden, el dashboard seguirá funcionando con el cálculo local del mantenimiento y lo indicará. | Deseable | MON-01 | T | Des | APP | Verificado |
| REQ-0053 | *Retirado: incluido en REQ-0050.* | — | — | — | — | — | Retirado |

### 4.7 Seguridad, rendimiento e infraestructura

| ID | Requisito | Prior. | Origen | Verif. | Lugar | Comp. | Estado |
|---|---|---|---|---|---|---|---|
| REQ-0060 | El sistema completo se levantará con `docker compose up -d --build` en el orden broker → conector → gemelo → dashboard, esperando a que cada uno esté sano. | Imprescindible | PLA-05, SGD | D | Des | INF | Verificado |
| REQ-0061 | El broker rechazará las conexiones anónimas. Cada servicio usará un usuario propio, y la ACL limitará la escritura de cada uno a sus topics. | Imprescindible | PLA-05 | I | Des | BRK | Verificado (I) |
| REQ-0062 | Cada servicio publicará un latido retenido cada 10 s en `.../sistema/<servicio>` y un último deseo (LWT) "caido" si se desconecta. | Imprescindible | MON-01 | T | Des | CON, GEM | Verificado |
| REQ-0063 | Una orden creará una copia de seguridad coherente de `datos/` y `runtime/`, y otra la restaurará. | Imprescindible | SGD | T | Des | INF | Verificado |
| REQ-0064 | Todas las marcas temporales internas estarán en UTC, y el reloj del host se sincronizará por NTP. | Imprescindible | PLA-04 | I | Des | todos | Verificado (I) |
| REQ-0065 | Los datos que lleguen con retraso (por ejemplo, un viaje enviado después de hacerlo) no se perderán: el gemelo los incorporará con Q=1 a su viaje. | Imprescindible | PLA-04 | D | Des | CON, GEM | Verificado (simulador en modo diferido) |
| REQ-0066 | El almacenamiento necesario para un año de uso previsto (1.600 km a 1 Hz) será menor de 500 MB. | Deseable | PLA-01 | A | Des | CON | Verificado (A) |
| REQ-0067 | El servicio HTTP de entrada exigirá autenticación básica cuando haya contraseña configurada. Expuesto fuera de la red local, irá cifrado con TLS (**TBD**: certificado). | Deseable | PLA-05 | I | Act | CON, INF | Propuesto |

### 4.8 Calidad y restricciones de diseño

| ID | Requisito | Prior. | Origen | Verif. | Lugar | Comp. | Estado |
|---|---|---|---|---|---|---|---|
| REQ-0070 | El repositorio tendrá pruebas automatizadas (pytest) de la calidad del dato, el conector, los viajes, los modelos, la validación y el diagnóstico, y una prueba de integración de extremo a extremo. | Imprescindible | SGD | I | Des | todos | Verificado |
| REQ-0071 | *Retirado: es una restricción de diseño, recogida en la decisión D9 y en el §5.6 del documento de diseño.* | — | — | — | — | — | Retirado |

## 5. Trazabilidad

### 5.1 Capacidad del CONOPS → requisitos

| Capacidad | Requisitos |
|---|---|
| SOS-01 Mantenimiento predictivo | REQ-0033, REQ-0050 |
| SOS-02 Recomendación explicada | REQ-0040, REQ-0041, REQ-0043 |
| SOS-03 Registro y sincronización | REQ-0044, REQ-0051 |
| SOS-04 Diagnóstico FMECA | REQ-0034 |
| OPE-01 Viajes automáticos | REQ-0002, REQ-0020, REQ-0022, REQ-0024 |
| OPE-02 Consumo validado | REQ-0023, REQ-0030, REQ-0031, REQ-0051 |
| OPE-03 Escenarios | REQ-0032, REQ-0050 |
| OPE-04 Vista 3D | REQ-0050 |
| MON-01 Salud del gemelo | REQ-0017, REQ-0052, REQ-0062 |
| MON-02 Calidad del dato | REQ-0011 a REQ-0015, REQ-0026, REQ-0042 |
| PLA-01 Datos | REQ-0010, REQ-0016, REQ-0018, REQ-0066 |
| PLA-02 Modelos | REQ-0023, REQ-0030 (las fichas de modelo están en `06_fichas_modelo.md`) |
| PLA-03 Simulación | REQ-0003 |
| PLA-04 Sincronización | REQ-0025, REQ-0064, REQ-0065 |
| PLA-05 Seguridad | REQ-0060, REQ-0061, REQ-0067 |
| SGD Sostenimiento | REQ-0060, REQ-0063, REQ-0070 |

### 5.2 Requisito → componente → prueba

La matriz completa, con la prueba concreta y su resultado, está en `07_verificacion_y_pruebas.md` §2. Cada prueba automatizada cita en su docstring los requisitos que verifica (`tests/`).

## 6. Notas y acrónimos

- **TBD**: pendiente de definir. No se inventa un valor.
- **LWT**: *Last Will and Testament*, mensaje que publica el broker cuando un cliente se desconecta sin avisar.
- **ACL**: lista de control de acceso del broker.
- **NPR**: número de prioridad de riesgo (FMECA).
- **MAE**: error absoluto medio.
- Los identificadores no se reutilizan: si un requisito se retira, conserva su número con el estado *Retirado*.
