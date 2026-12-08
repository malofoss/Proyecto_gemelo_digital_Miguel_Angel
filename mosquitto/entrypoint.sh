#!/bin/sh
# Genera el fichero de contraseñas a partir de las variables de entorno (.env) y arranca Mosquitto.
set -e
F=/mosquitto/data/passwd
rm -f "$F"
touch "$F"
for u in conector gemelo simulador movil admin; do
  var="MQTT_PASS_$(echo "$u" | tr 'a-z' 'A-Z')"
  eval clave=\$$var
  if [ -z "$clave" ]; then echo "Falta la variable $var" >&2; exit 1; fi
  mosquitto_passwd -b "$F" "$u" "$clave"
done
chown mosquitto:mosquitto "$F"
chmod 0600 "$F"
exec /usr/sbin/mosquitto -c /mosquitto/config/mosquitto.conf
