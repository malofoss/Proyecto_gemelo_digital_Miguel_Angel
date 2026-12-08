# Gemelo digital · Kawasaki Z400 (2020)

## Cómo ejecutarlo

### Opción 1: con Docker (recomendada)

Requisito: tener **Docker Desktop** instalado y abierto (en Windows, con WSL 2).

**En Windows**, haz doble clic en `arrancar_con_docker.bat`. El script crea el fichero `.env` si no existe, construye la imagen, arranca todo y abre el panel en el navegador: <http://localhost:8501>. La primera vez tarda unos minutos.

**Desde la terminal** (cualquier sistema):

```powershell
copy .env.example .env          # solo la primera vez (en Linux/Mac: cp .env.example .env)
docker compose up -d --build    # arranca servidor de mensajes, conector, gemelo y panel, en orden
```

- Panel web: <http://localhost:8501>
- Parar: `docker compose stop`
- Ver qué está pasando: `docker compose logs -f gemelo`

**Simular una salida en moto** (el simulador genera un recorrido y se lo envía al gemelo):

```powershell
docker compose --profile demo run --rm simulador --modo vivo --factor 10 --hasta-km 8 --anomalias
```

El viaje aparece en la pestaña "Viajes" unos segundos después de terminar.

### Opción 2: sin Docker

Requisito: **Python 3.13** instalado (en Windows, con el lanzador `py`).

1. Doble clic en `arrancar_sin_docker.bat`. La primera vez crea el entorno de Python e instala las dependencias (tarda unos minutos). Después arranca todo y deja el panel en <http://localhost:8501>.
2. Para simular una salida, doble clic en `simular_salida.bat`.
3. Para parar, cierra las ventanas que se han abierto.

### Pruebas automáticas

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests                 # 35 pruebas, incluida la de principio a fin
```

## Qué es

Gemelo digital de mi moto, una Kawasaki Z400 matriculada el 15/12/2020, hecho para la asignatura *Empresa Inteligente y Gemelos Digitales* (UIE). Sirve para tres cosas: **llevar al día el mantenimiento**, **ver las rutas que he hecho** y **predecir las rutas que voy a hacer**.

Los recorridos los genera un simulador de la moto; los mantenimientos y repostajes los registro yo en el panel. El gemelo:

1. **Guarda y comprueba** cada dato: copia en bruto, histórico con valor, calidad y coherencia (V/Q/K) y hora UTC.
2. **Reconstruye los viajes** y, con un **modelo físico** de la moto, estima la gasolina y cuánto trabajan neumáticos, frenos y cadena.
3. **Predice el mantenimiento** de 11 piezas por kilómetros y por tiempo, y **diagnostica** averías posibles (FMECA).
4. **Recomienda** qué hacer, antes de cuándo y por qué: es el lazo de retorno que lo hace gemelo y no sombra.
5. Permite **simular rutas** (estilo de conducción, lluvia, pasajero) y tiene una **vista 3D giratoria** con cada pieza, su desgaste y cuándo cambiarla.

Nivel de madurez: **3 (predictivo)** con lazo de retorno por recomendación. Documentación completa en [`docs/`](docs/README.md). Conectar el GPS del móvil queda como trabajo futuro.

## Copias de seguridad

```powershell
python herramientas\copia_seguridad.py crear                 # copias/gemelo_AAAAMMDD-HHMMSS.zip (datos/ y runtime/)
python herramientas\copia_seguridad.py restaurar copias\gemelo_....zip   # con los servicios parados
```

## Estructura

| Ruta | Qué es |
|---|---|
| `docker-compose.yml`, `Dockerfile`, `.env.example` | Despliegue completo con un comando |
| `mosquitto/` | Configuración del broker: sin anónimos, usuarios y ACL por topic |
| `servicios/conector.py` | Conector: MQTT (`owntracks/#`, `.../telemetry`) y HTTP (`/owntracks`) → lago → V/Q/K → histórico → bus |
| `servicios/gemelo.py` | Servicio del gemelo: viajes, mantenimiento, validación, diagnóstico, recomendación y alertas |
| `servicios/simulador.py` | Simulador del activo (ruta → telemetría OwnTracks con ruido y anomalías) |
| `servicios/comun.py` | MQTT con credenciales y LWT, latidos, API REST mínima |
| `gemelo_z400/dinamica.py` | MOD-001: modelo físico y de consumo (ruta simulada o perfil GPS medido) |
| `gemelo_z400/mantenimiento.py` | MOD-002: desgaste y mantenimiento predictivo |
| `gemelo_z400/diagnostico.py` | MOD-003: FMECA y recomendaciones |
| `gemelo_z400/viajes.py` | De muestras GPS a viajes analizados |
| `gemelo_z400/validacion.py` | Calibración y validación con repostajes; error del tiempo de ruta |
| `gemelo_z400/calidad.py` | Reglas V/Q/K y marca temporal UTC |
| `gemelo_z400/catalogo.py` | Lectura del catálogo de tags y de la maqueta |
| `gemelo_z400/ruta.py`, `escenarios.py`, `gemelo.py`, `vista3d.*` | Rutas (GPX y sintéticas), escenarios, núcleo del gemelo y visor 3D |
| `app.py` | Dashboard en Streamlit |
| `datos/` | Ficha técnica, estado de la moto, historial, repostajes, **maqueta** (`maqueta.json`), **catálogo de tags** (`tags.json`) y rutas GPX |
| `runtime/` (no versionado) | `conector/` (lago JSONL e histórico SQLite) y `gemelo/` (viajes, alertas, estado) |
| `tests/` | Pruebas unitarias y de integración (pytest) |
| `herramientas/` | Copias de seguridad y generación de la ruta Samil–Oia |
| `docs/` | Entregables: CONOPS, requisitos, diseño, interfaces, maqueta, fichas de modelo, verificación y sostenimiento |

## Modelo

**Dinámica longitudinal.** El modelo calcula la fuerza necesaria en la rueda:

F = m·a·1,05 + ½·ρ·CdA·v² + Crr·m·g·cos θ + m·g·sin θ

El perfil de velocidad sale de los límites de la vía, de la velocidad máxima en curva (v = √(g·tan φ_max·R)) y de dos pasadas:
- hacia atrás, para las frenadas;
- hacia delante, para las aceleraciones, limitadas por el piloto, el par del motor y la adherencia.

**Consumo.** Se usa un modelo de líneas de Willans:

P_combustible = (P_motor + P_rozamiento(rpm)) / η_ind

El rozamiento interno sigue la correlación de Heywood. Al retener hay corte de inyección. Después, un **factor de calibración** ajusta el modelo para que la ruta de referencia (ruta tipo Vigo, estilo normal, seco, solo) dé el consumo medio real de la moto.

**Sobre los viajes reales.** El mismo modelo de fuerzas y de consumo se aplica al perfil de velocidad y pendiente que mide el GPS (`consumo_perfil`). Como el GPS no ve la marcha, el régimen al que cambia el piloto se estima por lo fuerte que acelera (percentil 95 de la aceleración). Con muestreo ≤ 2 s, el error frente a la simulación es del −3 % al −7 % en litros y menor del 1 % en km (ficha MOD-001).

**Desgaste.** Cada componente se evalúa por kilómetros y por tiempo, y cuenta el mayor de los dos. Los kilómetros se multiplican por un factor de uso que sale de la simulación:
- neumáticos: trabajo longitudinal y lateral por km;
- frenos: energía disipada por km;
- cadena: trabajo de tracción por km, multiplicado por 1,6 con lluvia.

## Supuestos (a verificar)

- Relaciones de cambio, curva de par, CdA y Crr: valores de la plataforma Ninja 400/Z400 y de la literatura.
- Intervalos de mantenimiento: orientativos, hay que contrastarlos con el manual.
- El km del cambio de aceite de mayo de 2026 (8.800 km) es una estimación.
- Líquido de frenos (2024) y refrigerante (2023): cambiados en la revisión anual; día y km estimados.
- La ruta predeterminada es real: **Samil → Oia por la costa**, unos 35,6 km por PO-325, Panxón y PO-552 (Baiona), con los mismos puntos intermedios que la ruta de Google Maps de referencia. La genera `herramientas/crear_ruta_samil_oia.py`:
  - el trazado sale de OSRM (OpenStreetMap) y la altitud de Open-Meteo;
  - la velocidad de referencia de cada tramo es la que estima OSRM, redondeada a 30/40/50/70 km/h;
  - en las 50 rotondas, giros y cruces de la ruta se baja a 25 km/h.

  Son aproximaciones, no los límites legales exactos de la DGT. Las rutas sintéticas siguen disponibles, y la de Vigo es la referencia para calibrar el consumo.
