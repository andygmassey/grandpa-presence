#!/usr/bin/env python3
"""Count the people the living room camera can see, locally on the Pi.

The Reolink AI only reports person yes/no, so it cannot tell one person from
two - which is the case that matters, because a visitor usually sits WITH Dad in
the living room rather than moving between rooms. This grabs a still, runs a
COCO detector (SSD-MobileNetV1, ONNX Model Zoo) and writes the count to
/config/person_count.json, which Home Assistant reads as sensor.living_room_people.

Nothing leaves the house: the frame is fetched over the LAN, inference is local,
and the still is deleted immediately after. No image is ever stored or sent.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
import onnxruntime as ort
from PIL import Image

SECRETS = "/home/massey/ha-config/secrets.yaml"
OUT = "/home/massey/ha-config/person_count.json"
MODEL = "/home/massey/personcount/ssd_mobilenet.onnx"
CAMERA_IP = "192.168.1.136"          # living room
CONF = 0.45                          # detection confidence floor
PERSON_CLASS = 1                     # COCO: 1 = person
# A person on the TELEVISION is still a person to a detector, and Dad has the
# telly on a lot. Real people in the room fill much more of the frame than
# figures on a screen across the room, so ignore any box shorter than this
# fraction of the frame height. Raise it if the count reacts to the television.
MIN_BOX_HEIGHT = 0.22

_session = None


def write(count, state, confidence=0.0, note=""):
    payload = {
        "count": count,
        "state": state,
        "taken": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "confidence": round(float(confidence), 3),
    }
    if note:
        payload["note"] = note
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f)
    os.replace(tmp, OUT)
    return payload


def rtsp_url():
    """Reuse the credentials already stored for the snapshot command."""
    txt = open(SECRETS).read()
    m = re.search(r"rtsp://[^\s'\"]*" + re.escape(CAMERA_IP) + r"[^\s'\"]*", txt)
    if not m:
        raise RuntimeError("no rtsp url for %s in secrets.yaml" % CAMERA_IP)
    return m.group(0).replace("_sub", "_main")


def grab(path):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-rtsp_transport", "tcp",
           "-i", rtsp_url(), "-frames:v", "1", "-update", "1", path]
    r = subprocess.run(cmd, capture_output=True, timeout=45)
    if r.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) == 0:
        raise RuntimeError("ffmpeg failed rc=%s: %s" % (r.returncode, r.stderr.decode()[:200]))


def count_people(path):
    global _session
    if _session is None:
        _session = ort.InferenceSession(MODEL, providers=["CPUExecutionProvider"])
    img = Image.open(path).convert("RGB")
    img.thumbnail((640, 640))
    arr = np.expand_dims(np.array(img, dtype=np.uint8), axis=0)
    name = _session.get_inputs()[0].name
    boxes, classes, scores, num = _session.run(None, {name: arr})
    classes = np.array(classes).reshape(-1)
    scores = np.array(scores).reshape(-1)
    boxes = np.array(boxes).reshape(-1, 4)   # ymin, xmin, ymax, xmax (normalised)
    keep = []
    for i in range(len(scores)):
        if int(classes[i]) != PERSON_CLASS or scores[i] < CONF:
            continue
        if (boxes[i][2] - boxes[i][0]) < MIN_BOX_HEIGHT:
            continue          # too small to be someone actually in the room
        keep.append(i)
    best = float(max([scores[i] for i in keep])) if keep else 0.0
    return len(keep), best


def main():
    tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    tmp.close()
    try:
        grab(tmp.name)
        n, conf = count_people(tmp.name)
        p = write(n, "ok", conf)
        print(json.dumps(p))
    except Exception as e:
        # A failure must NOT read as "nobody there" - say so explicitly.
        p = write(0, "error", 0.0, str(e)[:120])
        print(json.dumps(p), file=sys.stderr)
        return 1
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
