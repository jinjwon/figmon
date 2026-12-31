"""
Figmon Windows 데스크톱 펫 (tkinter, 표준 라이브러리만 사용).

server.py가 Windows에서 메인 스레드로 실행한다(macOS는 Figmon.swift가 같은 역할).
서버의 /api/state를 읽어서 작업 표시줄 위를 걸어 다니고, 작업 중엔 커서 옆에서 지켜보고,
딴짓하면 커서로 달려와 말린다. 투명색(KEY)으로 칠한 부분은 클릭이 뒤 창으로 통과한다.
"""
import json
import math
import os
import random
import struct
import sys
import threading
import time
import tkinter as tk
import urllib.request
from pathlib import Path

IS_WIN = sys.platform == "win32"
if IS_WIN:
    import ctypes
    from ctypes import wintypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

KEY = "#ff00fe"  # 이 색은 투명 + 클릭 통과
RAW = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon"
CACHE = Path(os.environ.get("FIGMON_HOME", Path.home() / ".figmon")) / "sprites"
FONT = ("Malgun Gothic", 10, "bold")

LINES = {
    "work": ["잘 되고 있어! ✨", "집중력 최고야", "옆에서 지켜보고 있을게 👀", "같이 크는 중!", "이 속도면 곧 진화해!", "물 한 잔 마셔가며 해!"],
    "neutral": ["뭐 하는 중이야?", "작업 시작하면 같이 크자!", "심심해~"],
    "ai": ["AI랑 같이 머리 맞대는 중!", "좋은 질문이야 ✨", "같이 하니까 금방이다!"],
    "break": ["잠깐 쉬는 것도 좋아 🍿", "휴식 잔고 쓰는 중~", "잔고 다 쓰면 돌아가자!"],
    "penalty": ["경험치가 줄고 있어!! 😭", "작업으로 돌아가줘…", "레벨 떨어진단 말이야!"],
    "idle": ["Zzz…", "쿨쿨… 돌아오면 깨워줘"],
    "paused": ["일시정지 중 ⏸ 편하게 다녀와!", "기다리고 있을게~"],
}
# 포켓몬 특기 몸짓 (pet.html과 같은 표): 멈춰 있을 때 가끔 한 번. (몸짓, 초, 이모지, 말)
SIG_TYPE = {
    "normal": ("hop", 1.2, "♪", ""), "fire": ("flare", 1.4, "🔥", ""), "water": ("float", 1.8, "💧", ""),
    "grass": ("sprout", 1.6, "🌿", ""), "electric": ("zap", 1.1, "⚡", ""), "ice": ("shiver", 1.3, "❄", ""),
    "fighting": ("punch", 1.1, "💥", ""), "poison": ("ooze", 1.4, "☠", ""), "ground": ("dig", 1.6, "", ""),
    "flying": ("flutter", 1.8, "💨", ""), "psychic": ("levitate", 2.0, "✨", ""), "bug": ("scuttle", 1.0, "🌱", ""),
    "rock": ("stomp", 1.2, "", ""), "ghost": ("fade", 2.0, "👻", ""), "dragon": ("roar", 1.5, "🔥", ""),
    "dark": ("sneak", 1.8, "🌙", ""), "steel": ("shine", 1.2, "✨", ""), "fairy": ("twirl", 1.2, "🌸", ""),
}
SIG_MON = {
    25: ("zap", 1.2, "⚡", "피카피카!"), 26: ("zap", 1.2, "⚡", "라이라이!"), 172: ("zap", 1.0, "⚡", "피츄!"),
    129: ("flop", 1.4, "💦", "(튀어오르기… 아무 일도 없었다)"), 143: ("yawn", 2.2, "💤", "하아암~ 졸려…"),
    39: ("sing", 2.2, "🎵", "푸~린~ 푸~린~ 🎵"), 40: ("sing", 2.2, "🎵", "♪~"), 174: ("sing", 2.0, "🎵", "♪"),
    54: ("puzzle", 2.0, "❓", "고라파… 머리 아파…"), 133: ("wag", 1.4, "💕", "브이~!"),
    92: ("fade", 2.0, "👻", "히히히…"), 93: ("fade", 2.0, "👻", "히히히…"), 94: ("fade", 2.0, "👻", "깜짝 놀랐지? 히히"),
    6: ("roar", 1.5, "🔥", "크아앙!"), 150: ("levitate", 2.2, "🌀", "……"), 151: ("twirl", 1.2, "💖", "뮤~"),
    7: ("float", 1.8, "💧", "꼬북꼬북!"), 1: ("sprout", 1.6, "🌱", "이상해~"), 4: ("flare", 1.4, "🔥", "파이리!"),
}

# 감정 표현 (pet.html과 같은 표): 몸짓(초) + 머리 옆 감정 풍선 + 가끔 한마디. (초, 그림, 색, 말)
EMO = {
    "joy": (1.4, "♪", "#f08a00", ["신난다!", "오늘 기분 최고야!"]),
    "dance": (2.4, "♬", "#8a5cf0", ["둠칫 둠칫~", "같이 춤출래?"]),
    "love": (1.8, "♥", "#ff5c8d", ["네가 좋아!", "같이 있으니까 좋다~"]),
    "proud": (1.8, "★", "#e0a800", ["에헴! 우리 좀 멋지지?", "이만큼이나 컸어!"]),
    "curious": (2.0, "?", "#3b82f6", ["오, 그건 뭐야?", "뭐 만드는 거야?"]),
    "bored": (2.4, "…", "#7a8194", ["심심해애…", "놀아줘~"]),
    "doze": (2.8, "z", "#6b7bd6", ["꾸벅… 앗, 안 졸았어!"]),
    "yum": (1.8, "♨", "#d9772b", ["냠냠… 간식 최고!", "한 입 줄까?"]),
    "startle": (1.0, "!", "#f59e0b", ["앗! 돌아왔다!", "깜짝이야, 왔구나!"]),
    "relief": (1.8, "~", "#22a06b", ["휴… 돌아와서 다행이야", "다시 힘내자!"]),
    "worry": (1.6, "💧", "#3b9eea", ["괜찮은 거지…?"]),
    "cry": (2.0, "T_T", "#3b82f6", ["흑… 경험치가…"]),
    "angry": (1.4, "💢", "#e5484d", ["나 진짜 화났어!"]),
    "sulk": (2.4, "흥", "#b0506a", ["흥, 삐졌어."]),
}
EMO_MODE = {"work": ["joy", "love", "proud", "curious", "dance"], "neutral": ["curious", "bored", "dance", "love", "joy"],
            "break": ["yum", "dance", "joy", "love"], "ai": ["curious", "bored", "proud"],
            "warning": ["worry", "startle"], "penalty": ["cry", "angry", "sulk"]}


def pick_emotion(mode, hour, last=None):
    """지금 상황에 어울리는 감정 하나 (방금 한 건 빼고, 밤엔 졸기도 함)"""
    pool = EMO_MODE.get(mode, []) + (["doze", "doze"] if mode in ("work", "neutral") and (hour >= 22 or hour < 6) else [])
    pool = [e for e in pool if e != last]
    return random.choice(pool) if pool else None


def mode_emotion(old, new):
    """상태가 바뀐 순간의 감정"""
    if new in ("warning", "penalty"):
        return "worry" if new == "warning" else "cry"
    if old in ("warning", "penalty") and new == "work":
        return "relief"
    if old == "idle" and new in ("work", "neutral"):
        return "startle"
    return {"break": "yum", "work": "joy"}.get(new)


def sig_offset(kind, k, facing):
    """특기 몸짓의 위치 흔들림 (k: 0→1 진행도). tkinter는 이미지를 늘이거나 빛나게 못 하니 움직임으로만 표현"""
    s, pi = math.sin, math.pi
    if kind == "hop":
        return 0, -abs(s(k * 2 * pi)) * 18
    if kind in ("flare", "roar", "stomp"):
        return s(k * 60) * 2 * (k > .4), -max(0, s(k * pi * 1.4)) * 12
    if kind in ("float", "sprout"):
        return s(k * 2 * pi) * 3, -abs(s(k * 4 * pi)) * 5
    if kind in ("zap", "shiver"):
        return s(k * 90) * 3, 0
    if kind == "punch":
        return max(0, s(k * 4 * pi)) * 14 * facing, 0
    if kind in ("flutter", "levitate"):
        return s(k * 18) * 2, -s(k * pi) * 24
    if kind == "scuttle":
        return s(k * 40) * 5, -abs(s(k * 40)) * 4
    if kind in ("dig", "sneak", "ooze"):
        return s(k * 6 * pi) * 4, s(k * pi) * 7
    if kind == "fade":
        return s(k * 2 * pi) * 7, -s(k * pi) * 9
    if kind == "flop":
        return s(k * 6 * pi) * 4, -abs(s(k * 3 * pi)) * 30 * (1 - k)
    if kind == "stretch":   # 기지개: 쭉 올라갔다 좌우로 흔들고 내려옴
        return s(k * 4 * pi) * 3 * (k > .45), -s(k * pi) * 10
    if kind == "joy":       # 통통통, 점점 높이
        return 0, -abs(s(k * 3 * pi)) * (12 + 14 * k)
    if kind == "dance":     # 좌우로 스텝
        return s(k * 4 * pi) * 13, -abs(s(k * 8 * pi)) * 8
    if kind == "love":      # 살랑살랑 떠오름
        return s(k * 4 * pi) * 6, -s(k * pi) * 9
    if kind == "proud":     # 가슴 펴고 잠깐 멈춤
        return 0, -min(1, s(k * pi) * 2.2) * 9
    if kind == "curious":   # 앞으로 기웃, 한 번 더 기웃
        return abs(s(k * 2 * pi)) * 14 * facing, 0
    if kind == "bored":     # 축 처져서 느릿느릿
        return s(k * 2 * pi) * 7, s(k * pi) * 6
    if kind == "doze":      # 꾸벅, 꾸벅… 화들짝
        return (0, (k / .75 * 2 % 1) * 8) if k < .75 else (0, -s((k - .75) * 4 * pi) * 14)
    if kind == "yum":       # 오물오물
        return 0, -abs(s(k * 8 * pi)) * 4
    if kind == "startle":   # 펄쩍 뛰고 부르르
        return (0, -s(k / .4 * pi) * 26) if k < .4 else (s(k * 70) * 3 * (1 - k), 0)
    if kind == "relief":    # 숨을 크게 들이쉬고 내쉼
        return 0, -s(k * 2 * pi) * 6
    if kind == "worry":     # 안절부절
        return s(k * 6 * pi) * 8, 0
    if kind == "cry":       # 훌쩍훌쩍
        return s(k * 50) * 1.5, s(k * pi) * 5 - abs(s(k * 5 * pi)) * 4
    if kind == "angry":     # 쿵쿵 발 구르기
        return s(k * 60) * 2, -abs(s(k * 4 * pi)) * 12
    if kind == "sulk":      # 돌아앉아 웅크림
        return -min(1, s(k * pi) * 2) * 6 * facing, min(1, s(k * pi) * 2) * 4
    if kind == "twirl":
        return 0, -s(k * pi) * 14
    return s(k * 4 * pi) * 4, 0   # yawn, sing, wag, puzzle, shine


TYPE_COLOR = {"grass": "#78C850", "fire": "#F08030", "water": "#6890F0", "normal": "#A8A878", "bug": "#A8B820",
              "poison": "#A040A0", "electric": "#E8B820", "ground": "#D8B058", "fairy": "#EE99AC", "fighting": "#C03028",
              "psychic": "#F85888", "rock": "#B8A038", "ghost": "#705898", "ice": "#98D8D8", "dragon": "#7038F8",
              "dark": "#705848", "steel": "#B8B8D0", "flying": "#A890F0"}

PARTICLE = {"work": ("✦", "#f5c518"), "break": ("♪", "#ff8a3d"), "penalty": ("!", "#e5484d"),
            "warning": ("!", "#ff9f1a"), "idle": ("z", "#8a90a8"), "ai": ("?", "#7d8cff")}


# ---------- 시스템 ----------
def work_area(root):
    """펫이 있는 모니터에서 작업 표시줄을 뺀 영역 (left, top, right, bottom)"""
    if IS_WIN:
        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        u = ctypes.windll.user32
        hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
        mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        # SPI_GETWORKAREA는 주 모니터만 줘서 다른 모니터로 옮긴 펫이 되돌아왔음
        if u.GetMonitorInfoW(u.MonitorFromWindow(wintypes.HWND(hwnd), 2), ctypes.byref(mi)):  # MONITOR_DEFAULTTONEAREST
            r = mi.rcWork
            return r.left, r.top, r.right, r.bottom
        r = wintypes.RECT()
        u.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA
        return r.left, r.top, r.right, r.bottom
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 80


def animations_on():
    """Windows 설정 › 접근성 › 시각 효과 › 애니메이션 효과"""
    if not IS_WIN:
        return True
    v = wintypes.BOOL(True)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(v), 0)  # SPI_GETCLIENTAREAANIMATION
    return bool(v.value)


def startup_file():
    return Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/Figmon.vbs"


def launch_cmd():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --startup'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pyw if pyw.exists() else sys.executable}" "{Path(sys.argv[0]).resolve()}" --startup'


def gif_disposals(path):
    """GIF 각 프레임의 disposal 값 (1=그대로 둠, 2=배경으로 지움). 스프라이트가 변경분만 담고 있어서 직접 합성해야 한다."""
    d = path.read_bytes()
    i, flags, out, disp = 13, d[10], [], 0
    if flags & 0x80:
        i += 3 * (2 ** ((flags & 7) + 1))
    while i < len(d):
        b = d[i]
        if b == 0x21:
            label = d[i + 1]
            i += 2
            if label == 0xF9:
                disp = (d[i + 1] >> 2) & 7
            while d[i]:
                i += d[i] + 1
            i += 1
        elif b == 0x2C:
            l, t, w, h = struct.unpack("<HHHH", d[i + 1:i + 9])
            pf = d[i + 9]
            i += 10
            if pf & 0x80:
                i += 3 * (2 ** ((pf & 7) + 1))
            i += 1
            while d[i]:
                i += d[i] + 1
            i += 1
            out.append((disp, l, t, w, h))
            disp = 0
        else:
            break
    return out


def trim_cache(keep, limit=40):
    """펫 이미지 캐시는 최근 40장만 (포켓몬을 많이 바꿔도 쌓이지 않게)"""
    try:
        files = sorted(CACHE.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[limit:]:
            if f != keep:
                f.unlink()
    except OSError:
        pass


def fetch_sprite(pid):
    """애니메이션 GIF(없으면 정지 PNG)를 받아 캐시 경로를 돌려준다."""
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, url in ((f"{pid}.gif", f"{RAW}/other/showdown/{pid}.gif"), (f"{pid}.png", f"{RAW}/{pid}.png"),
                      (f"{pid}-art.png", f"{RAW}/other/official-artwork/{pid}.png")):   # 움직이는 이미지가 없으면 일러스트
        p = CACHE / name.replace("/", "-")   # 이로치는 shiny/ 폴더
        if p.exists() and p.stat().st_size > 0:
            p.touch()   # 최근에 쓴 것부터 남기려고
            return p
        try:
            tmp = p.with_suffix(".part")   # 받다가 꺼져도 반쪽짜리 이미지가 캐시에 남지 않게
            tmp.write_bytes(urllib.request.urlopen(url, timeout=15).read())
            tmp.replace(p)
            trim_cache(keep=p)
            return p
        except Exception:
            continue
    return None


# ---------- 펫 ----------
class Pet:
    def __init__(self, port, open_dashboard, check_update=None, start_hidden=False, version="", updated=False):
        self.base = f"http://127.0.0.1:{port}"
        self.open_dashboard = open_dashboard
        self.check_update, self.version = check_update, version
        self.hidden, self.last_summon = False, 0
        self.root = root = tk.Tk()
        root.title("Figmon")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        try:
            root.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass  # Windows 외에서는 투명 처리 없이(테스트용)
        root.configure(bg=KEY)
        if IS_WIN:  # 눌러도 포커스를 뺏지 않는 창 + 작업 표시줄/Alt+Tab에 안 보이게 (작업 감지가 끊기지 않도록)
            root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
            ex = ctypes.windll.user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex | 0x08000000 | 0x80)  # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
        self.dpi = max(1.0, root.winfo_fpixels("1i") / 96)
        self.W, self.H = int(300 * self.dpi), int(320 * self.dpi)
        self.size = 1.0
        self.live_size, self.live_until, self.size_win = None, 0.0, None
        self.cv = tk.Canvas(root, width=self.W, height=self.H, bg=KEY, highlightthickness=0, bd=0)
        self.cv.pack()
        self.area = work_area(root)
        self.area_at = time.time()
        self.calm = not animations_on()
        self.x = self.area[2] - self.W - 60
        self.y = self.area[3] - self.H

        self.new_state = self.state = None
        self.online = True
        self.mode = "neutral"
        self.prev = None
        self.frames, self.cur, self.cur_key, self.frame_i = {}, None, None, 0
        self.pending = None
        self.loading, self.bad = None, {}   # bad: 못 불러온 이미지 → 다시 시도할 시각
        self.sig, self.sig_start, self.sig_len = None, 0.0, 0.0
        self.emo_last, self.emo_until, self.next_emo = None, None, time.time() + 12
        self.facing, self.walking, self.running = -1, False, False
        self.target, self.speed, self.rest_until = None, 55.0, 0.0
        self.vx, self.look_until, self.next_look = 0.0, 0.0, 0.0
        self.last_click, self.clicks, self.last_hover, self.next_dust = 0.0, [], 0.0, 0.0
        self.squash_until = 0.0
        self.rub = {"x": None, "sign": 0, "travel": 0.0, "turns": 0, "last": 0.0, "pet": 0.0}   # 쓰다듬기 감지
        self.vx_air, self.thrown, self.bounced, self.spin_until, self.samples = 0.0, False, False, 0.0, []
        self.drag, self.falling, self.vy = None, False, 0.0
        self.evolving_until = 0.0
        self.fx, self.ring_fx = None, []
        self.bubble_until = None
        self.floats = []
        self.t0 = self.last = time.time()
        self.next_particle = 0.0
        self.next_chatter = time.time() + 20
        # 타이핑 리듬 (키 내용은 모르고, "입력은 있었는데 마우스는 그대로"인 순간만 셈)
        self.ty = {"hist": [], "start": 0.0, "last_key": 0.0, "combo": 0, "next_ring": 0.0}
        self.k_last, self.k_pt, self.next_ksample = None, None, 0.0
        self.tap_until, self.tap_len, self.tap_tilt, self.tap_amp = 0.0, 0.22, 1, 0.0
        self.rush_until = 0.0

        self.img_item = self.cv.create_image(self.W // 2, self.H - 6, anchor="s")
        self.cv.bind("<ButtonPress-1>", self.on_down)
        self.cv.bind("<B1-Motion>", self.on_move)
        self.cv.bind("<ButtonRelease-1>", self.on_up)
        self.cv.bind("<Button-3>", self.on_menu)
        self.cv.bind("<Enter>", self.on_hover)
        self.cv.bind("<Motion>", self.on_rub)
        self.place()

        threading.Thread(target=self.poll_loop, daemon=True).start()
        if start_hidden:   # 로그인 자동 실행: 작업을 시작하면 걸어 나옴
            self.hide()
        if IS_WIN:
            root.after(6000, self.ask_startup_once)
        root.after(16, self.tick)
        root.after(90, self.animate)
        root.after(300, self.apply_state)

    # ----- 서버 -----
    def poll_loop(self):
        while True:
            try:
                with urllib.request.urlopen(self.base + "/api/state?lite=1", timeout=3) as r:   # 가벼운 응답
                    self.new_state = json.loads(r.read())
                    self.online = True
            except Exception:
                self.online = False
            time.sleep(0.5)   # 대시보드에서 크기·설정을 바꾸면 바로 따라오게

    def post(self, path, body):
        def run():
            req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            try:
                urllib.request.urlopen(req, timeout=3).read()
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    # ----- 상태 반영 (메인 스레드) -----
    def apply_state(self):
        try:
            self.sync_state()
        finally:   # 한 번 오류가 나도 상태 반영이 멈추지 않게
            self.root.after(300, self.apply_state)

    def sync_state(self):
        s = self.new_state
        if not self.online:
            if self.online is not None and self.bubble_until != 0:
                self.say("Figmon 서버가 꺼져 있어… 💤", 0)
        elif s:
            self.state = s
            p, m = s["pet"], s["live"]["mode"]
            if s.get("news") and not getattr(self, "news_shown", False):   # 업데이트 직후 한 번: 새 기능 한 줄
                self.news_shown = True
                n = s["news"]
                self.root.after(3000, lambda: (self.hop(0.5), self.say(f"✨ v{n['v']} 업데이트! {n['text']}", 7)))
            ps = self.live_size if time.time() < self.live_until else float(s["config"].get("pet_size", 1) or 1)
            if ps != self.size:
                self.resize(ps)
            low = (s.get("ai_usage") or {}).get("low")   # 한도 경고는 창마다 한 번만 (숫자가 바뀔 때마다 말하지 않게)
            low_key = low and "".join(c for c in low if not c.isdigit())
            if low and low_key != getattr(self, "low_key", None):
                self.say("⚠️ " + low, 7)
            self.low_key = low_key
            if s["live"].get("summon", 0) > self.last_summon:   # 작업 앱을 켜서 불려 나옴
                self.last_summon = s["live"]["summon"]
                self.summon(s["live"].get("summon_label", ""))
            if m != self.mode:
                alert = m in ("warning", "penalty")
                self.say(self.mode_line(m), 0 if alert else 4.5, alert)
                if alert:
                    self.target, self.rest_until = None, 0
                self.emote(mode_emotion(self.mode, m), talk=False)
                self.mode = m
            elif m == "warning":
                self.say(self.mode_line(m), 0, True)

            if p and self.prev and self.prev["line"] == p["line"] and time.time() > self.evolving_until:
                if p["stage"] > self.prev["stage"]:
                    self.start_evo(False, f"✨ {p['species'][1]}(으)로 진화했다!")
                elif p["species"][0] != self.prev["species"]:   # 메가진화·아르세우스 타입처럼 모습만 바뀜
                    mega = (p.get("mega_info") or {}).get("active") and not self.prev.get("mega")
                    if mega:
                        self.start_evo(True, f"💎 {p['species'][1]}(으)로 메가진화!")
                    else:
                        self.say(f"✨ {p['species'][1]}!", 5)
                        self.burst()
                elif p["level"] > self.prev["level"]:
                    self.say(f"레벨 업! Lv.{p['level']} 🎉", 3)
                    self.float_text(f"Lv.{p['level']}!", "#e0a800")
                    self.emote("proud", talk=False)
                elif p["level"] < self.prev["level"]:
                    self.say(f"Lv.{p['level']}로 떨어졌어… 😢", 4, True)
                    self.emote("cry", talk=False)
                if self.prev["xp"] - p["xp"] > 0.05:
                    self.float_text(f"-{self.prev['xp'] - p['xp']:.1f} XP", "#e5484d")
            self.prev = {"line": p["line"], "stage": p["stage"], "level": p["level"], "xp": p["xp"], "species": p["species"][0],
                         "mega": (p.get("mega_info") or {}).get("active")} if p else None

            key = (("shiny/" if p.get("shiny") else "") + str(p["species"][0]), self.zoom_for(p, s)) if p else None   # Lv.100 이로치
            if key != self.cur_key and key != self.loading and time.time() > self.bad.get(key, 0):
                if time.time() > self.evolving_until:
                    self.load_sprite(key)
                elif self.fx and key not in self.frames:   # 진화 연출 중: 새 모습을 미리 불러 둠 (바꿔 보여 주는 데 씀)
                    self.loading = key
                    threading.Thread(target=lambda: setattr(self, "pending", (key, fetch_sprite(key[0]))), daemon=True).start()
                elif self.fx:
                    self.fx["new"] = key
            if not p and self.bubble_until is None:
                self.say("대시보드에서 파트너를 골라줘! (나를 클릭)", 0)
            now = time.time()
            if p and now > self.next_chatter and m not in ("warning", "penalty"):
                self.next_chatter = now + random.uniform(20, 35)
                self.say(self.status_line() if random.random() < .3 else self.mode_line(m), 4.5)
            if p and now > getattr(self, "next_sig", now + 20) and not self.calm and not self.walking \
                    and m in ("work", "neutral", "break", "ai") and now > self.evolving_until and not self.drag:
                self.signature(p)
            elif not hasattr(self, "next_sig"):
                self.next_sig = now + random.uniform(15, 30)
            if p and now > self.next_emo and not self.walking and not self.drag and not self.falling and not self.focus() \
                    and now > self.sig_start + self.sig_len:
                self.emote(pick_emotion(m, time.localtime().tm_hour, self.emo_last))
        if self.pending:
            key, path = self.pending
            self.pending = None
            self.build_frames(key, path)

    def zoom_for(self, p, s):
        # 레벨에 따라 조금씩 커짐 (진화 단계 수와 상관없이 같은 규칙)
        scale = (1.25 + 0.85 * min(p["level"], 40) / 40) * self.size * self.dpi   # 슬라이더 값이 바로 반영되게
        return max(1, round(scale * 1.4))

    def mode_line(self, m):
        if self.state and (self.state.get("pet") or {}).get("branch_pending") and random.random() < .5:
            return "진화할 수 있을 것 같아! 대시보드에서 골라줘 ✨"
        h = time.localtime().tm_hour
        part = "morning" if 6 <= h < 11 else "noon" if 11 <= h < 17 else "evening" if 17 <= h < 21 else "night"
        if m in ("work", "neutral") and random.random() < .25:
            return {"morning": "좋은 아침! ☀️ 오늘도 같이 크자", "noon": "점심은 먹었어? 🍚",
                    "evening": "저녁 시간이야, 조금만 더!", "night": "새벽이야… 무리하지 마 🌙"}[part]
        if m == "warning":
            return f"{math.ceil(self.state['live'].get('grace_left') or 0)}초 안에 돌아가! ⚠️"
        return random.choice(LINES.get(m, LINES["neutral"]))

    def status_line(self):
        u = (self.state.get("ai_usage") or {}).get("lines") or []   # AI 사용량 (Claude Code · Codex)
        if u and random.random() < .5:
            return "🧠 " + random.choice(u)
        p = self.state["pet"]
        mins = p.get("min_to_evo")
        left = "최종 진화 완료!" if mins is None else f"진화까지 {int(mins // 60)}시간 {int(mins % 60)}분"
        return f"{p['name']} Lv.{p['level']} · {left}"

    # ----- 스프라이트 -----
    def load_sprite(self, key):
        if key is None:
            self.cur, self.cur_key = None, None
            self.cv.itemconfigure(self.img_item, image="")
            self.draw_ball()
            return
        if key in self.frames:
            self.set_cur(key)
            return
        self.loading = key
        threading.Thread(target=lambda: setattr(self, "pending", (key, fetch_sprite(key[0]))), daemon=True).start()

    def build_frames(self, key, path):
        self.loading = None
        if path is None:
            return self.sprite_failed(key)
        pid, z = key
        frames = []
        try:
            if path.suffix == ".gif":
                info = gif_disposals(path)
                first = tk.PhotoImage(file=str(path), format="gif -index 0")
                w, h = first.width(), first.height()
                canvas, blank = tk.PhotoImage(width=w, height=h), tk.PhotoImage(width=w, height=h)
                for i, (disp, l, t, fw, fh) in enumerate(info[:150]):
                    f = first if i == 0 else tk.PhotoImage(file=str(path), format=f"gif -index {i}")
                    canvas.tk.call(str(canvas), "copy", str(f), "-compositingrule", "overlay")
                    snap = tk.PhotoImage(width=w, height=h)
                    snap.tk.call(str(snap), "copy", str(canvas), "-compositingrule", "set")
                    frames.append(snap)
                    if disp == 2:  # 이 프레임 영역을 투명하게 되돌림
                        canvas.tk.call(str(canvas), "copy", str(blank), "-from", l, t, l + fw, t + fh,
                                       "-to", l, t, "-compositingrule", "set")
            else:
                img = tk.PhotoImage(file=str(path))
                if path.name.endswith("-art.png") and img.width() > 120:   # 큰 일러스트는 도트 크기로 줄임
                    img = img.subsample(max(1, img.width() // 64))
                frames = [img]
        except Exception as e:   # 깨진 파일 (TclError·IndexError·struct.error)
            print("sprite error:", path.name, repr(e), flush=True)
        if not frames:
            path.unlink(missing_ok=True)   # 깨진 캐시를 계속 쓰지 않게 지우고 다시 받음
            return self.sprite_failed(key)
        fw, fh = frames[0].width(), frames[0].height()
        z = max(1, min(z, int((self.H - 110) / max(fh, 1)), int((self.W - 40) / max(fw, 1))))   # 말풍선·점프 자리 남기기
        left = [f.zoom(z) if z > 1 else f for f in frames]
        right = []
        for f in left:
            m = tk.PhotoImage()
            m.tk.call(str(m), "copy", str(f), "-subsample", -1, 1)  # 좌우 반전
            right.append(m)
        self.frames[key] = {"L": left, "R": right}
        if self.fx and time.time() < self.evolving_until:
            self.fx["new"] = key   # 연출이 끝나면 바꿈
            return
        self.set_cur(key)
        self.cv.delete("ball")

    def sprite_failed(self, key):
        """0.3초마다 끝없이 다시 부르지 않게 1분 쉬었다 재시도. 그동안 보여 줄 게 없으면 물음표 공"""
        self.bad[key] = time.time() + 60
        if not self.cur:
            self.draw_ball()

    def set_cur(self, key):
        # 캔버스를 새 이미지로 바로 바꿔야 함: 크기를 바꾸면 예전 이미지가 지워지는데,
        # 캔버스가 지워진 이미지를 가리킨 채로 남으면 tick에서 TclError가 나서 펫이 멈춤
        self.cur, self.cur_key, self.frame_i = self.frames[key], key, 0
        self.cv.itemconfigure(self.img_item, image=self.cur["R" if self.facing > 0 else "L"][0])

    def draw_ball(self):
        self.cv.delete("ball")
        cx, by = self.W // 2, self.H - 8
        r = 26 * self.dpi
        self.cv.create_oval(cx - r, by - 2 * r, cx + r, by, fill="#fdf8ec", outline="#c9c2b0", width=2, tags="ball")
        self.cv.create_text(cx, by - r, text="?", font=("Malgun Gothic", int(16 * self.dpi), "bold"), fill="#a9a39a", tags="ball")

    def animate(self):
        if self.cur and not self.fx and not self.hidden:
            seq = self.cur["R" if self.facing > 0 else "L"]
            self.frame_i = (self.frame_i + 1) % len(seq)
            self.cv.itemconfigure(self.img_item, image=seq[self.frame_i])
        self.root.after(70, self.animate)

    def sprite_top(self):
        if self.cur:
            return self.H - 6 - self.cur["L"][0].height()
        return self.H - 8 - 52 * self.dpi

    # ----- 말풍선 / 효과 -----
    def focus(self):   # 집중 모드: 화면을 가로지르지 않고 곁에서 가끔 자리만 조금 옮김
        return (getattr(self, "state", None) or {}).get("focus_until", 0) > time.time()

    def still(self):   # 집중 모드 · 움직임 최소화 설정: 제자리 근처에만 머묾
        return self.focus() or bool(((getattr(self, "state", None) or {}).get("config") or {}).get("pet_still"))

    def lift(self, now):   # 비행·부유 포켓몬은 땅에서 떠서 둥실거림
        p = (getattr(self, "state", None) or {}).get("pet") or {}
        return (26 + (0 if self.calm else 5 * math.sin(now * 2.4))) * self.dpi if p.get("air") else 0

    def hush(self):   # 말풍선 끔 · 집중 모드
        st = self.state or {}
        return bool(st) and (st.get("config", {}).get("pet_talk") is False or self.focus())

    def say(self, text, secs=4.0, alert=False):
        if not alert and self.hush():
            return
        self.cv.delete("bubble")
        bg, fg = ("#ff5d6c", "#ffffff") if alert else ("#ffffff", "#222222")
        y = max(40, self.sprite_top() - 14)
        t = self.cv.create_text(self.W // 2, y, text=text, font=FONT, fill=fg, width=self.W - 40,
                                justify="center", anchor="s", tags="bubble")
        x1, y1, x2, y2 = self.cv.bbox(t)
        x1, y1, x2, y2 = x1 - 10, y1 - 6, x2 + 10, y2 + 6
        r = 10
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
               x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        box = self.cv.create_polygon(pts, smooth=True, fill=bg, outline="#d0d0d0" if not alert else bg, tags="bubble")
        cx = self.W // 2
        tail = self.cv.create_polygon(cx - 7, y2 - 1, cx + 7, y2 - 1, cx, y2 + 8, fill=bg, outline=bg, tags="bubble")
        self.cv.tag_raise(t)
        self.cv.tag_lower(box, t)
        self.cv.tag_lower(tail, t)
        self.bubble_until = time.time() + secs if secs else 0

    def float_text(self, text, color, dx=0.0, speed=40.0):
        item = self.cv.create_text(self.W // 2 + dx, self.sprite_top() + 10, text=text, fill=color,
                                   font=("Malgun Gothic", int(12 * self.dpi), "bold"))
        self.floats.append([item, time.time(), 1.3, dx / 1.3 * 0.4, speed])

    def hearts(self, n):
        for i in range(n):
            self.root.after(i * 90, lambda: self.float_text("♥", "#ff7aa2", random.uniform(-35, 35), 50))

    def dust(self, n=1):
        foot_y = self.H - 10
        back = -1 if self.facing > 0 else 1   # 진행 반대쪽 발 뒤로
        for _ in range(n):
            x = self.W / 2 + back * 22 * self.dpi + random.uniform(-5, 5)
            r = 3 * self.dpi
            item = self.cv.create_oval(x - r, foot_y - r, x + r, foot_y + r, fill="#c9c1b3", outline="")
            self.floats.append([item, time.time(), 0.6, back * 18, 10])

    # ----- 진화 연출 -----
    # 일반: 빛이 모여들어 하얀 실루엣 → 예전 ↔ 새 모습이 점점 빠르게 바뀜 → 펑 (링 + 반짝이)
    # 메가: 아래에서 무지개 빛줄기 → 무지개 고리가 감싸며 하얗게 빛남 → 펑 (무지개 링 + 반짝이)
    RAINBOW = ("#ff5d8f", "#ffb84d", "#ffe94d", "#5dff9c", "#4dd2ff", "#8a6bff")

    def silhouette(self, key, side):
        """스프라이트 첫 장면의 하얀 실루엣 (불투명한 픽셀만 흰색으로)"""
        f = self.frames.get(key)
        if not f:
            return None
        cache = f.setdefault("W", {})
        if side not in cache:
            src = f[side][0]
            w, h = src.width(), src.height()
            out = tk.PhotoImage(width=w, height=h)
            for y in range(h):
                x = 0
                while x < w:
                    if src.transparency_get(x, y):
                        x += 1
                        continue
                    x0 = x
                    while x < w and not src.transparency_get(x, y):
                        x += 1
                    out.put("#ffffff", to=(x0, y, x, y + 1))
            cache[side] = out
        return cache[side]

    def start_evo(self, mega, text):
        now = time.time()
        if self.calm:   # 동작 줄이기: 연출 없이 바로
            self.say(text, 6)
            return
        gaps = [0.44, 0.38, 0.32, 0.27, 0.23, 0.19, 0.16, 0.13, 0.11, 0.09, 0.075, 0.06, 0.05]
        swaps, t = [], 1.7
        for g in gaps:
            swaps.append(t)
            t += g
        self.fx = {"mega": mega, "t0": now, "old": self.cur_key, "new": None, "text": text, "swaps": swaps,
                   "end": 3.3 if mega else t, "next_dot": 0.0, "beams": False, "rings": []}
        self.evolving_until = now + self.fx["end"]
        self.say("메가링이 반응하고 있어…!" if mega else "…어라? 몸이 빛나고 있어!", 0)

    def pet_center(self):
        h = self.cur["L"][0].height() if self.cur else 52 * self.dpi
        return self.W / 2, self.H - 6 - h / 2, h

    def run_fx(self, now):
        fx = self.fx
        el = now - fx["t0"]
        cx, cy, h = self.pet_center()
        side = "R" if self.facing > 0 else "L"
        if el >= fx["end"]:
            return self.reveal_fx()
        if not fx["mega"]:
            if el < 1.5 and el >= fx["next_dot"]:   # 빛이 모여듦
                fx["next_dot"] = el + 0.08
                a, r = random.uniform(0, math.tau), h * 0.7 + 40 * self.dpi
                x, y, d = cx + math.cos(a) * r, cy + math.sin(a) * r, 3 * self.dpi
                item = self.cv.create_oval(x - d, y - d, x + d, y + d, fill="#ffffff", outline="#bfe3ff", tags="fx")
                self.floats.append([item, now, 0.9, -math.cos(a) * r / 0.9, math.sin(a) * r / 0.9])
            n = sum(1 for t in fx["swaps"] if el >= t)
            show_new = n % 2 == 1 and fx["new"] in self.frames
            img = self.silhouette(fx["new"] if show_new else fx["old"], side)
        else:
            if el >= 0.3 and not fx["beams"]:   # 아래에서 무지개 빛줄기
                fx["beams"] = True
                for i, c in enumerate(self.RAINBOW):
                    x0 = cx + (i - 2.5) * 16 * self.dpi
                    fx["rings"].append(self.cv.create_line(x0, self.H, x0, self.H, fill=c, width=3 * self.dpi, tags="fx"))
            if el < 1.4:
                k = min(1.0, (el - 0.3) / 0.5) if el > 0.3 else 0
                for i, item in enumerate(fx["rings"]):
                    x0 = cx + (i - 2.5) * 16 * self.dpi
                    self.cv.coords(item, x0, self.H, x0 + (cx - x0) * k, self.H - (self.H - cy) * k)
                img = None
            else:
                if len(fx["rings"]) == len(self.RAINBOW):   # 빛줄기 → 무지개 고리
                    for item in fx["rings"]:
                        self.cv.delete(item)
                    r = h * 0.75 + 18 * self.dpi
                    fx["rings"] = [self.cv.create_arc(cx - r, cy - r, cx + r, cy + r, start=i * 60, extent=60, style="arc",
                                                      outline=c, width=4 * self.dpi, tags="fx")
                                   for i, c in enumerate(self.RAINBOW)] + [None]
                spin = (el - 1.4) * 360
                for i, item in enumerate(fx["rings"][:-1]):
                    self.cv.itemconfigure(item, start=(i * 60 + spin) % 360)
                img = self.silhouette(fx["old"], side)
        if img is not None:
            self.cv.itemconfigure(self.img_item, image=img)

    def reveal_fx(self):
        fx, self.fx = self.fx, None
        self.evolving_until = 0.0
        self.cv.delete("fx")
        if fx["new"] in self.frames:
            self.set_cur(fx["new"])
        else:
            self.cur_key = None   # 다음 상태 반영 때 새 모습을 불러옴
        cx, cy, h = self.pet_center()
        now = time.time()
        colors = self.RAINBOW if fx["mega"] else ("#ffffff", "#fff6b0", "#bfe3ff")
        for i in range(18):   # 반짝이가 사방으로
            a, d = i / 18 * math.tau, 3 * self.dpi
            item = self.cv.create_oval(cx - d, cy - d, cx + d, cy + d, fill=colors[i % len(colors)], outline="")
            sp = random.uniform(70, 110) * self.dpi
            self.floats.append([item, now, 1.0, math.cos(a) * sp, -math.sin(a) * sp])
        self.ring_fx = [(self.cv.create_oval(cx, cy, cx, cy, outline=c, width=3 * self.dpi), now, i * 0.05)
                        for i, c in enumerate(self.RAINBOW if fx["mega"] else ("#ffffff",))]
        self.hop(0.55)
        self.say(fx["text"], 6)
        self.burst()

    def burst(self):
        for i in range(6):
            self.root.after(i * 120, lambda: self.float_text("✦", "#f5c518", random.uniform(-40, 40)))

    def signature(self, p):
        kind, secs, fx, line = SIG_MON.get(p["species"][0]) or SIG_TYPE.get(p.get("type"), SIG_TYPE["normal"])
        now = time.time()
        self.next_sig = now + random.uniform(35, 80)   # 35~80초에 한 번쯤
        self.sig, self.sig_start, self.sig_len = kind, now, secs
        for i in range(3 if fx else 0):
            self.root.after(120 + i * 220, lambda: self.float_text(fx, "#f5a524", random.uniform(-35, 35)))
        if kind in ("dig", "stomp"):
            self.root.after(int(secs * 450), lambda: self.dust(5))
        if line and self.bubble_until is None:
            self.say(line, 2.4)

    def emote(self, name, talk=True):
        """감정 표현: 몸짓 + 머리 옆 감정 풍선 (동작 줄이기에선 풍선만)"""
        now = time.time()
        if not name or self.hidden or self.focus() or now < self.evolving_until:
            return
        secs, icon, color, lines = EMO[name]
        self.next_emo = now + random.uniform(14, 28)
        self.emo_last = name
        self.sig, self.sig_start, self.sig_len = name, now, secs
        self.cv.delete("emo")
        half = self.cur["L"][0].width() / 2 if self.cur else 26 * self.dpi
        r = 13 * self.dpi
        x = min(self.W / 2 + half + r * .6, self.W - r - 2)
        y = self.sprite_top() + r * 1.4
        for d, dx, dy in ((2.5, -1.15, 1.25), (4, -.75, .8)):   # 머리에서 이어지는 작은 방울
            d *= self.dpi
            self.cv.create_oval(x + dx * r - d, y + dy * r - d, x + dx * r + d, y + dy * r + d,
                                fill="#ffffff", outline="#d0d0d0", tags="emo")
        self.cv.create_oval(x - r, y - r, x + r, y + r, fill="#ffffff", outline="#d0d0d0", tags="emo")
        self.cv.create_text(x, y, text=icon, fill=color, tags="emo",
                            font=("Malgun Gothic", int((7 if len(icon) > 1 else 12) * self.dpi), "bold"))
        self.emo_until = now + secs + 0.6
        if talk and self.bubble_until is None and random.random() < .4:
            self.say(random.choice(lines), 2.6)

    def hop(self, secs=0.5):
        self.hop_until = time.time() + secs
        self.hop_len = secs

    def on_hover(self, e):
        now = time.time()
        if self.drag or self.walking or now - self.last_hover < 6:
            return
        self.last_hover = now
        self.hop(0.3)
        self.float_text("!", "#f5b400", 18, 25)
        if self.target is not None:
            self.target, self.vx, self.rest_until = None, 0.0, now + 3

    def on_rub(self, e):
        """커서를 펫 위에서 좌우로 비비면 쓰다듬기 (반응만, 경험치와 무관)"""
        if self.drag or self.falling:
            return
        r, now = self.rub, time.time()
        if r["x"] is not None:
            dxm = e.x_root - r["x"]
            if abs(dxm) > 1.5:
                sign = 1 if dxm > 0 else -1
                if sign != r["sign"] and r["travel"] > 6:
                    r["turns"] += 1
                    r["travel"] = 0.0
                r["sign"], r["last"] = sign, now
                r["travel"] += abs(dxm)
        r["x"] = e.x_root
        if now - r["last"] > 0.6:
            r["turns"] = 0
        if r["turns"] >= 3 and now - r["pet"] > 1.2:
            r["pet"], r["turns"] = now, 0
            self.target, self.vx, self.rest_until = None, 0.0, now + 4
            self.hop(0.3)
            self.hearts(2)
            if self.bubble_until is None or now - getattr(self, "pet_said", 0) > 2.6:
                self.pet_said = now
                self.say(random.choice(["쓰담쓰담~ 좋아 💕", "기분 좋아~ 😊", "헤헤 더 해줘!", "스르르… 행복해"]), 2.6)

    def react_line(self):
        if not self.state or not self.state.get("pet"):
            return "대시보드에서 파트너를 골라줘! (두 번 누르기)"
        lines = {
            "work": ["응? 나 불렀어? 😊", "쓰담쓰담 좋아!", "같이 힘내자!", self.status_line()],
            "neutral": ["헤헤, 반가워!", "놀아줄 거야?", self.status_line()],
            "break": ["같이 쉬자~", "간식 있어? 🍪"],
            "warning": ["지금 그럴 때가 아니야!", "빨리 돌아가자!"],
            "penalty": ["흥! 작업부터 해!", "쓰다듬어도 안 풀려 💢"],
            "idle": ["으음… 깼어…", "돌아왔구나!"],
            "paused": ["쉬는 중이지? 기다릴게", "다녀와~"],
            "ai": ["나도 같이 볼래!", "막히면 같이 물어보자~"],
        }
        return random.choice(lines.get(self.mode, lines["neutral"]))

    # ----- 마우스 -----
    def on_down(self, e):
        self.drag = {"ox": e.x_root - self.x, "oy": e.y_root - self.y, "dist": 0.0, "last": (e.x_root, e.y_root), "grab": False}
        self.falling = False
        self.samples = [(time.time(), e.x_root, e.y_root)]

    def on_move(self, e):
        if not self.drag:
            return
        lx, ly = self.drag["last"]
        self.drag["dist"] += math.hypot(e.x_root - lx, e.y_root - ly)
        self.drag["last"] = (e.x_root, e.y_root)
        self.x, self.y = e.x_root - self.drag["ox"], e.y_root - self.drag["oy"]
        now = time.time()
        self.samples = [p for p in self.samples if now - p[0] <= 0.12] + [(now, e.x_root, e.y_root)]
        if self.drag["dist"] > 6 and not self.drag["grab"]:
            self.drag["grab"] = True
            self.say(random.choice(["으아아 내려줘~", "높다…!", "어디 가는 거야?"]), 2)

    def on_up(self, e):
        d, self.drag = self.drag, None
        if d and d["dist"] <= 6:
            now = time.time()
            if now - self.last_click < 0.4:      # 두 번 누르기 → 대시보드
                self.last_click = 0
                self.say("대시보드 열게!", 1.5)
                self.open_dashboard(False)
                return
            self.last_click = now
            self.clicks = [t for t in self.clicks if now - t < 1.5] + [now]
            self.target, self.vx, self.rest_until = None, 0.0, now + 4   # 멈춰서 나를 봄
            self.facing = 1 if e.x_root > self.x + self.W / 2 else -1
            if len(self.clicks) >= 3:            # 연달아 누르면 간지러워함
                self.hop(0.7)
                self.hearts(5)
                self.say(random.choice(["간지러워~ ㅋㅋㅋ", "그만그만~ 😆", "히히 간지럽다니까!"]), 2.2)
            else:
                self.hop(0.55)
                if self.mode == "penalty":
                    self.float_text("💢", "#e5484d")
                else:
                    self.hearts(3)
                self.say(self.react_line(), 3)
        else:
            self.area, self.area_at = work_area(self.root), time.time()   # 다른 모니터에 놓았으면 그 모니터 기준으로
            self.falling, self.vy, self.vx_air, self.thrown, self.bounced = True, 0.0, 0.0, False, False
            self.target, self.vx, self.rest_until = None, 0.0, time.time() + 2
            (t0, x0, y0), (t1, x1, y1) = self.samples[0], self.samples[-1]
            if t1 - t0 > 0.01:
                vx, vy = (x1 - x0) / (t1 - t0), (y1 - y0) / (t1 - t0)
                if math.hypot(vx, vy) > 900 * self.dpi:   # 세게 던짐 → 날아감
                    self.thrown = True
                    self.vx_air = max(-2600.0, min(2600.0, vx))
                    self.vy = max(-2600.0, min(2600.0, vy))
                    self.spin_until = time.time() + 5
                    if not self.hush():   # 경고가 아니므로 말풍선 끔·집중 모드를 따름 (착지 대사가 막히면 안 지워짐)
                        self.say(random.choice(["으아아아~!", "날 수 있다…?!", "살려줘어~"]), 0, True)

    def on_menu(self, e):
        m = tk.Menu(self.root, tearoff=0, font=("Malgun Gothic", 10))
        m.add_command(label="대시보드 열기", command=lambda: self.open_dashboard(False))
        m.add_command(label="펫을 내 쪽으로 부르기", command=self.call)
        pm = tk.Menu(m, tearoff=0, font=("Malgun Gothic", 10))
        for label, mins in (("30분", 30), ("1시간", 60), ("2시간", 120), ("오늘 하루", 720)):
            pm.add_command(label=label, command=lambda v=mins: self.post("/api/pause", {"minutes": v}))
        pm.add_separator()
        pm.add_command(label="다시 시작", command=lambda: self.post("/api/pause", {"minutes": 0}))
        m.add_cascade(label="추적 일시정지 (회의·외출)", menu=pm)
        m.add_command(label=f"펫 크기 조절… (지금 {round(self.size * 100)}%)", command=self.open_size_window)
        m.add_command(label="펫 숨기기 (작업 앱을 켜면 다시 나와요)", command=self.hide)
        if IS_WIN:
            self.auto_var = tk.BooleanVar(value=startup_file().exists())
            m.add_checkbutton(label="Windows 시작 시 자동 실행", variable=self.auto_var, command=self.toggle_startup)
        if self.check_update:
            m.add_command(label="업데이트 확인", command=self.check_update)
        if self.version:
            m.add_command(label=f"Figmon v{self.version}", state="disabled")
        m.add_separator()
        m.add_command(label="Figmon 종료", command=self.root.destroy)
        m.tk_popup(e.x_root, e.y_root)

    def toggle_startup(self):
        f = startup_file()
        if f.exists():
            f.unlink()
        else:
            cmd = launch_cmd().replace('"', '""')
            f.write_text(f'CreateObject("WScript.Shell").Run "{cmd}", 0, False\r\n', encoding="utf-16")

    def ask_startup_once(self):
        """처음 한 번: 작업 앱을 켜면 펫이 바로 나오도록 Windows 시작 시 자동 실행할지 묻기"""
        flag = CACHE.parent / "asked_startup"
        if flag.exists() or startup_file().exists():
            return
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("1")
        r = ctypes.windll.user32.MessageBoxW(
            None, "작업 앱(Figma·VS Code 등)을 켜면 포켓몬이 바로 걸어 나오게 할까요?\n\n"
                  "Windows를 켤 때 Figmon을 조용히 실행해 두고, 작업을 시작하면 펫이 나타나요.\n"
                  "(나중에 펫 우클릭 › Windows 시작 시 자동 실행에서 바꿀 수 있어요)",
            "Figmon", 0x4 | 0x40 | 0x40000)  # 예/아니요 | 정보 아이콘 | 맨 위
        if r == 6:
            self.toggle_startup()
            self.say("좋아! 작업 앱을 켜면 바로 나올게 🎨", 4)

    def resize(self, size):
        """펫 크기에 맞춰 창도 키움 (크게 해도 잘리지 않게). 가운데·바닥 위치는 그대로"""
        self.size = size
        f = max(1.0, size * 1.15)
        nw, nh = int(300 * self.dpi * f), int(320 * self.dpi * f)
        if (nw, nh) == (self.W, self.H):
            return
        self.x -= (nw - self.W) / 2
        self.y -= nh - self.H
        self.W, self.H = nw, nh
        self.cv.config(width=nw, height=nh)
        self.frames.clear()          # 새 크기에 맞춰 다시 만듦
        self.cur_key = None

    def open_size_window(self):
        """작은 슬라이더 창: 끄는 동안 펫이 바로 커지고 작아짐"""
        if self.size_win and self.size_win.winfo_exists():
            self.size_win.lift()
            return
        w = self.size_win = tk.Toplevel(self.root)
        w.title("펫 크기")
        w.attributes("-topmost", True)
        w.resizable(False, False)
        w.geometry(f"+{max(0, int(self.x))}+{max(0, int(self.y) - 120)}")
        label = tk.Label(w, text=f"🐾 펫 크기  {round(self.size * 100)}%", font=("Malgun Gothic", 11, "bold"))
        label.pack(padx=16, pady=(12, 0))
        save_job = [None]

        def changed(v):
            v = round(float(v) * 20) / 20   # 5% 단위
            label.config(text=f"🐾 펫 크기  {round(v * 100)}%")
            self.live_size, self.live_until = v, time.time() + 2.5
            self.resize(v)
            if save_job[0]:
                self.root.after_cancel(save_job[0])
            save_job[0] = self.root.after(400, lambda: self.post("/api/config", {"pet_size": v}))

        scale = tk.Scale(w, from_=0.6, to=1.6, resolution=0.05, orient="horizontal", length=260, showvalue=False,
                         command=changed)
        scale.set(self.size)
        scale.pack(padx=16, pady=6)
        scale.focus_set()   # ← → 키로도 조절
        tk.Button(w, text="닫기", command=w.destroy, font=("Malgun Gothic", 10)).pack(pady=(0, 12))

    def hide(self):
        self.hidden = True
        self.root.withdraw()

    def summon(self, label=""):
        """화면 가장자리(커서와 가까운 쪽)에서 걸어 나와 인사"""
        mx = self.root.winfo_pointerx()
        l, _, r, _ = self.area
        if self.hidden:
            self.hidden = False
            self.x = (r - self.W * 0.7) if mx > (l + r) / 2 else (l - self.W * 0.3)
            self.root.deiconify()
            self.root.attributes("-topmost", True)
        self.target, self.speed, self.rest_until = mx - self.W / 2 + random.choice((-120, 120)), 170.0, 0
        self.look_until = time.time() + 0.4
        name = self.state["pet"]["name"] if self.state and self.state.get("pet") else "나"
        app = label.split(".")[0].capitalize() if "." in label else label
        self.say(f"{app} 켰구나! {name}도 같이 할게 🎨" if app else "불렀어? 왔어!", 4.5)

    def call(self):
        self.target = self.root.winfo_pointerx() - self.W / 2
        self.speed = 260
        self.say("불렀어? 갈게!", 2)

    # ----- 이동 (60fps) -----
    def place(self):
        g = f"{self.W}x{self.H}+{int(self.x)}+{int(self.y)}"
        if g != getattr(self, "_geo", None):   # 가만히 있을 땐 창을 다시 놓지 않음 (CPU 아끼기)
            self._geo = g
            self.root.geometry(g)

    def tick(self):
        now = time.time()
        dt = min(now - self.last, 0.1)
        self.last = now
        if self.hidden:   # 숨어 있을 땐 계산·그리기를 쉬고 가끔만 깨어남
            self.root.after(250, self.tick)
            return
        if now - self.area_at > 3:
            self.area, self.area_at, self.calm = work_area(self.root), now, not animations_on()
        l, _, r, b = self.area
        ground = b - self.H - self.lift(now)
        mx = self.root.winfo_pointerx()
        if self.drag:
            pass
        elif self.falling:
            self.vy += 2600 * dt
            self.y += self.vy * dt
            self.x += self.vx_air * dt
            self.vx_air *= 0.6 ** dt   # 공기 저항
            lo, hi = l - self.W * 0.3, r - self.W * 0.7   # 화면 가장자리에 튕김
            if self.x < lo:
                self.x, self.vx_air = lo, abs(self.vx_air) * 0.5
            if self.x > hi:
                self.x, self.vx_air = hi, -abs(self.vx_air) * 0.5
            top = self.area[1] - self.sprite_top()   # 창이 아니라 펫 몸 윗부분 기준 (크게 해도 던지는 범위가 그대로)
            if self.y < top:
                self.y, self.vy = top, abs(self.vy) * 0.3
            if self.y >= ground:
                impact = self.vy
                self.y = ground
                if self.thrown and not self.bounced and impact > 900:   # 한 번 통 튕기고
                    self.bounced, self.vy, self.vx_air = True, -impact * 0.35, self.vx_air * 0.6
                else:
                    self.vy, self.falling, self.vx, self.vx_air = 0.0, False, 0.0, 0.0
                    self.squash_until = time.time() + 0.35
                    self.dust(5 if self.thrown else 4)
                    if self.thrown:   # 깜짝 놀람
                        self.spin_until = 0
                        self.hop(0.7)
                        self.float_text("!?", "#f5b400", 18, 30)
                        self.root.after(300, lambda: self.float_text("💫", "#f5b400", -20, 30))
                        self.say(random.choice(["깜짝이야!! 😵", "어지러워~ 💫", "던지지 마아~ 😣", "휴… 살았다"]), 3.2)
                        self.rest_until = time.time() + 4
                    else:
                        self.say("착지!", 1.2)
                    self.thrown = False
        else:
            self.y = ground
            self.think(now, mx, l, r, dt)
            self.x = min(max(self.x, l - self.W * 0.3), r - self.W * 0.7)
        try:
            if IS_WIN and now >= self.next_ksample:
                self.next_ksample = now + 0.1
                self.typing(now)
            self.place()
            self.render(now)
        finally:   # 한 번 오류가 나도 움직임·드래그가 멈추지 않게
            self.root.after(16, self.tick)

    def key_sample(self):
        """0.1초 동안 키보드 입력이 있었는지 (입력 시각이 바뀌었는데 커서·마우스 버튼은 그대로면 키보드로 봄)"""
        u = ctypes.windll.user32
        li = LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(LASTINPUTINFO)
        pt = wintypes.POINT()
        if not u.GetLastInputInfo(ctypes.byref(li)) or not u.GetCursorPos(ctypes.byref(pt)):
            return 0
        cur, pos = li.dwTime, (pt.x, pt.y)
        hit = self.k_last is not None and cur != self.k_last and pos == self.k_pt \
            and not any(u.GetAsyncKeyState(vk) & 0x8000 for vk in (1, 2, 4))
        self.k_last, self.k_pt = cur, pos
        return 1 if hit else 0

    def typing(self, now):
        """말 대신 몸짓: 칠 때마다 통통 · 몰아치면 불꽃 · 30초 넘게 몰입하면 발밑에 기운 · 300타마다 점프 · 멈추면 기지개"""
        ty, p = self.ty, (self.state or {}).get("pet")
        d = self.key_sample()
        enter = d and ctypes.windll.user32.GetAsyncKeyState(0x0D) & 0x8001   # 엔터 (눌려 있거나 방금 눌림)
        ty["hist"] = [t for t in ty["hist"] if now - t < 2]
        if d:
            ty["hist"].append(now)
            if not ty["start"] or now - ty["last_key"] > 3:
                ty["start"], ty["combo"] = now, 0
            ty["last_key"] = now
            ty["combo"] += 1
        rate = len(ty["hist"]) / 2   # 초당 (최대 10)
        secs = ty["last_key"] - ty["start"] if ty["start"] else 0
        active = p and self.mode in ("work", "neutral", "ai") and not self.calm and now > self.evolving_until \
            and not self.drag and not self.falling
        if ty["start"] and now - ty["last_key"] > 2.5:
            if active and secs > 15:
                self.sig, self.sig_start, self.sig_len = "stretch", now, 1.5
            elif active:   # 잠깐 치다 멈춤: "응? 멈췄네" 하고 고개
                self.hop(0.25)
            ty["start"], self.rush_until = 0, 0.0
            return
        if not active or not d:
            return
        if self.target is not None and self.mode not in ("warning", "penalty"):   # 걷던 중이면 그 자리에 서서 같이 두드림
            self.target, self.vx, self.walking, self.running = None, 0.0, False, False
        self.rest_until = max(self.rest_until, now + 5)   # 치는 동안엔 곁에 머묾
        col = TYPE_COLOR.get(p.get("type"), "#f5c518")
        if now >= self.tap_until - 0.05:
            self.tap_tilt, self.tap_amp = -self.tap_tilt, min(1.0, 0.4 + rate / 8)
            self.tap_until, self.tap_len = now + 0.17, 0.17
            cx, _, h = self.pet_center()   # 누른 쪽 발밑에서 키캡이 톡
            x, y, w = cx + self.tap_tilt * h * 0.28, self.H - 10, 5 * self.dpi
            item = self.cv.create_rectangle(x - w, y - w * .8, x + w, y + w * .8, fill="#ffffff", outline=col, width=2)
            self.floats.append([item, now, 0.55, self.tap_tilt * 30, 45])
        if enter:   # 엔터: 그 포켓몬의 특기 몸짓을 짧게
            kind = (SIG_MON.get(p["species"][0]) or SIG_TYPE.get(p.get("type"), SIG_TYPE["normal"]))[0]
            self.sig, self.sig_start, self.sig_len = kind, now, 0.7
        if rate >= 7 and secs > 2:   # 아주 빠르면 발을 동동
            self.rush_until = now + 0.4
        if rate >= 5 and secs > 2 and random.random() < 0.25:   # 몰아치기: 타입 색 불꽃
            self.float_text("✦", col, random.choice((-1, 1)) * random.uniform(25, 50), 60)
        if secs > 30 and now > ty["next_ring"]:
            ty["next_ring"] = now + 4
            cx, cy, _ = self.pet_center()
            self.ring_fx.append((self.cv.create_oval(cx, cy, cx, cy, outline=col, width=2 * self.dpi), now, 0))
        if ty["combo"] % 300 == 0:
            self.hop(0.5)
            self.burst()

    def think(self, now, mx, left, right, dt):
        """작업 중엔 가끔 커서 근처로 와서 지켜보고, 딴짓하면 달려온다. 가속·감속해서 자연스럽게 걷는다."""
        cursor = mx - self.W / 2
        m = self.mode
        if m in ("idle", "paused"):
            if self.speed < 200:
                self.target = None
        elif m in ("warning", "penalty"):
            if not self.calm and abs(cursor - self.x) > 120 and self.target is None:
                # 커서가 다른 모니터에 있으면 갈 수 있는 끝까지만. 이미 끝이면 거기서 기다림 (벽 ↔ 반대쪽 무한 왕복 방지)
                goal = min(max(cursor + (-80 if self.x < cursor else 80), left - self.W * 0.3), right - self.W * 0.7)
                if abs(goal - self.x) > 4:
                    self.target, self.speed = goal, 220.0
        elif not self.calm and self.target is None and now >= self.rest_until:
            watch = random.random() < (0.6 if m == "work" else 0.25)
            t = self.x + random.uniform(-90, 90) if self.still() \
                else cursor + random.uniform(-160, 160) if watch else random.uniform(left, right - self.W)
            if abs(t - self.x) < 40:
                t = self.x + (60 if t > self.x else -60)
            self.target, self.speed = t, (32.0 if m == "break" or self.still() else 55.0)
            self.look_until = now + 0.6             # 출발 전에 갈 쪽을 먼저 봄
            self.facing = 1 if t > self.x else -1
        if self.target is not None and now >= self.look_until:
            # 크기 변경·커서 추적으로 목적지가 화면 밖에 남으면 도착하지 못하고 멈춰 버림.
            # tick의 위치 제한과 같은 범위 안에서 목적지를 정한다.
            lo, hi = left - self.W * 0.3, right - self.W * 0.7
            self.target = min(max(self.target, lo), hi)
            # 그래도 2초 넘게 제자리걸음이면(벽에 막힘) 반대쪽 아무 데나로 방향을 바꾼다
            if self.target != getattr(self, "stuck_goal", None) or abs(self.x - self.stuck_x) > 4:
                self.stuck_goal, self.stuck_x, self.stuck_since = self.target, self.x, now
            elif now - self.stuck_since > 2:
                mid = (lo + hi) / 2
                self.target = random.uniform(lo, mid) if self.x > mid else random.uniform(mid, hi)
                self.vx, self.speed = 0.0, 55.0
                self.look_until = now + 0.4
                self.facing = 1 if self.target > self.x else -1
                self.walking = self.running = False
                return
            d = self.target - self.x
            want = math.copysign(min(self.speed, abs(d) * 2.2), d)   # 도착할수록 천천히
            accel = 520 if self.speed > 150 else 160
            self.vx += max(-accel * dt, min(accel * dt, want - self.vx))
            self.x += self.vx * dt
            if abs(d) < 2 and abs(self.vx) < 12:
                self.target, self.vx = None, 0.0
                lo, hi = (40, 80) if self.still() else (14, 30) if m == "break" else (10, 24) if m == "work" else (6, 16)
                self.rest_until = now + random.uniform(lo, hi)
                self.speed, self.walking, self.running = 55.0, False, False
            else:
                self.facing = 1 if self.vx > 0 else -1
                self.walking, self.running = abs(self.vx) > 6, abs(self.vx) > 140
                if self.walking and now > self.next_dust and not self.calm:
                    self.next_dust = now + (0.26 if self.running else 0.42)
                    self.dust(2 if self.running else 1)
                return
        elif self.target is not None:
            self.walking = self.running = False
            return
        self.walking = self.running = False
        if abs(mx - (self.x + self.W / 2)) < 500:   # 멈춰 있을 땐 가까운 커서를 바라봄
            self.facing = 1 if mx > self.x + self.W / 2 else -1
        elif now >= self.next_look:                 # 멀리 있으면 가끔 두리번
            self.next_look = now + random.uniform(4, 9)
            self.facing = -self.facing

    def render(self, now):
        t = now - self.t0
        dx = dy = 0.0
        if not self.calm:   # 기본은 가만히, 걸을 때만 살짝 통통
            if getattr(self, "hop_until", 0) > now:
                k = (self.hop_until - now) / self.hop_len
                dy = -math.sin(k * math.pi) * (22 if self.hop_len > 0.4 else 8) * self.dpi
                if self.hop_len >= 0.7:
                    dx = math.sin(k * math.pi * 6) * 5   # 간지러워서 꿈틀
            elif self.drag and self.drag["grab"]:
                dx = math.sin(t * 7) * 4
            elif self.squash_until > now:
                dy = 2
            elif self.tap_until > now and not self.walking:   # 같이 키보드를 두드림: 누른 쪽으로 꾹
                k = math.sin((1 - (self.tap_until - now) / self.tap_len) * math.pi)
                dy = k * 3 * self.tap_amp * self.dpi
                dx = k * 4 * self.tap_amp * self.tap_tilt * self.dpi
            elif self.walking:
                dy = -abs(math.sin(t * (24 if self.running else 13.6))) * 3 * self.dpi
            elif self.rush_until > now:
                dx = math.sin(t * 45) * 2 * self.dpi
            elif self.sig and now < self.sig_start + self.sig_len:
                dx, dy = sig_offset(self.sig, (now - self.sig_start) / self.sig_len, self.facing)
                dx, dy = dx * self.dpi, dy * self.dpi
                if self.sig == "dance":   # 스텝 방향으로 몸을 돌림
                    self.facing = 1 if dx > 0 else -1
                elif self.sig == "sulk":   # 커서를 등지고 돌아앉음
                    self.facing = -1 if self.root.winfo_pointerx() > self.x + self.W / 2 else 1
            elif self.mode == "penalty":
                dx = math.sin(t * 22) * 2
            elif self.mode == "warning":
                dx = math.sin(t * 12) * 1.5
        if self.falling and self.thrown and now < self.spin_until and not self.calm:
            self.facing = 1 if int(t * 10) % 2 else -1
        xy = (self.W / 2 + dx, self.H - 6 + dy)
        if xy != getattr(self, "_xy", None):   # 같은 자리면 캔버스를 다시 그리지 않음
            self._xy = xy
            self.cv.coords(self.img_item, *xy)
        if self.fx:
            self.run_fx(now)
        for item, born, delay in list(getattr(self, "ring_fx", [])):   # 펑 하고 퍼지는 링
            k = (now - born - delay) / 0.8
            if k >= 1:
                self.cv.delete(item)
                self.ring_fx.remove((item, born, delay))
            elif k > 0:
                cx, cy, _ = self.pet_center()
                r = (10 + 150 * k) * self.dpi
                self.cv.coords(item, cx - r, cy - r, cx + r, cy + r)
        if self.bubble_until and now > self.bubble_until:
            self.cv.delete("bubble")
            self.bubble_until = None
        if self.emo_until and (now > self.emo_until or self.walking or self.drag or self.falling):
            self.cv.delete("emo")
            self.emo_until = None
        for f in self.floats[:]:
            item, born, life, vx, vy = f
            if now - born > life:
                self.cv.delete(item)
                self.floats.remove(f)
            else:
                self.cv.move(item, vx * 0.016, -vy * 0.016)
        if not self.calm and now > self.next_particle and self.mode in PARTICLE and self.cur:
            self.next_particle = now + random.uniform(1.4, 2.6)   # 파티클도 덜 자주
            ch, col = PARTICLE[self.mode]
            item = self.cv.create_text(self.W / 2 + random.uniform(-40, 40), self.sprite_top() + 20, text=ch, fill=col,
                                       font=("Malgun Gothic", int(12 * self.dpi), "bold"))
            self.floats.append([item, now, 1.6, 0, 40])


def run(port, open_dashboard, **kw):
    Pet(port, open_dashboard, **kw).root.mainloop()


if __name__ == "__main__":  # 단독 테스트: 서버가 떠 있어야 함
    run(int(os.environ.get("FIGMON_PORT", 7777)), lambda title=False: print("open dashboard"))
