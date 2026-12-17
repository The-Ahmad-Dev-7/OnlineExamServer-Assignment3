#!/bin/sh
# shape.sh - apply the path profiles of Section 3.2 with tc.
#
# Run inside a container:  sh /app/labnet/shape.sh <role> [on|off]
#
#   group    share  bandwidth  one-way delay      loss
#   lab      50 %   100 Mbps   2 ms               0 %
#   hostel   30 %   10 Mbps    15 ms              0.1 %
#   mobile   20 %   2 Mbps     60 ms +-20 ms      2 %
#
# Client containers shape their own uplink (client -> server).
# The server shapes its downlink per destination group with HTB classes, each
# with a netem child, so delay and loss apply in BOTH directions and the
# bandwidth limit applies to the question-paper download.
set -e
ROLE=$1
MODE=${2:-on}
DEV=eth0

tc qdisc del dev $DEV root 2>/dev/null || true
[ "$MODE" = "off" ] && { echo "shaping removed on $ROLE"; exit 0; }

add_aliases() {   # $1 = first host number, $2 = last
    i=$1
    while [ $i -le $2 ]; do
        ip addr add 10.10.0.$i/24 dev $DEV 2>/dev/null || true
        i=$((i + 1))
    done
}

case $ROLE in
  lab)
    tc qdisc add dev $DEV root netem delay 2ms rate 100mbit limit 10000 ;;
  hostel)
    add_aliases 33 47
    tc qdisc add dev $DEV root netem delay 15ms loss 0.1% rate 10mbit limit 10000 ;;
  mobile)
    add_aliases 49 63
    tc qdisc add dev $DEV root netem delay 60ms 20ms distribution normal loss 2% rate 2mbit limit 10000 ;;
  server)
    tc qdisc add dev $DEV root handle 1: htb default 99
    tc class add dev $DEV parent 1: classid 1:1 htb rate 1gbit
    tc class add dev $DEV parent 1:1 classid 1:10 htb rate 100mbit ceil 100mbit
    tc class add dev $DEV parent 1:1 classid 1:20 htb rate 10mbit ceil 10mbit
    tc class add dev $DEV parent 1:1 classid 1:30 htb rate 2mbit ceil 2mbit
    tc class add dev $DEV parent 1:1 classid 1:99 htb rate 1gbit
    tc qdisc add dev $DEV parent 1:10 handle 10: netem delay 2ms limit 10000
    tc qdisc add dev $DEV parent 1:20 handle 20: netem delay 15ms loss 0.1% limit 10000
    tc qdisc add dev $DEV parent 1:30 handle 30: netem delay 60ms 20ms distribution normal loss 2% limit 10000
    tc filter add dev $DEV parent 1: protocol ip prio 1 u32 match ip dst 10.10.0.11/32 flowid 1:10
    tc filter add dev $DEV parent 1: protocol ip prio 1 u32 match ip dst 10.10.0.32/28 flowid 1:20
    tc filter add dev $DEV parent 1: protocol ip prio 1 u32 match ip dst 10.10.0.48/28 flowid 1:30
    ;;
  *) echo "role must be lab|hostel|mobile|server"; exit 1 ;;
esac
echo "shaping on $ROLE:"
tc qdisc show dev $DEV
