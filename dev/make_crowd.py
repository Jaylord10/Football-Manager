"""Make the crowd's sound files with ElevenLabs sound effects (2 Dec) - run on Jay's PC, where his key is.

  python dev/make_crowd.py plan              what's still to make, and about how many credits (40 a second)
  python dev/make_crowd.py make              make them all - skips any already made
  python dev/make_crowd.py make trial        just the three hums and the two goal roars (try those first)
  python dev/make_crowd.py make <id> ...     just these ones (e.g. make ooh_1 boo)
  python dev/make_crowd.py remake <id> ...   make these again (you didn't like how one came out)

Your key: the same as the commentary's (elevenlabs_key.txt in the game folder, or ELEVENLABS_API_KEY).
What gets made: every sound in data/crowd/sounds.json, as data/crowd/audio/<id>.mp3.  Change a sound's "prompt"
there and run make again: just that one's made again.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.dirname(HERE)
SOUNDS = os.path.join(W, "data", "crowd", "sounds.json")
AUDIO = os.path.join(W, "data", "crowd", "audio")
INDEX = os.path.join(AUDIO, "made.json")              # id -> the prompt it was made from (to spot changes)
API = "https://api.elevenlabs.io/v1"
PER_SECOND = 40                                         # credits (ElevenLabs: "40 credits per second")
TRIAL = ("bed_small", "bed_mid", "bed_big", "goal_home_1", "goal_home_2")


def key():
    k = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    f = os.path.join(W, "elevenlabs_key.txt")
    if not k and os.path.exists(f):
        k = open(f).read().strip()
    if not k:
        sys.exit("No ElevenLabs key: put it in a file called elevenlabs_key.txt in the game folder.")
    return k


def make_one(sid, s):
    body = {"text": s["prompt"], "duration_seconds": s["secs"], "loop": bool(s.get("loop")),
            "prompt_influence": 0.5}
    req = urllib.request.Request(API + "/sound-generation?output_format=mp3_44100_128",
                                 data=json.dumps(body).encode(),
                                 headers={"xi-api-key": key(), "Content-Type": "application/json",
                                          "Accept": "audio/mpeg"}, method="POST")
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 4:                  # (too many at once: wait and try again)
                time.sleep(3 * (attempt + 1))
                continue
            sys.exit(f"ElevenLabs said no ({e.code}): {e.read().decode(errors='replace')[:400]}")
        except urllib.error.URLError as e:
            if attempt < 4:
                time.sleep(3)
                continue
            sys.exit(f"Couldn't reach ElevenLabs: {e}")


def main():
    sounds = json.load(open(SOUNDS))["sounds"]
    made = json.load(open(INDEX)) if os.path.exists(INDEX) else {}
    todo = [sid for sid, s in sounds.items()
            if made.get(sid) != s["prompt"] or not os.path.exists(os.path.join(AUDIO, sid + ".mp3"))]
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    args = sys.argv[2:]
    if cmd == "plan":
        secs = sum(sounds[s]["secs"] for s in todo)
        print(f"To make: {len(todo)} sounds, {secs} seconds - about {secs * PER_SECOND:,} credits")
        for sid in todo:
            print(f"  {sid:14s} {sounds[sid]['secs']:>3} s")
        t = [s for s in TRIAL if s in todo]
        if t:
            print(f"(Try first: python dev/make_crowd.py make trial - {sum(sounds[s]['secs'] for s in t)} s, "
                  f"about {sum(sounds[s]['secs'] for s in t) * PER_SECOND:,} credits)")
        return
    if cmd in ("make", "remake"):
        if cmd == "remake":
            if not args:
                sys.exit("remake which? e.g. python dev/make_crowd.py remake ooh_1")
            pick = args
        elif args == ["trial"]:
            pick = [s for s in TRIAL if s in todo]
        elif args:
            pick = [s for s in args if s in todo]
        else:
            pick = todo
        bad = [s for s in pick if s not in sounds]
        if bad:
            sys.exit(f"Not in data/crowd/sounds.json: {', '.join(bad)}")
        if not pick:
            print("Nothing to make - they're all done.")
            return
        os.makedirs(AUDIO, exist_ok=True)
        for i, sid in enumerate(pick):
            s = sounds[sid]
            audio = make_one(sid, s)
            open(os.path.join(AUDIO, sid + ".mp3"), "wb").write(audio)
            made[sid] = s["prompt"]
            json.dump(made, open(INDEX, "w"), indent=0)
            print(f"  {i + 1}/{len(pick)}  {sid} ({s['secs']} s)")
        print("Done. Have a listen in data/crowd/audio - and in a match (A turns the crowd on and off).")
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
