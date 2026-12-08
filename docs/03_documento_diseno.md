# Documento de diseño · Gemelo digital de la Kawasaki Z400

Versión 1.0 · 08/12/2026 · Autor: Miguel Ángel Lorenzo Fossati

## 1. Alcance

- **Identificación**: Gemelo Z400, versión 0.2.0 (imagen `gemelo-z400:0.2.0`).
- **Visión general del sistema**: gemelo de nivel 3 de una motocicleta. Toma la telemetría GPS del móvil del piloto, la convierte en viajes y uso real, y con un modelo físico y un modelo de desgaste predice el mantenimiento. El resultado vuelve al propietario como una recomendación explicada.
- **Visión general del documento**: decisiones de diseño justificadas, con las alternativas descartadas (§3); descomposición en componentes (§4); flujos de ejecución (§5); interfaces (§6); y asignación de requisitos a componentes (§7).

## 2. Documentos de referencia

1. `01_CONOPS.md` y `02_especificacion_requisitos.md`.
2. `04_especificacion_interfaces.md` (detalle de mensajes y tags).
3. *Guía para la construcción de un gemelo digital*, UIE, cap. 3 y 4.
4. Laboratorio "Sensores reales por MQTT: la flota de Helsinki" (S02), del que se toma la pila Mosquitto + Docker Compose.

## 3. Decisiones de diseño del sistema

Cada decisión se tomó en el momento y se justifica aquí junto con la alternativa descartada.

| # | Decisión | Justificación | Alternativas descartadas y motivo |
|---|---|---|---|
| D1 | **Fuente de los recorridos**: un simulador de la moto que envía la telemetría en el formato de la aplicación OwnTracks | Permite tener viajes completos sin hardware en la moto y en plena temporada baja. Usar el formato de OwnTracks deja el conector listo para conectar más adelante el GPS del móvil. | Conectar ya el GPS del iPhone con OwnTracks: exige red, cortafuegos y acceso desde fuera de casa; era complicado para esta entrega y queda como trabajo futuro (TF-01). Dongle OBD o ESP32 con GPS en la moto: más señales (rpm, marcha), pero requiere hardware y montaje, y no hay acceso estándar a la centralita de la Z400. Phyphox (usado en S05): da aceleraciones, pero no emite en continuo por MQTT. |
| D2 | **Contrato único de entrada**: el mensaje `location` de OwnTracks, también para el simulador | El conector no tendrá que cambiar el día que se conecte el móvil. | Un formato propio para el simulador: obligaría a mantener dos caminos y la demo no probaría el conector de verdad. |
| D3 | **Un único conector** por sistema externo, y el lago de datos antes que el procesamiento | Principio de la guía (§3.3). Ningún otro servicio habla con el activo. El dato en bruto queda guardado aunque el procesado falle o cambie. | Que el gemelo se suscriba directamente a `owntracks/#`: duplicaría la validación y saltaría el lago. |
| D4 | **Bus MQTT con Mosquitto** | Ya se usó en el laboratorio de Helsinki: no se cambia de tecnología. Es ligero, tiene QoS y mensajes retenidos (útiles para la recomendación) y es el protocolo nativo de OwnTracks. | NATS: nadie lo conoce en el equipo. HTTP *polling* entre servicios: no permite la suscripción. |
| D5 | **Histórico en SQLite**, con JSONL para el lago | Un activo, unas 8 señales y unos 36 h de uso al año: **unas 1,1 M filas/año, unos 280 MB/año** (§4.5). SQLite no necesita servicio aparte, la copia de seguridad es copiar un fichero y admite consultas por intervalo con índice. | **InfluxDB 2.7** (el del laboratorio): mejor para muchas series y paneles en Grafana, pero añade un servicio, tokens y unos 300 MB de RAM, que no compensan para este volumen. Queda como evolución si se añade una flota. |
| D6 | **Python** para conector, gemelo y modelos | Los modelos ya estaban en Python (NumPy y pandas). La biblioteca estándar basta para la API REST, sin depender de un *framework*. | FastAPI: más cómodo, pero añade dependencias; la API tiene cinco rutas. Node-RED como conector: visual, pero la lógica V/Q/K se prueba mejor con pytest. |
| D7 | **Streamlit** para la IHM | El dashboard ya existía y sirve para todo en un único punto de acceso. La vista 3D se integra como componente HTML. | Grafana: muy bueno para series, pero no para formularios (repostajes, mantenimientos) ni para la simulación de escenarios. |
| D8 | **Docker Compose**, con una imagen para todos los servicios Python | Reproducible en otra máquina con un comando. Una sola imagen reduce el tiempo de construcción y garantiza las mismas versiones (dependencias fijadas). | Una imagen por servicio: más aislado, pero sin beneficio real con un único lenguaje y las mismas dependencias. Kubernetes: desproporcionado. |
| D9 | **Orientación a servicios y propiedad de los datos** | El conector es dueño de `runtime/conector` (lago e histórico), el gemelo de `runtime/gemelo` (viajes, alertas, estado) y el propietario, a través del dashboard, de `datos/`. Nadie escribe en los datos de otro; se leen por API o por el bus. | Una base de datos compartida: más simple, pero acopla los servicios. |
| D10 | **Lazo de retorno por recomendación** (`GD.Z400.recomendacion`) | Convierte la sombra en gemelo. Para una moto, actuar automáticamente no es aceptable: la decisión es del propietario. | Ninguna actuación (sombra digital): no cumpliría el objetivo. Actuar sobre la moto: imposible y peligroso. |
| D11 | **Seguridad**: broker sin acceso anónimo, un usuario por servicio y ACL por topic (escritura solo en lista blanca); Basic auth en HTTP | Aplica la regla mínima de la guía (§4.5.3) a escala de laboratorio. Credenciales en `.env`, fuera del repositorio. | **TLS** en MQTT y HTTP: queda **pendiente** (REQ-0067) porque el broker solo es accesible desde la wifi de casa; es imprescindible antes de exponerlo a Internet. **Keycloak** para roles: desproporcionado con un solo usuario. |
| D12 | **Sincronización horaria**: todo en UTC; reloj del host por NTP (Windows Time); los contenedores heredan el reloj del host | Sin una referencia común no se pueden ordenar los viajes ni medir el retraso (Q). | Un servidor NTP propio: innecesario en un único host. |
| D13 | **Roles**: el propietario es administrador. El dashboard no tiene autenticación porque solo escucha en la red local | Un único usuario real. Los roles están en el broker (usuarios por servicio). | Login en Streamlit: aplazado (plan de sostenimiento) hasta que haya un segundo usuario. |
| D14 | **Simulador** basado en el propio modelo físico | Genera recorridos realistas por rutas reales, en vivo o en diferido, y con anomalías reproducibles para las pruebas. | Repetir una grabación real: llegará con los primeros datos (se añadirá como modo del simulador). |

## 4. Diseño de la arquitectura

### 4.1 Vista por capas

![Figura 2. Arquitectura por capas](figuras/arquitectura.svg)

*Figura 2. Arquitectura por capas y componentes desplegados. Fuente: elaboración propia.*

### 4.2 Elementos de configuración hardware

| HWCI | Descripción | Función |
|---|---|---|
| HW-01 Kawasaki Z400 | Activo físico | — |
| HW-03 Portátil del propietario | Windows 11 con Docker Desktop (WSL 2) | Ejecuta todos los contenedores; punto único de fallo (§5.7) |

### 4.3 Elementos de configuración software

| CSCI / componente | Contenedor | Código | Responsabilidad |
|---|---|---|---|
| BRK · Broker | `mosquitto` | `mosquitto/` | Bus pub/sub; autenticación y ACL; mensajes retenidos |
| CON · Conector | `conector` | `servicios/conector.py`, `gemelo_z400/calidad.py` | Recibe por MQTT y HTTP; lago; normalización V/Q/K; histórico; API de histórico |
| GEM · Servicio del gemelo | `gemelo` | `servicios/gemelo.py` | Viajes; recuperación; recalcula estado, mantenimiento, validación y diagnóstico; publica recomendación y alertas; API |
| MOD-001 · Dinámica y consumo | (librería en `gemelo`, `app`, `simulador`) | `gemelo_z400/dinamica.py`, `ruta.py`, `escenarios.py` | Simulación de rutas y consumo sobre el perfil medido |
| MOD-002 · Desgaste y mantenimiento | (librería) | `gemelo_z400/mantenimiento.py`, `viajes.py` | Factores de uso y fechas previstas |
| MOD-003 · Diagnóstico | (librería) | `gemelo_z400/diagnostico.py`, `validacion.py` | FMECA, consumo anómalo, calidad del sensor |
| MAQ · Maqueta | (datos) | `datos/maqueta.json`, `datos/tags.json`, `static/modelos/` | Estructura jerárquica, catálogo de tags y modelo glTF |
| APP · Dashboard | `app` | `app.py`, `gemelo_z400/vista3d.*` | IHM: estado y recomendaciones, vista 3D, viajes, repostajes, simulación de rutas, registro de mantenimiento |
| SIM · Simulador | `simulador` (perfil `demo`) | `servicios/simulador.py` | Hace de moto: genera los recorridos en formato OwnTracks, con ruido y anomalías |
| INF · Infraestructura | — | `docker-compose.yml`, `Dockerfile`, `herramientas/` | Despliegue, copias de seguridad, pruebas |

### 4.4 Servicios de usuario → componentes

| Capacidad (CONOPS) | Componentes que la implementan |
|---|---|
| SOS-01 Mantenimiento predictivo | MOD-002, GEM, APP, MAQ |
| SOS-02 Recomendación explicada | MOD-003, GEM, BRK, APP |
| SOS-03 Registro y sincronización | APP (escribe `datos/`), GEM (detecta el cambio y recalcula) |
| SOS-04 Diagnóstico FMECA | MOD-003, GEM |
| OPE-01 Viajes automáticos | CON, GEM, MOD-001 |
| OPE-02 Consumo validado | MOD-001, MOD-003 (validación), APP (repostajes) |
| OPE-03 Escenarios | MOD-001, APP |
| OPE-04 Vista 3D | APP, MAQ |
| MON-01 Salud del gemelo | CON, GEM (latidos MQTT, `/api/salud`), INF (healthchecks de Docker) |
| MON-02 Calidad del dato | CON (V/Q/K), GEM (alertas por MQTT y `/api/alertas`) |

### 4.5 Dimensionado

Uso previsto: 1.610 km/año a unos 45 km/h de media, es decir, unas 36 h de conducción al año. OwnTracks en modo *move* en iOS envía hasta una posición por segundo.

- Mensajes: 36 h × 3.600 s = **unos 130.000 mensajes/año** (en el peor caso, a 1 Hz).
- Lago: unos 290 B/mensaje (medido) → **unos 38 MB/año**.
- Histórico: 8 filas por mensaje, unos 246 B/fila con índices (medido en las pruebas) → 1,04 M filas → **unos 255 MB/año**.
- Total: **unos 300 MB/año**. Con el margen ×2 de la guía, 600 MB: cabe de sobra en el portátil (REQ-0066 se fija en 500 MB al uso previsto).
- Cálculo: el análisis de un viaje de 36 km (1.200 posiciones) tarda **0,2 s**; recalcular el estado, menos de 1 s. No hace falta GPU: la vista 3D se dibuja en el navegador.
- Memoria: 4 contenedores Python de unos 100–200 MB cada uno y Mosquitto con menos de 10 MB.

## 5. Concepto de ejecución

### 5.1 Flujo de recogida y almacenamiento de datos

```mermaid
sequenceDiagram
    participant M as iPhone (OwnTracks) / simulador
    participant B as Mosquitto
    participant C as Conector
    participant L as Lago (JSONL)
    participant H as Histórico (SQLite)
    participant G as Gemelo
    M->>B: PUBLISH owntracks/miguel/iphone (location, QoS 1)
    B->>C: entrega (suscrito a owntracks/#)
    C->>L: 1. guarda el mensaje en bruto
    C->>C: 2. normaliza: V, Q (retraso), K (rango, precisión, salto), ts UTC
    C->>H: 3. INSERT OR IGNORE (sin duplicados)
    C->>B: 4. PUBLISH uie/miguel/z400/tags (muestra V/Q/K)
    B->>G: entrega (suscrito a .../tags)
    G->>G: añade la muestra al viaje abierto · alerta si K≠0
```

El conector también acepta los mismos mensajes por HTTP (`POST /owntracks`), que siguen el mismo camino desde el paso 1.

### 5.2 Flujo de cierre de viaje y recomendación (lazo de retorno)

1. Un viaje se cierra si pasan más de 10 min entre posiciones o si no llega ninguna durante `GEMELO_CIERRE_S` (600 s en uso real; 30 s en la demo).
2. El gemelo descarta las posiciones con K≠0 y conserva las de Q=1. Después reconstruye el perfil: distancia, velocidad Doppler del GPS, pendiente en ventanas de 100 m y aceleración lateral.
3. MOD-001 aplica el modelo de fuerzas y de Willans al perfil y obtiene los litros y los indicadores de desgaste por km. Si el viaje coincide con una ruta GPX conocida, simula esa ruta y guarda el tiempo previsto.
4. Se recalculan el odómetro estimado (REQ-0024) y los factores de uso ponderados (REQ-0033). Después, MOD-002 calcula el mantenimiento, la validación del consumo con los repostajes y MOD-003 el diagnóstico FMECA.
5. Se publica `GD.Z400.recomendacion` (retenido) y la lista completa en `.../gd/recomendaciones`. El dashboard la muestra con "Basada en: …".
6. El propietario actúa (por ejemplo, cambia los neumáticos) y registra el mantenimiento en el dashboard. Eso escribe `datos/estado_moto.json`; el gemelo detecta el cambio en menos de 10 s, recalcula y publica la nueva recomendación.

### 5.3 Flujo de alertas e incidencias

Toda muestra con K≠0 genera en el gemelo una alerta de nivel "aviso". La alerta se guarda en `runtime/gemelo/gemelo.sqlite` (tabla `alertas`), se publica en `.../gd/alerta` y se consulta en `GET /api/alertas` del gemelo. Las recomendaciones tienen tres niveles: *cambiar*, *atención* e *información*. Los servicios publican latidos y, si se caen, el broker publica su LWT "caido" en `.../sistema/<servicio>`. Los errores de cada servicio van a la salida estándar con formato tipo syslog y se consultan con `docker compose logs`.

### 5.4 Flujo de arranque y parada

- **Arranque**: `docker compose up -d`. Compose respeta `depends_on: service_healthy`: primero Mosquitto (sano cuando publica con el usuario admin), después el conector (sano cuando responde `/api/salud`), después el gemelo, que al arrancar recupera el histórico (§5.5), y por último el dashboard. `restart: unless-stopped` los relanza tras un reinicio del portátil.
- **Parada**: `docker compose stop` desde un único punto. Docker envía SIGTERM a cada contenedor. Mosquitto conserva los mensajes retenidos en su volumen. Lo que estuviera a medias en un viaje abierto no se pierde, porque está en el histórico y se recupera al arrancar.

### 5.5 Flujo de sincronización tras una caída (resiliencia)

- **Datos que llegan tarde**: si un viaje se envía después de hacerlo (el simulador lo hace en modo diferido), los datos llegan con Q=1 y se incorporan a su viaje según su marca temporal de medida (REQ-0065).
- **Caída del gemelo**: el conector sigue guardando. Al arrancar, el gemelo pide al conector `GET /api/historico?desde_recepcion=<marca>`, donde la marca es la hora de recepción de lo último que procesó, y reconstruye los viajes (REQ-0025, probado en `test_integracion.py`).
- **Caída del broker**: los clientes reconectan solos (de 1 a 30 s); por HTTP, el conector sigue recibiendo y guardando en el lago y el histórico.

### 5.6 Flujo de sincronización de modelos y de la maqueta

Los modelos, la ficha técnica, la maqueta y el catálogo de tags se versionan en git. Una versión nueva se prueba con `pytest`, se construye con `docker compose build` y se despliega con `docker compose up -d`. El gemelo relee la ficha y el estado en cada recálculo, y el conector carga el catálogo de tags al arrancar.

### 5.7 Actualizaciones (DevOps), instancias y punto único de fallo

- **Entornos**: *desarrollo* es la carpeta del repositorio con `pytest` y los servicios lanzados con Python. *Producción* es el despliegue con Compose en el portátil, con `runtime/` propio. Hay una única instancia; la del móvil (OwnTracks) funciona desconectada.
- **Punto único de fallo**: el portátil. Si falla, se pierde el servicio, pero no los datos del móvil (que los guarda). Recuperación: en otra máquina con Docker, `git clone`, `docker compose up -d --build` y `python herramientas/copia_seguridad.py restaurar <zip>`.

## 6. Diseño de interfaces

### 6.1 Interfaces externas

| Interfaz | Sentido | Protocolo | Información | Especificación |
|---|---|---|---|---|
| IE-01 Móvil → Conector | Entrada | MQTT 3.1.1 (`owntracks/<u>/<d>`) o HTTP POST `/owntracks` | `location`: lat, lon, alt, vel, cog, acc, batt, tst | `04_especificacion_interfaces.md` §3 |
| IE-02 Simulador → Conector | Entrada | MQTT (`uie/<u>/z400/telemetry`) o HTTP | Igual que IE-01 | Ídem |
| IE-03 Gemelo → Propietario | Salida | Web (Streamlit) y MQTT `.../gd/recomendacion` (OwnTracks u otro cliente MQTT) | Recomendación, alertas, estado | Ídem §5 |
| IE-04 Propietario → Gemelo | Entrada | Formularios web → `datos/*.json/csv` | Repostajes y mantenimientos | Ídem §5.3 |
| IE-05 OSRM / Open-Meteo → herramienta de rutas | Entrada (fuera de línea) | HTTPS REST | Trazado, velocidad estimada, altitud | `herramientas/crear_ruta_samil_oia.py` |

### 6.2 Interfaces internas

| Interfaz | De → a | Mecanismo | Contenido |
|---|---|---|---|
| II-01 | CON → bus | MQTT `uie/<u>/z400/tags` QoS 1 | Muestra V/Q/K (una por posición) |
| II-02 | GEM → CON | REST `GET /api/historico` | Recuperación de muestras |
| II-03 | (retirada) | — | La pestaña de telemetría en vivo se retiró el 08/12/2026; la API del conector sigue disponible para consultas y para el gemelo |
| II-04 | APP → GEM | REST `/api/estado`, `/api/viajes`, `/api/viaje` | Estado, recomendaciones y viajes |
| II-05 | GEM → bus | MQTT `.../gd/recomendacion` (retenido), `.../gd/recomendaciones`, `.../gd/alerta`, `.../gd/viaje` | Lazo de retorno y eventos |
| II-06 | Todos → bus | MQTT `.../sistema/<servicio>` (retenido, LWT) | Latidos |
| II-07 | APP → GEM | Ficheros en `datos/` (el gemelo solo lee) | Entradas del propietario |

## 7. Asignación de requisitos (requisito → componente)

| Componente | Requisitos |
|---|---|
| CON | REQ-0002, 0003, 0010–0018, 0062, 0065, 0066, 0067 |
| GEM | REQ-0020–0022, 0024–0026, 0033, 0040–0042, 0044, 0062, 0065, 0071 |
| MOD-001/002/003 | REQ-0023, 0030–0035, 0041, 0043 |
| APP | REQ-0050–0053, 0071 |
| BRK | REQ-0061 |
| SIM | REQ-0003 |
| INF | REQ-0060, 0063, 0064, 0070 |

## 8. Notas y acrónimos

CSCI/HWCI: elemento de configuración software/hardware. LWT: último deseo MQTT. QoS: calidad de servicio MQTT. WAL: *write-ahead log* de SQLite (permite leer mientras se escribe). Las versiones de terceros están fijadas en `requirements.txt` (NumPy 2.5.3, pandas 3.0.5, Streamlit 1.68.0, Plotly 7.2.0, paho-mqtt 2.2.0) y en `docker-compose.yml` (Mosquitto 2.0.20, Python 3.12-slim).
