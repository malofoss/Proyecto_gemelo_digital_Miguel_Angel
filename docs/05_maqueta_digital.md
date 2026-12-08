# Maqueta digital · Kawasaki Z400

Versión 1.0 · 08/12/2026 · Ficheros: `datos/maqueta.json` (estructura), `datos/tags.json` (catálogo de tags), `static/modelos/z1000.glb` (geometría glTF) y `static/modelos/z1000.json` (ajustes del visor).

## 1. Estructura antes que geometría

La maqueta es una descomposición jerárquica **activo → sistema → equipo → componente sustituible**. Cada elemento tiene un identificador único (marca funcional `Z400.<SISTEMA>.<ELEMENTO>`) y enlaza:

- `mantenimiento`: la clave de su plan en la ficha técnica (intervalos de km y meses);
- `tags`: las señales que lo describen;
- `modelos`: los modelos que lo explican (MOD-001/002/003);
- `elemento_3d`: la pieza del visor que se colorea con su estado.

```
Z400  Kawasaki Z400 ABS (ER400D)
├── Z400.MOTOR         Motor ...................................... MOD-001
│   ├── Z400.MOTOR.BLOQUE       Bicilíndrico 399 cc (33 kW, 38 Nm) MOD-001
│   ├── Z400.MOTOR.ACEITE       Aceite y filtro ..... mant: aceite_filtro
│   ├── Z400.MOTOR.BUJIAS       Bujías .............. mant: bujias
│   ├── Z400.MOTOR.VALVULAS     Holgura de válvulas . mant: holgura_valvulas
│   └── Z400.MOTOR.REFRIGERANTE Líquido refrigerante  mant: refrigerante
├── Z400.TRANS         Transmisión ................................ MOD-001
│   ├── Z400.TRANS.CAMBIO       Caja de 6 marchas
│   └── Z400.TRANS.KIT          Kit de transmisión .. mant: kit_transmision · 3D
├── Z400.FRENOS
│   ├── Z400.FRENOS.PAST_DEL    Pastillas delanteras  mant: pastillas_del · 3D
│   ├── Z400.FRENOS.PAST_TRAS   Pastillas traseras .. mant: pastillas_tras · 3D
│   └── Z400.FRENOS.LIQUIDO     Líquido de frenos ... mant: liquido_frenos
├── Z400.RUEDAS
│   ├── Z400.RUEDAS.NEU_DEL     Neumático 110/70-17 . mant: neumatico_del · 3D
│   └── Z400.RUEDAS.NEU_TRAS    Neumático 150/60-17 . mant: neumatico_tras · 3D
├── Z400.CHASIS
│   └── Z400.CHASIS.REVISION    Revisión anual ...... mant: revision_general
└── Z400.SENS          Sensorización
    └── Z400.SENS.MOVIL         iPhone con OwnTracks  tags: Z400.GPS.*, Z400.MOVIL.bateria, Z400.ENLACE.retraso
```

*Figura 3. Árbol de la maqueta (generado a partir de `datos/maqueta.json`). Fuente: elaboración propia.*

## 2. Vínculo con los tags

Los tags siguen la nomenclatura `Z400.<equipo>.<magnitud>`. El equipo de todos los tags actuales es el sensor `Z400.SENS.MOVIL`: el campo `elemento` de cada tag en `tags.json` apunta a él y el elemento lista sus tags. El tag de escritura `GD.Z400.recomendacion` pertenece al activo completo (`Z400`).

Los componentes mecánicos no tienen sensor propio: su estado se **estima** con MOD-002 a partir de los tags del GPS (uso real) y de su fecha y km de montaje (*as-maintained*). Cada fila de mantenimiento y cada recomendación lleva el identificador de su elemento (`elemento` en la API del gemelo y en la tabla del panel).

## 3. Geometría y formato

- **glTF 2.0 binario** (`.glb`), formato neutro para la visualización web.
- Como no hay un modelo libre de la Z400, se usa como **sustituto geométrico** el modelo «Z1000 2014» de EmanuelRestrepoVelez (Sketchfab, licencia CC BY 4.0), recoloreado al verde de la moto. Es una limitación declarada: la geometría es representativa, no exacta.
- El visor (`gemelo_z400/vista3d.html`, three.js) es **estático y giratorio**: muestra la moto sobre un fondo neutro, detecta los ejes de las ruedas por los puntos de contacto con el suelo y coloca un punto en cada componente sustituible, en una posición relativa a los ejes (`ANCLAJES`, ajustable en `z1000.json → anclajes`). Cada punto lleva una etiqueta con el elemento de la maqueta, el desgaste, el motivo, la fecha y los km previstos del cambio y, si la hay, la recomendación del gemelo con su base. Las etiquetas se reparten en dos columnas ordenadas por altura para que no se pisen al girar, y un clic las despliega.

## 4. Configuración *as-built* y *as-maintained*

| Atributo | Valor | Estado |
|---|---|---|
| Modelo | Kawasaki Z400 ABS (ER400D), Euro 4 | Verificado (permiso de circulación) |
| Matriculación | 15/12/2020 | Verificado |
| Número de bastidor | No se publica en el repositorio | Se guarda fuera (dato del propietario) |
| Versión de la centralita | Desconocida | **Verificar** en el taller |
| Neumáticos montados | Originales de fábrica | **Verificar** marca, modelo y DOT en el flanco |
| Último aceite y revisión | 15/05/2026 a 8.800 km | **Supuesto** (día y km estimados) |
| Líquido de frenos | Cambiado en la revisión de 2024 (07/05/2024, 5.600 km) | **Supuesto** (día y km estimados) |
| Refrigerante | Cambiado en la revisión de 2023 (24/05/2023, 4.000 km) | **Supuesto** (día y km estimados) |
| Calibración del modelo de consumo | Factor 1,256 con 20,8 km/L del cuadro (25/11/2026) | Se recalibrará con los repostajes |

El estado *as-maintained* vive en `datos/estado_moto.json`. Cada mantenimiento registrado desde el panel actualiza el elemento (fecha, km y nota) y añade una línea a `datos/historial.csv`. Los valores supuestos llevan `"supuesto": true` y el panel los marca.

## 5. Uso de la maqueta en los servicios

La maqueta no es solo visualización:

1. **Mantenimiento predictivo**: el gemelo resuelve cada clave de mantenimiento con su elemento (`elemento_por_mantenimiento`) y lo devuelve en la API.
2. **Diagnóstico**: cada modo de fallo FMECA apunta a un elemento (por ejemplo, FM-01 → `Z400.RUEDAS.NEU_*`), y la recomendación lo cita.
3. **Calidad del dato**: el conector valida cada tag con el rango de su ficha del catálogo, que es la misma fuente que enlaza la maqueta.
4. **Visor 3D**: sitúa cada componente sobre la geometría con el color de su nivel y la recomendación que le corresponde (resuelta por el identificador del elemento).
