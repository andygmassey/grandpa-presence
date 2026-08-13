"""Sweep quiescence window / threshold / hold to find settings that detect a
settled period on every night and produce plausible times."""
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


def intervals(entity):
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
spans.sort()
t0 = int(min(s for s, _ in spans))
t1 = int(max(e for _, e in spans))
n = (t1 - t0) // 60 + 1
active = bytearray(n)
for s, e in spans:
    for k in range(max(0, int(s - t0) // 60), min(n - 1, int(e - t0) // 60) + 1):
        active[k] = 1


def at(i):
    return datetime.datetime.fromtimestamp(t0 + i * 60)


def in_window(dt, start_h, end_h):
    h = dt.hour
    return (start_h <= h or h < end_h) if start_h > end_h else (start_h <= h < end_h)


def run(window, thresh, hold):
    quiescent = bytearray(n)
    tot = sum(active[:window])
    for i in range(n):
        if i >= window:
            tot += active[i] - active[i - window]
        quiescent[i] = 1 if tot < thresh else 0
    settled, up = {}, {}
    rs = 0
    for i in range(1, n):
        if quiescent[i] != quiescent[i - 1]:
            rs = i
        held = i - rs + 1
        dt, start_dt = at(i), at(rs)
        if quiescent[i] and held >= hold and in_window(dt, 20, 3) and in_window(start_dt, 20, 3):
            settled.setdefault((dt - datetime.timedelta(hours=12)).strftime("%m-%d"), start_dt)
        if (not quiescent[i]) and held >= hold and in_window(dt, 5, 12) and in_window(start_dt, 5, 12):
            up.setdefault((dt - datetime.timedelta(days=1)).strftime("%m-%d"), start_dt)
    return settled, up


print("window thresh hold | nights settled | nights up | median settled | median up")
best = []
for window in (30, 60):
    for thresh in (2, 3, 4, 5, 6, 8, 10):
        if thresh >= window:
            continue
        for hold in (30, 45, 60):
            s, u = run(window, thresh, hold)
            if not s:
                continue
            ms = sorted(v.hour * 60 + v.minute for v in s.values())[len(s) // 2]
            mu = sorted(v.hour * 60 + v.minute for v in u.values())[len(u) // 2] if u else -1
            print("  %3d    %2d    %2d  |      %2d        |    %2d     |     %02d:%02d      |   %s"
                  % (window, thresh, hold, len(s), len(u), ms // 60, ms % 60,
                     "%02d:%02d" % (mu // 60, mu % 60) if mu >= 0 else "--"))
            best.append((len(s) + len(u), window, thresh, hold, s, u))

best.sort(key=lambda x: -x[0])
score, window, thresh, hold, s, u = best[0]
print()
print("Best coverage: window=%d thresh=%d hold=%d" % (window, thresh, hold))
print("night of     settled      up")
for night in sorted(set(s) | set(u)):
    a, b = s.get(night), u.get(night)
    print("  %s       %-12s %s" % (night,
          a.strftime("%H:%M") if a else "not detected",
          b.strftime("%H:%M") if b else "not detected"))
