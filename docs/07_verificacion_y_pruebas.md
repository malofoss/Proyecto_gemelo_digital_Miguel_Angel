# Matriz de verificación e informe de pruebas · Gemelo Z400

Versión 1.0 · 08/12/2026 · Ejecución de referencia: `pytest` del 08/12/2026: **35 pruebas superadas de 35** (41 s), Python 3.13, Linux.

## 1. Niveles de prueba

| Nivel | Qué cubre | Cómo se ejecuta | Dónde |
|---|---|---|---|
| Unitarias | Calidad V/Q/K, conector, viajes, modelos, validación, diagnóstico | `python -m pytest tests -k "not integracion"` | Desarrollo |
| Integración | Broker + conector + gemelo como procesos reales; recuperación tras caída; latencias | `python -m pytest tests/test_integracion.py` (broker amqtt en Python, sin Docker) | Desarrollo |
| Aceptación en fábrica (FAT) | Sistema completo en Docker con el simulador del activo y anomalías provocadas | Procedimiento §4 (`docker compose …`) | Portátil y una segunda máquina · **ejecutada** |

## 2. Matriz de verificación

Método: D demostración · T test · A análisis · I inspección. Lugar: Des desarrollo · FAT · Act con la moto. Resultado: ✅ superado · ⏳ pendiente · ⚠️ superado con reservas.

| Requisito | Método | Lugar | Prueba o evidencia | Resultado |
|---|---|---|---|---|
| REQ-0002 HTTP con autenticación | T | Des | `test_conector::test_http_owntracks_exige_credenciales`, `test_lista_de_mensajes_http` | ✅ |
| REQ-0003 Telemetría del simulador | T | Des | `test_integracion::test_extremo_a_extremo` | ✅ |
| REQ-0010 Lago antes que procesamiento | T | Des | `test_conector::test_lago_guarda_en_bruto_incluso_si_no_es_json` | ✅ |
| REQ-0011 V/Q/K + UTC | I, T | Des | `test_calidad::test_marca_temporal_utc_y_campos_vqk`; inspección del esquema del histórico | ✅ |
| REQ-0012 Q=1 diferido | T | Des | `test_calidad::test_q1_si_llega_diferido` | ✅ |
| REQ-0013 K=30/40 y K=1 | T | Des | `test_calidad::test_fuera_de_rango_con_margen`, `test_campo_ausente_no_inicializado` | ✅ |
| REQ-0014 K=20 precisión | T | Des | `test_calidad::test_precision_mala_invalida_la_posicion` | ✅ |
| REQ-0015 K=50 salto o futuro | T | Des | `test_calidad::test_salto_imposible_y_futuro` | ✅ |
| REQ-0016 Sin duplicados | T | Des | `test_conector::test_duplicados_no_se_repiten_en_el_historico` | ✅ |
| REQ-0017 Bus < 1 s | T | Des | `test_integracion` (5 medidas): máximo ≤ 0,50 s (resolución de la medida: 0,5 s) | ✅ |
| REQ-0018 Histórico por API | T | Des | `test_conector::test_consulta_historico_por_tag_e_intervalo`; recuperación por `desde_recepcion` en `test_integracion` | ✅ |
| REQ-0020 Cierre de viaje y tramos mínimos | T, I | Des | `test_viajes::test_segmentacion_por_hueco`; cierre por inactividad en `test_integracion`; `KM_MIN` y `PUNTOS_MIN` en `servicios/gemelo.py` | ✅ |
| REQ-0022 km con error < 2 % | T | Des | `test_viajes::test_km_y_tiempo_del_viaje`, `test_rango_validado_*` (−0,5 % a −1,0 %) | ✅ |
| REQ-0023 Litros sobre perfil | T | Des | `test_modelos::test_modelo_sobre_perfil_medido_coincide_con_la_simulacion` (< 3 %) | ✅ |
| REQ-0024 Odómetro estimado | T | Des | `test_integracion` + inspección de `/api/estado` (9.559 + 35,7 = 9.595 km) | ✅ |
| REQ-0025 Recuperación | T | Des | `test_integracion` (gemelo parado durante un viaje diferido; al arrancar hay 2 viajes) | ✅ |
| REQ-0026 Solo K=0, Q=1 sí | T | Des | `test_viajes::test_anomalias_se_descartan`; `test_integracion` (viaje con `diferidos` > 0) | ✅ |
| REQ-0030 Calibración 20,8 ± 0,1 | T | Des | `test_modelos::test_calibracion_reproduce_el_consumo_del_cuadro` | ✅ |
| REQ-0031 Validación con repostajes | A | Act | Procedimiento probado con datos sintéticos (`test_validacion::*`); **sin repostajes reales todavía** | ⏳ |
| REQ-0032 Tiempo de ruta < 10 % | A | Des | `test_viajes::test_km_y_tiempo_del_viaje` (simulador) | ⚠️ (solo con el simulador) |
| REQ-0033 Factores de uso | T | Des | `test_integracion` + `/api/estado` (`fuente_factores` = "medidos en N viajes GPS") | ✅ |
| REQ-0034 Consumo anómalo | T | Des | `test_validacion::test_consumo_anomalo`, `test_diagnostico::test_consumo_anomalo_activa_fm07` | ✅ |
| REQ-0040 Recomendación retenida | T | Des | `test_integracion` (`.../gd/recomendacion` con `t = GD.Z400.recomendacion`) | ✅ |
| REQ-0041 Recomendación explicada | I, T | Des | `test_diagnostico::test_cada_recomendacion_explica_su_base` | ✅ |
| REQ-0042 Alerta < 2 s | T | Des | `test_integracion`: máximo ≤ 0,50 s | ✅ |
| REQ-0043 Orden de recomendaciones | T | Des | `test_diagnostico::test_neumaticos_de_seis_anos_primero` | ✅ |
| REQ-0044 Recálculo al cambiar datos | D | Des | Registrar un repostaje en el panel → el estado cambia en ≤ 10 s (bucle de 5 s) | ✅ |
| REQ-0050 Dashboard único | D | Des | Prueba del panel con `streamlit.testing` (0 excepciones, con servicios y sin ellos); revisión visual en FAT. La pestaña de telemetría en vivo se retiró el 08/12/2026: con la moto aún sin conectar solo mostraba datos del simulador | ✅ |
| REQ-0051 Registros | D | Des | Formularios de mantenimiento y de repostaje | ✅ |
| REQ-0052 Modo local | T | Des | `streamlit.testing` con los servicios parados: el panel indica "no responden" y calcula en local | ✅ |
| REQ-0060 Compose ordenado | D | FAT | 08/12/2026: `docker compose up -d --build` en el portátil (Windows 11, Docker Desktop) con `arrancar_con_docker.bat`; los 4 servicios arrancan en orden y el dashboard muestra el estado y los datos migrados. Repetido en una segunda máquina con Docker | ✅ |
| REQ-0061 Broker sin anónimos y con ACL | I | Des | `mosquitto/mosquitto.conf` (`allow_anonymous false`), `mosquitto/acl` · prueba de rechazo: FAT §4 paso 7 | ✅ I · ⏳ T |
| REQ-0062 Latidos y LWT | T | Des | `test_integracion` (latidos de conector y gemelo) | ✅ |
| REQ-0063 Copia y restauración | T | Des | `herramientas/copia_seguridad.py crear` y `listar` ejecutados (zip con `datos/` y `runtime/`) | ✅ |
| REQ-0064 UTC | I | Des | `calidad.iso_utc`; `TZ=UTC` en los servicios | ✅ |
| REQ-0065 Sin cobertura | D | Des | Simulador `--modo diferido` y corte de 30 s en `--anomalias` | ✅ |
| REQ-0066 < 500 MB/año | A | Des | Dimensionado (diseño §4.5): unos 300 MB/año a 1 Hz | ✅ |
| REQ-0067 TLS | I | Act | No implementado | ⏳ |
| REQ-0070 Pruebas automatizadas | I | Des | `tests/` (35 pruebas) | ✅ |

**Resumen**: 39 requisitos activos (más 5 retirados, que no se verifican). Superados: 35. Superados con reservas: 2 (REQ-0032, comprobado solo con el simulador; REQ-0061, inspeccionado pero sin la prueba de rechazo). Pendientes: 2 (REQ-0031, faltan repostajes; REQ-0067, TLS).

## 3. Informe de resultados

### 3.1 Pruebas automatizadas

```
$ python -m pytest -q tests
...................................                                      [100%]
35 passed in 41.42s
```

| Fichero | Pruebas | Qué demuestra |
|---|---|---|
| `test_calidad.py` | 7 | Las reglas Q y K del catálogo, incluidas las anomalías del simulador |
| `test_conector.py` | 5 | Lago antes que histórico, duplicados, HTTP con autenticación y en lista, consultas |
| `test_viajes.py` | 7 | Segmentación, descarte de K≠0, km y tiempo, rango validado del modelo en 3 estilos |
| `test_modelos.py` | 3 | Calibración, consistencia simulación–perfil, coherencia física |
| `test_validacion.py` | 5 | Intervalos de repostaje, calibración y validación separadas, anomalías, MAE de tiempos |
| `test_diagnostico.py` | 5 | Orden por nivel y urgencia, explicación, FM-07, FM-10, coherencia de la FMECA |
| `test_registros.py` | 1 | Un registro desde el panel no pisa cambios hechos por otra sesión |
| `test_vista3d.py` | 1 | Cada componente de la vista 3D lleva su elemento de la maqueta y su recomendación |
| `test_integracion.py` | 1 | Sistema de extremo a extremo con 4 anomalías, recomendación, latidos, latencias y recuperación |

### 3.2 Latencias medidas (`tests/resultados/latencias.json`)

| Camino | Requisito | Medido (máx. de 5) |
|---|---|---|
| Publicación del activo → muestra en el bus | < 1 s | ≤ 0,50 s |
| Publicación del activo → alerta del gemelo | < 2 s | ≤ 0,50 s |

### 3.3 Anomalías provocadas con el simulador (`--anomalias`)

| Anomalía | Valor | Detección | Efecto en el gemelo |
|---|---|---|---|
| Velocidad imposible | 412 km/h | K=30 en `Z400.GPS.velocidad` | Alerta inmediata; la velocidad no se usa en el perfil |
| Precisión mala | 180 m | K=30 en la precisión y K=20 en lat/lon | Alerta; la posición se descarta |
| Salto de posición | +5,5 km en 2 s | K=50 en lat/lon | Alerta; la posición se descarta y no contamina la siguiente |
| Corte de cobertura | 30 s sin datos | Hueco < 10 min | El viaje continúa; la distancia del hueco se cuenta en línea recta |

### 3.4 Validación de modelos

Ver `06_fichas_modelo.md`: análisis de sensibilidad al GPS (tabla 1) y estado de la validación con datos reales.

## 4. Procedimiento de aceptación en fábrica (FAT) con Docker

En el portátil, en la carpeta del proyecto:

1. `copy .env.example .env` (Windows) y revisar las contraseñas.
2. `docker compose up -d --build` → `docker compose ps`: 4 servicios *running (healthy)*. Medir el tiempo de arranque.
3. Abrir `http://localhost:8501`: la recomendación de los neumáticos aparece arriba.
4. `docker compose --profile demo run --rm simulador --modo vivo --factor 10 --anomalias --hasta-km 8` → el conector y el gemelo registran los datos y las 4 alertas (`/api/alertas` del gemelo).
5. Esperar a que se cierre el viaje (con `GEMELO_CIERRE_S=30` en `.env`) → la pestaña "Viajes" lo muestra y el odómetro estimado sube.
6. `docker compose stop gemelo`, lanzar otro viaje en modo `diferido` y `docker compose start gemelo` → aparece el viaje (recuperación).
7. Seguridad: `docker compose exec mosquitto mosquitto_pub -h localhost -t prueba -m x` sin usuario → debe fallar ("not authorised"); con `-u simulador` publicar en `uie/miguel/z400/tags` → la ACL lo rechaza en silencio (no llega al gemelo).
8. `python herramientas/copia_seguridad.py crear`, `docker compose down`, `docker compose up -d` → los viajes siguen ahí.
9. **Otra máquina**: clonar el repositorio en otro ordenador con Docker y repetir los pasos 1–4 (criterio A7 Sobresaliente).

## 5. Procedimiento de aceptación con el activo real (SAT)

1. Configurar OwnTracks (`04_especificacion_interfaces.md` §8) y comprobar (API del conector `/api/ultimo`) que llegan posiciones con K=0 y Q=0 en casa.
2. Hacer una salida real por la ruta Samil → Oia en modo *Move* (REQ-0001, REQ-0022: comparar los km del viaje con el cuentakilómetros parcial de la moto).
3. Al volver, comprobar los datos diferidos (Q=1) de las zonas sin cobertura (REQ-0065) y el tiempo real frente al simulado (REQ-0032).
4. Repostar con el depósito lleno antes y después de varias salidas y registrar cada repostaje (REQ-0031). Con 3 intervalos aparece la primera métrica de validación.

## 6. Requisitos no cumplidos: análisis y acciones

| Requisito | Por qué no se cumple | Acción | Responsable | Fecha objetivo |
|---|---|---|---|---|
| REQ-0031 Validación del consumo | Diciembre: poco uso de la moto y ningún repostaje registrado | Registrar todos los repostajes desde ahora; mientras tanto, presentar el procedimiento probado con datos sintéticos | Propietario | Primer intervalo validado en cuanto haya 3 llenos |
| REQ-0067 TLS | El sistema solo funciona en local, en mi portátil | Certificado autofirmado y listener 8883 en Mosquitto antes de exponerlo a Internet | Autor | Evolución (v0.3) |
| REQ-0032 Tiempo real | Solo comprobado con el simulador, que comparte el modelo con la predicción | Comparar con un viaje real cuando el GPS del móvil esté conectado (TF-01) | Propietario | Tras TF-01 |
