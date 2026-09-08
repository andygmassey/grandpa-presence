"""Replay the v1.8 settled/up logic over recorded history.

WARNING (v2.0, 2026-09-08): this script counts MINUTES CONTAINING ACTIVITY.
sensor.dad_activity_30m, which it is supposed to model, uses history_stats and
measures SECONDS THE SOURCE WAS ON, SUMMED. Dad's cameras fire in ~4.8 second
bursts, so the two differ by roughly 10x. Calibrating on this script and
deploying that sensor is exactly the error that made the Late Rise alert fire on
a man who had been up for hours. Do not use this to choose a live threshold
unless you first make it compute what the sensor computes.

Rebuilds binary_sensor.dad_activity_raw minute by minute, derives the 30-minute
rolling total that sensor.dad_activity_30m computes, and applies the same
thresholds the automations use. Use it to check a parameter change before
trusting it overnight - the recorder holds about 10 days.

Run it inside the HA container so it can read the recorder database:

    scp scripts/backtest_sleep.py massey@<pi>:/tmp/
    ssh massey@<pi> 'docker cp /tmp/backtest_sleep.py homeassistant:/tmp/ && \
        docker exec homeassistant python3 /tmp/backtest_sleep.py'

backtest_sleep_sweep.py does the same across a grid of window/threshold/hold
values; that is how the 10-min threshold and 30-min holds were chosen.
"""
import sqlite3
import datetime

C = sqlite3.connect("/config/home-assistant_v2.db")
SOURCES = [
    "binary_sensor.gramps_living_room_motion",
    "binary_sensor.gramps_living_room_person",
    "binary_sensor.gramps_conservatory_motion",
    "binary_sensor.gramps_conservatory_person",
    "binary_sensor.shower_room_occupied",
]
QUIESCENCE_MINUTES = 10.0  # input_number.dad_quiescence_minutes
SETTLED_HOLD = 30          # minutes of continuous quiescence
UP_HOLD = 30               # minutes of continuous non-quiescence


def intervals(entity):
    """[(start_ts, end_ts)] where the entity was on."""
    q = ("select s.state, s.last_updated_ts from states s join states_meta m "
         "on s.metadata_id = m.metadata_id where m.entity_id = ? "
         "and s.state is not null order by s.last_updated_ts")
    rows = C.execute(q, (entity,)).fetchall()
    out, start = [], None
    for st, ts in rows:
        if st == "on" and start is None:
            start = ts
        elif st != "on" and start is not None:
            out.append((start, ts))
            start = None
    if start is not None:
        out.append((start, rows[-1][1]))
    return out


spans = []
for e in SOURCES:
    spans.extend(intervals(e))
if not spans:
    raise SystemExit("no history")
spans.sort()

t0 = int(min(s for s, _ in spans))
t1 = int(max(e for _, e in spans))

# active[i] = True if any source was on during minute i
n = (t1 - t0) // 60 + 1
active = bytearray(n)
for s, e in spans:
    i = max(0, int(s - t0) // 60)
    j = min(n - 1, int(e - t0) // 60)
    for k in range(i, j + 1):
        active[k] = 1

# rolling 30-minute activity total -> quiescent flag per minute
quiescent = bytearray(n)
run = sum(active[:30])
for i in range(n):
    if i >= 30:
        run += active[i] - active[i - 30]
    quiescent[i] = 1 if run < QUIESCENCE_MINUTES else 0


def at(i):
    return datetime.datetime.fromtimestamp(t0 + i * 60)


def in_window(dt, start_h, end_h):
    """start_h..end_h, wrapping past midnight."""
    h = dt.hour
    return (start_h <= h or h < end_h) if start_h > end_h else (start_h <= h < end_h)


settled, up = {}, {}
run_start = 0
for i in range(1, n):
    if quiescent[i] != quiescent[i - 1]:
        run_start = i
    held = i - run_start + 1
    dt, start_dt = at(i), at(run_start)
    # The run must both complete AND have started inside the window - the
    # automations carry the same condition. Without it a restless spell starting
    # at 02:00 and running into the morning gets recorded as the time he got up.
    if (quiescent[i] and held >= SETTLED_HOLD
            and in_window(dt, 20, 3) and in_window(start_dt, 20, 3)):
        night = (dt - datetime.timedelta(hours=12)).strftime("%m-%d")
        settled.setdefault(night, start_dt)
    if (not quiescent[i] and held >= UP_HOLD
            and in_window(dt, 5, 12) and in_window(start_dt, 5, 12)):
        night = (dt - datetime.timedelta(days=1)).strftime("%m-%d")
        up.setdefault(night, start_dt)

print("Replay of the v1.8 chair logic over recorded history")
print("(threshold %.1f activity-min per 30, %d-min holds)" % (QUIESCENCE_MINUTES, SETTLED_HOLD))
print()
print("night of     settled      up for the day    hours settled")
for night in sorted(set(settled) | set(up)):
    s = settled.get(night)
    u = up.get(night)
    dur = "-"
    if s and u:
        dur = "%.1f" % ((u - s).total_seconds() / 3600.0)
    print("  %s       %-12s %-17s %s" % (
        night,
        s.strftime("%H:%M") if s else "not detected",
        u.strftime("%H:%M") if u else "not detected",
        dur))

pct = 100.0 * sum(quiescent) / n
print()
print("quiescent for %.1f%% of the whole period" % pct)
for label, lo, hi in (("overnight 23-06", 23, 6), ("daytime 09-20", 9, 20)):
    idx = [i for i in range(n) if in_window(at(i), lo, hi)]
    if idx:
        print("  %s: quiescent %.1f%% of the time"
              % (label, 100.0 * sum(quiescent[i] for i in idx) / len(idx)))
