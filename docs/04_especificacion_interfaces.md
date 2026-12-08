# Especificación de interfaces · Gemelo Z400 ↔ móvil del piloto (OwnTracks)

Versión 1.0 · 08/12/2026 · Interfaces IE-01, IE-02 y IE-03 del documento de diseño.

## 1. Introducción

### 1.1 Sistemas implicados

- **Simulador de la moto** (sistema externo, fuente de los recorridos): `servicios/simulador.py`. Envía mensajes `location` en el formato de la aplicación OwnTracks por MQTT (`uie/miguel/z400/telemetry`) o por HTTP (`POST /owntracks`). Mide la posición con el GPS y la publica en formato JSON `location`. En modo *move* envía una posición cada pocos segundos mientras hay movimiento. Sin red, guarda los mensajes en cola y los envía al recuperar la conexión.
- **Conector del gemelo**: el único componente que habla con los sistemas externos. Valida, normaliza a tags V/Q/K y entrega al resto del gemelo por el bus.

### 1.2 Diagrama de bloques

```
 Simulador ──MQTT uie/miguel/z400/telemetry, usuario "simulador"──▶ Mosquitto ──▶ Conector
     └──────────HTTP POST :8081/owntracks, Basic auth (alternativa)──────────────▶ Conector
 Conector ──MQTT uie/miguel/z400/tags──▶ Gemelo ──MQTT .../gd/recomendacion (retenido)──▶ panel
```

## 2. Documentos de referencia

1. Documentación de OwnTracks: formato JSON (`_type: location`) y modos MQTT y HTTP.
2. OASIS MQTT 3.1.1.
3. Guía de la asignatura, §4.5 y anexo 10.2.
4. `datos/tags.json`, catálogo de tags, la fuente única que lee el conector.

## 3. Información intercambiada

| Sentido | Información | Caso de uso |
|---|---|---|
| Simulador → gemelo | Posición, altitud, velocidad, rumbo, precisión, batería y marca temporal de cada fijación GPS | OPE-01 viajes, SOS-01 uso real, MON-02 calidad |
| Gemelo → propietario | Recomendación principal (`GD.Z400.recomendacion`) | SOS-02 lazo de retorno |
| Gemelo → propietario | Estado y viajes (dashboard); alertas de calidad y latidos (MQTT y API) | MON-01, MON-02 |

## 4. Descripción lógica

### 4.1 Transporte, seguridad y formato

| Capa | MQTT | HTTP |
|---|---|---|
| Transporte | TCP 1883 en local | TCP 8081 en local |
| Seguridad | Sin anónimos. Usuario `simulador` con contraseña (`.env`). La ACL solo le deja escribir en su topic. **TLS (8883) pendiente** (REQ-0067) | Basic auth con usuario y contraseña de `.env`. **TLS pendiente** (proxy inverso con certificado antes de exponerlo a Internet) |
| Formato | JSON UTF-8, `_type: location` | Igual; el cuerpo puede ser un objeto o una lista. Respuesta: `[]` |
| QoS | 1 (al menos una vez); los duplicados se descartan en el histórico (REQ-0016) | — |

### 4.2 Secuencia de conexión

1. OwnTracks abre la conexión TCP con el broker y envía CONNECT con su usuario y contraseña (más adelante, sobre TLS).
2. El broker comprueba las credenciales en `passwd` y los permisos en la `acl`.
3. OwnTracks publica las posiciones con QoS 1 en `owntracks/miguel/<dispositivo>`. Si no hay conexión, las encola.
4. El conector, suscrito a `owntracks/#` con su propio usuario, recibe cada mensaje (latido: *keepalive* de 30 s del cliente MQTT del conector).
5. Al reconectar tras un corte, OwnTracks vacía su cola. Esos mensajes llegan con marca temporal antigua y el conector los marca Q=1.

Para el histórico no hace falta reenviar señal a señal: el gemelo pide al conector **todo lo recibido después de su última marca** (`GET /api/historico?desde_recepcion=…`), que es el patrón de *journal* de la guía (§4.5.2).

### 4.3 Concepto de tag

Cada muestra se descompone en tags `Z400.<equipo>.<magnitud>`, donde el equipo coincide con la maqueta (`Z400.SENS.MOVIL` → `Z400.GPS.*`, `Z400.MOVIL.*`, `Z400.ENLACE.*`). Cada tag lleva:

- **V**: valor con tipo y unidad.
- **Q**: 0 si el dato llega en tiempo útil (≤ 120 s); 1 si llega diferido.
- **K**: 0 correcto · 1 no inicializado · 20 fallo de sensor (precisión peor que 50 m) · 30/40 fuera de rango superior o inferior con un margen del 10 % · 50 incoherente (salto de más de 250 km/h implícitos o marca temporal en el futuro).
- **ts**: marca temporal de la **medida** en UTC ISO 8601 con milisegundos (`2026-12-08T10:15:32.000Z`), más la hora de recepción.

## 5. Especificación funcional

### 5.1 Fichas de tag (anexo 10.2)

| Campo | Z400.GPS.latitud | Z400.GPS.longitud | Z400.GPS.altitud | Z400.GPS.velocidad |
|---|---|---|---|---|
| Elemento de la maqueta | Z400.SENS.MOVIL | Z400.SENS.MOVIL | Z400.SENS.MOVIL | Z400.SENS.MOVIL |
| Tipo y unidad | FLOAT · grados WGS84 | FLOAT · grados WGS84 | FLOAT · m | FLOAT · km/h |
| Rango físico | −90 a 90 (K=30/40 ±10 %) | −180 a 180 | −50 a 3.000 | 0 a 190 (velocidad máxima de la Z400) |
| Origen | Campo `lat` | Campo `lon` | Campo `alt` | Campo `vel` |
| Periodo | Por cambio (1–10 s en marcha) | Ídem | Ídem | Ídem |
| Sentido | Lectura | Lectura | Lectura | Lectura |
| Calidad y coherencia | Q por retraso; K=20 si precisión > 50 m; K=50 si salto > 250 km/h | Ídem | Q; K rango | Q; K rango |
| Servicios que la usan | Viajes, km, odómetro, mapa | Ídem | Pendiente (MOD-001) | Perfil (MOD-001), desgaste (MOD-002) |

| Campo | Z400.GPS.rumbo | Z400.GPS.precision | Z400.MOVIL.bateria | Z400.ENLACE.retraso | GD.Z400.recomendacion |
|---|---|---|---|---|---|
| Elemento de la maqueta | Z400.SENS.MOVIL | Z400.SENS.MOVIL | Z400.SENS.MOVIL | Z400.SENS.MOVIL | Z400 |
| Tipo y unidad | FLOAT · grados | FLOAT · m | INTEGER · % | FLOAT · s | STRING (≤ 255 caracteres) |
| Rango físico | 0 a 360 | 0 a 50 (más es mala precisión) | 0 a 100 | 0 a 604.800 | — |
| Origen | Campo `cog` | Campo `acc` | Campo `batt` | Calculado: recepción − medida | Servicio del gemelo |
| Periodo | Por cambio | Por cambio | Por cambio | Por mensaje | Por evento (cada recálculo) |
| Sentido | Lectura | Lectura | Lectura | Lectura | **Escritura** (única en la lista blanca) |
| Calidad y coherencia | Q; K rango | Q; K rango | Q; K rango | Q=1 si > 120 s | Siempre Q=0, K=0 |
| Servicios que la usan | Panel | Calidad de la posición | FM-09 (batería baja) | Calidad del enlace | Propietario (panel, MQTT) |

### 5.2 Flujo de mensajes

| # | Mensaje | Protocolo / topic | Formato | Origen → destino | Objetivo | Restricción de tiempo |
|---|---|---|---|---|---|---|
| M1 | Posición | MQTT `owntracks/<u>/<d>` | `location` | Móvil → conector | Telemetría | Sin límite (puede llegar diferida) |
| M2 | Posición (HTTP) | `POST /owntracks` | `location` o lista | Móvil → conector | Telemetría sin broker | Respuesta en < 1 s |
| M3 | Telemetría simulada | MQTT `uie/<u>/z400/telemetry` | `location` | Simulador → conector | Pruebas y demo | — |
| M4 | Muestra normalizada | MQTT `uie/<u>/z400/tags` | Muestra V/Q/K | Conector → gemelo | Bus interno | < 1 s desde la recepción (medido: < 0,5 s) |
| M5 | Recomendación | MQTT `uie/<u>/z400/gd/recomendacion`, retenido | Tag | Gemelo → propietario | Lazo de retorno | En cada recálculo |
| M6 | Alerta | MQTT `uie/<u>/z400/gd/alerta` | Alerta | Gemelo → suscriptores MQTT y `/api/alertas` | Avisos de calidad | < 2 s (medido: < 0,5 s) |
| M7 | Latido | MQTT `uie/<u>/z400/sistema/<servicio>`, retenido, LWT | Estado | Servicios → suscriptores MQTT | Salud del gemelo | Cada 10 s |
| M8 | Histórico | `GET /api/historico` | REST | Gemelo o panel → conector | Recuperación y consulta | — |

### 5.3 Entradas manuales del propietario

Se registran desde el dashboard: mantenimientos (en `datos/estado_moto.json` y `datos/historial.csv`) y repostajes (en `datos/repostajes.csv`: fecha, ODO, litros, lleno y nota). No son tags: son entradas de configuración que el gemelo relee al cambiar (REQ-0044).

## 6. Comportamiento ante desconexión del activo

| Situación | Comportamiento | Calidad |
|---|---|---|
| Datos enviados tarde (modo diferido del simulador) | El viaje se reconstruye por marca de medida | Q=1 en los datos diferidos |
| Hueco de más de 10 min | Se cierra el viaje y empieza otro | — |
| Batería del emisor por debajo del 20 % | Alerta FM-09 al cerrar el viaje | — |
| El conector caído | MQTT: el conector tiene una **sesión persistente** (`gd-conector`, *clean session* = false), así que Mosquitto le guarda hasta 100.000 mensajes QoS 1 durante 7 días y se los entrega al volver. | Q=1 si el retraso supera los 120 s |
| El gemelo caído | El conector sigue guardando; el gemelo recupera al arrancar (M8) | — |

## 7. Especificación física

Sin cableado: el móvil va en la moto y se conecta por wifi o red móvil a la wifi de casa o, en el futuro, a Internet. Sin redundancia (un único sensor). El portátil ejecuta el gemelo.

## 8. Configuración de OwnTracks en el iPhone

1. Instalar OwnTracks (App Store). En *Settings → Connection*:
   - **Modo MQTT**: Host = IP del portátil en la wifi (por ejemplo `192.168.1.40`), Port = 1883, TLS = off (hasta REQ-0067), Authentication = on, UserID = `movil`, Password = la de `MQTT_PASS_MOVIL` en `.env`, DeviceID = `iphone`, TrackerID = `Z4`.
   - **Modo HTTP** (alternativa, no necesita el broker): URL = `http://192.168.1.40:8081/owntracks`, usuario `movil` y contraseña de `HTTP_PASS_MOVIL`.
2. Modo de seguimiento: **Move** (se pulsa el icono de la flecha hasta "Move") durante la salida; *Significant* el resto del tiempo para ahorrar batería.
3. Comprobar que llegan posiciones con K=0 (API del conector `/api/ultimo`, o la pestaña "Viajes" al cerrar el primer viaje).

Fuera de casa, el móvil no ve el portátil: los mensajes se quedan en la cola de OwnTracks y se envían al volver a la wifi (Q=1). Es el comportamiento previsto (REQ-0065).

## Anexo A. Ejemplos literales de mensajes

**M1, posición de OwnTracks** (`owntracks/miguel/iphone`):

```json
{"_type":"location","tid":"Z4","lat":42.208806,"lon":-8.77614,"alt":12,"vel":48,"cog":201,"acc":5,"batt":86,"tst":1796722601,"m":2}
```

**M4, muestra normalizada** (`uie/miguel/z400/tags`), abreviada:

```json
{"ts":"2026-12-08T09:36:41.000Z","ts_recepcion":"2026-12-08T09:36:41.412Z","fuente":"owntracks/miguel/iphone",
 "tags":[{"t":"Z400.GPS.latitud","v":42.208806,"q":0,"k":0},
         {"t":"Z400.GPS.velocidad","v":412.0,"q":0,"k":30},
         {"t":"Z400.ENLACE.retraso","v":0.412,"q":0,"k":0}]}
```

**M5, recomendación** (retenido):

```json
{"t":"GD.Z400.recomendacion","v":"Cambiar neumático delantero y neumático trasero antes del 15/12/2026: la goma llega a los 6 años aunque le quede dibujo.","q":0,"k":0,"ts":"2026-12-08T12:40:28.055Z","nivel":"atención","basado_en":"Fecha de montaje 71.7 meses atrás (maqueta/estado); límite de 72 meses."}
```

**M6, alerta**:

```json
{"ts":"2026-12-08T12:41:32.617Z","nivel":"aviso","texto":"Dato descartado: Z400.GPS.velocidad = 412.0 (Fuera de rango superior (máximo + 10 %))","datos":{"tag":"Z400.GPS.velocidad","v":412.0,"q":0,"k":30,"ts_medida":"2026-12-08T12:41:30.000Z"}}
```

**M7, latido**:

```json
{"servicio":"conector","estado":"ok","ts":"2026-12-08T12:36:42.114Z","recibidos":1198,"ultima_recepcion":"2026-12-08T12:36:42.114Z","muestras_historico":9584}
```

**M8, histórico (REST)**: `GET http://localhost:8081/api/historico?tag=Z400.GPS.velocidad&limite=2`

```json
{"estado":"ok","mensaje":"2 muestras","datos":[{"ts":"2026-12-08T09:36:41.000Z","t":"Z400.GPS.velocidad","v":15.0,"q":1,"k":0,"fuente":"uie/miguel/z400/telemetry","ts_recepcion":"2026-12-08T12:36:41.370Z"}],"errores":[]}
```
