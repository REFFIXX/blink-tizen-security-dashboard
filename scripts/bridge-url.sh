#!/bin/sh
# Print the address to open on a phone and to type into the TV.
set -eu
port=${PORT:-8099}
ip=$(hostname -I 2>/dev/null | awk '{print $1}')
if [ -z "${ip}" ]; then
  ip=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i = 1; i <= NF; i++) if ($i == "src") { print $(i + 1); exit }}')
fi
if [ -z "${ip}" ]; then
  ip="YOUR_COMPUTER_IP"
fi
printf 'Bridge:  http://%s:%s\n' "$ip" "$port"
printf 'Pairing: http://%s:%s/setup\n' "$ip" "$port"
printf 'On the TV, press RED and enter the Bridge address.\n'
