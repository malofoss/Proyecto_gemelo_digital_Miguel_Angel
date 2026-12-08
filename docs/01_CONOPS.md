# Concepto de operación (CONOPS) · Gemelo digital de la Kawasaki Z400

| | |
|---|---|
| Proyecto | Gemelo digital de una motocicleta Kawasaki Z400 ABS (2020) |
| Asignatura | Empresa Inteligente y Gemelos Digitales · UIE, campus de Vigo |
| Autor | Miguel Ángel Lorenzo Fossati |
| Versión | 1.0 · 08/12/2026 |
| Estado | Revisado (contrastado con una persona ajena al proyecto, ver §10) |

## 1. Introducción y objeto

### 1.1 De dónde nace la necesidad

El propietario de la moto la usa sobre todo en verano: unos 1.600 km al año, con 9.559 km en casi seis años. Con tan pocos kilómetros, el mantenimiento por kilometraje casi nunca avisa: lo que caduca es el **tiempo**. Los neumáticos de fábrica cumplen seis años el 15/12/2026 aunque les quede dibujo. Lo mismo pasa con los líquidos: el de frenos se cambió en 2024 y ya ha superado su intervalo de dos años con muy pocos kilómetros. Hoy el propietario decide "de memoria" y con la libreta del taller: no sabe cuánto desgasta su forma de conducir, ni si la moto consume lo que debería.

### 1.2 Qué se quiere conseguir

Un gemelo digital que se mantenga sincronizado con la moto **sin teclear datos**, gracias al GPS del móvil que el piloto ya lleva encima, y que devuelva al propietario **recomendaciones de mantenimiento justificadas**: qué hacer, antes de qué fecha y con qué datos lo ha decidido.

### 1.3 Alcance funcional

- **Dentro**: una moto concreta (la del autor); telemetría GPS del móvil; registro de viajes; modelo físico de dinámica y consumo; mantenimiento predictivo por kilómetros, uso y tiempo; diagnóstico de modos de fallo; validación del modelo con repostajes reales; panel web; simulador del activo para pruebas y demostración.
- **Fuera**: lectura directa de la centralita (la Z400 no tiene OBD accesible sin hardware adicional); flotas de motos; actuación sobre la moto (el gemelo **recomienda**, no actúa); integración con el taller; adiestramiento en realidad virtual.

## 2. Contexto

### 2.1 El activo

Kawasaki Z400 ABS (ER400D), bicilíndrico de 399 cc y 33 kW, matriculada el 15/12/2020. A 25/11/2026 tiene 9.559 km y un consumo medio de 20,8 km/L según el ordenador de a bordo. El uso típico son salidas de ocio por la costa de Vigo y Baiona y algún trayecto urbano. Su ficha técnica, estado y plan de mantenimiento están en `datos/` (ficha técnica, estado y maqueta).

### 2.2 El entorno y los procesos

- **Conducción**: el piloto lleva un iPhone en la moto (soporte de manillar o bolsillo) con la aplicación OwnTracks. OwnTracks publica la posición por MQTT o HTTP y, sin cobertura, guarda los mensajes y los envía después.
- **Mantenimiento**: revisión anual en mayo en un taller; el propietario lee el cuadro (ODO y consumo medio) de vez en cuando y reposta en gasolineras de la zona.
- **Organizaciones implicadas**: solo el propietario. El taller es un actor externo que no usa el sistema.

### 2.3 Inventario de datos disponibles (paso previo al diseño)

| Dato | Fuente | Automático | Frecuencia | Uso en el gemelo |
|---|---|---|---|---|
| Posición, velocidad, rumbo, altitud, precisión | Simulador de la moto (formato OwnTracks) | Sí | 1–10 s en marcha | Viajes, km, perfil de velocidad, desgaste |
| Batería del emisor | Simulador de la moto (formato OwnTracks) | Sí | Con cada posición | Salud del sensor |
| Odómetro y consumo medio | Cuadro de la moto | No (lectura manual) | Ocasional | Odómetro de referencia, calibración inicial |
| Litros y km de cada repostaje | Ticket y cuadro | No (registro manual) | Cada 200–300 km | Validación del modelo de consumo |
| Mantenimientos realizados | Factura del taller | No (registro manual) | Anual | Estado de cada componente |
| Trazado y altitud de rutas | OpenStreetMap (OSRM), Open-Meteo | Sí (al preparar) | Una vez por ruta | Simulación y validación del tiempo de ruta |

**Señales que no hay** (y que condicionan el diseño): régimen del motor, marcha engranada, inclinación real, presión de neumáticos y consumo instantáneo. Se **estiman con el modelo físico** a partir de la velocidad y la ruta; no se miden.

## 3. Objetivos priorizados y limitaciones

| Id | Objetivo | Prioridad |
|---|---|---|
| OBJ-1 | Avisar a tiempo de cada mantenimiento, por km, uso real o tiempo, con su fecha límite | Esencial |
| OBJ-2 | Mantener el gemelo al día sin teclear: los km y el uso salen del GPS | Esencial |
| OBJ-3 | Que cada recomendación diga en qué datos se basa (lazo de retorno explicable) | Esencial |
| OBJ-4 | Un modelo de consumo validado con repostajes reales y una métrica declarada | Esencial |
| OBJ-5 | Detectar consumos anómalos y relacionarlos con modos de fallo | Deseable |
| OBJ-6 | Comparar escenarios "¿qué pasa si…?" (estilo, lluvia, pasajero) | Deseable |
| OBJ-7 | Ver la moto y el desgaste en 3D | Deseable |

**Alcance acotado en cifras**: 1 activo; 1 fuente de recorridos (el simulador de la moto) con 8 señales; 11 componentes con plan de mantenimiento, de los que 5 tienen un factor de uso calculado con datos (2 neumáticos, 2 juegos de pastillas y el kit de transmisión); 3 modelos (dinámica y consumo, desgaste, diagnóstico).

**Limitaciones declaradas**

- *Datos*: los recorridos los genera el simulador de la moto, con el ruido típico de un GPS de móvil (±5 m, velocidad ±1 km/h) y una muestra cada pocos segundos, lo que infravalora las frenadas (ver ficha MOD-001). Hay pocos repostajes al año, así que la validación del consumo tardará varias semanas de uso en tener datos.
- *Tiempo*: proyecto individual de asignatura, con entrega en diciembre de 2026 y en temporada de poco uso de la moto. Por eso el simulador del activo es imprescindible para las pruebas y la demostración.
- *Presupuesto*: cero. Solo software libre y el portátil que ya tengo.
- *Madurez tecnológica*: sin acceso a la centralita, el régimen y la marcha no se miden; se estiman.

**Nivel de madurez objetivo**: **nivel 3, predictivo** (vida restante de los componentes y desviaciones frente al modelo), con un **lazo de retorno por recomendación** al propietario. Con ese lazo el sistema es un **gemelo digital** y no una sombra: el flujo activo → gemelo es automático y el retorno, aunque lo ejecute una persona, se produce siempre que cambia el estado. No se aspira al nivel 4 (prescriptivo automático), porque el gemelo no debe actuar sobre una moto.

## 4. Vista operativa de alto nivel (OV-1)

![Figura 1. OV-1 del gemelo digital de la Z400](figuras/ov1.svg)

*Figura 1. OV-1 del gemelo de la Z400. Fuente: elaboración propia.*

La moto, con el móvil a bordo, envía su posición al gemelo, que corre en contenedores en el portátil del propietario. El gemelo guarda todo lo que llega, lo valida, lo convierte en viajes y actualiza el estado de cada componente. El propietario consulta el panel web y recibe la recomendación del momento: qué hacer, antes de cuándo y por qué. Él actúa sobre la moto (o la lleva al taller) y registra lo hecho, lo que vuelve a actualizar el gemelo. El simulador ocupa el lugar de la moto cuando no se puede salir a rodar.

## 5. Actores

| Actor | Rol en el sistema | Qué hace | Qué recibe |
|---|---|---|---|
| Propietario y piloto | Administrador | Registra repostajes y mantenimientos, consulta viajes, simula rutas y administra el sistema | Estado, alertas y recomendaciones |
| Piloto ocasional o acompañante | Usuario (solo lectura) | Consulta el estado de la moto | Estado y recomendaciones |
| Taller | Externo | Hace los cambios | Nada directamente: el propietario le traslada la recomendación |
| Simulador de la moto | Fuente de los recorridos | Genera la telemetría de los viajes en formato OwnTracks | — |

## 6. Capacidades del gemelo (servicios de usuario)

| Código | Prioridad | Capacidad (frase verificable) | Valor para el propietario |
|---|---|---|---|
| SOS-01 | Imprescindible | El sistema calculará para cada componente su desgaste por km, uso y tiempo y la fecha prevista de cambio. | Saber qué toca y cuándo, sin consultar el manual |
| SOS-02 | Imprescindible | El sistema publicará una recomendación priorizada que indique la acción, la fecha límite y los datos en que se basa. | Una sola cosa que hacer, y entender por qué |
| SOS-03 | Imprescindible | El sistema permitirá registrar los mantenimientos y los incorporará al estado del gemelo. | El gemelo refleja la moto tal como se mantiene (*as-maintained*) |
| SOS-04 | Deseable | El sistema relacionará síntomas (edad, desgaste, consumo anómalo, calidad del dato) con modos de fallo FMECA y sus causas probables. | Pistas concretas cuando algo no cuadra |
| OPE-01 | Imprescindible | El sistema registrará automáticamente cada viaje (km, duración, velocidades y litros estimados) a partir del GPS. | Odómetro y uso al día sin teclear |
| OPE-02 | Imprescindible | El sistema estimará el consumo con un modelo físico y lo validará con los repostajes reales. | Saber si la moto gasta lo que debe |
| OPE-03 | Deseable | El sistema simulará una ruta con distintos estilos, climas y cargas y comparará consumo, tiempo y desgaste. | Decidir cómo y cuándo salir |
| OPE-04 | Deseable | El sistema mostrará sobre un modelo 3D giratorio de la moto cada componente con su desgaste, su fecha prevista de cambio y la recomendación del gemelo. | Ver el estado de un vistazo |
| MON-01 | Imprescindible | El sistema publicará el estado de cada servicio (latido cada 10 s y aviso si se cae) y la hora del último dato recibido, consultables por su API y en Docker. | Saber si el gemelo está vivo y al día |
| MON-02 | Imprescindible | El sistema detectará cada dato de mala calidad o incoherente, no lo usará en los modelos y generará una alerta (publicada por MQTT y consultable en la API del gemelo). | Confiar en lo que ve |

## 7. Capacidades de la plataforma (servicios base)

| Código | Capacidad |
|---|---|
| PLA-01 Datos | Recepción por MQTT y HTTP; lago de datos en bruto; histórico de señales con V/Q/K y marca UTC; consulta del histórico por API |
| PLA-02 Modelos | Modelos versionados en el repositorio y ejecutados en el *backend*, nunca en la interfaz |
| PLA-03 Simulación | Simulador del activo con el mismo contrato que el móvil, con anomalías provocables |
| PLA-04 Sincronización | Hora UTC en todo el sistema; recuperación desde el histórico tras una caída; tolerancia a datos diferidos |
| PLA-05 Seguridad | Broker sin acceso anónimo, usuario y permisos por servicio (ACL), autenticación en HTTP |
| PLA-06 Interfaz | Un único punto de acceso web con todas las funciones |

## 8. Sostenimiento del propio gemelo

El gemelo es un producto con su propio ciclo de vida. El código y la documentación se versionan con git desde el primer día. El despliegue es reproducible con Docker Compose y hay copias de seguridad de los datos con un solo comando. Los modelos se revalidan cada tres repostajes, al cambiar neumáticos y cuando el error supere el umbral. El detalle está en el plan de sostenimiento (`08_plan_sostenimiento.md`).

## 9. Arquitectura propuesta a nivel de contexto

Seis capas sobre un portátil con Docker:

1. **Activo**: la Z400 con el móvil.
2. **Adquisición**: un único conector MQTT y HTTP.
3. **Plataforma de datos**: Mosquitto, el lago en JSONL y el histórico en SQLite.
4. **Maqueta y modelos**: la maqueta en JSON con el modelo glTF y los tres modelos.
5. **Servicios**: el gemelo, con viajes, mantenimiento y recomendación.
6. **Interfaz**: el panel en Streamlit.

El detalle está en el documento de diseño (`03_documento_diseno.md`).

## 10. Contraste con una persona ajena al proyecto

La guía pide presentar el OV-1 a alguien que no conozca el proyecto y comprobar que lo entiende en cinco minutos. Se hizo antes de la entrega:

| Fecha | Persona (relación) | Qué entendió / qué no | Cambios hechos |
|---|---|---|---|
| [completar] | [completar: nombre y relación] | [completar] | [completar] |

## Anexo A. Glosario

| Término | Significado en este proyecto |
|---|---|
| Activo | La Kawasaki Z400 del autor |
| OwnTracks | Aplicación libre para iOS y Android que publica la posición del móvil por MQTT o HTTP |
| Tag | Señal con nombre `Z400.<equipo>.<magnitud>`, con valor (V), calidad de comunicación (Q), coherencia (K) y marca temporal UTC |
| Viaje | Serie de posiciones válidas sin huecos de más de 10 minutos |
| Factor de uso | Cuánto más (o menos) trabaja un componente por km con la conducción real que con la de referencia |
| Lazo de retorno | Recomendación del gemelo que el propietario ejecuta sobre la moto |
| Q=1 (dato diferido) | Dato que llegó más de 120 s tarde, por ejemplo guardado sin cobertura |
| NPR | Número de prioridad de riesgo: severidad × ocurrencia × detectabilidad (FMECA) |

## Anexo B. Trazabilidad hacia las necesidades de origen

| Necesidad (§1.1) | Objetivos | Capacidades |
|---|---|---|
| El mantenimiento caduca por tiempo y no por km | OBJ-1 | SOS-01, SOS-02 |
| Hay componentes sin registro | OBJ-1, OBJ-3 | SOS-03, SOS-04 |
| No se sabe cuánto desgasta la conducción real | OBJ-2 | OPE-01, SOS-01 |
| No se sabe si la moto gasta lo que debe | OBJ-4, OBJ-5 | OPE-02, SOS-04 |
| Decidir cómo salir (lluvia, pasajero) | OBJ-6 | OPE-03 |
| Confiar en los datos | OBJ-2, OBJ-3 | MON-01, MON-02 |
