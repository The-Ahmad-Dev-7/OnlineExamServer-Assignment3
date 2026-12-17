"""
capacity_model.py - the analytical calculations of Section 4.4.

Run it with your own measured inputs and it prints the predicted numbers and,
where you give the measured value too, the error. Put these tables in the
report next to the measurements.

  python -m analysis.capacity_model --service-ms 6 --servers 1 \
      --login-N 2000 --login-T 60 --save-rate 66 --p-synloss 0.02

Everything here is standard queueing / TCP arithmetic. The derivations are in
the report; the code is only the calculator so the numbers are reproducible.
"""

import argparse
import math


def mm1(lam, mu):
    """Ideal stationary M/M/1 result; None for an unstable queue."""
    if not math.isfinite(lam) or not math.isfinite(mu) or lam < 0 or mu <= 0:
        raise ValueError("arrival rate must be nonnegative and service rate positive")
    rho = lam / mu
    if rho >= 1:
        return rho, None, None
    L = rho / (1 - rho)
    W = 1 / (mu - lam)
    return rho, L, W


def erlang_c(c, a):
    """M/M/c wait probability for a stable system with identical servers."""
    if c < 1 or not math.isfinite(a) or a < 0 or a >= c:
        raise ValueError("Erlang C requires c >= 1 and offered load 0 <= a < c")
    if a == 0:
        return 0.0
    s = sum(a ** k / math.factorial(k) for k in range(c))
    top = a ** c / (math.factorial(c) * (1 - a / c))
    return top / (s + top)


def mmc(lam, mu, c):
    """Stationary M/M/c estimate with Poisson arrivals and exponential service."""
    if not math.isfinite(lam) or not math.isfinite(mu) or lam < 0 or mu <= 0 or c < 1:
        raise ValueError("arrival rate must be nonnegative, service rate positive, and c >= 1")
    a = lam / mu
    rho = a / c
    if rho >= 1:
        return rho, None, None
    pw = erlang_c(c, a)
    Wq = pw / (c * mu - lam)          # mean wait in queue (s)
    W = Wq + 1 / mu                   # mean time in system (s)
    L = lam * W                       # Little's law
    return rho, L, W


def syn_loss_delay(p, schedule=(1, 3, 7, 15, 31), rtt_ms=20):
    """Expected successful handshake delay conditional on eventual success.

    ``p`` is the independent probability that a complete handshake attempt
    fails (for example, its SYN or SYN-ACK is lost). ``schedule`` gives the
    wait before each retry. The second return value is the probability all
    attempts fail. This idealized ladder is not an OS-specific TCP timer model.
    """
    if (not math.isfinite(p) or not math.isfinite(rtt_ms) or
            not 0 <= p <= 1 or rtt_ms < 0 or
            any(not math.isfinite(wait) or wait < 0 for wait in schedule)):
        raise ValueError("loss probability must be in [0, 1] and times nonnegative")
    cum = [0.0]
    for w in schedule:
        cum.append(cum[-1] + w)
    weighted_success_delay = 0.0
    for k in range(1, len(schedule) + 2):
        ps = (p ** (k - 1)) * (1 - p)
        weighted_success_delay += ps * (cum[k - 1] + rtt_ms / 1000.0)
    p_fail = p ** (len(schedule) + 1)
    p_success = 1 - p_fail
    if p_success == 0:
        return None, p_fail
    return weighted_success_delay / p_success, p_fail


def time_wait_estimate(conn_rate, tw_seconds=60, eph_low=32768, eph_high=60999):
    """Little's-law count for one active-closing IP and a single destination tuple."""
    if (not math.isfinite(conn_rate) or not math.isfinite(tw_seconds) or
            conn_rate < 0 or tw_seconds <= 0 or eph_low < 1 or eph_high < eph_low):
        raise ValueError("invalid connection rate, TIME_WAIT duration, or ephemeral range")
    tw = conn_rate * tw_seconds
    ports = eph_high - eph_low + 1
    max_rate = ports / tw_seconds
    return tw, ports, max_rate


def keepalive_detection(idle, intvl, cnt):
    return idle + intvl * cnt


def heartbeat_detection(hb_interval, read_timeout, misses=1):
    return hb_interval * misses + read_timeout


def queue_sizing(N, T, time_in_queue_ms):
    """Estimate mean occupancy from Little's law, not a required burst backlog.

    This assumes a stable, roughly stationary arrival rate and a known mean
    residence time. It cannot predict queue overflow for a burst.
    """
    if (not math.isfinite(N) or not math.isfinite(T) or
            not math.isfinite(time_in_queue_ms) or N < 0 or T <= 0 or time_in_queue_ms < 0):
        raise ValueError("N and residence time must be nonnegative and T must be positive")
    rate = N / T
    return rate, math.ceil(rate * time_in_queue_ms / 1000.0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--service-ms", type=float, default=6.0, help="mean service time per request")
    p.add_argument("--servers", type=int, default=1, help="c in M/M/c (effective parallel workers)")
    p.add_argument("--save-rate", type=float, default=66.0, help="steady-state requests/s (measured)")
    p.add_argument("--spike-rate", type=float, default=400.0, help="requests/s during deadline spike")
    p.add_argument("--login-N", type=int, default=2000)
    p.add_argument("--login-T", type=float, default=60)
    p.add_argument("--accept-service-ms", type=float, default=0.5)
    p.add_argument("--p-synloss", type=float, default=0.02)
    p.add_argument("--rtt-ms", type=float, default=20)
    p.add_argument("--conn-rate", type=float, default=200, help="connections/s for TIME_WAIT")
    p.add_argument("--tw-seconds", type=float, default=60)
    p.add_argument("--ka-idle", type=int, default=60)
    p.add_argument("--ka-intvl", type=int, default=10)
    p.add_argument("--ka-cnt", type=int, default=5)
    p.add_argument("--hb-interval", type=float, default=15)
    p.add_argument("--read-timeout", type=float, default=10)
    # optional measured values for comparison
    p.add_argument("--measured-save-W-ms", type=float, default=None)
    p.add_argument("--measured-spike-W-ms", type=float, default=None)
    a = p.parse_args()

    numeric_inputs = (a.service_ms, a.save_rate, a.spike_rate, a.login_T,
                      a.accept_service_ms, a.p_synloss, a.rtt_ms, a.conn_rate,
                      a.tw_seconds, a.hb_interval, a.read_timeout)
    if (not all(math.isfinite(value) for value in numeric_inputs) or
            a.service_ms <= 0 or a.servers < 1 or a.save_rate < 0 or a.spike_rate < 0):
        p.error("service-ms and servers must be positive; request rates must be nonnegative")
    if not 0 <= a.p_synloss <= 1 or a.rtt_ms < 0 or a.accept_service_ms < 0:
        p.error("p-synloss must be in [0, 1] and times must be nonnegative")
    if a.login_N < 0 or a.login_T <= 0 or a.conn_rate < 0 or a.tw_seconds <= 0:
        p.error("login and connection rates must be nonnegative; durations must be positive")
    if (a.ka_idle < 0 or a.ka_intvl < 0 or a.ka_cnt < 1 or
            a.hb_interval <= 0 or a.read_timeout <= 0):
        p.error("keep-alive values must be nonnegative with at least one probe; heartbeat timeouts must be positive")

    mu = 1000.0 / a.service_ms
    print("=" * 64)
    print("ANALYTICAL CAPACITY MODEL  (inputs you can override on the CLI)")
    print("=" * 64)
    print(f"service time   = {a.service_ms} ms  -> mu = {mu:.1f} req/s per worker")
    print(f"workers c      = {a.servers}")
    print("Assumptions: stationary Poisson arrivals, exponential service, identical "
          "independent workers, FCFS and an unbounded queue. This is an idealized "
          "reference model, not a forecast for the bounded server/store queues.")

    print("\n-- Little's Law + M/M/c: steady state --")
    rho, L, W = mmc(a.save_rate, mu, a.servers)
    if W:
        print(f"lambda = {a.save_rate} req/s, rho = {rho:.3f}")
        print(f"predicted mean # in system L = {L:.2f}")
        print(f"predicted mean response W    = {W*1000:.2f} ms")
        if a.measured_save_W_ms is not None:
            err = 100 * (a.measured_save_W_ms - W * 1000) / (W * 1000)
            print(f"measured W = {a.measured_save_W_ms} ms  -> error {err:+.1f}%")

    print("\n-- Deadline spike --")
    rho, L, W = mmc(a.spike_rate, mu, a.servers)
    if W:
        print(f"lambda = {a.spike_rate} req/s, rho = {rho:.3f}")
        print(f"predicted L = {L:.2f}, W = {W*1000:.2f} ms")
    else:
        print(f"lambda = {a.spike_rate} req/s > capacity c*mu = {a.servers*mu:.0f}: "
              f"the ideal unbounded M/M/c queue is unstable. The implementation has "
              f"bounded queues and sheds or rejects work; backlog does not increase service capacity.")
    if a.measured_spike_W_ms is not None:
        print(f"measured spike W = {a.measured_spike_W_ms} ms")

    print("\n-- Queue occupancy illustration (Little's law) --")
    rate, depth = queue_sizing(a.login_N, a.login_T, a.accept_service_ms)
    print(f"{a.login_N} logins over {a.login_T}s -> arrival rate {rate:.1f}/s")
    print(f"if each arrival resides for {a.accept_service_ms} ms, estimated mean occupancy "
          f"under a stable constant rate ~= {depth}")
    print(f"a 10 s burst instead of {a.login_T}s -> rate {a.login_N/10:.0f}/s, "
          f"Little's-law occupancy illustration ~= "
          f"{math.ceil(a.login_N/10*a.accept_service_ms/1000)}. This is not a "
          f"backlog-size or SYN-drop prediction; kernel queues and accept service must be measured.")

    print("\n-- Connection setup under SYN loss --")
    d, pf = syn_loss_delay(a.p_synloss, rtt_ms=a.rtt_ms)
    if d is None:
        print(f"per-attempt handshake failure probability = {a.p_synloss}: "
              f"no successful handshake is possible; P(fail) = {pf:.2e}")
    else:
        print(f"per-attempt handshake failure probability = {a.p_synloss}: "
              f"mean successful setup ~= {d*1000:.1f} ms, P(all attempts fail) = {pf:.2e}")
    for pp in (0.0, 0.02, 0.1, 0.3):
        d, pf = syn_loss_delay(pp, rtt_ms=a.rtt_ms)
        delay = "no success" if d is None else f"{d*1000:7.1f} ms"
        print(f"   p={pp:<4} -> successful setup ~= {delay},  P(fail)={pf:.2e}")

    print("\n-- TIME_WAIT estimate --")
    tw, ports, maxr = time_wait_estimate(a.conn_rate, a.tw_seconds)
    print(f"at {a.conn_rate} conn/s and TIME_WAIT={a.tw_seconds}s: "
          f"~{tw:.0f} TIME_WAIT sockets on one active-closing IP")
    print(f"ephemeral range ~{ports} ports -> max sustainable rate on ONE "
          f"client IP to one destination tuple ~= {maxr:.0f} conn/s before reuse pressure; "
          f"actual port reuse depends on destination tuples and OS policy")

    print("\n-- Dead-peer detection time --")
    ka = keepalive_detection(a.ka_idle, a.ka_intvl, a.ka_cnt)
    hb = heartbeat_detection(a.hb_interval, a.read_timeout)
    print(f"TCP keep-alive (idle {a.ka_idle}, intvl {a.ka_intvl}, cnt {a.ka_cnt}) "
          f"worst case = {ka} s")
    print(f"app heartbeat (every {a.hb_interval}s, read timeout {a.read_timeout}s) "
          f"worst case ~= {hb} s")
    print("=" * 64)


if __name__ == "__main__":
    main()
