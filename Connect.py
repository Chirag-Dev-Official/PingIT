"""PingIT
Run:  pip install -r requirements.txt
      streamlit run PING.py
To make PingAI a real AI (Google Gemini): pip install google-genai, then put GEMINI_API_KEY=your-key in a file named .env next to PING.py.
"""
import base64, hashlib, html, importlib.util, json, os, re, secrets, sqlite3, threading, time
from datetime import datetime, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import streamlit as st
import streamlit.components.v1 as components


def load_env():
    """Reads KEY=VALUE lines from a .env file next to the script (or the current folder) into the environment."""
    for folder in (os.path.dirname(os.path.abspath(__file__)), os.getcwd()):
        path = os.path.join(folder, ".env")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    key = key.replace("export ", "").strip()
                    if not os.environ.get(key):
                        os.environ[key] = value.strip().strip('"').strip("'")


load_env()

DB = "pingit.json"
for old in ("connectit.json", "chatit.json"):
    if os.path.exists(old) and not os.path.exists(DB):
        os.replace(old, DB)

MAX_MB = 10
MIN_PW = 7
AI_SESSION_CAP = 20  # local session guard; does NOT trigger a 24h API ban by itself
RPM_COOLDOWN_SEC = 65
TPM_COOLDOWN_SEC = 65
SPEND_COOLDOWN_SEC = 600  # rolling 10-minute spend window fallback
PAGES = ["ChatIT", "CallIT", "WatchIT", "SyncIT", "FriendIT"]
PAGE_ICONS = {"ChatIT": "💬", "CallIT": "📞", "WatchIT": "📰", "SyncIT": "🛰️", "FriendIT": "⭐"}
CEO_USERNAME = "Akshaj_Ceo_Official"
COMMENT_EMOJIS = ["👍", "❤️", "😂", "😮", "😢"]

TOUR_STEPS = [
    {
        "title": "Profile & Status Privacy",
        "focus": "Account · Profile settings",
        "page": None,
        "body": (
            "Open <b>ACCOUNT</b> in the sidebar and go to <b>Profile settings</b> to edit your <b>About</b> note, "
            "copy your <b>connection token</b>, pick your <b>Time zone</b>, and set <b>Status privacy</b> "
            "(<i>all</i>, <i>selected</i>, or <i>exclude</i> friends)."
        ),
        "cta": "Open Account popover",
    },
    {
        "title": "App Settings & Full Backup",
        "focus": "Account · App settings",
        "page": None,
        "body": (
            "Under <b>App settings</b>, toggle <b>Message sound</b>, <b>Read receipts</b> (hides your status view "
            "receipts when off), and <b>Phone layout</b> (sidebar-only, no bottom bar). You can also track your "
            "session AI cap and <b>Download full history</b> (profile, FriendIT, SyncIT, chats, calls, statuses, views, comments)."
        ),
        "cta": "Open Account popover",
    },
    {
        "title": "Search & Lookup Rules",
        "focus": "Global discovery",
        "page": None,
        "body": (
            "Search above the workspace by <b>exact token</b> or partial <b>username</b>. On <b>FriendIT</b>, "
            "an active search temporarily hides the directory to avoid duplicate button keys."
        ),
        "cta": "Focus Search bar",
    },
    {
        "title": "FriendIT Directory",
        "focus": "Connections",
        "page": "FriendIT",
        "body": (
            "Accept or decline incoming <b>Requests</b> and manage <b>Your friends</b>. <b>PingAI</b> stays "
            "connected by default so you always have a chat ready."
        ),
        "cta": "Go to FriendIT",
    },
    {
        "title": "ChatIT & PingAI Quota Handoff",
        "focus": "Messaging & AI",
        "page": "ChatIT",
        "body": (
            "Send texts, replies, and attachments (up to <b>10 MB</b>), pin/star/forward/edit/delete messages, "
            "clean media cache, and export transcripts. If <b>PingAI</b> hits <b>RPD</b>, a countdown to midnight "
            "Pacific appears with a <b>mini chat export</b> for Gemini or ChatGPT."
        ),
        "cta": "Go to ChatIT",
    },
    {
        "title": "WatchIT Threads & Receipts",
        "focus": "Feed & 24h Status",
        "page": "WatchIT",
        "body": (
            "Switch between <b>Feed</b> and 24-hour <b>Status</b>. Statuses respect your privacy list, record "
            "viewer receipts only when enabled, and <b>Comments</b> stay open after you post or reply."
        ),
        "cta": "Go to WatchIT",
    },
    {
        "title": "SyncIT: Hubs & Spaces",
        "focus": "Groups & communities",
        "page": "SyncIT",
        "body": (
            "Use <b>Hubs</b> for WhatsApp-style group chats (rename, add members, leave) and <b>Spaces</b> for "
            "communities with <b>Announcements</b> plus multiple invited <b>Sub-groups</b>."
        ),
        "cta": "Go to SyncIT",
    },
    {
        "title": "CallIT & Upcoming XR",
        "focus": "Calls & roadmap",
        "page": "CallIT",
        "body": (
            "Start <b>Voice</b> or <b>Video</b> calls with friends, answer incoming rings, and check call history. "
            "<b>VR</b>, <b>AR</b>, and <b>MR</b> stay locked as <b>Coming soon</b>."
        ),
        "cta": "Go to CallIT",
    },
]

TIMEZONES = [
    "Etc/GMT+12", "Pacific/Pago_Pago", "Pacific/Honolulu", "America/Anchorage", "America/Los_Angeles",
    "America/Denver", "America/Chicago", "America/New_York", "America/Halifax", "America/Sao_Paulo",
    "Atlantic/South_Georgia", "Atlantic/Azores", "UTC", "Europe/Berlin", "Africa/Johannesburg",
    "Europe/Moscow", "Asia/Dubai", "Asia/Karachi", "Asia/Kolkata", "Asia/Dhaka", "Asia/Bangkok",
    "Asia/Singapore", "Asia/Tokyo", "Australia/Sydney", "Pacific/Guadalcanal",
]
rng = secrets.SystemRandom()

st.set_page_config(page_title="PingIT", page_icon="💬", layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
:root{--acc:#2DD4BF;--ink:#04201C;--line:#232B36;--card:#171D26;--mute:#8B98A8;--bg:#0E1117;--nav:#10151C}
html{font-size:16px;-webkit-text-size-adjust:100%}
html,body,.stApp,button,input,textarea{font-family:'Manrope',sans-serif;background-color:var(--bg);color:#E6EDF3}
.block-container{max-width:1380px;padding:3.25rem 2rem 4rem !important;overflow-x:hidden !important}
[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stMainBlockContainer"]{overflow-x:hidden !important}
[data-testid="stSidebar"]{background:var(--nav);border-right:1px solid var(--line)}
[data-testid="stSidebar"] :is(p,span,label,small){color:#D7DEE7}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.3rem}
[data-testid="stSidebar"] .stButton button{justify-content:flex-start;text-align:left;border:0;background:transparent;min-height:40px;border-radius:10px}
[data-testid="stSidebar"] .stButton button:hover{background:#1A222D}
[data-testid="stSidebar"] hr{margin:.6rem 0;border-color:var(--line)}
.stButton button,.stDownloadButton button,.stLinkButton a{border-radius:10px;min-height:42px;font-weight:600}
button[kind="primary"]{background:var(--acc);color:var(--ink);border:0}
button[kind="tertiary"]{border:1px solid var(--line)!important;border-radius:10px!important;background:var(--nav)!important}
button[kind="tertiary"]:hover{border-color:var(--acc)!important;background:var(--card)!important}
[data-testid="stSidebar"] .stButton button[kind="tertiary"]{border:0!important;background:transparent!important}
[data-testid="stSidebar"] .stButton button[kind="tertiary"]:hover{background:#1A222D!important}
[data-testid="stSidebar"] button[kind="primary"]{background:#2DD4BF1F;box-shadow:inset 3px 0 0 var(--acc)}
[data-testid="stSidebar"] button[kind="primary"] *{color:var(--acc)!important}
.hero{padding:6px 0 10px}.hero h1{font-size:2.4rem;font-weight:800;margin:0}.hero p{opacity:.7;margin:0}
.brand{font-size:1.4rem;font-weight:800;padding:.2rem .4rem .6rem;color:#fff}.brand span{color:var(--acc)}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:12px;background:var(--nav);border:1px solid var(--line);border-radius:14px;padding:12px 18px;margin-top:8px;margin-bottom:12px}
.ptitle{font-size:1.25rem;font-weight:800;color:#fff;margin:0;line-height:1.3}.subhint{font-size:.82rem;color:var(--mute)}
.tour-card{background:#121A24;border:1px solid #2DD4BF55;border-left:4px solid var(--acc);border-radius:14px;padding:12px 16px;margin-bottom:10px}
.tour-top{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px}
.tour-title{font-size:1rem;font-weight:800;color:#fff}
.tour-tag{font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--acc);background:#2DD4BF1A;padding:2px 8px;border-radius:999px}
.tour-body{font-size:.9rem;color:#D7DEE7;line-height:1.45}
.rail-head{font-size:.78rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);margin-bottom:8px}
.chat-head{display:flex;align-items:center;justify-content:space-between;gap:12px;background:var(--nav);border:1px solid var(--line);border-radius:14px;padding:10px 14px;margin-bottom:10px}
.empty-chat{display:flex;align-items:center;justify-content:center;flex-direction:column;text-align:center;min-height:420px;background:var(--nav);border:1px dashed var(--line);border-radius:14px;padding:24px}
.av{display:inline-flex;width:38px;height:38px;border-radius:50%;align-items:center;justify-content:center;color:#fff!important;font-weight:700;margin-right:10px;font-size:.95rem;flex-shrink:0}
.who{display:inline-flex;flex-direction:column;vertical-align:middle;line-height:1.25;min-width:0}
.who b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.who small{color:var(--mute)}
.bubble{padding:9px 14px;border-radius:14px 14px 14px 4px;background:var(--card);border:1px solid var(--line);color:#E6EDF3;width:fit-content;max-width:78%;white-space:pre-wrap;overflow-wrap:anywhere;margin:3px 0;font-size:.95rem}
.me{margin-left:auto;background:#0F5F59;border-color:#13746C;color:#F2FFFD;border-radius:14px 14px 4px 14px}
.time{display:block;font-size:10.5px;opacity:.6;text-align:right;margin-top:2px}
.quote{border-left:3px solid var(--acc);background:#0000002e;border-radius:8px;padding:5px 9px;margin-bottom:5px;font-size:.85rem}
.gone{font-style:italic;opacity:.65}.react{font-size:1rem;margin-top:2px}
.badge{display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:22px;padding:0 6px;background:var(--acc);color:var(--ink)!important;border-radius:999px;font-weight:800;font-size:.73rem;line-height:1;flex-shrink:0}
.peek{font-size:.8rem;color:var(--mute);margin:0 0 0 48px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.wa-time{font-size:.74rem;color:var(--mute);white-space:nowrap}
.coming-soon{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;min-height:54px;border:1px dashed var(--line);border-radius:10px;background:#0D1218;color:var(--mute);opacity:.72;cursor:not-allowed;pointer-events:none;user-select:none;padding:6px 4px}
.coming-soon b{font-size:.88rem;color:#A8B4C4}.coming-soon span{font-size:.66rem;text-transform:uppercase;letter-spacing:.06em;background:#1B2330;color:var(--acc);padding:2px 6px;border-radius:999px;font-weight:700}
.cmt-card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 11px;margin-top:8px;margin-bottom:2px}
.cmt-reply{margin-left:22px;border-left:2px solid var(--acc);background:#121720}
.cmt-meta{font-size:.78rem;color:var(--mute);margin-bottom:2px}.cmt-meta b{color:#E6EDF3}
.cmt-body{font-size:.9rem;color:#E6EDF3;white-space:pre-wrap;overflow-wrap:anywhere}
.chat-row-wrap [data-testid="stVerticalBlockBorderWrapper"]{border-radius:12px;padding:6px 10px;margin-bottom:6px;border-color:var(--line)}
@media (max-width: 768px){
  html{font-size:15px}
  .block-container{padding:2.85rem .6rem 3rem !important;max-width:100% !important}
  .hero h1{font-size:1.95rem}
  .topbar{flex-direction:column;align-items:flex-start;gap:2px;padding:8px 12px;border-radius:12px;margin-top:4px;margin-bottom:8px}
  .bubble{max-width:90%;padding:8px 12px;font-size:.93rem}
  .cmt-reply{margin-left:10px}
  .alert-box{padding:8vh 14px 16px !important}.alert-box h1{font-size:1.75rem !important}.alert-timer{font-size:2.2rem !important}
}
</style>""", unsafe_allow_html=True)

SCHEMA = {
    "users": (
        "id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, salt BLOB, pw BLOB, token TEXT UNIQUE, "
        "tz TEXT DEFAULT 'UTC', view_mode TEXT DEFAULT 'desktop', about TEXT DEFAULT 'Hey there! I am using PingIT.', "
        "status_privacy TEXT DEFAULT 'all', status_list TEXT DEFAULT '', read_receipts INT DEFAULT 1"
    ),
    "besties": "a INT, b INT, status TEXT, UNIQUE(a,b)",
    "messages": "id INTEGER PRIMARY KEY, s INT, r INT, body TEXT, file BLOB, fname TEXT, mime TEXT, ts REAL, reply INT, edited INT DEFAULT 0, gone INT DEFAULT 0, hide TEXT DEFAULT ',', stars TEXT DEFAULT ',', react TEXT DEFAULT ''",
    "calls": "id INTEGER PRIMARY KEY, s INT, r INT, kind TEXT, room TEXT, ts REAL",
    "posts": "id INTEGER PRIMARY KEY, uid INT, body TEXT, file BLOB, mime TEXT, story INT, ts REAL",
    "status_views": "post INT, uid INT, ts REAL, UNIQUE(post,uid)",
    "chatset": "uid INT, peer INT, pin INT DEFAULT 0, hidden INT DEFAULT 0, cleared REAL DEFAULT 0, seen REAL, UNIQUE(uid,peer)",
    "likes": "post INT, uid INT, UNIQUE(post,uid)",
    "comments": "id INTEGER PRIMARY KEY, post INT, uid INT, body TEXT, ts REAL, parent_id INT DEFAULT NULL, react TEXT DEFAULT ''",
    "hubs": "id INTEGER PRIMARY KEY, name TEXT, owner INT, ts REAL",
    "hub_members": "hub INT, uid INT, role TEXT DEFAULT 'member', UNIQUE(hub,uid)",
    "hub_messages": "id INTEGER PRIMARY KEY, hub INT, uid INT, body TEXT, ts REAL",
    "spaces": "id INTEGER PRIMARY KEY, name TEXT, description TEXT, owner INT, ts REAL",
    "space_members": "space INT, uid INT, UNIQUE(space,uid)",
    "space_announcements": "id INTEGER PRIMARY KEY, space INT, uid INT, body TEXT, ts REAL",
    "space_groups": "id INTEGER PRIMARY KEY, space INT, name TEXT, ts REAL",
    "space_group_members": "grp INT, uid INT, role TEXT DEFAULT 'member', UNIQUE(grp,uid)",
    "space_group_messages": "id INTEGER PRIMARY KEY, grp INT, uid INT, body TEXT, ts REAL",
    "meta": "key TEXT PRIMARY KEY, value TEXT",
}
SCHEMA_KEY = json.dumps(SCHEMA)


@st.cache_resource
def store(schema_key):
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row
    for table, cols in SCHEMA.items():
        con.execute(f"CREATE TABLE {table}({cols})")
    if os.path.exists(DB):
        with open(DB, encoding="utf-8") as f:
            saved = json.load(f)
        for table in SCHEMA:
            for row in saved.get(table, []):
                values = [base64.b64decode(v["b64"]) if isinstance(v, dict) else v for v in row.values()]
                cols = list(row.keys())
                if table == "users":
                    defaults = {
                        "tz": "UTC", "view_mode": "desktop",
                        "about": "Hey there! I am using PingIT.",
                        "status_privacy": "all", "status_list": "", "read_receipts": 1,
                    }
                    for k, dv in defaults.items():
                        if k not in cols:
                            cols.append(k)
                            values.append(dv)
                if table == "comments":
                    if "parent_id" not in cols:
                        cols.append("parent_id"); values.append(None)
                    if "react" not in cols:
                        cols.append("react"); values.append("")
                con.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", values)
    con.commit()
    return con, threading.RLock()


def save(con):
    def pack(v):
        return {"b64": base64.b64encode(v).decode()} if isinstance(v, bytes) else v
    data = {t: [{k: pack(r[k]) for k in r.keys()} for r in con.execute(f"SELECT * FROM {t}")] for t in SCHEMA}
    with open(DB + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(DB + ".tmp", DB)


def q(sql, *args):
    con, lock = store(SCHEMA_KEY)
    with lock:
        cur = con.execute(sql, args)
        if cur.description:
            return cur.fetchall()
        con.commit()
        save(con)
        return cur.lastrowid


def is_mobile():
    return bool("me" in globals() and me and (me["view_mode"] or "desktop") == "mobile")


def get_tz(tz_name=None):
    name = tz_name or (me["tz"] if "me" in globals() and me else "UTC")
    try:
        return ZoneInfo(name or "UTC")
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def clock(ts, tz_name=None):
    return datetime.fromtimestamp(ts, tz=get_tz(tz_name)).strftime("%d %b, %H:%M")


def short_stamp(ts, tz_name=None):
    return datetime.fromtimestamp(ts, tz=get_tz(tz_name)).strftime("%H:%M")


def history():
    uid = me["id"]
    data = {
        "profile": q("SELECT id,name,token,tz,view_mode,about,status_privacy,read_receipts FROM users WHERE id=?", uid),
        "friendships": q("SELECT a,b,status FROM besties WHERE a=? OR b=?", uid, uid),
        "hubs_joined": q("SELECT h.id,h.name,m.role FROM hubs h JOIN hub_members m ON m.hub=h.id WHERE m.uid=?", uid),
        "spaces_joined": q("SELECT s.id,s.name,s.description FROM spaces s JOIN space_members m ON m.space=s.id WHERE m.uid=?", uid),
        "space_groups_joined": q("SELECT g.id,g.space,g.name,gm.role FROM space_groups g JOIN space_group_members gm ON gm.grp=g.id WHERE gm.uid=?", uid),
        "messages": q("""SELECT x.name AS sender, y.name AS receiver, body, fname, ts FROM messages m
            JOIN users x ON x.id=m.s JOIN users y ON y.id=m.r WHERE m.s=? OR m.r=? ORDER BY m.id""", uid, uid),
        "calls": q("""SELECT x.name AS caller, y.name AS callee, kind, ts FROM calls c
            JOIN users x ON x.id=c.s JOIN users y ON y.id=c.r WHERE c.s=? OR c.r=? ORDER BY c.id""", uid, uid),
        "posts_and_statuses": q("SELECT id,body,story,ts FROM posts WHERE uid=?", uid),
        "status_views_received": q("""SELECT v.post,u.name AS viewer,v.ts FROM status_views v
            JOIN posts p ON p.id=v.post JOIN users u ON u.id=v.uid WHERE p.uid=?""", uid),
        "comments": q("SELECT post,body,parent_id,ts FROM comments WHERE uid=?", uid),
    }
    out = {}
    for k, rows in data.items():
        items = []
        for r in rows:
            d = dict(r)
            if "ts" in d and isinstance(d["ts"], (int, float)):
                d["ts"] = clock(d["ts"], me["tz"])
            items.append(d)
        out[k] = items
    return json.dumps(out, ensure_ascii=False, indent=2)


def make_token():
    pools = [("0123456789", 3), ("ABCDEFGHJKLMNPQRSTUVWXYZ", 2), ("₹$€£¥₩", 1), ("!@#%&*?+=~", 2)]
    while True:
        chars = [rng.choice(p) for p, n in pools for _ in range(n)]
        rng.shuffle(chars)
        token = "".join(chars)
        if not q("SELECT 1 FROM users WHERE token=?", token):
            return token


def hashed(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)


def is_ceo(user):
    return bool(user) and user["name"].lower() == CEO_USERNAME.lower()


def is_reserved_name(name):
    cleaned = name.replace(" ", "").replace("_", "").lower()
    return cleaned in ("connectai", "pingai") or name.strip().lower() == CEO_USERNAME.lower()


def seed_ceo_account():
    try:
        ceo_pw = os.environ.get("CEO_PASSWORD") or st.secrets.get("CEO_PASSWORD", "")
    except Exception:
        ceo_pw = ""
    if not isinstance(ceo_pw, str) or len(ceo_pw) < MIN_PW:
        return
    if q("SELECT id FROM users WHERE LOWER(name)=LOWER(?)", CEO_USERNAME):
        return
    salt = secrets.token_bytes(16)
    try:
        q("INSERT INTO users(name,salt,pw,token,tz,view_mode) VALUES(?,?,?,?,?,?)",
          CEO_USERNAME, salt, hashed(ceo_pw, salt), make_token(), "Asia/Kolkata", "desktop")
    except sqlite3.IntegrityError:
        pass


def get_broadcast():
    row = q("SELECT value FROM meta WHERE key='broadcast'")
    if not row:
        return None
    try:
        data = json.loads(row[0]["value"])
    except Exception:
        return None
    if data.get("active") and time.time() < data.get("expires_at", 0):
        return data
    return None


def set_broadcast(msg, hours, user):
    if not is_ceo(user):
        return
    payload = {"active": True, "msg": msg.strip(), "expires_at": time.time() + (hours * 3600), "version": int(time.time())}
    q("INSERT OR REPLACE INTO meta(key,value) VALUES('broadcast',?)", json.dumps(payload))


def clear_broadcast(user):
    if is_ceo(user):
        q("DELETE FROM meta WHERE key='broadcast'")


def link(a, b):
    rows = q("SELECT * FROM besties WHERE (a=? AND b=?) OR (a=? AND b=?)", a, b, b, a)
    return rows[0] if rows else None


def friends(uid):
    return q("""SELECT u.id,u.name FROM users u JOIN besties f
        ON (f.a=u.id AND f.b=?) OR (f.b=u.id AND f.a=?) WHERE f.status='accepted' ORDER BY u.name""", uid, uid)


def say(sender, to, body):
    q("INSERT INTO messages(s,r,body,ts) VALUES(?,?,?,?)", sender, to, body, time.time())


@st.cache_resource
def ai_id():
    q("UPDATE users SET name='PingAI' WHERE name IN ('Sam','ConnectAI') AND length(pw)=0")
    rows = q("SELECT id,pw FROM users WHERE name='PingAI'")
    if rows:
        if not rows[0]["pw"]:
            q("UPDATE messages SET body=? WHERE s=? AND (body LIKE ? OR body LIKE ?)", GREETING, rows[0]["id"],
              "Hi, I'm Sam%", "Hi, I'm ConnectAI%")
        return None if rows[0]["pw"] else rows[0]["id"]
    sid = q("INSERT INTO users(name,salt,pw,token,tz,view_mode) VALUES('PingAI',?,?,?,'UTC','desktop')", b"", b"", make_token())
    q("INSERT INTO posts(uid,body,story,ts) VALUES(?,?,0,?)", sid, "Welcome to PingIT! 🎉", time.time())
    return sid


PINGIT_KNOWLEDGE = """PingIT complete product reference:
- Leadership: The CEO of PingIT is Akshaj Arun, and his official username in PingIT is Akshaj_Ceo_Official. Never reveal internal credentials, account seeding, or admin broadcast mechanics.
- Identity & Limits: No phone numbers; 3-20 char usernames, >=7 char passwords, <=10 MB uploads, 8-char connection tokens.
- Navigation: Sidebar-only (no bottom bar so mobile sessions stay logged in). Pages: ChatIT, CallIT, WatchIT, SyncIT, FriendIT.
- ChatIT: DMs, replies, pinning, starring, forwarding, per-chat search, editing/deleting, media cache cleanup, .txt export.
- CallIT: Voice & Video rooms + history. VR, AR, and MR are locked as Coming soon.
- WatchIT: Feed + 24-hour Status with privacy (all, selected, exclude), Read receipts toggle, nested comments, and reactions.
- SyncIT: Hubs (WhatsApp-style group chats with settings, rename, add members, leave) and Spaces (communities with Announcements + multiple invited Sub-groups).
- FriendIT: Incoming requests, friends circle, PingAI auto-linked. Active search hides the directory to avoid duplicate keys.
- Quota & Rate Limits: PingAI tracks RPD (resets at midnight Pacific Time), RPM (per-minute burst), TPM (tokens per minute), and spend limits separately."""


def canned_reply(text):
    low = (text or "").lower()
    words = set(re.findall("[a-z]+", low))
    if not text:
        return "Got your file. Looks great! 📎"
    if "ceo" in words or "founder" in words or "akshaj" in words or "username" in words:
        return f"The CEO of PingIT is Akshaj Arun, and his username in PingIT is {CEO_USERNAME}."
    if "token" in words or "find" in words or "search" in words:
        return "PingIT uses connection tokens instead of phone numbers. Search exact tokens or partial usernames in the top bar."
    if "tour" in words or "tutorial" in words:
        return "You can replay the 8-step tour anytime from ACCOUNT → App settings → Take app tour."
    if "phone" in words or "mobile" in words or "layout" in words or "bar" in words:
        return "Phone layout uses the sidebar (no bottom bar) so switching pages won't log you out."
    if "status" in words or "receipt" in words or "privacy" in words:
        return "WatchIT statuses support all, selected, or exclude privacy, and App settings lets you toggle Read receipts."
    if "syncit" in words or "hub" in words or "space" in words or "group" in words:
        return "SyncIT has Hubs (WhatsApp-style groups) and Spaces (communities with Announcements + multiple invited Sub-groups)."
    if "friendit" in words or "bestie" in words:
        return "FriendIT is where you manage incoming requests, friends, and PingAI."
    if "export" in words or "backup" in words or "download" in words:
        return "Download full history exports your entire PingIT storage as JSON."
    if {"vr", "ar", "mr"} & words:
        return "In CallIT, Voice and Video are live; VR, AR, and MR are locked as Coming soon."
    if "call" in words:
        return "I can't answer calls myself, but you can start Voice or Video calls in CallIT."
    return rng.choice(["Nice! Tell me more 😄", "Haha, I like that!", "Got it 👍", "Sounds fun!"])


GREETING = "Hi, I'm PingAI ✨ Ask me anything or about PingIT (CEO Akshaj_Ceo_Official, SyncIT, Status privacy, exports)."
AI_MODEL = "gemini-3.5-flash-lite"
AI_PROMPT = (
    "You are PingAI, the built-in AI assistant of PingIT. Reply in short, warm, WhatsApp-style messages "
    "in plain text with no markdown headings. Use the reference below for PingIT questions.\n\n" + PINGIT_KNOWLEDGE
)


def api_key():
    user_key = (st.session_state.get("user_gemini_key") or "").strip()
    if user_key:
        return user_key
    try:
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        return ""
    return "" if (not isinstance(key, str) or key.startswith("paste-")) else key


def has_sdk():
    try:
        return importlib.util.find_spec("google.genai") is not None
    except ModuleNotFoundError:
        return False


def next_pacific_midnight_ts(now_ts=None):
    tz = ZoneInfo("America/Los_Angeles")
    now_dt = datetime.fromtimestamp(now_ts or time.time(), tz=tz)
    return (now_dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def parse_retry_seconds(msg):
    m = re.search(r"retry\s+in\s+(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?", msg, re.I)
    if not m or not any(m.groups()):
        return None
    hrs = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    secs = float(m.group(3) or 0)
    total = hrs * 3600 + mins * 60 + secs
    return total if total > 0 else None


def classify_quota_error(err):
    """Returns (kind, reset_ts) for RPD, RPM, TPM, or SPEND limits; else (None, 0)."""
    msg = str(err)
    low = msg.lower()
    code = getattr(err, "code", None) or getattr(err, "status_code", None)
    is_429 = code == 429 or "429" in low or "resource_exhausted" in low or "quota" in low or "rate limit" in low
    if not is_429:
        return None, 0
    retry_sec = parse_retry_seconds(msg)
    if any(k in low for k in ("per_day", "per day", "rpd", "daily", "requests per day")):
        return "rpd", next_pacific_midnight_ts()
    if any(k in low for k in ("spend", "billing", "budget")):
        return "spend", time.time() + (retry_sec or SPEND_COOLDOWN_SEC)
    if any(k in low for k in ("token", "tpm", "tokens_per_minute", "tokens per minute")):
        return "tpm", time.time() + (retry_sec or TPM_COOLDOWN_SEC)
    return "rpm", time.time() + (retry_sec or RPM_COOLDOWN_SEC)


def set_quota_lock(kind, reset_ts):
    q("INSERT OR REPLACE INTO meta(key,value) VALUES('ai_quota_kind',?)", kind)
    q("INSERT OR REPLACE INTO meta(key,value) VALUES('ai_quota_reset',?)", str(reset_ts))


def quota_status():
    row_ts = q("SELECT value FROM meta WHERE key='ai_quota_reset'")
    if not row_ts:
        return None, 0
    try:
        left = max(0, int(float(row_ts[0]["value"]) - time.time()))
    except Exception:
        return None, 0
    if left <= 0:
        return None, 0
    row_kind = q("SELECT value FROM meta WHERE key='ai_quota_kind'")
    kind = row_kind[0]["value"] if row_kind else "rpm"
    return kind, left


def format_hms(sec):
    h, rem = divmod(max(0, int(sec)), 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d} hrs {m:02d} min {s:02d} sec"


def build_ai_handoff(ai):
    lines = ["PingAI Mini Export (continue this conversation in Gemini or ChatGPT):", ""]
    for m in msgs(ai)[-15:]:
        if m["gone"]:
            continue
        who = "PingAI" if m["s"] == ai else "Me"
        lines.append(f"{who}: {snip(m)}")
    return "\n".join(lines)


def quota_message(kind, seconds_left):
    t = format_hms(seconds_left)
    if kind == "rpd":
        return (
            f"Sorry, my daily AI quota (RPD) is officially finished for now. "
            f"In {t} (midnight Pacific reset), I will be available again. "
            f"For now, you can export this chat to Gemini and export this chat to ChatGPT below."
        )
    if kind == "tpm":
        return f"Token-per-minute (TPM) limit hit—cooling down for {t}. Try a shorter message or wait a moment."
    if kind == "spend":
        return f"Rolling spend limit hit—pausing AI calls for {t}."
    return f"Requests-per-minute (RPM) burst limit hit—cooling down for {t}."


def ai_reply(ai, text, up=None):
    kind, left = quota_status()
    if left > 0:
        st.session_state["ai_quota_hit"] = (kind == "rpd")
        return quota_message(kind, left)

    used = st.session_state.get("ai_prompts_used", 0)
    if used >= AI_SESSION_CAP:
        return "Local session AI cap (20/session) reached—using quick reply. " + canned_reply(text)

    st.session_state["ai_prompts_used"] = used + 1
    st.session_state["ai_quota_hit"] = False
    key = api_key()
    if not key or not has_sdk():
        return canned_reply(text)
    turns = []
    for m in msgs(ai)[-20:]:
        if m["gone"]:
            continue
        role = "model" if m["s"] == ai else "user"
        content = m["body"] or f"[sent a file: {m['fname']}]"
        if turns and turns[-1][0] == role:
            turns[-1][1] += "\n" + content
        else:
            turns.append([role, content])
    while turns and turns[0][0] != "user":
        turns.pop(0)
    if not turns:
        return canned_reply(text)
    try:
        from google import genai
        from google.genai import types
        parts = [[types.Part(text=t)] for _, t in turns]
        if up and up.type in ("image/png", "image/jpeg", "image/gif", "image/webp"):
            parts[-1].insert(0, types.Part.from_bytes(data=up.getvalue(), mime_type=up.type))
        contents = [types.Content(role=r, parts=ps) for (r, _), ps in zip(turns, parts)]
        client = genai.Client(api_key=key)
        resp = client.models.generate_content(
            model=AI_MODEL, contents=contents,
            config=types.GenerateContentConfig(system_instruction=AI_PROMPT, max_output_tokens=2000))
        return (resp.text or "").strip() or "…"
    except Exception as e:
        q_kind, reset_ts = classify_quota_error(e)
        if q_kind:
            set_quota_lock(q_kind, reset_ts)
            st.session_state["ai_quota_hit"] = (q_kind == "rpd")
            return quota_message(q_kind, max(1, int(reset_ts - time.time())))
        return f"Fallback reply (AI error: {type(e).__name__}). " + canned_reply(text)


def send(to, body, up=None, reply=None):
    q("INSERT INTO messages(s,r,body,file,fname,mime,ts,reply) VALUES(?,?,?,?,?,?,?,?)", me["id"], to, body,
      up.getvalue() if up else None, up.name if up else None, up.type if up else None, time.time(), reply)
    if to == ai_id():
        say(to, me["id"], ai_reply(to, body, up))


def avatar(name):
    color = ["#334155", "#1F4E5F", "#3F3D56", "#4A4E69", "#2E5E4E"][sum(map(ord, name)) % 5]
    return f'<span class="av" style="background:{color}">{html.escape(name[0].upper())}</span>'


def media(data, mime, name, key):
    mime = mime or ""
    if mime in ("image/png", "image/jpeg", "image/gif", "image/webp"):
        st.image(data, width=320)
    elif mime.startswith("video/"):
        st.video(data, format=mime)
    elif mime.startswith("audio/"):
        st.audio(data, format=mime)
    else:
        st.download_button(f"📎 {name or 'file'}", data, name or "file", key=key)


def go(page, **state):
    st.session_state.update(page=page, jump=True, **state)


def open_chat(friend_id):
    q("UPDATE chatset SET hidden=0 WHERE uid=? AND peer=?", me["id"], friend_id)
    q("INSERT INTO chatset(uid,peer,seen) VALUES(?,?,?) ON CONFLICT(uid,peer) DO UPDATE SET seen=excluded.seen",
      me["id"], friend_id, time.time())
    st.session_state.update(page="ChatIT", friend=friend_id, chat_open=True, global_search="")


def back_to_chats():
    st.session_state.chat_open = False
    st.session_state.pop("friend", None)


def start_call(to, kind):
    call = q("INSERT INTO calls(s,r,kind,room,ts) VALUES(?,?,?,?,?)",
             me["id"], to, kind, "pingit" + secrets.token_hex(8), time.time())
    send(to, f"📞 Started a {kind} call. Open CallIT to join.")
    go("CallIT", live=call)


def besty_button(u):
    f = link(me["id"], u["id"])
    if not f:
        st.button("⭐ Friend", key=f"b{u['id']}", type="primary", on_click=q, width="stretch",
                  args=("INSERT OR IGNORE INTO besties VALUES(?,?,'pending')", me["id"], u["id"]))
    elif f["status"] == "accepted":
        st.button("Chat", key=f"c{u['id']}", on_click=open_chat, args=(u["id"],), width="stretch")
    elif f["a"] == me["id"]:
        st.caption("Request sent")
    else:
        st.button("Accept", key=f"a{u['id']}", type="primary", on_click=q, width="stretch",
                  args=("UPDATE besties SET status='accepted' WHERE a=? AND b=?", u["id"], me["id"]))


def login():
    st.markdown('<div class="hero"><h1>PingIT</h1><p>Chat, call and share</p></div>', unsafe_allow_html=True)
    mode = st.radio("Mode", ["Log in", "Create account"], horizontal=True, label_visibility="collapsed")
    with st.form("auth"):
        name = st.text_input("Username").strip()
        pw = st.text_input("Password", type="password")
        tz = st.selectbox("Time zone", TIMEZONES, index=TIMEZONES.index("Asia/Kolkata")) if mode == "Create account" else None
        if not st.form_submit_button(mode, type="primary", width="stretch"):
            return
    rows = q("SELECT * FROM users WHERE name=?", name)
    is_signup = mode == "Create account"
    if is_signup:
        if not (3 <= len(name) <= 20 and re.fullmatch(r"[A-Za-z0-9_]+( [A-Za-z0-9_]+)*", name)):
            return st.error("Username: 3–20 chars (letters, numbers, _, single spaces).")
        if is_reserved_name(name):
            return st.error("That name is reserved.")
        if len(pw) < MIN_PW:
            return st.error(f"Password must be at least {MIN_PW} characters.")
        salt = secrets.token_bytes(16)
        try:
            uid = q("INSERT INTO users(name,salt,pw,token,tz,view_mode) VALUES(?,?,?,?,?,?)",
                    name, salt, hashed(pw, salt), make_token(), tz or "UTC", "desktop")
        except sqlite3.IntegrityError:
            return st.error("That username is taken.")
    elif rows and secrets.compare_digest(rows[0]["pw"], hashed(pw, rows[0]["salt"])):
        uid = rows[0]["id"]
    else:
        return st.error("Wrong username or password.")
    st.session_state.uid = uid
    st.session_state.pop("friend", None)
    st.session_state.chat_open = False
    if is_signup:
        st.session_state.tour_step = 0
    st.rerun()


def start_tour():
    st.session_state.tour_step = 0


def stop_tour():
    st.session_state.pop("tour_step", None)


def apply_tour_step(step_idx):
    step = TOUR_STEPS[step_idx]
    st.session_state.tour_step = step_idx
    if step["page"] in PAGES:
        st.session_state.page = step["page"]
        if step["page"] == "ChatIT":
            st.session_state.chat_open = False
            st.session_state.pop("friend", None)
        if step["page"] == "FriendIT":
            st.session_state.global_search = ""


def render_tour():
    idx = st.session_state.get("tour_step")
    if idx is None:
        return
    idx = max(0, min(int(idx), len(TOUR_STEPS) - 1))
    step = TOUR_STEPS[idx]
    st.markdown(
        f'<div class="tour-card"><div class="tour-top"><span class="tour-title">Step {idx + 1}/{len(TOUR_STEPS)} · {html.escape(step["title"])}</span>'
        f'<span class="tour-tag">{html.escape(step["focus"])}</span></div><div class="tour-body">{step["body"]}</div></div>',
        unsafe_allow_html=True,
    )
    c1, c2, c3, c4 = st.columns([1, 1.5, 1.2, 1], gap="small")
    c1.button("← Back", key="tour_back", disabled=idx == 0, on_click=apply_tour_step, args=(idx - 1,), width="stretch")
    if step["page"] in PAGES:
        c2.button(step["cta"], key="tour_go", on_click=apply_tour_step, args=(idx,), width="stretch")
    else:
        c2.caption("Use ACCOUNT or search above.")
    if idx < len(TOUR_STEPS) - 1:
        c3.button("Next →", key="tour_next", type="primary", on_click=apply_tour_step, args=(idx + 1,), width="stretch")
    else:
        c3.button("Finish ✓", key="tour_done", type="primary", on_click=stop_tour, width="stretch")
    c4.button("Skip", key="tour_skip", on_click=stop_tour, width="stretch")


# ---------- ChatIT ----------
def msgs(other):
    cs = q("SELECT cleared FROM chatset WHERE uid=? AND peer=?", me["id"], other)
    return q("""SELECT * FROM messages WHERE ((s=? AND r=?) OR (s=? AND r=?)) AND ts>? AND instr(hide,?)=0
        ORDER BY id""", me["id"], other, other, me["id"], cs[0]["cleared"] if cs else 0, f",{me['id']},")


def snip(m):
    return "🚫 This message was deleted" if m["gone"] else (m["body"] or m["fname"] or "")


def react(mid, emoji):
    mine = f"{me['id']}:"
    cur = [x for x in q("SELECT react FROM messages WHERE id=?", mid)[0]["react"].split(",") if x]
    new = [x for x in cur if not x.startswith(mine)]
    if mine + emoji not in cur:
        new.append(mine + emoji)
    q("UPDATE messages SET react=? WHERE id=?", ",".join(new), mid)


def edit_msg(mid):
    q("UPDATE messages SET body=?, edited=1 WHERE id=? AND s=?", st.session_state[f"ed{mid}"], mid, me["id"])


def forward(mid):
    q("""INSERT INTO messages(s,r,body,file,fname,mime,ts) SELECT ?,?,'↪️ '||body,file,fname,mime,? FROM messages
        WHERE id=?""", me["id"], st.session_state[f"fw{mid}"], time.time(), mid)


def export(other, name):
    return "\n".join(f"[{clock(m['ts'], me['tz'])}] {'You' if m['s'] == me['id'] else name}: {snip(m)}" for m in msgs(other))


@st.dialog("Are you sure?")
def confirm(text, jobs):
    st.write(text)
    if st.button("Yes, do it", type="primary", width="stretch"):
        for sql, args in jobs:
            q(sql, *args)
        st.rerun()


@st.dialog("Contact info")
def info(uid, name):
    tag, rows = f",{me['id']},", msgs(uid)
    u_row = q("SELECT token,about FROM users WHERE id=?", uid)[0]
    st.markdown(avatar(name) + f"<b>{html.escape(name)}</b>", unsafe_allow_html=True)
    st.caption("About")
    st.write("Built-in AI assistant ✨" if uid == ai_id() else (u_row["about"] or "Hey there! I am using PingIT."))
    st.caption("Connection token")
    st.code(u_row["token"], language=None)
    st.write(f"💬 {len(rows)} messages · 📎 {sum(1 for m in rows if m['file'])} media · ⭐ {sum(1 for m in rows if tag in m['stars'])} starred")


@st.dialog("Starred messages")
def starred(other, name):
    tag = f",{me['id']},"
    rows = [m for m in msgs(other) if tag in m["stars"] and not m["gone"]]
    for m in rows:
        st.caption(("You" if m["s"] == me["id"] else name) + " · " + clock(m["ts"], me["tz"]))
        st.text(snip(m))
    if not rows:
        st.caption("Nothing starred yet.")


@st.dialog("Send Global Emergency Alert")
def broadcast_dialog():
    hours = st.number_input("Buffer time (hours)", min_value=1, max_value=720, value=72, step=1)
    body = st.text_area("Alert message", value="PingIT will be rebooting soon. Download your full backup now!", height=120)
    c1, c2 = st.columns(2)
    if c1.button("Send to ALL Users", type="primary", width="stretch"):
        set_broadcast(body, int(hours), me)
        st.session_state["show_broadcast_form"] = False
        st.rerun()
    if c2.button("Clear Active Alert", width="stretch"):
        clear_broadcast(me)
        st.session_state["show_broadcast_form"] = False
        st.rerun()


@st.fragment(run_every=3)
def thread(other, name, word, height=380):
    rows = msgs(other)
    last_in = max((m["ts"] for m in rows if m["s"] == other), default=0)
    seen = q("SELECT seen FROM chatset WHERE uid=? AND peer=?", me["id"], other)
    if last_in > ((seen[0]["seen"] or 0) if seen else 0):
        q("INSERT INTO chatset(uid,peer,seen) VALUES(?,?,?) ON CONFLICT(uid,peer) DO UPDATE SET seen=excluded.seen",
          me["id"], other, time.time())
    by = {m["id"]: m for m in rows}
    shown = [m for m in rows if word.lower() in snip(m).lower()]
    tag = f",{me['id']},"
    with st.container(height=height):
        if word:
            st.caption(f"Showing messages containing: {word}")
        if not shown:
            st.caption("No messages here. Say hi 👋")
        for m in shown:
            quote = ""
            if m["reply"] in by:
                o = by[m["reply"]]
                quote = f'<div class="quote"><b>{"You" if o["s"] == me["id"] else name}</b><br>{html.escape(snip(o)[:60])}</div>'
            emojis = "".join(x.split(":")[1] for x in (m["react"] or "").split(",") if ":" in x)
            chips = f'<div class="react">{emojis}</div>' if emojis else ""
            note = ("⭐ " if tag in m["stars"] else "") + ("edited · " if m["edited"] else "")
            cls = "bubble" + (" me" if m["s"] == me["id"] else "") + (" gone" if m["gone"] else "")
            st.markdown(f'<div class="{cls}">{quote}{html.escape(snip(m))}{chips}'
                        f'<span class="time">{note}{clock(m["ts"], me["tz"])}</span></div>', unsafe_allow_html=True)
            if m["file"] and not m["gone"]:
                media(m["file"], m["mime"], m["fname"], f"m{m['id']}")


def message_options(other, name):
    recent = [m for m in msgs(other) if not m["gone"]][-30:][::-1]
    if not recent:
        return st.caption("No messages yet.")
    by = {m["id"]: m for m in recent}
    mid = st.selectbox("Pick a message", list(by), key=f"sel{other}", format_func=lambda i: (
        "You" if by[i]["s"] == me["id"] else name) + " · " + clock(by[i]["ts"], me["tz"]) + " · " + snip(by[i])[:30])
    m, tag = by[mid], f",{me['id']},"
    mine, starred_now = m["s"] == me["id"], tag in m["stars"]
    if m["body"]:
        st.code(m["body"], language=None)
    for col, emoji in zip(st.columns(5), COMMENT_EMOJIS):
        col.button(emoji, key=f"r{emoji}", on_click=react, args=(mid, emoji), width="stretch")
    a, b = st.columns(2)
    a.button("↩️ Reply", key="rp", on_click=st.session_state.update, kwargs={f"reply{other}": mid}, width="stretch")
    b.button("☆ Unstar" if starred_now else "⭐ Star", key="sr", on_click=q, width="stretch", args=(
        "UPDATE messages SET stars=replace(stars,?,',') WHERE id=?" if starred_now
        else "UPDATE messages SET stars=stars||? WHERE id=?", tag if starred_now else f"{me['id']},", mid))
    c, d = st.columns(2)
    c.button("🗑️ Delete for me", key="dm", on_click=q, width="stretch",
             args=("UPDATE messages SET hide=hide||? WHERE id=?", f"{me['id']},", mid))
    if mine:
        d.button("🗑️ Delete for everyone", key="de", on_click=q, width="stretch", args=(
            "UPDATE messages SET body='',file=NULL,fname=NULL,mime=NULL,gone=1 WHERE id=? AND s=?", mid, me["id"]))
        if m["body"]:
            st.text_input("Edit message", value=m["body"], key=f"ed{mid}")
            st.button("Save edit", key="se", on_click=edit_msg, args=(mid,), width="stretch")
    others = {u["id"]: u["name"] for u in friends(me["id"]) if u["id"] != other}
    if others:
        st.selectbox("Forward to", list(others), key=f"fw{mid}", format_func=others.get)
        st.button("↪️ Forward", key="fwd", on_click=forward, args=(mid,), width="stretch")


DING = """<script>
const c = new (window.AudioContext || window.webkitAudioContext)();
c.resume();
[[880, 0], [1320, .14]].forEach(([f, t]) => {
  const o = c.createOscillator(), g = c.createGain();
  o.frequency.value = f; o.connect(g); g.connect(c.destination);
  g.gain.setValueAtTime(.0001, c.currentTime + t);
  g.gain.exponentialRampToValueAtTime(.3, c.currentTime + t + .02);
  g.gain.exponentialRampToValueAtTime(.0001, c.currentTime + t + .3);
  o.start(c.currentTime + t); o.stop(c.currentTime + t + .35);
});
</script>"""


@st.fragment(run_every=3)
def notifier():
    top = q("SELECT MAX(id) m FROM messages WHERE r=? AND s!=?", me["id"], me["id"])[0]["m"] or 0
    heard = st.session_state.setdefault("heard", top)
    if top > heard:
        st.session_state.heard = top
        if st.session_state.get("sound", True):
            components.html(DING + f"<!-- {top} -->", height=0)


def chat_items():
    sets = {r["peer"]: r for r in q("SELECT * FROM chatset WHERE uid=?", me["id"])}
    items = []
    for u in friends(me["id"]):
        cs = sets.get(u["id"])
        if cs is None or cs["seen"] is None:
            q("INSERT INTO chatset(uid,peer,seen) VALUES(?,?,?) ON CONFLICT(uid,peer) DO UPDATE SET seen=COALESCE(chatset.seen,excluded.seen)",
              me["id"], u["id"], time.time())
            cs = sets[u["id"]] = q("SELECT * FROM chatset WHERE uid=? AND peer=?", me["id"], u["id"])[0]
        cut = cs["cleared"] or 0
        last = q("""SELECT body,fname,ts,gone FROM messages WHERE ((s=? AND r=?) OR (s=? AND r=?))
            AND instr(hide,?)=0 ORDER BY id DESC LIMIT 1""", me["id"], u["id"], u["id"], me["id"], f",{me['id']},")
        last = last[0] if last and last[0]["ts"] > cut else None
        if cs["hidden"] and not last:
            continue
        unread = q("SELECT COUNT(*) n FROM messages WHERE s=? AND r=? AND ts>? AND gone=0 AND instr(hide,?)=0",
                   u["id"], me["id"], max(cut, cs["seen"] or 0), f",{me['id']},")[0]["n"]
        items.append((not cs["pin"], -(last["ts"] if last else 0), u, last, cs, unread))
    items.sort(key=lambda t: (t[0], t[1]))
    return items, sets


def pick(uid):
    q("INSERT INTO chatset(uid,peer,seen) VALUES(?,?,?) ON CONFLICT(uid,peer) DO UPDATE SET seen=excluded.seen",
      me["id"], uid, time.time())
    st.session_state.update(friend=uid, chat_open=True, switch=True)


@st.fragment(run_every=2)
def chat_list():
    items, _ = chat_items()
    st.markdown('<div class="chat-row-wrap">', unsafe_allow_html=True)
    for _, _, u, last, cs, unread in items:
        with st.container(border=True):
            c_av, c_main, c_meta = st.columns([0.85, 4.9, 1.45], vertical_alignment="center")
            c_av.markdown(avatar(u["name"]), unsafe_allow_html=True)
            title = ("📌 " if cs["pin"] else "") + u["name"].replace("_", "\\_") + (" · AI" if u["id"] == ai_id() else "")
            btn_type = "primary" if (not is_mobile() and st.session_state.get("friend") == u["id"]) else "tertiary"
            c_main.button(title, key=f"open{u['id']}", type=btn_type, on_click=pick, args=(u["id"],), width="stretch")
            if last:
                c_main.markdown(f'<div class="peek">{html.escape(snip(last)[:56])}</div>', unsafe_allow_html=True)
            stamp = short_stamp(last["ts"], me["tz"]) if last else ""
            badge = f'<span class="badge">{"99+" if unread > 99 else unread}</span>' if unread else ""
            c_meta.markdown(f'<div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px"><span class="wa-time">{html.escape(stamp)}</span>{badge}</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)
    if st.session_state.pop("switch", False):
        st.rerun()


@st.fragment(run_every=1)
def pingai_quota_handoff(ai):
    kind, left = quota_status()
    if left <= 0 and not st.session_state.get("ai_quota_hit"):
        return
    label = {"rpd": "Daily RPD reset", "tpm": "TPM cooldown", "spend": "Spend limit cooldown"}.get(kind, "RPM cooldown")
    st.info(f"⏳ {label} in **{format_hms(left)}**")
    if kind == "rpd" or st.session_state.get("ai_quota_hit"):
        handoff = build_ai_handoff(ai)
        c_g, c_c, c_dl = st.columns(3)
        c_g.link_button("↗️ Export to Gemini", "https://gemini.google.com/app", width="stretch")
        c_c.link_button("↗️ Export to ChatGPT", "https://chatgpt.com/", width="stretch")
        c_dl.download_button("📥 Mini chat (.txt)", handoff, "pingai_mini_export.txt", "text/plain", width="stretch")
        with st.expander("Copy mini PingAI chat"):
            st.code(handoff, language=None)


def render_active_chat(other, name, sets, searching=False, show_back=False):
    if show_back:
        back, head = st.columns([1.3, 4.7], vertical_alignment="center")
        back.button("← Chats", key="back_to_chats", on_click=back_to_chats, width="stretch")
        head.markdown(f'<div class="chat-head" style="margin-bottom:0">{avatar(name)}<span class="who"><b>{html.escape(name)}</b><small>{"AI assistant" if other == ai_id() else "Friend"}</small></span></div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="chat-head">{avatar(name)}<span class="who"><b>{html.escape(name)}</b><small>{"AI assistant" if other == ai_id() else "Friend"}</small></span></div>', unsafe_allow_html=True)
    v, vid, menu = st.columns(3, vertical_alignment="center")
    v.button("📞 Voice", on_click=start_call, args=(other, "Voice"), width="stretch")
    vid.button("🎥 Video", on_click=start_call, args=(other, "Video"), width="stretch")
    with menu.popover("More", width="stretch"):
        word = st.text_input("Search in this chat", key=f"find{other}")
        if st.button("ℹ️ Contact info", key="mi", width="stretch"):
            info(other, name)
        if st.button("⭐ Starred messages", key="ms", width="stretch"):
            starred(other, name)
        pinned = bool(sets.get(other) and sets[other]["pin"])
        st.button("📌 Unpin" if pinned else "📌 Pin", key="mp", on_click=q, width="stretch", args=(
            "INSERT INTO chatset(uid,peer,pin) VALUES(?,?,1) ON CONFLICT(uid,peer) DO UPDATE SET pin=1-pin", me["id"], other))
        st.download_button("📤 Export chat", export(other, name), f"chat_{name}.txt", width="stretch")
        if st.button("🧹 Clear chat", key="mc", width="stretch"):
            confirm("Clear all messages in this chat for you?", [(
                "INSERT INTO chatset(uid,peer,cleared) VALUES(?,?,?) ON CONFLICT(uid,peer) DO UPDATE SET cleared=excluded.cleared",
                (me["id"], other, time.time()))])
        if st.button("🗑️ Delete chat", key="mx", width="stretch"):
            confirm("Delete this chat for you? It returns when a new message arrives.", [(
                "INSERT INTO chatset(uid,peer,cleared,hidden) VALUES(?,?,?,1) ON CONFLICT(uid,peer) DO UPDATE SET cleared=excluded.cleared, hidden=1",
                (me["id"], other, time.time()))])
        if st.button("💾 Delete cache (media)", key="mk", width="stretch"):
            confirm("Remove all photos, videos and files from this chat for both of you? Text stays.", [(
                "UPDATE messages SET file=NULL, mime=NULL, fname='🧹 Media removed' WHERE file IS NOT NULL AND ((s=? AND r=?) OR (s=? AND r=?))",
                (me["id"], other, other, me["id"]))])
    if other == ai_id():
        pingai_quota_handoff(other)
    rid = st.session_state.get(f"reply{other}")
    if rid:
        orig = q("SELECT body,fname FROM messages WHERE id=?", rid)
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        c1.markdown("<small>↩️ Replying to: " + html.escape(((orig[0]["body"] or orig[0]["fname"] or "") if orig else "")[:60]) + "</small>", unsafe_allow_html=True)
        c2.button("✖", key="rx", on_click=st.session_state.pop, args=(f"reply{other}", None), width="stretch")
    if text := st.chat_input(f"Message {name}"):
        send(other, text, reply=st.session_state.pop(f"reply{other}", None))
    attach, opts = st.columns(2)
    with attach.popover("Attach", width="stretch"):
        with st.form("attach", clear_on_submit=True):
            up = st.file_uploader("Photo, video, audio or file")
            if st.form_submit_button("Send", width="stretch") and up:
                if up.size > MAX_MB * 1024 * 1024:
                    st.error(f"Keep files under {MAX_MB} MB.")
                else:
                    send(other, "", up)
    with opts.popover("Message options", width="stretch"):
        message_options(other, name)
    thread(other, name, word, height=350 if show_back else (320 if searching else 430))


def chats(searching=False):
    items, sets = chat_items()
    if not items:
        return st.info("No chats yet. Search or open FriendIT.")
    names = {t[2]["id"]: t[2]["name"] for t in items}
    active = st.session_state.get("friend")
    if is_mobile() and not st.session_state.get("chat_open", False):
        st.markdown('<div class="rail-head">Chats</div>', unsafe_allow_html=True)
        chat_list()
    elif is_mobile():
        other = active if active in names else next(iter(names))
        render_active_chat(other, names[other], sets, searching=searching, show_back=True)
    else:
        left_pane, right_pane = st.columns([1.05, 2.35], gap="medium")
        with left_pane:
            st.markdown('<div class="rail-head">Chats</div>', unsafe_allow_html=True)
            chat_list()
        with right_pane:
            if active in names:
                render_active_chat(active, names[active], sets, searching=searching, show_back=False)
            else:
                st.markdown(
                    '<div class="empty-chat"><div class="ptitle">Click a chat and start pinging</div>'
                    '<div class="subhint">Select PingAI or any friend on the left to open the conversation.</div></div>',
                    unsafe_allow_html=True,
                )


# ---------- CallIT ----------
def callit(searching=False):
    calls = q("""SELECT c.*, a.name AS caller, b.name AS callee FROM calls c
        JOIN users a ON a.id=c.s JOIN users b ON b.id=c.r WHERE c.s=? OR c.r=? ORDER BY c.id DESC""", me["id"], me["id"])
    live = next((c for c in calls if c["id"] == st.session_state.get("live")), None)
    main, log = st.columns([2.1, 1], gap="medium")
    with main:
        if live:
            url = f"https://vdo.ninja/?room={live['room']}&label={quote(me['name'])}&webcam&autostart"
            if live["kind"] != "Video":
                url += "&videodevice=0"
            components.iframe(url, height=380 if live["kind"] == "Video" else 210)
            st.button("End call", on_click=st.session_state.pop, args=("live", None), width="stretch")
        buds = {u["id"]: u["name"] for u in friends(me["id"])}
        with st.container(border=True):
            st.markdown('<div class="rail-head">Start a Call</div>', unsafe_allow_html=True)
            if buds:
                other = st.selectbox("Call a friend", buds, format_func=buds.get)
                r1 = st.columns(2)
                r1[0].button("📞 Voice", on_click=start_call, args=(other, "Voice"), width="stretch")
                r1[1].button("🎥 Video", on_click=start_call, args=(other, "Video"), width="stretch")
                r2 = st.columns(3)
                for col, ico, label in zip(r2, ("🥽", "📱", "🌀"), ("VR", "AR", "MR")):
                    col.markdown(f'<div class="coming-soon" aria-disabled="true"><b>{ico} {label}</b><span>Coming soon</span></div>', unsafe_allow_html=True)
            else:
                st.info("Add a friend to make your first call.")
    with log:
        with st.container(border=True):
            st.markdown('<div class="rail-head">Call history</div>', unsafe_allow_html=True)
            for c in calls:
                arrow, who = ("↗️", c["callee"]) if c["s"] == me["id"] else ("↙️", c["caller"])
                st.caption(f"{arrow} {who} · {c['kind']} · {clock(c['ts'], me['tz'])}")


@st.fragment(run_every=5)
def ringing():
    for c in q("SELECT c.*,u.name FROM calls c JOIN users u ON u.id=c.s WHERE r=? AND ts>? ORDER BY c.id DESC LIMIT 1", me["id"], time.time() - 60):
        if st.session_state.get("live") != c["id"]:
            st.warning(f"📞 {c['name']} is calling ({c['kind']})")
            st.button("Answer", on_click=go, args=("CallIT",), kwargs={"live": c["id"]}, width="stretch")


# ---------- WatchIT ----------
def can_view_status(post_row, viewer_id):
    if post_row["uid"] == viewer_id:
        return True
    owner = q("SELECT status_privacy,status_list FROM users WHERE id=?", post_row["uid"])
    if not owner:
        return False
    mode = owner[0]["status_privacy"] or "all"
    ids = {int(x) for x in (owner[0]["status_list"] or "").split(",") if x.strip().isdigit()}
    if mode == "selected":
        return viewer_id in ids
    if mode == "exclude":
        return viewer_id not in ids
    return True


def react_comment(cid, emoji):
    mine = f"{me['id']}:"
    rows = q("SELECT react FROM comments WHERE id=?", cid)
    if not rows:
        return
    cur = [x for x in (rows[0]["react"] or "").split(",") if x]
    new = [x for x in cur if not x.startswith(mine)]
    if mine + emoji not in cur:
        new.append(mine + emoji)
    q("UPDATE comments SET react=? WHERE id=?", ",".join(new), cid)


def render_comment_card(c, is_reply=False, parent_author=None):
    cid = c["id"]
    cls = "cmt-card cmt-reply" if is_reply else "cmt-card"
    note = f' · replying to <b>{html.escape(parent_author)}</b>' if (is_reply and parent_author) else ""
    st.markdown(f'<div class="{cls}"><div class="cmt-meta"><b>{html.escape(c["name"])}</b> · {clock(c["ts"], me["tz"])}{note}</div><div class="cmt-body">{html.escape(c["body"])}</div></div>', unsafe_allow_html=True)
    c1, c2, _ = st.columns([1.3, 1.1, 4.6], gap="small")
    with c1.popover("😊 React"):
        for col, em in zip(st.columns(5), COMMENT_EMOJIS):
            col.button(em, key=f"cr_{cid}_{em}", on_click=react_comment, args=(cid, em), width="stretch")
    c2.button("↩️ Reply", key=f"reply_cmt_{cid}", on_click=st.session_state.update, kwargs={f"cmt_reply_{c['post']}": cid, f"cmt_open_{c['post']}": True})


def watchit(searching=False):
    composer, stream = st.columns([1.05, 1.95], gap="medium")
    with composer:
        with st.expander("➕ Create a post or status", expanded=not is_mobile()):
            with st.form("post", clear_on_submit=True):
                body = st.text_area("What's happening?", max_chars=1000)
                up = st.file_uploader("Photo or video", type=["png", "jpg", "jpeg", "gif", "mp4", "webm"])
                story = st.checkbox("24-hour status (uses your Status privacy)")
                if st.form_submit_button("Post", type="primary", width="stretch") and (body or up):
                    if up and up.size > MAX_MB * 1024 * 1024:
                        st.error(f"Keep files under {MAX_MB} MB.")
                    else:
                        q("INSERT INTO posts(uid,body,file,mime,story,ts) VALUES(?,?,?,?,?,?)",
                          me["id"], body, up.getvalue() if up else None, up.type if up else None, int(story), time.time())
    with stream:
        view = st.radio("Show", ["Feed", "Status"], horizontal=True, label_visibility="collapsed")
        sql = "SELECT p.*,u.name FROM posts p JOIN users u ON u.id=p.uid "
        if view == "Feed":
            posts = q(sql + "WHERE story=0 ORDER BY p.id DESC LIMIT 20")
        else:
            ids = {me["id"], *(u["id"] for u in friends(me["id"]))}
            posts = [p for p in q(sql + "WHERE story=1 AND ts>? ORDER BY p.id DESC", time.time() - 86400)
                     if p["uid"] in ids and can_view_status(p, me["id"])]
        if not posts:
            st.info("Nothing here yet.")
        for p in posts:
            pid = p["id"]
            if p["story"] and p["uid"] != me["id"] and bool(me["read_receipts"]):
                q("INSERT OR IGNORE INTO status_views(post,uid,ts) VALUES(?,?,?)", pid, me["id"], time.time())
            with st.container(border=True):
                st.markdown(f"**{html.escape(p['name'])}** · {clock(p['ts'], me['tz'])}")
                if p["body"]:
                    st.text(p["body"])
                if p["file"]:
                    media(p["file"], p["mime"], None, f"p{pid}")
                if p["story"] and p["uid"] == me["id"]:
                    viewers = q("SELECT u.name,v.ts FROM status_views v JOIN users u ON u.id=v.uid WHERE v.post=?", pid)
                    st.caption("Viewed by: " + (", ".join(f"{v['name']} ({short_stamp(v['ts'], me['tz'])})" for v in viewers) or "No receipts yet"))
                liked = q("SELECT 1 FROM likes WHERE post=? AND uid=?", pid, me["id"])
                count = q("SELECT COUNT(*) n FROM likes WHERE post=?", pid)[0]["n"]
                st.button(f"{'❤️' if liked else '🤍'} {count}", key=f"l{pid}", on_click=q, args=(
                    "DELETE FROM likes WHERE post=? AND uid=?" if liked else "INSERT OR IGNORE INTO likes VALUES(?,?)", pid, me["id"]))
                cmts = q("SELECT c.*,u.name FROM comments c JOIN users u ON u.id=c.uid WHERE c.post=? ORDER BY c.id ASC", pid)
                reply_key, open_key = f"cmt_reply_{pid}", f"cmt_open_{pid}"
                active_reply_id = st.session_state.get(reply_key)
                is_open = st.session_state.setdefault(open_key, False) or bool(active_reply_id)
                with st.expander(f"Comments ({len(cmts)})", expanded=is_open):
                    by_id = {c["id"]: c for c in cmts}
                    top = [c for c in cmts if not c["parent_id"] or c["parent_id"] not in by_id]
                    replies = {}
                    for c in cmts:
                        if c["parent_id"] and c["parent_id"] in by_id:
                            replies.setdefault(c["parent_id"], []).append(c)
                    for c in top:
                        render_comment_card(c)
                        for r in replies.get(c["id"], []):
                            render_comment_card(r, is_reply=True, parent_author=c["name"])
                    with st.form(f"f{pid}", clear_on_submit=True):
                        ph = f"Reply to {by_id[active_reply_id]['name']}..." if (active_reply_id and active_reply_id in by_id) else "Add a comment"
                        reply = st.text_input("Add a comment", placeholder=ph, label_visibility="collapsed")
                        if st.form_submit_button("Post", width="stretch") and reply.strip():
                            parent = active_reply_id if (active_reply_id and active_reply_id in by_id) else None
                            q("INSERT INTO comments(post,uid,body,ts,parent_id) VALUES(?,?,?,?,?)", pid, me["id"], reply.strip(), time.time(), parent)
                            st.session_state.pop(reply_key, None)
                            st.session_state[open_key] = True
                            st.rerun()


# ---------- SyncIT (Hubs = groups, Spaces = announcements + invited sub-groups) ----------
def syncit(searching=False):
    mode = st.radio("SyncIT mode", ["Hubs (Groups)", "Spaces (Communities)"], horizontal=True)
    bud_rows = friends(me["id"])
    bud_map = {u["id"]: u["name"] for u in bud_rows}
    c_left, c_right = st.columns([1.05, 2.35], gap="medium")

    if mode.startswith("Hubs"):
        with c_left:
            with st.expander("➕ Create Hub", expanded=False):
                with st.form("create_hub", clear_on_submit=True):
                    hname = st.text_input("Hub name")
                    picked = st.multiselect("Invite friends", list(bud_map), format_func=bud_map.get)
                    if st.form_submit_button("Create", type="primary", width="stretch") and hname.strip():
                        hid = q("INSERT INTO hubs(name,owner,ts) VALUES(?,?,?)", hname.strip(), me["id"], time.time())
                        q("INSERT OR IGNORE INTO hub_members(hub,uid,role) VALUES(?,?,'admin')", hid, me["id"])
                        for uid in picked:
                            q("INSERT OR IGNORE INTO hub_members(hub,uid,role) VALUES(?,?,'member')", hid, uid)
                        st.session_state["active_hub"] = hid
                        st.rerun()
            st.markdown('<div class="rail-head">Your Hubs</div>', unsafe_allow_html=True)
            for h in q("SELECT h.* FROM hubs h JOIN hub_members m ON m.hub=h.id WHERE m.uid=? ORDER BY h.id DESC", me["id"]):
                active = st.session_state.get("active_hub") == h["id"]
                if st.button(f"👥 {h['name']}", key=f"hub_{h['id']}", type="primary" if active else "tertiary", width="stretch"):
                    st.session_state["active_hub"] = h["id"]
                    st.rerun()
        with c_right:
            hid = st.session_state.get("active_hub")
            h_rows = q("SELECT * FROM hubs WHERE id=?", hid) if hid else []
            if not h_rows:
                st.markdown('<div class="empty-chat"><div class="ptitle">Click a Hub to start chatting</div></div>', unsafe_allow_html=True)
                return
            hub = h_rows[0]
            members = q("SELECT u.id,u.name,m.role FROM hub_members m JOIN users u ON u.id=m.uid WHERE m.hub=?", hid)
            is_member = any(m["id"] == me["id"] for m in members)
            st.markdown(f'<div class="chat-head"><span class="who"><b>{html.escape(hub["name"])}</b><small>Hub · {len(members)} members</small></span></div>', unsafe_allow_html=True)
            with st.expander("⚙️ Group settings"):
                new_name = st.text_input("Rename Hub", value=hub["name"], key=f"hrename_{hid}")
                if st.button("Save Hub name", key=f"hsave_{hid}") and new_name.strip():
                    q("UPDATE hubs SET name=? WHERE id=?", new_name.strip(), hid)
                    st.rerun()
                add_uid = st.selectbox("Add member", [0, *bud_map], format_func=lambda x: "Pick friend" if x == 0 else bud_map[x], key=f"hadd_{hid}")
                if add_uid and st.button("Add to Hub", key=f"haddbtn_{hid}"):
                    q("INSERT OR IGNORE INTO hub_members(hub,uid,role) VALUES(?,?,'member')", hid, add_uid)
                    st.rerun()
                st.caption("Members: " + ", ".join(f"{m['name']} ({m['role']})" for m in members))
                if is_member and st.button("Leave Hub", key=f"hleave_{hid}"):
                    q("DELETE FROM hub_members WHERE hub=? AND uid=?", hid, me["id"])
                    st.rerun()
            rows = q("SELECT m.*,u.name FROM hub_messages m JOIN users u ON u.id=m.uid WHERE m.hub=? ORDER BY m.id ASC LIMIT 80", hid)
            with st.container(height=360):
                for m in rows:
                    cls = "bubble me" if m["uid"] == me["id"] else "bubble"
                    who = "" if m["uid"] == me["id"] else f"<b>{html.escape(m['name'])}</b><br>"
                    st.markdown(f'<div class="{cls}">{who}{html.escape(m["body"])}<span class="time">{clock(m["ts"], me["tz"])}</span></div>', unsafe_allow_html=True)
            if is_member and (msg := st.chat_input(f"Message {hub['name']}")):
                q("INSERT INTO hub_messages(hub,uid,body,ts) VALUES(?,?,?,?)", hid, me["id"], msg, time.time())
                st.rerun()
    else:
        with c_left:
            with st.expander("➕ Create Space", expanded=False):
                with st.form("create_space", clear_on_submit=True):
                    sname = st.text_input("Space name")
                    sdesc = st.text_area("Description")
                    invited_sp = st.multiselect("Add friends to community", list(bud_map), format_func=bud_map.get)
                    if st.form_submit_button("Launch Space", type="primary", width="stretch") and sname.strip():
                        sid = q("INSERT INTO spaces(name,description,owner,ts) VALUES(?,?,?,?)", sname.strip(), sdesc.strip(), me["id"], time.time())
                        q("INSERT OR IGNORE INTO space_members(space,uid) VALUES(?,?)", sid, me["id"])
                        for uid in invited_sp:
                            q("INSERT OR IGNORE INTO space_members(space,uid) VALUES(?,?)", sid, uid)
                        st.session_state["active_space"] = sid
                        st.session_state.pop("active_space_group", None)
                        st.rerun()
            st.markdown('<div class="rail-head">Spaces</div>', unsafe_allow_html=True)
            for s in q("SELECT * FROM spaces ORDER BY id DESC"):
                active = st.session_state.get("active_space") == s["id"]
                if st.button(f"🌐 {s['name']}", key=f"sp_{s['id']}", type="primary" if active else "tertiary", width="stretch"):
                    st.session_state["active_space"] = s["id"]
                    st.session_state.pop("active_space_group", None)
                    st.rerun()
        with c_right:
            sid = st.session_state.get("active_space")
            s_rows = q("SELECT * FROM spaces WHERE id=?", sid) if sid else []
            if not s_rows:
                st.markdown('<div class="empty-chat"><div class="ptitle">Click a Space to open its community</div></div>', unsafe_allow_html=True)
                return
            sp = s_rows[0]
            members = q("SELECT u.id,u.name FROM space_members m JOIN users u ON u.id=m.uid WHERE m.space=?", sid)
            joined = any(m["id"] == me["id"] for m in members)
            is_owner = sp["owner"] == me["id"]
            h1, h2 = st.columns([4.4, 1.3], vertical_alignment="center")
            h1.markdown(f'<div class="chat-head" style="margin-bottom:0"><span class="who"><b>{html.escape(sp["name"])}</b><small>{html.escape(sp["description"] or "Community")} · {len(members)} members</small></span></div>', unsafe_allow_html=True)
            if h2.button("Leave" if joined else "Join Space", key=f"spj_{sid}", type="tertiary" if joined else "primary", width="stretch"):
                q("DELETE FROM space_members WHERE space=? AND uid=?" if joined else "INSERT OR IGNORE INTO space_members(space,uid) VALUES(?,?)", sid, me["id"])
                st.rerun()

            with st.expander(f"👥 Community members ({len(members)})"):
                st.caption(", ".join(m["name"] for m in members) or "No members yet.")
                addable_sp = [uid for uid in bud_map if all(m["id"] != uid for m in members)]
                if (is_owner or joined) and addable_sp:
                    add_uid = st.selectbox(
                        "Add friend to Space",
                        [0, *addable_sp],
                        format_func=lambda x: "Pick friend" if x == 0 else bud_map[x],
                        key=f"sp_add_{sid}",
                    )
                    if add_uid and st.button("Add to Space", key=f"sp_add_btn_{sid}"):
                        q("INSERT OR IGNORE INTO space_members(space,uid) VALUES(?,?)", sid, add_uid)
                        st.rerun()

            tab_ann, tab_grp = st.tabs(["📢 Announcements", "👥 Sub-groups"])
            with tab_ann:
                anns = q("SELECT a.*,u.name FROM space_announcements a JOIN users u ON u.id=a.uid WHERE a.space=? ORDER BY a.id DESC LIMIT 40", sid)
                with st.container(height=320):
                    if not anns:
                        st.caption("No announcements yet.")
                    for a in anns:
                        with st.container(border=True):
                            st.markdown(f"**📢 {html.escape(a['name'])}** · {clock(a['ts'], me['tz'])}")
                            st.write(a["body"])
                if is_owner:
                    with st.form(f"sp_ann_{sid}", clear_on_submit=True):
                        body = st.text_area("Post an announcement to everyone in this Space")
                        if st.form_submit_button("Broadcast announcement", type="primary", width="stretch") and body.strip():
                            q("INSERT INTO space_announcements(space,uid,body,ts) VALUES(?,?,?,?)", sid, me["id"], body.strip(), time.time())
                            st.rerun()
                else:
                    st.caption("Only the Space owner can post announcements.")

            with tab_grp:
                groups = q("SELECT * FROM space_groups WHERE space=? ORDER BY id ASC", sid)
                space_member_map = {m["id"]: m["name"] for m in members}
                if joined:
                    with st.expander("➕ New sub-group"):
                        with st.form(f"new_sg_{sid}", clear_on_submit=True):
                            gname = st.text_input("Sub-group name")
                            invited_sg = st.multiselect(
                                "Add Space members",
                                [uid for uid in space_member_map if uid != me["id"]],
                                format_func=space_member_map.get,
                            )
                            if st.form_submit_button("Create sub-group", width="stretch") and gname.strip():
                                gid = q("INSERT INTO space_groups(space,name,ts) VALUES(?,?,?)", sid, gname.strip(), time.time())
                                q("INSERT OR IGNORE INTO space_group_members(grp,uid,role) VALUES(?,?,'admin')", gid, me["id"])
                                for uid in invited_sg:
                                    q("INSERT OR IGNORE INTO space_group_members(grp,uid,role) VALUES(?,?,'member')", gid, uid)
                                st.session_state["active_space_group"] = gid
                                st.rerun()
                if not groups:
                    st.info("No sub-groups in this Space yet. Create one above to start chatting.")
                    return
                g_ids = [g["id"] for g in groups]
                active_gid = st.session_state.get("active_space_group")
                if active_gid not in g_ids:
                    active_gid = g_ids[0]
                picked_gid = st.selectbox(
                    "Sub-group",
                    g_ids,
                    index=g_ids.index(active_gid),
                    format_func=lambda i: next(g["name"] for g in groups if g["id"] == i),
                    key=f"sg_pick_{sid}",
                )
                st.session_state["active_space_group"] = picked_gid

                grp_members = q(
                    "SELECT u.id,u.name,gm.role FROM space_group_members gm JOIN users u ON u.id=gm.uid WHERE gm.grp=?",
                    picked_gid,
                )
                is_grp_member = any(m["id"] == me["id"] for m in grp_members)

                with st.expander(f"👥 Sub-group members ({len(grp_members)})"):
                    st.caption(", ".join(f"{m['name']} ({m['role']})" for m in grp_members) or "No members yet.")
                    addable_sg = [uid for uid in space_member_map if all(m["id"] != uid for m in grp_members)]
                    if joined and (is_owner or is_grp_member) and addable_sg:
                        add_uid = st.selectbox(
                            "Add from this Space",
                            [0, *addable_sg],
                            format_func=lambda x: "Pick member" if x == 0 else space_member_map[x],
                            key=f"sg_add_{picked_gid}",
                        )
                        if add_uid and st.button("Add to sub-group", key=f"sg_add_btn_{picked_gid}"):
                            q("INSERT OR IGNORE INTO space_group_members(grp,uid,role) VALUES(?,?,'member')", picked_gid, add_uid)
                            st.rerun()
                    if is_grp_member and st.button("Leave sub-group", key=f"sg_leave_{picked_gid}"):
                        q("DELETE FROM space_group_members WHERE grp=? AND uid=?", picked_gid, me["id"])
                        st.rerun()

                g_msgs = q(
                    "SELECT m.*,u.name FROM space_group_messages m JOIN users u ON u.id=m.uid WHERE m.grp=? ORDER BY m.id ASC LIMIT 80",
                    picked_gid,
                )
                with st.container(height=300):
                    if not is_grp_member:
                        st.caption("You aren't in this sub-group yet.")
                    elif not g_msgs:
                        st.caption("No messages in this sub-group yet.")
                    else:
                        for m in g_msgs:
                            cls = "bubble me" if m["uid"] == me["id"] else "bubble"
                            who = "" if m["uid"] == me["id"] else f"<b>{html.escape(m['name'])}</b><br>"
                            st.markdown(f'<div class="{cls}">{who}{html.escape(m["body"])}<span class="time">{clock(m["ts"], me["tz"])}</span></div>', unsafe_allow_html=True)
                if is_grp_member and (msg := st.chat_input("Message this sub-group")):
                    q("INSERT INTO space_group_messages(grp,uid,body,ts) VALUES(?,?,?,?)", picked_gid, me["id"], msg, time.time())
                    st.rerun()
                elif not joined:
                    st.info("Join this Space to participate.")


# ---------- FriendIT ----------
def friendit(searching=False):
    reqs, circle = st.columns([1, 1.4], gap="medium")
    asks = q("SELECT u.id,u.name FROM users u JOIN besties f ON f.a=u.id WHERE f.b=? AND status='pending'", me["id"])
    with reqs:
        with st.container(border=True):
            st.subheader("Requests")
            for u in asks:
                st.markdown(avatar(u["name"]) + f"<b>{html.escape(u['name'])}</b>", unsafe_allow_html=True)
                c1, c2 = st.columns(2)
                c1.button("Accept", key=f"acc_{u['id']}", type="primary", on_click=q, width="stretch",
                          args=("UPDATE besties SET status='accepted' WHERE a=? AND b=?", u["id"], me["id"]))
                c2.button("Decline", key=f"dec_{u['id']}", on_click=q, width="stretch",
                          args=("DELETE FROM besties WHERE a=? AND b=?", u["id"], me["id"]))
            if not asks:
                st.caption("No new requests.")
    with circle:
        with st.container(border=True):
            st.subheader("Your friends")
            for u in friends(me["id"]):
                with st.container(border=True):
                    c1, c2 = st.columns([3, 1.2], vertical_alignment="center")
                    c1.markdown(avatar(u["name"]) + f"<b>{html.escape(u['name'])}</b>", unsafe_allow_html=True)
                    c2.button("Chat", key=f"fchat_{u['id']}", on_click=open_chat, args=(u["id"],), width="stretch")
                    if u["id"] != ai_id():
                        st.button("Remove", key=f"frem_{u['id']}", on_click=q, width="stretch",
                                  args=("DELETE FROM besties WHERE (a=? AND b=?) OR (a=? AND b=?)", me["id"], u["id"], u["id"], me["id"]))


# ---------- App ----------
seed_ceo_account()
if "uid" not in st.session_state:
    login()
    st.stop()
me_rows = q("SELECT * FROM users WHERE id=?", st.session_state.uid)
if not me_rows:
    st.session_state.clear()
    st.rerun()
me = me_rows[0]
st.session_state.pop("jump", None)

alert = get_broadcast()
if alert and st.session_state.get("alert_ack") != alert["version"]:
    st.markdown("""<style>.stApp{background:#7F1D1D !important;color:#FFFFFF !important}header,[data-testid="stSidebar"]{display:none !important}
    .alert-box{text-align:center;padding:10vh 24px 20px}.alert-timer{font-size:3rem;font-weight:800}</style>""", unsafe_allow_html=True)

    @st.fragment(run_every=1)
    def alert_countdown():
        left = max(0, int(alert["expires_at"] - time.time()))
        hrs, rem = divmod(left, 3600); mins, secs = divmod(rem, 60)
        st.markdown(
            f'<div class="alert-box"><h1>⚠️ EMERGENCY REBOOT ALERT</h1><p>{html.escape(alert["msg"])}</p>'
            f'<div class="alert-timer">{hrs:02d}:{mins:02d}:{secs:02d}</div></div>',
            unsafe_allow_html=True,
        )

    alert_countdown()
    st.download_button("Download full history backup", history(), "pingit_full_backup.json", "application/json", width="stretch")
    if st.button("OK", type="primary", width="stretch"):
        st.session_state["alert_ack"] = alert["version"]
        st.rerun()
    st.stop()

sam = ai_id()
if sam and not link(me["id"], sam):
    q("INSERT INTO besties VALUES(?,?,'accepted')", sam, me["id"])
    q("INSERT OR IGNORE INTO chatset(uid,peer,seen) VALUES(?,?,?)", me["id"], sam, time.time() - 1)
    say(sam, me["id"], GREETING)

page = st.session_state.get("page", "ChatIT")
if page not in PAGES:
    page = st.session_state.page = "ChatIT"

with st.sidebar:
    st.markdown('<div class="brand">Ping<span>IT</span></div>', unsafe_allow_html=True)
    for p in PAGES:
        st.button(
            f"{PAGE_ICONS[p]}  {p}",
            key=f"nav{p}",
            type="primary" if p == page else "tertiary",
            on_click=lambda target=p: st.session_state.update(page=target, chat_open=False, friend=None),
            width="stretch",
        )
    st.divider()
    st.caption("ACCOUNT")
    with st.popover(me["name"].replace("_", "\\_"), width="stretch"):
        tab_prof, tab_app = st.tabs(["Profile settings", "App settings"])
        with tab_prof:
            st.code(me["token"], language=None)
            about_val = st.text_area("About", value=me["about"] or "", key="prof_about")
            tz_opts = TIMEZONES if me["tz"] in TIMEZONES else [me["tz"], *TIMEZONES]
            tz_val = st.selectbox("Time zone", tz_opts, index=tz_opts.index(me["tz"]), key="prof_tz")
            priv_opts = ["all", "selected", "exclude"]
            priv_val = st.selectbox("Status privacy", priv_opts, index=priv_opts.index(me["status_privacy"] or "all"), key="prof_priv")
            bud_map = {u["id"]: u["name"] for u in friends(me["id"])}
            cur_list = [int(x) for x in (me["status_list"] or "").split(",") if x.strip().isdigit() and int(x) in bud_map]
            picked_list = st.multiselect("Selected / excluded friends", list(bud_map), default=cur_list, format_func=bud_map.get, key="prof_slist")
            if st.button("Save profile", type="primary", width="stretch"):
                q("UPDATE users SET about=?,tz=?,status_privacy=?,status_list=? WHERE id=?",
                  about_val, tz_val, priv_val, ",".join(map(str, picked_list)), me["id"])
                st.rerun()
        with tab_app:
            st.toggle("Message sound", value=True, key="sound")
            rr = st.toggle("Read receipts", value=bool(me["read_receipts"]), key="rr_toggle")
            if rr != bool(me["read_receipts"]):
                q("UPDATE users SET read_receipts=? WHERE id=?", int(rr), me["id"])
            phone_ui = st.toggle("Phone layout", value=is_mobile(), key="phone_ui")
            if phone_ui != is_mobile():
                q("UPDATE users SET view_mode=? WHERE id=?", "mobile" if phone_ui else "desktop", me["id"])
                st.session_state.chat_open = False
                st.session_state.pop("friend", None)
                st.rerun()
            st.text_input("Optional Gemini key (session only)", type="password", key="user_gemini_key")
            st.caption(f"AI prompts used this session: {st.session_state.get('ai_prompts_used', 0)}/{AI_SESSION_CAP}")
            st.button("🧭 Take app tour", on_click=start_tour, width="stretch")
            if is_ceo(me) and st.button("🚨 Emergency Broadcast", type="primary", width="stretch"):
                st.session_state["show_broadcast_form"] = True
            st.download_button("Download full history", history(), "pingit_full_backup.json", "application/json", width="stretch")
            if st.button("Log out", width="stretch"):
                st.session_state.clear()
                st.rerun()

if st.session_state.get("show_broadcast_form") and is_ceo(me):
    broadcast_dialog()

st.markdown(f'<div class="topbar"><div><div class="ptitle">{page}</div><div class="subhint">PingIT Workspace · {html.escape(me["name"])}</div></div>'
            f'<div class="subhint">Token: <code>{html.escape(me["token"])}</code></div></div>', unsafe_allow_html=True)

ringing()
notifier()
render_tour()

find = st.text_input("Search", placeholder="Find anyone by username or token", label_visibility="collapsed", key="global_search").strip()
if find:
    found = q("SELECT id,name FROM users WHERE id!=? AND (token=? OR instr(lower(name),lower(?))>0) LIMIT 10", me["id"], find.upper(), find)
    with st.container(border=True):
        for u in found:
            c1, c2 = st.columns([3, 1.3], vertical_alignment="center")
            c1.markdown(f"**{html.escape(u['name'])}**")
            with c2:
                besty_button(u)
        if not found:
            st.caption("No one found.")

if not (find and page == "FriendIT"):
    {"ChatIT": chats, "CallIT": callit, "WatchIT": watchit, "SyncIT": syncit, "FriendIT": friendit}[page](bool(find))
else:
    st.caption("Clear the search to view FriendIT.")
