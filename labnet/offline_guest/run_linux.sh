#!/bin/sh
set -eu
cd /app
export PATH=/usr/sbin:/usr/bin:/sbin:/bin PYTHONPATH=/app
export PYTHONDONTWRITEBYTECODE=1
uname -a
ip -V
tc -V
python3 -V
ip link set lo up
for module in veth sch_htb sch_netem inet_diag tcp_diag af_packet; do modprobe "$module" || true; done
if grep -q 'exam_peer=1' /proc/cmdline; then
  exec python3 /app/peer_timer.py
fi
if grep -q 'exam_extra=1' /proc/cmdline; then
  ip netns add queues
  ip -n queues link set lo up
  ip netns exec queues python3 /app/queue_study.py >/evidence/queues.log 2>&1 &
  queue_pid=$!
  python3 /app/close_study.py
  wait "$queue_pid"
  exit $?
fi
ip -brief link >/evidence/initial-links.txt
shape() {
  dev=$1; rate=$2; delay=$3; jitter=$4; loss=$5
  tc qdisc add dev "$dev" root handle 1: htb default 10
  tc class add dev "$dev" parent 1: classid 1:10 htb rate "$rate" ceil "$rate"
  tc qdisc add dev "$dev" parent 1:10 handle 10: netem delay "$delay" "$jitter" loss "$loss"
}
for group in lab hostel mobile; do
  case "$group" in
    lab) id=1; rate=100mbit; delay=2ms; jitter=0ms; loss=0%;;
    hostel) id=2; rate=10mbit; delay=15ms; jitter=0ms; loss=0.1%;;
    mobile) id=3; rate=2mbit; delay=60ms; jitter=20ms; loss=2%;;
  esac
  ip netns add "$group"
  ip link add "s$id" type veth peer name "c$id"
  ip link set "c$id" netns "$group"
  ip addr add "10.66.$id.1/30" dev "s$id"
  ip link set "s$id" up
  ip -n "$group" link set lo up
  ip -n "$group" addr add "10.66.$id.2/30" dev "c$id"
  ip -n "$group" link set "c$id" up
  shape "s$id" "$rate" "$delay" "$jitter" "$loss"
  ip netns exec "$group" tc qdisc add dev "c$id" root handle 1: htb default 10
  ip netns exec "$group" tc class add dev "c$id" parent 1: classid 1:10 htb rate "$rate" ceil "$rate"
  ip netns exec "$group" tc qdisc add dev "c$id" parent 1:10 netem delay "$delay" "$jitter" loss "$loss"
done
{
  uname -a; python3 -V; ip route; cat /proc/meminfo | head -4
  for k in net.core.somaxconn net.ipv4.tcp_max_syn_backlog net.ipv4.tcp_congestion_control net.ipv4.tcp_syncookies net.ipv4.ip_local_port_range net.ipv4.tcp_fin_timeout; do sysctl "$k"; done
} >/evidence/settings.txt
python3 /app/peer_timer.py >/evidence/peer-timer.log 2>&1 &
peer_pid=$!
python3 /app/linux_study.py
wait "$peer_pid"
