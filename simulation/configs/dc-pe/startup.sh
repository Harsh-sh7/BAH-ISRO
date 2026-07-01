#!/bin/bash
# Install net-snmp and start services
apt-get update -qq && apt-get install -y -qq snmpd net-snmp-utils iproute2 iperf3
# Add dummy interface and IP for traffic generator
ip link add dev dummy0 type dummy
ip link set dev dummy0 up
ip address add 192.168.10.1/24 dev dummy0
mkdir -p /var/agentx
chown snmp:snmp /var/agentx
service snmpd start
/usr/lib/frr/frrinit.sh start
tail -f /dev/null
