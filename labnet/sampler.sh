#!/bin/sh
# sampler.sh - record transport-layer state once per second until killed.
# This is a MEASUREMENT tool only (reads kernel counters, writes CSV).
#   sh /app/labnet/sampler.sh <out_dir> [port]
# Writes:
#   sockstat.csv  ts, tcp_inuse, tcp_orphan, tcp_tw, tcp_alloc
#   states.csv    ts, established, syn_recv, time_wait, close_wait, fin_wait
#   nstat.txt     nstat snapshot every 5 s (ListenOverflows, ListenDrops, retrans, ...)
#   ss_ti.txt     ss -tin for the exam port every 5 s (per-connection rtt, cwnd, retrans)
OUT=$1
PORT=${2:-5050}
mkdir -p "$OUT"
echo "ts,tcp_inuse,tcp_orphan,tcp_tw,tcp_alloc" > "$OUT/sockstat.csv"
echo "ts,established,syn_recv,time_wait,close_wait,fin_wait" > "$OUT/states.csv"
: > "$OUT/nstat.txt"
: > "$OUT/ss_ti.txt"
nstat -n 2>/dev/null || true          # reset nstat baseline
n=0
while true; do
    ts=$(date +%s.%N)
    awk -v ts="$ts" '/^TCP:/ {print ts "," $3 "," $5 "," $7 "," $9}' \
        /proc/net/sockstat >> "$OUT/sockstat.csv"
    ss -tan "( sport = :$PORT or dport = :$PORT )" 2>/dev/null | awk -v ts="$ts" '
        NR>1 {c[$1]++}
        END {print ts "," c["ESTAB"]+0 "," c["SYN-RECV"]+0 "," c["TIME-WAIT"]+0 \
                   "," c["CLOSE-WAIT"]+0 "," c["FIN-WAIT-1"]+c["FIN-WAIT-2"]+0}' \
        >> "$OUT/states.csv"
    if [ $((n % 5)) -eq 0 ]; then
        echo "=== $ts" >> "$OUT/nstat.txt"
        nstat -az 2>/dev/null | grep -Ei \
            'ListenOverflows|ListenDrops|TCPReqQFullDrop|SyncookiesSent|SyncookiesRecv|RetransSegs|TCPSynRetrans|TimeoutRexmit' \
            >> "$OUT/nstat.txt" || true
        echo "=== $ts" >> "$OUT/ss_ti.txt"
        ss -tin "( sport = :$PORT )" 2>/dev/null | head -60 >> "$OUT/ss_ti.txt"
    fi
    n=$((n + 1))
    sleep 1
done
