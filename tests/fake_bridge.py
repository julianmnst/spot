"""Speaks the bridge.ps1 protocol. Writes what it was asked to the file in argv[1]."""

import json
import sys
import time

log = open(sys.argv[1], "a", buffering=1)
print("Windows PowerShell banner", flush=True)
for line in sys.stdin:
    r = json.loads(line)
    cmd = r["cmd"]
    log.write(f"{cmd} {r.get('value', '')}".strip() + "\n")
    reply = {"id": r["id"], "ok": True}
    if cmd == "hello":
        reply.update(computer="PC", installed=True, running=False, clientId="")
    elif cmd == "start":
        reply["started"] = True
    elif cmd == "state":
        reply.update(available=True, running=True, status="Playing", title="Canción", artist="A, B", album="Al",
                     trackNumber=2, position=10.5, length=200.0, shuffle=True, loop="List")
    elif cmd == "next":
        reply = {"id": r["id"], "ok": False, "error": "Spotify refused: next track"}
    elif cmd == "previous":
        sys.exit(3)                     # crash
    elif cmd == "pause":
        time.sleep(30)                  # hang
    print(json.dumps(reply, ensure_ascii=False), flush=True)
    if cmd in ("release", "detach"):
        break
log.write("bye\n")
