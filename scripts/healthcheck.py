#!/usr/bin/env python3
"""Watchdog for a care-monitoring Pi.

The point: it alerts by PUSH, not email, so it still works when email is the
thing that has broken. On 9 Sep 2026 both houses lost their Gmail app passwords
and could not raise an alarm for ~24 hours; nothing said so. This is that gap.

Checks, hourly:
  1. Can we still authenticate to Gmail?   (login then quit - sends nothing)
  2. Is Home Assistant responding?
  3. Are the containers up?
  4. Has any sensor reported recently?     (a silent sensor path is as bad as a silent alert)
  5. Is the disk filling?

Writes health.json for the dashboard, and pushes to ntfy.sh when something is
wrong. Re-alerts at most once every 6 hours per problem so a persistent fault
cannot spam.
"""
import datetime, json, os, re, socket, sqlite3, ssl, smtplib, subprocess, sys
import urllib.request

HOST = socket.gethostname().lower()
IS_GRAN = "gran" in HOST
NAME = "gran" if IS_GRAN else "gramps"
CFG = "/home/massey/homeassistant" if IS_GRAN else "/home/massey/ha-config"
STATE = "/home/massey/health_state.json"
OUT = CFG + "/health.json"
TOPIC_FILE = "/home/massey/.ntfy_topic"
RATE_LIMIT_H = 6

def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()

def smtp_creds():
    """Dad keeps them in secrets.yaml; Gran in a HA config entry."""
    sec = CFG + "/secrets.yaml"
    if os.path.exists(sec):
        t = open(sec).read()
        u = re.search(r'^smtp_username:\s*"?([^"\n]+)"?', t, re.M)
        p = re.search(r'^smtp_password:\s*"?([^"\n]+)"?', t, re.M)
        if u and p:
            return u.group(1).strip(), p.group(1).strip()
    raw = sh("sudo cat %s/.storage/core.config_entries" % CFG)
    if raw:
        for e in json.loads(raw)["data"]["entries"]:
            if e["domain"] == "smtp":
                return e["data"].get("username"), e["data"].get("password")
    return None, None

problems = []

# 1. email credential
try:
    u, p = smtp_creds()
    if not u or not p:
        problems.append("cannot read the email credentials")
    else:
        s = smtplib.SMTP("smtp.gmail.com", 587, timeout=25)
        s.starttls(context=ssl.create_default_context())
        s.login(u, p)
        s.quit()
except smtplib.SMTPAuthenticationError:
    problems.append("EMAIL IS DEAD - Gmail rejected the app password, so no alert can reach you")
except Exception as e:
    problems.append("email check failed (%s)" % type(e).__name__)

# 2. Home Assistant responding
code = sh("curl -s -o /dev/null -m 15 -w '%{http_code}' http://localhost:8123/")
if code != "200":
    problems.append("Home Assistant not responding (HTTP %s)" % (code or "no reply"))

# 3. containers
for c in ("homeassistant", "influxdb", "grafana"):
    if sh("docker inspect -f '{{.State.Running}}' %s 2>/dev/null" % c) != "true":
        problems.append("container %s is not running" % c)

# 4. is anything still being sensed?
# 2026-12-26: Dad's house is empty now, so activity silence is EXPECTED there.
# For Dad's Pi this became a recorder heartbeat (any fresh state row). Gran's
# side keeps the activity check.
try:
    db = CFG + "/home-assistant_v2.db"
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    if IS_GRAN:
        ent = "input_datetime.mil_last_activity"
        row = con.execute(
            "select max(s.last_updated_ts) from states s join states_meta m "
            "on s.metadata_id=m.metadata_id where m.entity_id=?", (ent,)).fetchone()
    else:
        row = con.execute(
            "select max(s.last_updated_ts) from states s "
            "where s.last_updated_ts is not null").fetchone()
    if not row or not row[0]:
        problems.append("no activity data at all in the recorder")
    else:
        hrs = (datetime.datetime.now().timestamp() - row[0]) / 3600.0
        if hrs > 12:
            what = "no sensor activity recorded" if IS_GRAN else "recorder silent"
            problems.append("%s for %.0f hours" % (what, hrs))
except Exception as e:
    problems.append("could not read the recorder (%s)" % type(e).__name__)

# 4b. Can the alerts actually be DELIVERED?
# On 10 Sep 2026 Gran's notify.email_andy service vanished after an SMTP config
# entry was reconfigured. All 14 automations failed with "Service not found" -
# every alert in that house was dead - and this watchdog reported healthy,
# because it only tested that the CREDENTIAL authenticated. Authenticating is
# not delivering. This reads HA's own log for delivery failures.
LOGF = CFG + "/home-assistant.log"
try:
    if os.path.exists(LOGF):
        recent = sh("sudo tail -n 4000 %s | grep -iE 'Service not found|not found for call_service' "
                    "| grep -i notify | tail -3" % LOGF)
        if recent:
            problems.append("ALERTS CANNOT BE DELIVERED - Home Assistant reports a missing notify "
                            "service, so alerts are being generated and discarded")
except Exception:
    pass

# 5. disk
try:
    pct = int(sh("df / | awk 'NR==2{gsub(/%/,\"\"); print $5}'"))
    if pct > 85:
        problems.append("disk %d%% full" % pct)
except Exception:
    pass

# 6. THE OTHER HOUSE - the dead man's switch.
# A Pi that loses power or its internet cannot push an alert for itself, so
# silence from it would otherwise mean nothing. The two houses are on separate
# addresses and separate internet connections, so each watches the other over
# Tailscale and pushes on its behalf. Requires two consecutive misses (~2 hours)
# so a restart or a brief blip does not cry wolf.
PEER_IP = "100.99.134.78" if IS_GRAN else "100.97.59.13"
PEER_NAME = "gramps" if IS_GRAN else "gran"

try:
    st_pre = json.load(open(STATE))
except Exception:
    st_pre = {}

# 2026-12-25: peer monitoring disabled by agreement - the two systems no
# longer watch each other (Dad's system retired/repurposed; Gran no longer
# alerts if gramps goes dark). Payload keys kept so dashboard JSON is unchanged.
PEER_MONITORING = False

if PEER_MONITORING:
    peer_code = sh("curl -s -o /dev/null -m 15 -w '%%{http_code}' http://%s:8123/" % PEER_IP)
    peer_ok = (peer_code == "200")
    misses = 0 if peer_ok else int(st_pre.get("peer_misses", 0)) + 1
else:
    peer_ok = None
    misses = 0
peer_problems = []
if misses >= 2:
    peer_problems.append(
        "%s's system has been unreachable for %d hours - it may have lost power or "
        "internet, and cannot raise its own alarm" % (PEER_NAME, misses))

healthy = not problems
payload = {"healthy": healthy, "problems": problems,
           "peer": {"name": PEER_NAME, "reachable": peer_ok, "consecutive_misses": misses},
           "peer_problems": peer_problems,
           "checked": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "host": NAME}
try:
    tmp = OUT + ".tmp"
    open(tmp, "w").write(json.dumps(payload))
    os.replace(tmp, OUT)
    os.chmod(OUT, 0o644)
except Exception:
    subprocess.run(["sudo", "tee", OUT], input=json.dumps(payload).encode(),
                   stdout=subprocess.DEVNULL)

# push, rate limited per distinct problem set
def push(msg, priority="high", title="Care system"):
    if not os.path.exists(TOPIC_FILE):
        return
    topic = open(TOPIC_FILE).read().strip()
    if not topic:
        return
    req = urllib.request.Request("https://ntfy.sh/" + topic, data=msg.encode(),
                                 headers={"Title": title, "Priority": priority, "Tags": "warning"})
    try:
        urllib.request.urlopen(req, timeout=20)
    except Exception:
        pass

# Optional external dead man's switch. Drop a healthchecks.io ping URL into
# ~/.healthchecks_url and this pings it on every healthy run; if the pings stop
# (Pi dead, no internet), healthchecks.io alerts independently of this house.
# Covers the one case peer monitoring cannot: BOTH houses down at once.
HC_FILE = "/home/massey/.healthchecks_url"
if healthy and os.path.exists(HC_FILE):
    url = open(HC_FILE).read().strip()
    if url.startswith("https://"):
        try:
            urllib.request.urlopen(url, timeout=20)
        except Exception:
            pass

all_problems = problems + peer_problems
now = datetime.datetime.now().timestamp()
st = st_pre
key = "|".join(sorted(all_problems))
last = st.get(key, 0)
if all_problems and (now - last) > RATE_LIMIT_H * 3600:
    push("%s: %s" % (NAME, "; ".join(all_problems)), title="Care system needs attention")
    st[key] = now
elif not all_problems and st.get("was_broken"):
    push("%s: back to normal" % NAME, priority="default", title="Care system recovered")
st["was_broken"] = bool(all_problems)
st["peer_misses"] = misses
try:
    json.dump(st, open(STATE, "w"))
except Exception:
    pass

print(json.dumps(payload))
sys.exit(0 if (healthy and not peer_problems) else 1)
