import os
import sys
import json
import time
import threading
import subprocess
import requests
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

CONFIG_FILE = os.environ.get("CONFIG_FILE", "lewis_host.json")
KEEPALIVE_URL = os.environ.get("KEEPALIVE_URL", "")
KEEPALIVE_INTERVAL = int(os.environ.get("KEEPALIVE_INTERVAL", "600"))
BOT_FILE = os.environ.get("BOT_FILE", "monster_runtime.py")

BOT_CODE = r'''
import os
import re
import json
import time
import threading
import requests
import websocket

USER_NAME = os.environ.get("LEWIS_BOT_NAME", "𝐋ᴇᴡɪs")
OWNER_ID = os.environ.get("LEWIS_OWNER_ID", "").strip()
TOKEN = os.environ.get("LEWIS_BOT_TOKEN", "").strip()
PREFIX = "!"

RUNNING = {}
RUNNING_LOCK = threading.Lock()
MY_ID = None
MY_NAME = ""

BOLD = {'A':'𝐀','B':'𝐁','C':'𝐂','D':'𝐃','E':'𝐄','F':'𝐅','G':'𝐆','H':'𝐇','I':'𝐈','J':'𝐉','K':'𝐊','L':'𝐋','M':'𝐌','N':'𝐍','O':'𝐎','P':'𝐏','Q':'𝐐','R':'𝐑','S':'𝐒','T':'𝐓','U':'𝐔','V':'𝐕','W':'𝐖','X':'𝐗','Y':'𝐘','Z':'𝐙','a':'𝐚','b':'𝐛','c':'𝐜','d':'𝐝','e':'𝐞','f':'𝐟','g':'𝐠','h':'𝐡','i':'𝐢','j':'𝐣','k':'𝐤','l':'𝐥','m':'𝐦','n':'𝐧','o':'𝐨','p':'𝐩','q':'𝐪','r':'𝐫','s':'𝐬','t':'𝐭','u':'𝐮','v':'𝐯','w':'𝐰','x':'𝐱','y':'𝐲','z':'𝐳','0':'𝟎','1':'𝟏','2':'𝟐','3':'𝟑','4':'𝟒','5':'𝟓','6':'𝟔','7':'𝟕','8':'𝟖','9':'𝟗'}

MOONS = ["🌑","🌒","🌓","🌔","🌕","🌖","🌗","🌘"]

def bold(t):
    return ''.join(BOLD.get(c, c) for c in t)

def send(cid, text):
    try:
        requests.post(
            f"https://discord.com/api/v9/channels/{cid}/messages",
            headers={"Authorization": TOKEN, "Content-Type": "application/json"},
            json={"content": text[:1990]},
            timeout=8,
        )
    except Exception as e:
        print(f"[!] send err: {e}")

def rename(cid, name):
    try:
        r = requests.patch(
            f"https://discord.com/api/v9/channels/{cid}",
            headers={"Authorization": TOKEN, "Content-Type": "application/json"},
            json={"name": name[:100]},
            timeout=8,
        )
        return r.status_code == 200
    except Exception:
        return False

def gcnc_loop(cid, base_text):
    key = str(cid)
    while RUNNING.get(key):
        moon = MOONS[int(time.time() * 5) % len(MOONS)]
        name = f"{bold(base_text)} {moon} {bold(USER_NAME)}"
        ok = rename(cid, name)
        time.sleep(0.05 if ok else 0.5)
    RUNNING.pop(key, None)
    print(f"[+] gcnc stopped in {cid}")

def start_gcnc(cid, text):
    key = str(cid)
    with RUNNING_LOCK:
        if RUNNING.get(key):
            send(cid, "⚠️ gcnc already running in this channel.")
            return
        RUNNING[key] = True
    send(cid, f"🔁 gcnc started · base: `{text}`")
    threading.Thread(target=gcnc_loop, args=(cid, text), daemon=True).start()

def stop_gcnc(cid):
    key = str(cid)
    with RUNNING_LOCK:
        if key in RUNNING:
            RUNNING[key] = False
            send(cid, "🛑 gcnc stopped.")
        else:
            send(cid, "ℹ️ No gcnc running here.")

def handle_command(cid, content):
    global OWNER_ID
    parts = content[len(PREFIX):].strip().split(maxsplit=1)
    if not parts:
        return
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "gcnc":
        if not arg:
            send(cid, "usage: `!gcnc <text>`")
            return
        start_gcnc(cid, arg)
        return

    if cmd in ("stopgcnc", "stopnc"):
        stop_gcnc(cid)
        return

    if cmd == "ping":
        send(cid, f"🏓 pong · running: {sum(1 for v in RUNNING.values() if v)}")
        return

    if cmd == "help":
        send(cid, "**𝐋ᴇᴡɪs commands**\n`!gcnc <text>` — start rename loop\n`!stopgcnc` — stop\n`!ping` — check\n`!help` — this")
        return

def on_message(ws, raw):
    global MY_ID, MY_NAME
    try:
        data = json.loads(raw)
    except Exception:
        return
    op = data.get("op")
    if op == 10:
        hb = data["d"]["heartbeat_interval"] / 1000.0
        def heartbeat():
            while True:
                try:
                    ws.send(json.dumps({"op": 1, "d": None}))
                except Exception:
                    break
                time.sleep(hb)
        threading.Thread(target=heartbeat, daemon=True).start()
        ws.send(json.dumps({"op": 2, "d": {
            "token": TOKEN,
            "properties": {"os": "linux", "browser": "chrome", "device": "pc"},
            "presence": {"status": "online", "since": 0,
                         "activities": [{"name": f"{USER_NAME} 🪽", "type": 0}], "afk": False}
        }}))
        try:
            r = requests.get("https://discord.com/api/v9/users/@me",
                             headers={"Authorization": TOKEN}, timeout=8)
            if r.status_code == 200:
                d = r.json()
                MY_ID = d.get("id")
                MY_NAME = d.get("username", "")
                print(f"[+] connected as {MY_NAME} ({MY_ID})")
                if not OWNER_ID and MY_ID:
                    OWNER_ID = MY_ID
        except Exception as e:
            print(f"[!] me fetch err: {e}")
        return
    if data.get("t") != "MESSAGE_CREATE":
        return
    msg = data.get("d", {})
    author = msg.get("author", {}) or {}
    if author.get("id") == MY_ID or author.get("bot"):
        return
    if OWNER_ID and str(author.get("id")) != str(OWNER_ID):
        return
    content = (msg.get("content") or "").strip()
    if not content.startswith(PREFIX):
        return
    cid = msg.get("channel_id")
    if not cid:
        return
    handle_command(cid, content)

def run():
    if not TOKEN:
        print("[!] LEWIS_BOT_TOKEN missing — cannot start")
        return
    while True:
        try:
            print("[~] connecting gateway")
            ws = websocket.WebSocketApp(
                "wss://gateway.discord.gg/?v=9&encoding=json",
                on_message=on_message,
            )
            ws.run_forever()
        except Exception as e:
            print(f"[!] ws err: {e}")
        time.sleep(5)

if __name__ == "__main__":
    run()
'''

def _write_bot_file():
    try:
        with open(BOT_FILE, "w", encoding="utf-8") as f:
            f.write(BOT_CODE)
        return True
    except Exception as e:
        print(f"[!] failed writing bot file: {e}")
        return False

_write_bot_file()

PROCS = {}
LOGS = {}
LOG_LOCK = threading.Lock()

def _append_log(bid, line):
    with LOG_LOCK:
        LOGS.setdefault(bid, []).append({"t": time.strftime("%H:%M:%S"), "m": line})
        if len(LOGS[bid]) > 800:
            LOGS[bid] = LOGS[bid][-800:]

def _reader(bid, proc):
    try:
        for raw in iter(proc.stdout.readline, b""):
            try:
                line = raw.decode("utf-8", "ignore").rstrip()
            except Exception:
                line = str(raw)
            if line:
                _append_log(bid, line)
    except Exception as e:
        _append_log(bid, f"[!] reader died: {e}")

def load_cfg():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                return json.load(f)
        except Exception:
            return {"bots": [], "owner_id": ""}
    return {"bots": [], "owner_id": ""}

def save_cfg(cfg):
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
        return True
    except Exception:
        return False

def validate_token(tok):
    try:
        r = requests.get("https://discord.com/api/v9/users/@me",
                         headers={"Authorization": tok}, timeout=8)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None

def _spawn(bid, token, owner_id, name):
    if not os.path.exists(BOT_FILE):
        _write_bot_file()
    env = os.environ.copy()
    env["LEWIS_OWNER_ID"] = owner_id
    env["LEWIS_BOT_TOKEN"] = token
    env["LEWIS_BOT_NAME"] = name
    env["LEWIS_BOT_ID"] = bid
    env["PYTHONUNBUFFERED"] = "1"
    try:
        proc = subprocess.Popen(
            [sys.executable, "-u", BOT_FILE],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            bufsize=0,
        )
    except Exception as e:
        _append_log(bid, f"[!] spawn failed: {e}")
        return False
    PROCS[bid] = proc
    threading.Thread(target=_reader, args=(bid, proc), daemon=True).start()
    return True

def _keepalive():
    if not KEEPALIVE_URL:
        return
    while True:
        try:
            requests.get(KEEPALIVE_URL, timeout=10)
        except Exception:
            pass
        time.sleep(KEEPALIVE_INTERVAL)

threading.Thread(target=_keepalive, daemon=True).start()

@app.route("/")
def panel():
    cfg = load_cfg()
    bots_view = []
    for b in cfg.get("bots", []):
        bid = str(b.get("id"))
        proc = PROCS.get(bid)
        alive = proc is not None and proc.poll() is None
        tok = b.get("token", "")
        masked = (tok[:12] + "..." + tok[-6:]) if tok else ""
        bots_view.append({
            "id": bid,
            "name": b.get("name", "lewis"),
            "username": b.get("username", "?"),
            "masked": masked,
            "running": alive,
        })
    return render_template("panel.html",
                           bots=bots_view,
                           owner_id=cfg.get("owner_id", ""))

@app.route("/api/set_owner", methods=["POST"])
def api_set_owner():
    data = request.get_json() or {}
    oid = str(data.get("owner_id", "")).strip()
    if not oid.isdigit():
        return jsonify({"ok": False, "msg": "numeric id only"})
    cfg = load_cfg()
    cfg["owner_id"] = oid
    save_cfg(cfg)
    return jsonify({"ok": True})

@app.route("/api/add_token", methods=["POST"])
def api_add_token():
    data = request.get_json() or {}
    tok = str(data.get("token", "")).strip()
    name = str(data.get("name", "")).strip() or "lewis"
    if not tok:
        return jsonify({"ok": False, "msg": "token empty"})
    me = validate_token(tok)
    if not me:
        return jsonify({"ok": False, "msg": "invalid token"})
    cfg = load_cfg()
    for b in cfg.get("bots", []):
        if b.get("token") == tok:
            return jsonify({"ok": False, "msg": "already added"})
    bid = str(int(time.time() * 1000))
    cfg.setdefault("bots", []).append({
        "id": bid,
        "token": tok,
        "name": name,
        "username": me.get("username", "?"),
    })
    save_cfg(cfg)
    return jsonify({"ok": True, "id": bid, "username": me.get("username", "?")})

@app.route("/api/remove_token", methods=["POST"])
def api_remove():
    data = request.get_json() or {}
    bid = str(data.get("id", ""))
    proc = PROCS.get(bid)
    if proc and proc.poll() is None:
        try:
            proc.terminate()
        except Exception:
            pass
    PROCS.pop(bid, None)
    cfg = load_cfg()
    cfg["bots"] = [b for b in cfg.get("bots", []) if str(b.get("id")) != bid]
    save_cfg(cfg)
    return jsonify({"ok": True})

@app.route("/api/start", methods=["POST"])
def api_start():
    data = request.get_json() or {}
    bid = str(data.get("id", ""))
    cfg = load_cfg()
    bot = next((b for b in cfg.get("bots", []) if str(b.get("id")) == bid), None)
    if not bot:
        return jsonify({"ok": False, "msg": "bot not found"})
    if PROCS.get(bid) and PROCS[bid].poll() is None:
        return jsonify({"ok": False, "msg": "already running"})
    ok = _spawn(bid, bot["token"], cfg.get("owner_id", ""), bot.get("name", "lewis"))
    return jsonify({"ok": ok})

@app.route("/api/stop", methods=["POST"])
def api_stop():
    data = request.get_json() or {}
    bid = str(data.get("id", ""))
    proc = PROCS.get(bid)
    if proc and proc.poll() is None:
        try:
            proc.terminate()
        except Exception:
            pass
        return jsonify({"ok": True})
    return jsonify({"ok": False, "msg": "not running"})

@app.route("/api/logs")
def api_logs():
    with LOG_LOCK:
        return jsonify(LOGS)

@app.route("/api/status")
def api_status():
    cfg = load_cfg()
    running = sum(1 for p in PROCS.values() if p.poll() is None)
    return jsonify({
        "total": len(cfg.get("bots", [])),
        "running": running,
        "owner_id": cfg.get("owner_id", ""),
        "ts": int(time.time()),
    })

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, threaded=True)