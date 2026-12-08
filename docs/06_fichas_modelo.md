# Fichas de modelo · Gemelo Z400

Versión 1.0 · 08/12/2026 · Plantilla del anexo 10.3 de la guía.

## 0. Jerarquía de modelos

| Nivel | Modelo | Qué representa | Servicio que lo justifica |
|---|---|---|---|
| 1 · activo completo | **MOD-003** Diagnóstico y recomendación | Plan de acciones de la moto, priorizado por riesgo | SOS-02, SOS-04 |
| 2 · sistema | **MOD-001** Dinámica longitudinal y consumo | Moto + piloto + transmisión + motor en una ruta o un perfil medido | OPE-01, OPE-02, OPE-03 |
| 3 · equipo | **MOD-002** Desgaste y mantenimiento | Cada componente sustituible (neumáticos, pastillas, kit…) | SOS-01 |

MOD-003 compone las salidas de MOD-002 (estado de cada equipo) y de MOD-001 (consumo previsto frente al real). A su vez, MOD-002 usa los indicadores de trabajo por km de MOD-001.

Todos se ejecutan en el *backend* (servicio `gemelo`) y se versionan con git. Están encapsulados como paquete Python (`gemelo_z400`) con funciones de entradas, salidas y parámetros explícitos, y el servicio los expone por la API REST (`/api/estado`). Es el equivalente en Python a una FMU, tal como permite la guía (§4.7.5).

---

## MOD-001 · Dinámica longitudinal y consumo · v1.2

| Campo | Contenido |
|---|---|
| **Nivel** | 2 (sistema) · comportamiento |
| **Propósito y servicio** | ¿Cuánta gasolina gasta la moto y cuánto trabajan sus componentes en una ruta (simulación) o en un viaje real (perfil GPS)? Da servicio a OPE-01 (litros por viaje), OPE-02 (consumo validado), OPE-03 (escenarios) y a MOD-002 (indicadores de trabajo). |
| **Tipo** | Físico (fuerzas longitudinales y modelo de motor de líneas de Willans) con un factor de calibración |
| **Código** | `gemelo_z400/dinamica.py` (`simular`, `consumo_perfil`), `ruta.py`, `escenarios.py`, `viajes.py` (`analizar`) |

**Entradas**

| Tipo | Entrada | Unidad | Origen |
|---|---|---|---|
| Parámetro | Masa en orden de marcha 167 · piloto 75 · pasajero 70 | kg | Ficha técnica / escenario |
| Parámetro | CdA 0,50 · Crr 0,018 · ρ 1,20 | m² · – · kg/m³ | Literatura (Cossalter), **verificar** |
| Parámetro | Curva de par (13 puntos), primaria 2,029, final 2,929, 6 marchas, η transmisión 0,90 | Nm · – | Ficha técnica, **verificar** |
| Parámetro | η indicado 0,33 · rozamiento Heywood fmep = 97 + 15N + 5N² kPa | – | Literatura |
| Variable (simulación) | Ruta: distancia, cota, radio de curva, límite por punto (GPX con `<vlim>`) | m, m/s | `datos/rutas/*.gpx` |
| Variable (perfil real) | Tiempo, velocidad, posición y altitud de cada fijación | s, km/h, grados, m | Tags `Z400.GPS.velocidad`, `latitud`, `longitud`, `altitud` (K=0) |

**Salidas**

| Salida | Unidad | Publicación |
|---|---|---|
| Litros por viaje (`litros_estimados`) y km/L | L, km/L | `.../gd/viaje`, `/api/viajes` |
| Energía de frenado, trabajo de tracción y trabajo de neumático por km | kJ/km | Entrada de MOD-002 (factores de uso) |
| Telemetría simulada: velocidad, marcha, rpm, inclinación, potencia | km/h, –, rpm, grados, kW | Panel (simulación, 3D) |
| Tiempo previsto de una ruta conocida | min | `tiempo_simulado_min` |

**Lógica de operación.** En simulación:

1. El perfil de velocidad sale del límite de la vía y de la velocidad máxima en curva, v = √(μ_lat·g·R).
2. Una pasada hacia atrás calcula las frenadas.
3. Una pasada hacia delante calcula las aceleraciones, limitadas por el piloto, el par y la adherencia.

Sobre un perfil medido, el perfil viene dado: se remuestrea a una posición cada 2 s como mínimo, se suavizan las posiciones en una ventana de 5 s y la pendiente se calcula en ventanas de 100 m.

En los dos casos, la fuerza en rueda es F = m·a·1,05 + ½ρCdA·v² + Crr·m·g·cos θ + m·g·sin θ. La marcha se elige con la regla del piloto (cambia a `rpm_cambio`). Con el motor empujando, el combustible es P_comb = (P_motor + P_roz(rpm)) / η_ind; al retener, hay corte de inyección por encima de 2.000 rpm; parado, ralentí. Como **el GPS no ve la marcha**, en los viajes reales `rpm_cambio` se estima del percentil 95 de la aceleración positiva (1,3 → 4.000 rpm; 1,9 → 5.500; 3,0 → 9.000), un valor calibrado con el simulador.

**Rangos**

| Rango | Definición |
|---|---|
| Validado | Muestreo GPS ≤ 2 s; velocidades de 0 a 120 km/h; pendientes ±15 %; asfalto seco o mojado; estilos de tranquilo a agresivo (en simulación) |
| Nominal | Consumo de 3 a 7 L/100 km; aceleración p95 de 1 a 3,5 m/s² |
| Criterio de aviso | Viaje con muestreo medio > 2,5 s, o aceleración p95 fuera del rango nominal (se marcará en una versión futura) |
| Criterio de alarma | Consumo real de un intervalo de repostaje > 15 % sobre el previsto → FM-07 (MOD-003) |

**Calibración**

- *Inicial (25/11/2026)*: un solo punto de carga, el consumo medio del cuadro (20,8 km/L con 9.559 km), en la ruta tipo de Vigo con estilo normal, seco y sin carga. Factor = 26,13 / 20,8 = **1,256**. El modelo sin calibrar consume un 20 % menos de lo real, algo razonable porque no incluye arranques en frío, ralentís largos ni la mezcla enriquecida en transitorios.
- *Con repostajes (procedimiento, `gemelo_z400/validacion.py`)*: en cada intervalo entre dos llenos con al menos un 60 % de cobertura GPS, el factor = Σ litros reales / Σ litros del modelo sin calibrar, usando la **primera mitad** (orden cronológico) de los intervalos. Es un **factor adaptativo** (guía §4.7.4) que se recalcula solo con cada repostaje nuevo.

**Validación**

| Prueba | Datos | Métrica | Resultado |
|---|---|---|---|
| V1 Consumo con repostajes | Segunda mitad de los intervalos, no usados para calibrar | MAE en km/L y error medio en litros | **Pendiente de datos reales**: hacen falta al menos 3 repostajes llenos con viajes GPS entre ellos (objetivo MAE < 1,5 km/L, REQ-0031). El procedimiento está implementado y probado (`test_validacion.py`). |
| V2 Tiempo de ruta | Viajes GPS por una ruta GPX conocida frente a la simulación | MAE en min | Pendiente con datos reales. Con el simulador: 0,05 min (comprueba la cadena; no es una validación independiente). |
| V3 Consistencia del modelo sobre perfil (verificación) | Perfil exacto de la simulación | Error relativo en litros | < 3 % (`test_modelos.py`) |
| V4 Sensibilidad al GPS (análisis de errores) | Telemetría simulada con ruido realista (±5 m, ±1 km/h) a 1, 2 y 5 s, en tres estilos | Error frente a la simulación sin ruido | Tabla siguiente |

| Estilo | Muestreo | rpm cambio estimado | Litros | Frenado | Tracción | Neumático | km |
|---|---|---|---|---|---|---|---|
| tranquilo | 1 s | 4.222 | −3,9 % | −9 % | +6 % | +8 % | −0,7 % |
| tranquilo | 2 s | 4.222 | −4,1 % | −10 % | +5 % | +7 % | −0,7 % |
| tranquilo | 5 s | 4.000 | −3,3 % | −11 % | +8 % | −18 % | −0,5 % |
| normal | 1 s | 5.641 | −3,5 % | −14 % | +4 % | +2 % | −0,8 % |
| normal | 2 s | 5.641 | −4,2 % | −23 % | +4 % | +2 % | −0,8 % |
| normal | 5 s | 4.396 | −11,9 % | −21 % | +4 % | −22 % | −0,6 % |
| agresivo | 1 s | 9.000 | −6,6 % | −37 % | +1 % | −4 % | −1,0 % |
| agresivo | 2 s | 8.801 | −6,3 % | −33 % | +2 % | −4 % | −1,0 % |
| agresivo | 5 s | 6.030 | −33,9 % | −43 % | −1 % | −26 % | −0,8 % |

*Tabla 1. Error del modelo sobre el perfil GPS frente a la simulación sin ruido (ruta Samil–Oia, 35,6 km). Fuente: elaboración propia con el simulador del activo.*

**Análisis de errores y límites de validez**

- La **distancia** es robusta (< 1 %) con cualquier muestreo.
- Los **litros** tienen un sesgo sistemático de −3 % a −7 % dentro del rango validado. Es constante, así que el factor de calibración de los repostajes lo absorbe. Con muestreo de 5 s, el estilo deja de reconocerse: la aceleración p95 se aplana y en estilo agresivo el error llega al −34 %. Por eso el rango validado es de ≤ 2 s.
- La **energía de frenado** se infravalora hasta un 37 %: las frenadas cortas caen entre dos muestras y la retención del motor depende de la marcha, que se estima. El factor de pastillas es, por tanto, conservador hacia el lado optimista. Mitigación: los intervalos de las pastillas son largos (20.000–25.000 km) y la revisión anual las mira igualmente.
- **Primera versión del estimador de estilo**: sin él, el error del estilo agresivo era del −32 % incluso a 2 s. Ese error salió en el análisis V4 y obligó a añadir la estimación de `rpm_cambio` (cambio documentado en el commit cf93a51).
- **Lo que el modelo no ve**: viento, presión de neumáticos, temperatura del motor, gasolina de distinto octanaje, tráfico. Todo eso queda dentro del factor de calibración y es lo que FM-07 intenta detectar cuando se desvía.

**Ejecución.** Casi real: al cerrar cada viaje. Un viaje de 36 km se analiza en unos 0,2 s; la simulación de una ruta tarda menos de 1 s. Recursos: una CPU, menos de 100 MB.

**Revalidación.** Cada 3 repostajes llenos (automática); al cambiar neumáticos, kit de transmisión o escape; si el error de validación supera 1,5 km/L; si cambia el piloto habitual o la carga (pasajero).

---

## MOD-002 · Desgaste y mantenimiento predictivo · v1.1

| Campo | Contenido |
|---|---|
| **Nivel** | 3 (equipo) · comportamiento (vida útil restante) |
| **Propósito y servicio** | ¿Cuánta vida le queda a cada componente y cuándo hay que cambiarlo? Servicio SOS-01; alimenta a MOD-003. |
| **Tipo** | Analítico (intervalos del fabricante y del mercado) corregido con datos (factor de uso medido) |
| **Código** | `gemelo_z400/mantenimiento.py`; factores en `servicios/gemelo.py` (`recalcular`) |

**Entradas.** Parámetros: los intervalos en km y meses de los 11 componentes (`ficha_tecnica.json → mantenimiento`, **verificar** con el manual) y el aviso de neumático a 60 meses. Variables: la fecha y los km del último cambio de cada componente (`estado_moto.json`, el elemento de la maqueta), el odómetro estimado (lectura + km GPS), los km anuales, y los factores de uso de neumático, frenos y cadena (media ponderada por km de los viajes GPS, a partir de 20 km acumulados).

**Salidas.** Por componente: desgaste (%), motivo (km, tiempo o edad), nivel (ok, atención ≥ 80 %, cambiar ≥ 100 %, sin datos), fecha y km previstos del cambio. Se publican en `/api/estado` y el panel las muestra.

**Lógica.** Desgaste por km = km desde el cambio × factor de uso / intervalo de km. Desgaste por tiempo = meses / intervalo de meses. Cuenta el mayor de los dos. Fecha prevista = la primera entre agotar los km (al ritmo de km anuales) y agotar el tiempo. Factor de uso = indicador del viaje / indicador de referencia (ruta tipo de Vigo, estilo normal): trabajo de neumático (|m·a| + m·a_lat por km), energía de frenado por km y trabajo de tracción por km (×1,6 con lluvia en simulación).

**Rangos.** Validado: factores de uso entre 0,5 y 2. Nominal: entre 0,8 y 1,3. Aviso: componente ≥ 80 % o neumático con más de 60 meses. Alarma: ≥ 100 %.

**Calibración.** Intervalos de catálogo (orientativos, pendientes de verificar con la tabla de mantenimiento periódico del manual de la Z400). La conducción real calibra el factor de uso.

**Validación.** **Pendiente** y difícil con este horizonte: el desgaste real se mide al cambiar un componente. Método previsto: medir la profundidad del dibujo de los neumáticos (en mm, con un medidor) en cada revisión anual y en el cambio, y compararla con el desgaste previsto. La métrica será el error absoluto en puntos porcentuales. Hoy se verifica la lógica (tests) y la coherencia física (el estilo agresivo desgasta más: `test_modelos.py`).

**Ejecución.** En cada recálculo del gemelo (al cerrar un viaje, al cambiar `datos/` y cada hora). Menos de 50 ms.

**Revalidación.** En cada cambio de componente (se compara la vida real con la prevista) y si cambian los intervalos del manual.

---

## MOD-003 · Diagnóstico FMECA y recomendación · v1.0

| Campo | Contenido |
|---|---|
| **Nivel** | 1 (activo completo) · diagnóstico (reglas) |
| **Propósito y servicio** | ¿Qué modo de fallo está activo, qué debe hacer el propietario y por qué? Servicio SOS-02 y SOS-04; produce el lazo de retorno `GD.Z400.recomendacion`. |
| **Tipo** | Reglas sobre una tabla FMECA |
| **Código** | `gemelo_z400/diagnostico.py`, `gemelo_z400/validacion.py` |

**Tabla FMECA** (S, O, D de 1 a 10; NPR = S·O·D)

| Id | Elemento | Modo de fallo | Efecto | Señal o dato que lo delata | S | O | D | NPR |
|---|---|---|---|---|---|---|---|---|
| FM-01 | Z400.RUEDAS.NEU_* | Goma envejecida | Menos agarre, sobre todo en mojado | Fecha de montaje frente a 5 y 6 años | 8 | 6 | 3 | 144 |
| FM-02 | Z400.RUEDAS.NEU_* | Banda gastada | Menos agarre, aquaplaning | km × factor de neumático | 8 | 5 | 4 | 160 |
| FM-03 | Z400.FRENOS.PAST_* | Pastillas gastadas | Más distancia de frenado | km × factor de frenos | 9 | 3 | 4 | 108 |
| FM-04 | Z400.FRENOS.LIQUIDO | Líquido con humedad | Fading, tacto esponjoso | Meses desde el cambio (24) | 9 | 5 | 7 | 315 |
| FM-05 | Z400.TRANS.KIT | Cadena estirada | Tirones, salto de cadena | km × factor de cadena | 7 | 4 | 4 | 112 |
| FM-06 | Z400.MOTOR.ACEITE | Aceite degradado | Más desgaste del motor | Meses o km desde el cambio | 6 | 5 | 3 | 90 |
| FM-07 | Z400 | Consumo anómalo | Gasto y avería incipiente | Real > previsto + 15 % (repostajes y MOD-001) | 5 | 4 | 5 | 100 |
| FM-08 | Z400.SENS.MOVIL | GPS poco fiable | km y desgaste mal estimados | > 10 % de muestras con K≠0 en el viaje | 4 | 4 | 2 | 32 |
| FM-09 | Z400.SENS.MOVIL | Batería baja en ruta | Pérdida de datos | `Z400.MOVIL.bateria` < 20 % | 3 | 4 | 2 | 24 |
| FM-10 | Líquidos | Sin registro de mantenimiento | No se puede predecir | Componente sin fecha | 5 | 6 | 8 | 240 |

*Tabla 2. FMECA del gemelo Z400. Fuente: elaboración propia.*

**Entradas.** Salidas de MOD-002, validación del consumo (intervalos y anomalías), calidad y batería del último viaje y la fecha de hoy.

**Salidas.** Una lista de modos activos con nivel, acción, elemento, NPR, fecha límite, días restantes y "basado en". La primera es `GD.Z400.recomendacion` (MQTT retenido, ≤ 255 caracteres).

**Lógica.** Cada regla se activa con su condición (tabla). Orden: nivel (cambiar > atención > información), después lo que vence en menos de 30 días y después el NPR. FM-07 usa la **estimación por diferencia** de la guía (§4.7.4): la desviación entre el consumo real y el previsto para esa conducción concreta revela una degradación que no se mide directamente (presión de neumáticos, cadena, freno que roza, filtro).

**Rangos.** No aplica: son reglas binarias con umbrales explícitos (80 %, 100 %, 60/72 meses, 15 %, 10 %, 20 %).

**Calibración.** Valores S, O y D asignados por criterio propio con la experiencia de uso de la moto y la literatura de mantenimiento; revisables con el taller.

**Validación.** Verificación de las reglas con tests (`test_diagnostico.py`). La validación de utilidad será la confirmación del propietario y el taller en cada recomendación ejecutada: se anotará en el historial si la recomendación era acertada (métrica: % de recomendaciones confirmadas). Hoy: FM-01 (neumáticos de 6 años) coincide con la recomendación habitual de los fabricantes de neumáticos.

**Ejecución.** En cada recálculo; menos de 10 ms.

**Revalidación.** Al cambiar la FMECA, los intervalos o tras cada recomendación que el taller no confirme.
