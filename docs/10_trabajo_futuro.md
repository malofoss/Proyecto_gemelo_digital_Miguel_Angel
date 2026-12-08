# Trabajo futuro · Gemelo Z400

Mejoras identificadas durante el desarrollo, pendientes de implementar. Sirven para el apartado de líneas futuras de la memoria.

## TF-01 · Conectar la moto real (OwnTracks en el iPhone)

**Estado a 08/12/2026**: el gemelo solo recibe datos del simulador del activo. El conector ya está preparado para la moto real (REQ-0001, REQ-0002), pero falta configurar el móvil.

**Implementación prevista (modo HTTP, la más sencilla)**

1. Averiguar la IP del portátil en la wifi de casa (`ipconfig` → Dirección IPv4, por ejemplo `192.168.1.40`).
2. Instalar OwnTracks en el iPhone y configurar en *Settings → Connection*:
   - Mode: **HTTP**
   - URL: `http://<IP del portátil>:8081/owntracks`
   - DeviceID: `iphone` · TrackerID: `Z4`
   - Autenticación: usuario `movil` y la contraseña de `HTTP_PASS_MOVIL` (con Docker; en el arranque sin Docker no hay contraseña).
3. Permitir Python en el cortafuegos de Windows para **redes privadas** (aviso que sale al arrancar el conector).
4. Prueba en casa: publicar la posición a mano desde OwnTracks y comprobar que llega con fuente `http/miguel/iphone` y K=0 (API del conector `/api/ultimo`).
5. En ruta: modo de seguimiento **Move**.

Alternativa por MQTT: la misma configuración apuntando al broker (puerto 1883, usuario `movil`), solo con el despliegue en Docker. El broker en Python del arranque sin Docker solo escucha en el propio portátil.

**Limitación y cómo se resolvería**

El móvil solo alcanza el portátil dentro de la wifi de casa. En ruta, OwnTracks guarda las posiciones y las envía al volver, si el portátil está encendido con el gemelo en marcha. Esos datos llegan con Q=1 (diferidos) y el gemelo reconstruye el viaje igualmente (REQ-0065). Para recibir los datos en directo durante la conducción haría falta que el portátil fuera accesible desde Internet:

- una VPN entre el móvil y el portátil (por ejemplo, Tailscale), o
- desplegar el gemelo en un servidor con dominio y **TLS** (REQ-0067), que entonces pasa a ser imprescindible.

**Qué desbloquea**: la condición mínima 1 con el activo real, la validación del tiempo de ruta (REQ-0032) y, junto con los repostajes, la validación del consumo (REQ-0031).

## TF-02 · Volver a mostrar la telemetría en vivo

Se retiró del dashboard el 08/12/2026: con la moto aún sin conectar solo mostraba datos del simulador. Cuando esté hecho TF-01, conviene recuperarla (está en el historial de git, commit dc28e34 o anteriores). Mostraba el estado de los servicios, cada tag con su V/Q/K, el mapa de los últimos 30 minutos, la velocidad y las alertas en directo. Es la mejor evidencia en la demo del flujo de datos automático (condición mínima 1) y de la reacción ante anomalías (criterio B2).
