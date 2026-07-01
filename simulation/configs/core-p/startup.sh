#!/bin/bash
# Install net-snmp and start services
apt-get update -qq && apt-get install -y -qq snmpd net-snmp-utils iproute2 iperf3
mkdir -p /var/agentx
chown snmp:snmp /var/agentx
service snmpd start
/usr/lib/frr/frrinit.sh start
tail -f /dev/null
