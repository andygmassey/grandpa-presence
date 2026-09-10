# CLAUDE.md

Instructions for Claude Code when working on this project.

## MANDATORY: Config File Edit Rules

**These rules are NON-NEGOTIABLE. Violating them wastes hours of user time.**

### Before ANY edit to YAML/config files:
1. **READ THE ENTIRE FILE FIRST** - Not just the section you're changing
2. **BACKUP FIRST** - `cp file.yaml file.yaml.bak` before any modification
3. **ONE CHANGE AT A TIME** - Make one change, verify it works, then proceed
4. **NEVER USE SED ON YAML** - Use the Edit tool with exact string matching only

### When editing dashboards (status.yaml):
1. **LIST ALL EXISTING CARDS** before making changes - count them
2. **VERIFY CAMERAS STILL EXIST** after any edit
3. **VERIFY ROOM STATUSES STILL EXIST** after any edit
4. **VERIFY CONFIG OPTIONS STILL EXIST** after any edit
5. **If you remove something by accident, STOP and restore from backup immediately**

### When editing automations:
1. **READ the full automation** before changing any part of it
2. **TEST the logic mentally** - trace through what will happen
3. **CHECK trigger.to_state vs now()** - know which time you're capturing

### After ANY config change:
1. **Restart HA** and verify it comes up without errors
2. **CHECK THE DASHBOARD** in a browser - don't assume it worked
3. **If something broke, restore backup FIRST before trying another fix**

### NEVER:
- Claim something is fixed without testing it
- Make multiple changes at once hoping they all work
- Use sed/awk for structured file edits
- Delete sections to "simplify" - you'll remove working features

---

## CRITICAL: Shared Pi - Two Projects

This Pi runs **TWO separate projects**:

| Project | Local Folder | Purpose | Pi Location |
|---------|--------------|---------|-------------|
| **Gramps Transcriber (BK001)** | `BK001 - Gramps Transcriber/01 - Code/` | Real-time phone caption display | `/home/massey/gramps-transcriber/` |
| **Dad Presence (BK004)** | `BK004 - Dad Presence/` | Home Assistant elderly monitoring | `/home/massey/ha-config/` + Docker |

**Both projects share the same Raspberry Pi 5.**

**Sister project:** Gran Presence (BK0003) - same HA architecture for MiL

---

## Project Overview

This is the "Dad Presence" project (BK004) - a Raspberry Pi 5-based elderly monitoring system using Home Assistant, InfluxDB, and Grafana. It monitors Dad's activity via Xiaomi presence sensors and Reolink cameras, sending alerts when unusual patterns are detected.

## Current Status: OPERATIONAL

The system is fully operational with:
- Bedroom presence sensor (Xiaomi)
- Shower Room presence sensor (Xiaomi)
- Living Room and Conservatory cameras (Reolink E1 Pro)
- Grafana dashboards configured
- All automations tuned for Dad's schedule

---

## Reolink E1 Pro Cameras (WORKING)

| Camera | Motion Entity |
|--------|---------------|
| Living Room | binary_sensor.gramps_living_room_motion |
| Conservatory | binary_sensor.gramps_conservatory_motion |

Credentials: see `secrets.yaml`

---

## Working Xiaomi Entities

| Entity | Purpose |
|--------|---------|
| sensor.xiaomi_03_85df_occupancy_sensor | Bedroom presence |
| sensor.xiaomi_03_85df_battery_level | Bedroom battery % |
| binary_sensor.bedroom_occupied | Bedroom template sensor |
| sensor.xiaomi_03_b987_occupancy_sensor | Shower room presence |
| sensor.xiaomi_03_b987_battery_level | Shower room battery % |
| binary_sensor.shower_room_occupied | Shower room template sensor |

---

## Key Input Helpers

| Entity | Purpose |
|--------|---------|
| input_boolean.dad_monitoring_enabled | MUST BE ON for alerts to work |
| input_datetime.dad_last_activity | Updated on presence detection |
| input_datetime.dad_bed_time | Detected bed time |
| input_datetime.dad_wake_time | Detected wake time |
| input_datetime.dad_avg_wake_time | Rolling average wake time |

---

## Automations (Tuned for Dad's Schedule)

Dad typically goes to bed 11pm-midnight and wakes 6-7am.

| Automation | Trigger | Notes |
|------------|---------|-------|
| Track Last Activity | Any presence/motion | Updates dad_last_activity |
| Daytime No Activity | 1 hour no activity | 7am-11pm |
| Nighttime No Activity | 8 hours no activity | 11pm-7am |
| Morning Check | 8am if no activity today | URGENT alert |
| Daily Summary | 7am email | Sleep pattern + status |
| Late Wake Alert | 45 mins past avg wake | If still in bedroom |
| Bed Time Detection | Bedroom occupied after 10pm | Records bed time |
| Wake Time Detection | Bedroom vacated 5am-10am | Records wake time + updates avg |
| Low Battery | Sensor < 25% | Email alert |
| System Health | Disk > 80%, CPU > 75C | Email alerts |
| Motion Snapshots | Camera motion | Captures RTSP snapshot |

---

## v1.4.1 Features: Email Notification Rate Limiting (Jan 2026)

### Problem Solved
Xiaomi sensors flapping online/offline caused notification spam:
- 5 "Integration Restarted" emails in 24 hours
- 8 "Sensors Back Online" emails in 24 hours

The auto-restart automation had a 1-hour rate limit, but the recovery notification had NO rate limiting and no hysteresis.

### Changes

**New Input Helper:**
- `input_datetime.xiaomi_recovery_notification_sent` - Tracks last recovery notification timestamp

**Auto-Restart Rate Limit:** Increased from 1 hour to **4 hours**
- Reduces maximum restart notifications from 24/day to 6/day

**Recovery Notification - Hysteresis:**
- Now requires sensors to be stable online for **5 minutes** before sending notification
- Prevents spam from brief recovery periods before re-failing

**Recovery Notification - Rate Limiting:**
- Only sends once per **24 hours** (even if sensors flap multiple times)
- Records timestamp in `xiaomi_recovery_notification_sent` helper

### Expected Results
- Auto-restart: Max 1 email per 4 hours (if sensors keep failing)
- Recovery: Max 1 email per 24 hours (even if sensors flap multiple times)
- **Total worst case: ~7 emails/day vs. 13+ previously**

---

## v1.4 Features: Sensor Staleness Tracking & Auto-Recovery (Jan 2026)

### Problem Solved
Xiaomi cloud API can fail silently, causing sensors to report stale data. This led to false "no activity" alerts because the system couldn't distinguish between "no presence detected" and "sensor not updating".

### New Input Helpers

| Entity | Purpose |
|--------|---------|
| input_datetime.bedroom_sensor_last_update | Tracks last update from bedroom sensor |
| input_datetime.shower_room_sensor_last_update | Tracks last update from shower room sensor |
| input_datetime.xiaomi_last_restart | Rate-limits auto-restart attempts |

### New Template Sensors

| Entity | Purpose |
|--------|---------|
| sensor.bedroom_sensor_age | Human-readable age ("5 min ago", "2 hr ago") |
| sensor.shower_room_sensor_age | Human-readable age for shower room sensor |
| sensor.bedroom_sensor_stale | True if bedroom sensor >15 min old |
| sensor.shower_room_sensor_stale | True if shower room sensor >15 min old |

### New Automations

| Automation | Trigger | Action |
|------------|---------|--------|
| Dad - Initialize Sensor Timestamps | HA start | Sets timestamps to now() after 30s delay |
| Dad - Track Bedroom Sensor Update | Illumination or occupancy change | Updates bedroom_sensor_last_update |
| Dad - Track Shower Room Sensor Update | Illumination or occupancy change | Updates shower_room_sensor_last_update |
| Dad - Cloud Offline Detection | Both sensors stale >15 min | Sets xiaomi_cloud_available OFF |
| Dad - Cloud Online Detection | Both sensors fresh | Sets xiaomi_cloud_available ON |
| Dad - Xiaomi Auto-Restart | Cloud offline for 30 min | Reloads Xiaomi config entry (rate-limited, see v1.4.1) |

### Dashboard Changes
- Room Status table now shows sensor ages with staleness warnings
- Warning banner appears when Xiaomi Cloud is offline

### Xiaomi Miot Config Entry ID
Config entry ID used by auto-restart automation is stored in the automations file. Update it if you re-add the integration.

---

## Troubleshooting

### Xiaomi Cloud Authentication Failure (Most Common Issue)

**Symptoms:**
- Email alert: "Presence Sensors Still Offline"
- HA logs show: `MiCloudException: Too many failures when login to Xiaomi`
- HA logs show: `MiCloudNeedVerify: need_verify`
- Dashboard shows sensors as stale/unavailable
- `input_boolean.xiaomi_cloud_available` is OFF

**Cause:**
Xiaomi's cloud API periodically expires authentication tokens and requires manual re-verification (2FA). This typically happens every few weeks. The auto-restart automation cannot fix this because it's an authentication issue, not a temporary network glitch.

**Solution:**
1. Go to HA: **Settings -> Devices & Services**
2. Find **Xiaomi Miot Auto** integration
3. Click **three dots -> Configure**
4. Re-enter Xiaomi account credentials
5. Complete verification (SMS code or Mi Home app approval)
6. Click **three dots -> Reload**
7. Verify sensors come back online (check logs for errors)

**Prevention:**
- Keep Xiaomi Miot integration updated (check for updates regularly)
- v1.1.2+ has improved login failure handling

**History:**
- 2026-01-20: Authentication expired, required manual 2FA re-verification. Updated Xiaomi Miot v1.1.1 -> v1.1.2, re-authenticated, sensors restored.

### Storage Corruption (core.config)

**Symptoms:**
- HA alert: "Storage corruption detected for core.config"
- Error: "Input is a zero-length, empty document"

**Cause:**
Disk write issue caused the config file to be zeroed out (empty).

**Solution:**
- HA auto-recovers by creating a default config
- Check the current `/config/.storage/core.config` is valid JSON
- If valid, just dismiss the alert (click Submit)
- If invalid, restore from backup or the `.corrupt.*` file if it has content

---

## Target Pi Details

- **Tailscale IP:** (see secrets / deploy notes)
- **SSH User:** massey
- **SSH Command:** `ssh massey@<TAILSCALE_IP>`

## Key File Locations on Pi

| Path | Purpose |
|------|---------|
| ~/docker-compose.yml | Container orchestration |
| ~/ha-config/ | Home Assistant config directory |
| ~/ha-config/configuration.yaml | Main HA config |
| ~/ha-config/automations.yaml | Monitoring automations |
| ~/ha-config/dashboards/status.yaml | Status dashboard |
| ~/watchdog.sh | Container health check |
| ~/influxdb-data/ | InfluxDB data volume |
| ~/grafana-data/ | Grafana data volume |

## Service Ports

| Service | Port |
|---------|------|
| Home Assistant | 8123 |
| InfluxDB | 8086 |
| Grafana | 3000 |

## Credentials

All credentials are stored in:
- `homeassistant/secrets.yaml` - HA secrets (SMTP, API keys, camera passwords)
- `.env` - Docker environment variables (InfluxDB, Grafana passwords)

**These files are gitignored and must never be committed.**

## Common Commands

```bash
# SSH to Pi
ssh massey@<TAILSCALE_IP>

# Check containers
docker ps

# Restart HA
docker restart homeassistant

# Check HA logs
docker logs homeassistant --tail 50

# Restart all containers
cd ~ && docker compose restart
```

## Reference Project

The Gran Presence project (BK0003) has aligned config and dashboards.

---

## Troubleshooting History

### 2026-01-19: Timezone Fix (v1.4.2)

**Symptoms:**
- Bed times not being detected properly
- `dad_avg_wake_time` showing 04:00 (nonsense value)
- Time-based automations behaving incorrectly

**Root Cause:**
HA timezone was set to `Asia/Hong_Kong` instead of `Europe/London`. All time-based automations were 8 hours off. The bed time condition `after: '22:00:00'` was being evaluated in HK time, meaning it would only trigger at 6am UK time.

**Fix:**
Changed `/config/.storage/core.config` -> `time_zone` from `Asia/Hong_Kong` to `Europe/London`, then restarted HA.

### 2026-02-01: Daily Summary Alignment (v1.4.3)

**Changes:**
- Daily summary time changed from 07:00 -> **08:00** (aligned with Gran)
- Subject line now prefixed with emoji for easy identification

**Both systems now send daily summaries at 08:00 local time.**

### 2026-02-01: Xiaomi Quick Reload - Two-Tier Recovery (v1.5)

**Problem:**
Xiaomi sensors frequently become stale due to transient cloud API issues. The existing 30-minute wait + 4-hour rate limit was too conservative - a simple integration reload usually fixes it within seconds.

**Solution - Two-Tier Approach:**

| Tier | Trigger | Rate Limit | Action | Email |
|------|---------|------------|--------|-------|
| **Quick Reload** | 10 mins stale | 30 mins | Silent reload | No |
| **Persistent Issue** | 30 mins stale | 4 hours | Reload + alert | Yes |

**New Components:**
- `input_datetime.xiaomi_last_quick_reload` - tracks quick reload timestamps
- `dad_xiaomi_quick_reload` automation - silent reload after 10 mins

**Timeline when sensors go stale:**
```
0 min   - Sensor stops updating
15 min  - Cloud marked offline (xiaomi_cloud_available -> OFF)
25 min  - Quick reload triggered (silent)
55 min  - If still stale, another quick reload (30 min rate limit)
30 min+ - If still offline, Tier 2 kicks in with email notification
```

**Key Learning:**
- Integration reload (`homeassistant.reload_config_entry`) is lightweight and fast
- Most Xiaomi cloud issues are transient and resolve with a quick reload
- Silent reloads reduce notification fatigue while maintaining reliability

### 2026-02-01: Quick Reload Timing Fix (v1.5.1)

**Problem:**
Quick reload was triggering on `xiaomi_cloud_available` being OFF for 10 mins, but that boolean only turns OFF at 15 mins stale. Result: quick reload fired at 25 mins (15+10), AFTER the cloud offline email at 20 mins.

**Fix:**
Changed quick reload to trigger directly on sensor staleness (10 min threshold) using a template trigger, same pattern as cloud offline detection but with 600s instead of 900s threshold.

**Correct Timeline:**
```
0 min   - Sensor stops updating
10 min  - Quick reload (silent)
20 min  - Cloud offline email (15 min stale + 5 min for:)
30 min  - Tier 2 restart + email
```

**Full System Audit Performed:**
- All timing windows verified correct
- Rate limits: Quick reload 10 min (v1.5.2), Auto-restart 4 hr
- Bed time: Gran 19:00-06:00, Dad 22:00-06:00
- Activity alerts: Day 07:00-22:00, Night 22:00-07:00
- Cloud online requires BOTH sensors fresh (prevents flapping)
- No other timing bugs found

### 2026-02-01: Quick Reload Rate Limit Reduction (v1.5.2)

**Problem:**
Cloud offline email still firing despite quick reload feature. Sensors would recover briefly after quick reload, then go stale again within the 30-minute rate limit window.

**Fix:**
Reduced quick reload rate limit from 30 minutes to **10 minutes**.

**New timeline:**
```
0 min   - Sensor goes stale
10 min  - Quick reload #1
20 min  - Quick reload #2 (if still stale)
30 min  - Quick reload #3 + Tier 2 persistent issue email
```

**Benefits:**
- 3 reload attempts before "persistent issue" email (was 1)
- Max 6 reloads/hour (was 2/hour) - still reasonable
- Better recovery for transient Xiaomi cloud issues

### 2026-02-04: Bed Time Detection Fix - Template Binary Sensors (v1.6)

**Symptoms:**
- Bed time showing very late times (4-5am) instead of actual bedtime
- Binary sensors stuck in "unknown" state after HA restart
- Bed time detected only when Xiaomi cloud recovered, not actual bedtime

**Root Cause:**
Template binary sensors with `availability` conditions have a startup race condition:
1. HA starts, binary sensor created at T+0 with state "unknown"
2. Xiaomi integration loads at T+2 seconds, sensor becomes available
3. Binary sensor stays "unknown" because no state CHANGE occurred
4. If cloud was offline during actual bedtime, first detection is when cloud recovers

**Fix:**
Changed template binary sensors from **state-based** to **trigger-based**:

```yaml
# OLD (broken - state-based with availability)
- binary_sensor:
    - name: "Bedroom Occupied"
      state: "{{ 'has' in states('sensor.xiaomi...') }}"
      availability: "{{ states('sensor.xiaomi...') not in ['unknown', 'unavailable'] }}"

# NEW (working - trigger-based)
- trigger:
    - platform: state
      entity_id: sensor.xiaomi_03_85df_occupancy_sensor
    - platform: homeassistant
      event: start  # Re-evaluate after HA startup!
  binary_sensor:
    - name: "Bedroom Occupied"
      state: >
        {% set s = states('sensor.xiaomi_03_85df_occupancy_sensor') | lower %}
        {{ s not in ['unknown', 'unavailable', ''] and ('has' in s or 'someone' in s) }}
```

**Key Learning:**
- `platform: homeassistant event: start` trigger ensures re-evaluation AFTER HA is fully loaded
- Aligned with Gran's system (same fix applied to both)

### 2026-02-06: Auto-Restart Bug Fix (v1.6.1)

**Problem:**
Auto-restart automation only triggered ONCE when cloud went offline. If it stayed offline for extended periods, no re-trigger occurred even after the 4-hour rate limit expired.

**Root Cause:**
State trigger `to: 'off' for: 30 minutes` only fires on state CHANGE. Once cloud is offline, staying offline doesn't re-trigger the automation.

**Fix:**
Changed from **state trigger** to **time-based trigger**:

```yaml
# OLD (broken - only triggers once)
trigger:
  - platform: state
    entity_id: input_boolean.xiaomi_cloud_available
    to: 'off'
    for: minutes: 30

# NEW (working - checks every hour)
trigger:
  - platform: time_pattern
    hours: "/1"
condition:
  - Cloud must be offline
  - Sensors stale for 30+ minutes
  - Last restart was 4+ hours ago
```

Now checks every hour and will retry restart every 4 hours while offline.

**Note:** Cannot auto-fix expired Xiaomi authentication - requires manual 2FA re-authentication via HA UI.

### 2026-03-14: Xiaomi Miot Update v1.1.2 → v1.1.4

**Problem:**
Recurring Xiaomi cloud auth expiry every 1-2 weeks requiring manual 2FA re-verification.

**Fix:**
Updated Xiaomi Miot Auto from v1.1.2 to v1.1.4. Key fixes in this update:
- v1.1.3: "fix token retrieval issue" (#2795)
- v1.1.4: "fix get device token" (#2798)

Re-authenticated and restarted HA. Sensors came back online cleanly with no errors.

**Expected improvement:** Token fixes should reduce or eliminate the frequent auth expiry cycle.

### 2026-08-13: Chair-Era Rebuild - Settled/Up Replaces Bed/Wake (v1.8)

**Trigger:** Dad has taken to sleeping in his living room armchair rather than
going to bed, and the daily summary was reporting Bed Time 00:00:00 / Wake Time
00:00:00.

#### What the investigation actually found

The chair was not the cause. Bed-based tracking had never worked:

- **100 days of InfluxDB history: the bedroom sensor has NEVER recorded presence
  between 20:00 and 08:00.** `binary_sensor.bedroom_occupied` changed state 31
  times in 100 days. Every presence burst falls between 09:46 and 13:39 local
  and lasts 1-5 minutes - someone walking in to make the bed.
- In the 10-day recorder window the raw bedroom sensor reported `has one` **3
  times**, against 1,013 `no one`. The shower room sensor, same model, reported
  `has one` **222 times** - so the hardware and cloud path are fine. The bedroom
  unit either cannot see the bed or cannot hold a still person lying down.
  **Repeat Gran's placement test (lie still for 5 minutes, sensor must hold
  presence) on the next visit before trusting it again.**
- `dad_detect_bed_time` required 10 unbroken minutes of bedroom occupancy, which
  has never happened, so `dad_bed_time` had sat at 00:00:00 throughout and
  `dad_avg_wake_time` was frozen at a stale 08:37.
- **Three alerts were silently dead.** Late Wake required `bedroom_occupied` to
  be on. Morning Check required no activity at all since midnight, impossible
  with him in the living room all night. The "he's in bed" suppression on both
  no-activity alerts keyed off a bed time that was never recorded.
- **Thresholds were far too loose.** Longest real gap between ANY sensor event
  over 10 days: 88 min daytime, 169 min overnight - against alert thresholds of
  4h and 12h.
- **Xiaomi dropouts:** both sensors blink `unavailable` for 1-2s about every 11
  minutes (2,020 dropouts each per 10 days, 8.3/hour). Dad's templates lacked
  Gran's v1.8.4 sticky hold, so each blink was a false off/on pair.
- **3-10 shower room trips every night between 23:00 and 05:00**, without
  exception. Inflated by the dropout double-counting, but the pattern is real.

#### The new model

"Bed time / wake time" is replaced by **settled / up for the day**, which is
location-agnostic, plus `input_select.dad_sleep_location` (bed / chair /
unclear) recording where. Both have two detection paths:

| Path | Rule | Quality |
|------|------|---------|
| Bedroom (preferred) | occupied 30 min continuous, 20:00-03:00 / empty 20 min continuous, 05:00-12:00 | Measurement |
| Chair (fallback) | 30-min rolling movement below/above threshold for 30 min | Estimate |

The chair path rests on `sensor.dad_activity_30m`, a rolling history_stats total
over `binary_sensor.dad_activity_raw`, and `binary_sensor.dad_quiescent`
(activity below `input_number.dad_quiescence_minutes`).

**Bedroom occupancy is deliberately NOT an activity source** - it is a location
signal. An mmWave sensor holds presence while he lies still, so counting it as
activity would read a night in bed as 24h of continuous activity. Both
no-activity alerts suppress on bedroom occupancy directly instead. Same
separation as Gran v1.8.2.

#### Parameters were backtested, not guessed

`scripts/backtest_sleep.py` replays the logic over recorder history. Findings:

- A tight quiescence threshold (2 activity-min per 30, which the overnight duty
  cycle suggested on paper) found a settled period on only **3 nights out of
  10** - he shifts in the chair, and person detection pulses, often enough to
  break the run. **10 min per 30 finds one on 9 nights out of 10**, between
  20:14 and 00:29, with up times of 07:25-08:46.
- The backtest also caught a **trigger bug**: a state trigger with `for:` fires
  exactly once, and if the time condition rejects it at that moment it never
  fires again. A quiet run starting at 02:00 was being recorded as an up time of
  02:04. Both chair automations now carry a `/15` time_pattern safety net plus a
  condition that the run itself started inside the window. (Same class of bug as
  v1.6.1 and Gran v1.9.1.)

**Honest limitation:** sitting still watching television and sleeping in the
same chair are identical to a camera. The chair path detects "settled for the
evening", not sleep onset, and is labelled `(estimated)` everywhere it appears.
The morning figure is the more trustworthy of the two. **A presence sensor aimed
at the chair is the proper fix** - same Xiaomi model as the others, so no code
changes needed beyond pointing a template at it.

#### Alert changes (all thresholds evidence-backed)

| Alert | Was | Now | Basis |
|-------|-----|-----|-------|
| Daytime no activity | 4 hr, 07:00-23:00 | **2 hr**, 07:00-22:00 | Longest real daytime gap 88 min, plus headroom |
| Nighttime no activity | 12 hr, 23:00-07:00 | **3.5 hr**, 22:00-07:00 | Longest real overnight gap 169 min |
| Morning check | No activity since midnight | **No shower room visit since 04:00** | Every day on record has one by 06:29; zero false alarms backtested |
| Late wake | Required bedroom occupied (dead) | **Late Rise** - 45 min past avg up time, still settled | Works from the chair |

The nighttime alert deliberately does **not** stand down once he has settled -
for a chair sleeper, "no movement anywhere" is the only thing separating
sleeping from collapsed.

#### Other fixes ported from Gran

- Sticky occupancy templates that hold through cloud dropouts (v1.8.4)
- AI person detection as an activity source (v1.8.3)
- Composite `*_occupied` room sensors, motion OR person with a 10-min hold (v1.9)
- `_prev` helpers so the 08:00 email is not reading values that reset at noon,
  and bathroom count parked before the midnight reset (v1.9)
- Camera offline alert - there was none (v1.9)
- Per-room history_stats defined in YAML so they cannot silently go missing (v1.9)
- Bathroom counter and the extended-presence alert now watch the sticky sensor.
  The extended-presence alert previously waited for 30 unbroken minutes on a raw
  template that blinks every 11 minutes, so it could almost never fire.

#### New entities

| Entity | Purpose |
|--------|---------|
| `input_datetime.dad_settled_time` / `_prev` | Settled for the night |
| `input_datetime.dad_up_time` / `_prev` | Up for the day |
| `input_datetime.dad_avg_up_time` | Rolling average, replaces `dad_avg_wake_time` |
| `input_select.dad_sleep_location` | bed / chair / unclear |
| `input_number.dad_chair_nights` | Consecutive nights not in the bed |
| `input_number.dad_quiescence_minutes` | Settled threshold (default 10) |
| `input_number.dad_bathroom_visits_yesterday` | Parked before midnight reset |
| `input_number.dad_night_disturbances_yesterday` | Parked before noon reset |
| `counter.dad_night_disturbances` | Shower trips 22:00-07:00 |
| `binary_sensor.dad_activity_raw` | Any movement, no hold - history_stats input |
| `binary_sensor.dad_quiescent` | Below the settled threshold |
| `binary_sensor.living_room_occupied` / `conservatory_occupied` / `kitchen_occupied` | Motion OR person, 10-min hold |
| `sensor.dad_activity_30m` | Rolling 30-min activity total (hours) |
| `sensor.*_time_yesterday` | Per-room hours |
| `input_datetime.dad_camera_alert_sent` | Camera alert rate limit |

`dad_detect_bed_time` was removed, superseded by `dad_detect_settled_bedroom`.
`dad_bed_time` / `dad_wake_time` are kept and still written by the bedroom path,
so a return to the bed shows up in the history.

#### Note on `initial:`

`initial:` is deliberately KEPT on the two alert thresholds and the quiescence
threshold, so they are pinned in version control rather than left to whatever
was last clicked in the UI. **Changing them in the dashboard will not survive a
restart - change them here.** (Gran removed `initial:` for the opposite reason
in v1.8.3; the difference is that these are the primary safety net now.)

#### Kitchen camera - NOT yet added

A third Reolink is at **192.168.1.114** (MAC `ec:71:db:f8:0b:37`). It pings, and
port 9000 (Baichuan) is open, but **80, 443 and 554 are all closed** and it
rejects the password the other two cameras use. So: HTTP/HTTPS/RTSP are disabled
in its settings and it has its own password.

To finish: in the Reolink app enable HTTPS and RTSP (Settings > Network >
Advanced > Port Settings), then add it in HA (Settings > Devices & Services >
Add Integration > Reolink, host 192.168.1.114). Name it **Gramps Kitchen** so the
entities land as `binary_sensor.gramps_kitchen_motion` /
`binary_sensor.gramps_kitchen_person` - all the config already references those
and is inert until they exist.

#### Also fixed

The dashboard's Grafana iframes pointed at `100.127.255.80`, an old Tailscale
address for the Pi (now `100.99.134.78`), so all three charts were broken. The
repo copy keeps the `YOUR_IP` placeholder for publishing; the Pi copy has the
real address substituted at deploy time.

---

## HA Repairs

Three repair issues, investigated 2026-08-13 against HA 2026.7.1. One is fixed
properly, one must be Ignored (not actioned), one is a safe delete. Details each.

### 1. "The InfluxDB YAML configuration is being removed" – FIXED in v1.8.1

Resolved properly on 2026-08-13. The nuance the repair dialog spells out (and
that an over-cautious first read here missed): only the **connection and auth
keys** need to go - `include`, `exclude`, and `tags` **stay in YAML**. The
connection was already auto-imported into a config entry
(Settings > Devices & Services > InfluxDB, `source: import`, holds url + token +
org + bucket + api_version).

What was done: removed `api_version, host, port, ssl, token, organization,
bucket` from the `influxdb:` block, leaving `tags`, `tags_attributes`,
`include`. Verified after restart that (a) data still flows to InfluxDB and (b)
the include filter still limits export to the ~14 listed entities, NOT every
entity in HA. The integration only raises the repair when a CONNECTION-schema
key is present in YAML (source: `influxdb/__init__.py`, checks
`config.keys() & COMPONENT_CONFIG_SCHEMA_CONNECTION`), so it will not re-raise.

**Still do NOT delete the whole `influxdb:` block** - without `include:` the
filter falls back to `default_filter_settings` and every entity in HA gets
exported. The block must remain, just without the connection keys.

The stale July 8 issue may linger in the badge until dismissed once; it will not
come back. The `influxdb_token` secret is kept in secrets.yaml in case the config
entry ever needs recreating. Apply the same change to Gran's config.

### 2. "The SMTP YAML configuration is being removed" – DO NOT ACT

There is already an `smtp` config entry (`email_family`), but it creates three
**per-recipient notify entities**:

```
notify.email_family_alisonmassey_mac_com
notify.email_family_emmaj_oneill_icloud_com
notify.email_family_me_andymassey_com
```

Every automation calls `notify.email_family`, the legacy service that the YAML
block provides. Removing the YAML breaks **every alert in the system**.

Worse, migrating is not just a find-and-replace. The entity platform's method is
`MailNotifyEntity.send_message(self, message, title)` - **no `data` parameter**.
The legacy `MailNotificationService.send_message(self, message, **kwargs)`
handles `ATTR_DATA` and calls `_build_html_msg`. Every email this system sends is
HTML. Migrating today turns all of them into plain text.

**This is a time bomb:** when HA finally removes YAML notify, the alerts stop.
When that happens the options are (a) the smtp notify entity has gained HTML
support by then, or (b) add a `script.notify_family` that fans out to the three
entities and change every `service: notify.email_family` to call it, accepting
plain text. Check this at every major HA upgrade.

### 3. "Authentication expired for Occupancy Sensor B987" – safe to delete

A dead `xiaomi_ble` config entry from 2026-01-03, seven months stale. **Nothing
depends on it.** Every sensor the system actually uses comes from `xiaomi_miot`
(cloud) - confirmed in the entity registry. The only entity this entry ever
created is `sensor.occupancy_sensor_b987_signal_strength`, which is
`disabled_by: integration`.

Delete the entry in the UI to clear the badge (Settings > Devices & Services >
Xiaomi BLE > delete).

**Do not bother re-authenticating it as things stand.** Local BLE would be a real
win - it bypasses the Xiaomi cloud entirely, so no 11-minute dropouts and no
recurring 2FA expiry - but the Pi cannot hear the sensor: a 15-second BLE scan
found 10 devices and the sensor's MAC (`B4:89:31:66:B9:87`) was not among them.
It would need a Bluetooth proxy (e.g. an ESPHome device) near the shower room
first. Worth considering if the cloud auth expiry becomes annoying again.

### 2026-09-08: September Review - Kitchen-Based Rise, Camera Blackout, Person Counting (v2.0)

Triggered by Andy: "we often get Dad - Late Getting Up emails a while after he
has been up for a while", plus a request to record when he has company (he has
said he is lonely). Full analysis artefact:
https://claude.ai/code/artifact/efde2996-75d6-42cd-91d9-188f31718d95

#### THE v1.8 METRIC ERROR - read this before touching the settled logic

**I calibrated on one metric and shipped another.** The v1.8 backtest counted
*minutes containing any activity*. The sensor actually deployed,
`sensor.dad_activity_30m` built on `history_stats`, measures *seconds the source
was ON, summed*. Dad's cameras fire in bursts with a **median duration of 4.8
seconds** (p90 12.8s), so the two differ by roughly 10x.

Measured on the same half-hours:

| Half-hour | Live sensor (mins ON) | Backtest (mins w/ activity) | Live sensor said |
|-----------|----------------------|------------------------------|------------------|
| Sat 08:37, he is up | 0.6 | 12 / 30 | "settled" |
| Sat 16:37, afternoon | 0.9 | 13 / 30 | "settled" |
| Sun 03:37, fast asleep | 10.6 | 20 / 30 | "awake" |
| Sun 00:37, fast asleep | 3.0 | 28 / 30 | "settled" |

The live metric **reads higher at 3am than at 8:30am**. It is not measuring
wakefulness at all. Consequences: `dad_quiescent` sat on "settled" nearly all
day, the chair "up for the day" rule (30 unbroken minutes of non-settled) rarely
completed, and the Late Rise alert - which only fired *while he still looked
settled* - went off mid-morning on a man who had been up for hours.

Recorded "up" vs. when he actually went to the kitchen:

| Day | First kitchen activity | System recorded | Late by |
|-----|------------------------|-----------------|---------|
| Sat 29 Aug | 09:00 | 11:18 | 2h 18m |
| Wed 02 Sep | 08:43 | 11:22 | 2h 39m |
| Thu 03 Sep | 07:50 | never recorded | - |
| Sat 05 Sep | 08:50 | never recorded | - |
| Mon 07 Sep | camera dead | 11:13 | - |

**Rule going forward: a backtest must compute EXACTLY what the deployed sensor
computes.** If the backtest and the sensor are different code, they are
different metrics. `scripts/backtest_sleep.py` still measures minutes-with-
activity and is therefore NOT a valid model of `sensor.dad_activity_30m`.

#### Why there is no rate-based fix

Both replacement metrics were tested against history and both fail:

- Event counts: overnight 50-65 per half hour vs. daytime 17-89. No separation,
  because he sleeps in the living room so the camera sees him all night.
- Out-of-chair activity (kitchen/shower/conservatory-person/bedroom, measured
  exactly as history_stats would): night median 0.00 min, **day median 0.20 min**.
  No separation either, because he sits still most of the day as well.

`dad_activity_raw`, `dad_activity_30m` and `dad_quiescent` were therefore LEFT
ALONE rather than re-tuned to another number that would not work. The settled
time remains a rough estimate and is labelled as such. Discrete routine events
are the only reliable markers for Dad, which is what v2.0 uses.

#### Up for the day is now the kitchen (`dad_detect_up_kitchen`)

First kitchen activity over 10 days: **07:50, 08:09, 08:11, 08:41, 08:43, 08:43,
08:50, 09:00, 09:05** - nine mornings out of ten, and **zero** firings between
midnight and 6am. He gets up and makes breakfast.

The chair and bedroom paths are kept as fallbacks; they only fire if the kitchen
path has not already set `dad_up_time`, so a morning the kitchen camera is down
still produces an answer.

#### Late Rise alert rewritten

| | Was | Now |
|---|-----|-----|
| Compared against | mean (`dad_avg_up_time`) | **median** (`sensor.dad_up_median`, 14 days) |
| Margin | +45 min | **+90 min** |
| Window | 05:00-12:00 | 06:00-13:00 |
| Also required | `dad_quiescent` still on (miscalibrated) | **nothing has moved for 60 min** |

The last condition is the important one: if he is moving, he is fine, whatever
any derived sensor thinks. Note `sensor.dad_up_median` reads 11:13 immediately
after this change because it is the median of the OLD broken times - it degrades
safely (alert threshold too late rather than too early) and self-corrects over
a fortnight as real kitchen-based times accumulate.

#### THE KITCHEN CAMERA DIES EVERY NIGHT

Offline **51.8% of the last 10 days**, 13 outages, every one starting at dusk
(19:33-19:55) and ending at first light (06:34-07:33). One outage ran 34.5 hours.
The living room and conservatory cameras were up **100%** of the same period, so
it is not the network.

This is the identical failure Gran's cameras had in July 2026: the IR
illuminator roughly doubles the current draw at the switch to night vision and
browns out a tired 5V supply.

- `dad_kitchen_camera_ir_off` turns `switch.gramps_kitchen_infrared_lights_in_night_mode`
  off whenever the camera reconnects, at 18:30 daily, and at HA start. Costs
  nothing - the camera is dead all night as things stand.
- **If it now survives the night, the power supply is confirmed. Replace it at
  Christmas.** If it still dies, force `select.gramps_kitchen_day_night_mode`
  to `color`.

**And no alert fired for three weeks**, because `dad_camera_offline_alert` was
written in August before the kitchen camera existed and only watched the other
two. The kitchen camera is now in its trigger list and in the alert body.

#### Conservatory phantom motion (safety)

`binary_sensor.gramps_conservatory_motion` fired **1,516 times between midnight
and 6am** over ten days (25/hour) while `gramps_conservatory_person` fired
**zero** in the same hours. Glass, shadows, headlights - not Dad.

Those phantom events fed `dad_last_activity`, which meant the overnight "no
movement anywhere" alert - the one thing between a collapse in the chair and
morning - was being continuously reassured. Raw conservatory motion is now
removed from `dad_activity_raw`, `dad_track_last_activity`,
`dad_track_sustained_activity`, both no-activity alert suppressions, and the
`conservatory_occupied` composite. The camera's **person** detection is used
instead. Motion is still used for `dad_motion_snapshot_conservatory` only.

#### Company detection (loneliness)

Two layers, because one alone is not enough:

1. **Two rooms at once** (`binary_sensor.dad_company`): one man cannot be in two
   rooms simultaneously, so two different rooms showing a person means a second
   person. Person-grade signals only. Validated against history: **zero
   overnight firings**, which is the control that says the method is sound.
   Structural blind spot: a visitor sitting WITH him in the living room is one
   room containing two people, which a yes/no detector cannot see.
2. **Local person counting** (`sensor.living_room_people`), which covers exactly
   that blind spot - see below.

`counter.dad_company_periods` counts distinct visits (reset at noon),
`sensor.dad_company_yesterday` gives hours, and the daily summary reports either
the minutes of company or a plain "No company detected".

**Measured reality over 10 days: no sustained company on any day.** Candidate
two-room overlaps were all 5-7 minutes, which is the length of Dad walking from
the kitchen to his chair, and requiring 10 minutes found nothing at all.

#### Local person counting - how it works

The Reolink AI reports person yes/no with no count, and the camera cannot count
natively (checked: only `ai_person_sensitivity`, no count entity). Counting is
therefore done on the Pi. **No hardware, no one at the house needed.**

| Piece | Location |
|-------|----------|
| venv (onnxruntime 1.29, Pillow, numpy) | `~/personcount/venv` |
| Model: SSD-MobileNetV1, ONNX Model Zoo, 29MB | `~/personcount/ssd_mobilenet.onnx` |
| Counter script | `~/personcount/count_people.py` |
| Output, read by HA | `~/ha-config/person_count.json` -> `sensor.living_room_people` |
| Schedule | cron, every 3 min, 07:00-22:59 |

- **Nothing leaves the house.** The frame is fetched over the LAN, inference is
  local, and the still is deleted immediately. No image is stored or transmitted.
- **No API token needed** - the script writes a JSON file into the HA config
  directory and a `command_line` sensor reads it.
- Credentials are read from `secrets.yaml` at runtime, never hardcoded.
- **A failure writes `state: "error"`, not a silent zero** - "camera unreachable"
  and "nobody there" must not print identically.
- **Television guard:** a person on the TV is still a person to a detector.
  `MIN_BOX_HEIGHT = 0.22` ignores any detection shorter than 22% of frame
  height. Raise it if the count reacts to the telly.
- Runtime ~11.5s per run (mostly the ffmpeg grab), about 1.6% of the Pi.

**Validation:** a zero from a detector and a broken detector print identically,
so the pipeline was proved with an independent positive control - the standard
YOLO test image, known to contain people, returns 2 detections at 0.98/0.89
confidence with the size filter applied. The live camera returning 0 at the same
moment that Reolink's own AI also reported no person is therefore agreement, not
failure. **It has not yet registered a real person; confirm it counts 1 when Dad
is in his chair before trusting a 2.**

#### Other findings

- `~/watchdog.sh` is scheduled on **Gran's** Pi (every 5 min, alongside
  `camwatch.sh` every minute) but **not** on Dad's. Left unscheduled on Dad
  deliberately: all containers on both Pis run `restart: unless-stopped`, so
  Docker already covers the case it was written for. (An earlier note here said
  it was unscheduled on both - that was wrong; Dad's crontab was empty, Gran's
  was not, and I only checked the count.)
- Both Pis healthy: disk 52-53%, CPU 34.6C (Gran) / 48.5C (Dad), Gran up 7 days,
  Dad up 35 days.

#### Gotchas learned this session

- **iCloud eviction produces a FALSE ZERO.** The Gran repo's YAML files were
  evicted (`ls` showed correct sizes, `md5` read them as empty and reported a
  bogus repo/Pi mismatch). Check `find . -flags +dataless` before believing any
  empty result under `~/Documents`; `brctl download <dir>` materialises them.
- **The recorder lags a restart.** New entities can be absent from `states_meta`
  for a minute or two after HA restarts and then appear. Do not conclude a
  template failed to load without re-checking, or reading the log for an actual
  error.
- **`zsh` does not word-split unquoted variables.** `set -- $var` silently
  produced an empty hostname and an ssh failure that looked like a host-key
  problem.
- A `sensor:` key appears many times in these configs (nested under `template:`
  blocks). Anchoring an edit on `sensor:` alone matches 9 places, and adding a
  second top-level `template:` key would silently drop the first one.

#### Still outstanding (Christmas, needs someone at the house)

1. **Presence sensor at Dad's chair** - makes settled/up measured rather than
   estimated. Still the highest-value item.
2. **Front door contact sensor** (~£15) - the reliable answer to "did anyone
   visit", which no camera method fully solves.
3. **Kitchen camera power supply** - if IR-off does not cure the nightly death.
4. **Rotate the shared camera password** - outstanding since 14 August.

### 2026-09-09: Push watchdog - closing the silent-failure hole (v2.1)

The 9 Sep email outage exposed the real gap: **both houses generated their
alerts correctly and threw them away, and nothing said so.** A single delivery
channel cannot report its own failure. Cross-monitoring between the two Pis
would not have helped either - both app passwords died together, so neither
could have emailed about the other.

`~/healthcheck.py` on both Pis, hourly at :17, alerts by **push (ntfy.sh), not
email**, so it works precisely when email is what has broken.

| Check | Catches |
|-------|---------|
| Gmail auth (login then quit, sends nothing) | the 9 Sep failure - a revoked app password |
| Home Assistant answering on :8123 | HA wedged but container up |
| all three containers running | a crashed service |
| any sensor activity in the last 12h | a silent sensor path, which is as bad as a silent alert |
| disk under 85% | slow death |

- Writes `health.json` into the HA config dir for a dashboard card (not yet wired
  to one - worth doing).
- Re-alerts at most once per 6 hours per distinct problem, and sends a single
  "back to normal" when it clears.
- Topic is in `~/.ntfy_topic` (chmod 600) on each Pi. It is a random 20-hex-char
  topic; ntfy topics are public to anyone who knows the name, so messages are
  kept operational ("gramps: email is dead") with no personal or health detail.
- Subscribe: the ntfy app (iOS/Android), add the topic. No account needed.

**Not covered:** if a Pi loses power or internet entirely it cannot push, so
silence still means nothing. A dead-man's-switch (healthchecks.io, free, expects
a periodic ping and shouts when it stops) is the second layer - reachable from
both Pis, tested 9 Sep, not yet set up.

#### Credential rotation helpers

Because credentials must never pass through an agent, each Pi has a script the
human runs. Both prompt with hidden input, TEST against the provider before
writing anything, back up first, and restart HA:

| Script | Where | For |
|--------|-------|-----|
| `~/update_smtp_password.py` | Dad's Pi | `smtp_password` in secrets.yaml |
| `~/update_gran_smtp.py` | Gran's Pi | the SMTP **config entry** (stops HA, edits .storage, starts) |
| `~/rotate_deepseek_key.py` | Mac Mini | DeepSeek key across all hr016 configs, shreds stale backups |

#### Keep one app password per system

The 9 Sep revocation killed the two Pi passwords but NOT the Mac Mini's, which
uses a different one shared across six projects and kept working. That
separation is why the Mini survived. Do not consolidate them.

#### v2.1 verification: the push channel is CONFIRMED WORKING (9 Sep 2026, 21:42 HKT)

Test pushes sent from **both Pis** - the exact path a real alert takes, using the
same `~/.ntfy_topic` file the watchdog reads - were received on Andy's phone.
HTTP 200 from ntfy on both, both confirmed server-side, both delivered. The
alert channel is proven end to end, not merely assumed.

**Gotcha: a scheduled cloud routine CANNOT reach ntfy.sh.** A one-shot cloud
routine was created to re-test the channel at 21:00. It fired on time but its
curl failed:

```
ntfy.sh:443 - connect_rejected
(the egress proxy denied the CONNECT (organization policy))
```

Cloud agent sandboxes block outbound connections to ntfy.sh at the egress proxy.
So **cloud routines cannot be used to test or send to this channel** - only the
Pis themselves, or a local machine, can. Do not build monitoring that depends on
a cloud routine reaching an arbitrary external host; check egress first.

The watchdog itself is unaffected: it runs on the Pis, which have unrestricted
outbound access (verified: both reached ntfy.sh and healthchecks.io).

#### v2.2: dead man's switch - the two houses watch each other

The watchdog could not cover its own worst case: a Pi that loses power or
internet cannot push, so silence from it meant nothing.

Solved without any third-party signup, because the two houses are genuinely
independent - separate addresses, separate internet connections (Dad
192.168.1.x, Gran 192.168.0.x) - and each Pi can reach the other's Home
Assistant over Tailscale. So each now checks the other hourly and pushes on its
behalf:

- Requires **two consecutive misses (~2 hours)** before alerting, so a restart or
  a brief blip does not cry wolf.
- If the *reporting* Pi is the one that lost internet, it simply cannot push and
  stays silent - no false alarm. The other Pi raises it instead.

**Verified by drill, not assumed** (9 Sep 2026, 22:07): with the peer address
pointed at an unroutable IP and state isolated, run 1 (one miss) correctly
stayed quiet and run 2 (two misses) fired and the push reached the phone.

**Optional external layer, drop-in:** put a healthchecks.io ping URL in
`~/.healthchecks_url` on either Pi and it is pinged on every healthy run; if the
pings stop, healthchecks.io alerts independently of both houses. No code change
needed - the file simply has to exist. This covers the only remaining case:
**both** houses down simultaneously, which peer monitoring cannot see.

Coverage now:

| Failure | Caught by |
|---------|-----------|
| Email credential revoked | local watchdog, pushes |
| HA wedged / container dead / disk full | local watchdog, pushes |
| Sensors silent 12h+ | local watchdog, pushes |
| One house loses power or internet | **the other house** |
| Both houses down at once | healthchecks.io, if the URL file is added |

### 2026-09-10: Gran lost every alert path, and the watchdog did not notice (v2.3)

Andy: "I'm getting Dad's daily alert emails, but not Gran's."

**Reconfiguring Gran's SMTP config entry silently removed the legacy
`notify.email_andy` SERVICE.** All 14 automation call sites failed with
`Service not found: Action notify.email_andy not found` - the daily summary, the
late-wake alert, both no-activity alerts, the morning check, bathroom extended
presence, low battery and every system alert. Gran had **no working alert path
at all** from the reconfigure on 9 Sep until 12:34 on 10 Sep.

**The fix was a restart.** Reconfiguring reloads the entry but does not
re-register the legacy service; a full HA restart does. **After reconfiguring
any SMTP entry, restart HA and verify the service** rather than assuming.

#### Two traps worth remembering

1. **Legacy notify services are NOT entities.** Looking for `notify.email_andy`
   in the entity registry or `states_meta` finds nothing even when it exists -
   Dad's working `notify.email_family` does not appear either. The only reliable
   test is functional: call it and see. A temporary automation on a
   `time_pattern` trigger, then check the log, works and needs no API token.
2. **The YAML `notify:` block added here does NOT initialise** ("Failed to
   initialize notification service smtp") because an SMTP config entry already
   exists. Dad has the identical block and the identical harmless error - on
   both machines the working service comes from the **config entry**, not the
   YAML. The block is inert; it is kept only for parity with Dad and as a
   documented dead end so nobody re-derives this.

#### The watchdog gap this exposed

`healthcheck.py` reported **healthy** the entire time every alert in the house
was dead, because it tested that the Gmail credential **authenticated**.
Authenticating is not delivering. It now also greps HA's own log for missing
notify services and reports:

> ALERTS CANNOT BE DELIVERED - Home Assistant reports a missing notify service,
> so alerts are being generated and discarded

Verified against a known-bad log line rather than assumed - the live log reads
clean only because HA rotates it on restart.

**General lesson: test the layer that actually fails.** Two of the three
incidents this week were silent alert-delivery failures that every existing
check called healthy.

### 2026-09-10: The recovery mechanism was causing the failure (v2.5)

Found while verifying that today's alerts had fired. Nothing was reported broken;
this was invisible from the outside.

**`Dad - Xiaomi Quick Reload` had fired 313 times in 72 hours** - every ~11
minutes, day and night, on Dad's Pi, and 298 times on Gran's. It is a recovery
action. It was running as a permanent state.

#### What it was actually doing

| Measurement | Result |
|---|---|
| Median gap between reloads | **11.0 min** (min 10.2) - pinned to the 600s rate limit |
| "Xiaomi cloud dropouts" within 30s of a reload | **406 of 410 (99%)**, median delay **0.0s** |
| Reload rate vs. household activity, by hour | **Pearson r = -0.72** |
| Overnight rate (20:00-05:00) | 5.5/h, the ceiling |
| Busy afternoon rate | 2.0/h |

Two conclusions, both measured, not inferred:

1. **The documented "Xiaomi dropouts every 11 minutes, 2,020 per 10 days" were
   this system's own reloads.** `homeassistant.reload_config_entry` unloads the
   integration, and its entities go `unavailable` for ~2 seconds while it comes
   back. That *is* the blip. It was never a Xiaomi cloud problem. The v1.8
   sticky-occupancy templates were built to paper over a wound that was
   self-inflicted. (They are harmless and stay - but the premise was wrong.)
2. **The staleness test measured the wrong property.** It asked "has the value
   changed recently", using `input_datetime.*_sensor_last_update`, which the
   trackers only advanced on an illumination or occupancy *change*. At 3am in an
   empty room nothing changes - so a perfectly healthy sensor is indistinguishable
   from a dead integration. Hence the -0.72 correlation: **the quieter the house,
   the harder the system "recovered" a sensor that was working perfectly.**

This is the same failure as the v2.0 metric error and the kitchen-camera false
zero: *"found nothing" and "could not look" printing identically.*

#### Why it mattered

~100 needless integration reloads per day per Pi, ~200 across both houses, each
one a fresh cloud login. CLAUDE.md documents recurring `MiCloudException: Too many
failures when login to Xiaomi` and auth expiry "every 1-2 weeks" requiring manual
2FA. **A reload storm at that rate is a very plausible cause of the lockouts the
storm exists to recover from.** Not proven - stated as the leading hypothesis, and
now testable: if the 2FA expiries stop, that was it.

#### The fix

Liveness is now measured from **`last_reported`**, which HA advances on every poll
even when the value is unchanged. Measured on Dad's sensors: median silence
between reports **1 second**, p99 10s. The two tracker automations now run on a
`time_pattern` every minute and write the sensor's `last_reported` into the
existing helper, so **all nine downstream template blocks were left untouched** and
simply became correct.

| Threshold | Old test (state change) | New test (last_reported) |
|---|---|---|
| 600s "stale" | ~100 firings/day | **1 firing in 96h** (0.2/day) |

The one remaining firing is the HA restart window, which genuinely is a gap in
reporting.

**Critical detail, and a bug in the first version of this fix:** when the cloud
really dies, xiaomi_miot sets its entities to `unavailable` - and *that is itself a
report*, so `last_reported` keeps advancing and staleness would never be detected
again. The first deployment had exactly this hole. Both trackers now require the
state to be a real value before counting the report:

```jinja
{% set ok = ['unavailable', 'unknown', ''] %}
{% set ta = (a.last_reported | as_timestamp(0)) if (a and a.state not in ok) else 0 %}
```

So: healthy but quiet -> fresh, no false alarm. Cloud dead -> entities go
unavailable -> helper stops advancing -> staleness detected as designed.

#### Gotchas found while doing this

- **`last_triggered` is NOT recorded.** HA lists it in the automation platform's
  `_unrecorded_attributes`, so the recorder stores only `friendly_name`. Querying
  the states table for it returns `None` for every automation and looks exactly
  like "nothing has ever fired". The readable surface is the **`automation_triggered`
  event** in the `events` table. A uniform zero across 22 rows is the tell.
- **`last_reported_ts` is NULL in the recorder for most rows.** Rows are only
  written on change, so a NULL there says nothing about the live state object.
  Gran's looked entirely NULL while her sensors were reporting normally.
- **Gran's HA blocks on `upnp` at every restart** - roughly 2-4 minutes of
  "Waiting for integrations to complete setup" during which **no automation
  fires**. It does complete. Do not diagnose a template as broken inside that
  window; check the bootstrap line first.
- **Gran's `~/homeassistant` directory is owned by root** (the files inside are
  world-writable). `cp` into it needs sudo; overwriting an existing file with
  `cat > file` works.
