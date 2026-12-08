# Plan de sostenimiento · Gemelo Z400

Versión 1.0 · 08/12/2026

El gemelo es un producto con su propio ciclo de vida. Este plan dice quién hace qué y cada cuánto para que siga vivo después de la entrega.

## 1. Usuarios y roles

| Rol | Quién | Permisos | Dónde se gestiona |
|---|---|---|---|
| Administrador | Miguel (propietario) | Todo: despliegue, `.env`, copias, registros en el panel, modelos | Repositorio y `.env` |
| Usuario (solo lectura) | Acompañante u otro piloto | Ver el panel (red local) | Aún sin login (D13): hoy el panel solo se abre en local. Se añadirá autenticación antes de dar acceso a un segundo usuario |
| Servicios | `conector`, `gemelo`, `simulador`, `movil`, `admin` | Usuario MQTT propio con ACL (`mosquitto/acl`) | `.env` y `mosquitto/acl` |

**Cambio de contraseñas**: cada 12 meses (en la revisión de mayo) o al instante si se sospecha una fuga. Se edita `.env` y se ejecuta `docker compose up -d`: el broker regenera el fichero de contraseñas al arrancar.

## 2. Gestión de incidencias

- **Registro**: *issues* del repositorio, con las etiquetas `fallo`, `mejora`, `datos` y `modelo`. Cada incidencia lleva la fecha, lo observado, los logs (`docker compose logs --since 1h <servicio>`) y, si aplica, el id del viaje.
- **Detección**: `docker compose ps` (o Docker Desktop) muestra si cada servicio está sano; `GET /api/salud` del conector da la hora del último dato. Las alertas de calidad (K≠0) se revisan semanalmente en temporada en `GET /api/alertas` del gemelo.
- **Prioridad**: P1 (no llegan datos o el gemelo está caído) → en 24 h; P2 (recomendación errónea) → antes de la siguiente salida; P3 (mejora) → en la siguiente versión.

## 3. Actualizaciones (DevOps)

1. **Desarrollo**: rama de trabajo en el repositorio; `python -m pytest tests` debe pasar entero, incluida la integración.
2. **Aprobación**: fusión a `main` con un mensaje que diga qué cambia; la versión se sube en `docker-compose.yml` (`image: gemelo-z400:X.Y.Z`) y en la etiqueta del Dockerfile.
3. **Despliegue**: copia de seguridad previa (`python herramientas/copia_seguridad.py crear`), después `git pull` y `docker compose up -d --build`. Se comprueba que los 4 servicios están *healthy* y que el panel muestra la recomendación.
4. **Marcha atrás**: `git checkout <versión anterior>`, `docker compose up -d --build` y, si hace falta, `copia_seguridad.py restaurar <zip>`.
5. **Terceros**: las versiones están fijadas en `requirements.txt` y `docker-compose.yml`. Se revisan cada 6 meses (enero y julio) y se actualizan solo si las pruebas siguen pasando.

## 4. Copias de seguridad

| Qué | Cómo | Cada cuánto | Responsable | Dónde |
|---|---|---|---|---|
| `datos/` y `runtime/` | `python herramientas/copia_seguridad.py crear` | Semanal en temporada (mayo–octubre); mensual el resto | Propietario | `copias/` más una copia fuera del portátil (nube o disco externo) |
| Restauración de prueba | `restaurar` en una carpeta de prueba | Cada 6 meses | Propietario | — |
| Código y documentación | `git push` al repositorio remoto | En cada cambio | Autor | Repositorio |

## 5. Revalidación de los modelos

| Modelo | Disparador | Qué se hace | Responsable |
|---|---|---|---|
| MOD-001 Consumo | Cada 3 repostajes llenos (automático) | El gemelo recalcula el factor y el MAE; si el MAE supera 1,5 km/L, se revisan CdA, Crr y la curva de par | Gemelo + propietario |
| MOD-001 Consumo | Cambio de neumáticos, kit de transmisión o escape; pasajero habitual | Se reinicia el conjunto de calibración con los repostajes posteriores al cambio | Propietario |
| MOD-001 Dinámica | Cada salida por una ruta GPX conocida | Se mira el MAE del tiempo de ruta en la pestaña "Viajes" | Propietario |
| MOD-002 Desgaste | Revisión anual de mayo | Medir el dibujo de los neumáticos en mm y compararlo con el desgaste previsto; ajustar los intervalos con el manual | Propietario + taller |
| MOD-003 Diagnóstico | Cada recomendación ejecutada | Anotar en el historial si el taller la confirmó; revisar S, O y D si fallan 2 seguidas | Propietario |

## 6. Datos de configuración pendientes

Hay que verificar estos datos con el manual y el taller antes de la temporada 2027: la ficha técnica (relaciones, curva de par), los intervalos de mantenimiento, el cambio de aceite de mayo de 2026 (8.800 km supuestos) y las fechas del líquido de frenos y del refrigerante. Cada dato verificado quita su marca `supuesto` o `verificar`.

## 7. Fin de vida

Si se vende la moto: copia final, `docker compose down -v` y borrado de `runtime/`. El repositorio puede quedar como plantilla para otra moto: basta con cambiar `datos/`.
