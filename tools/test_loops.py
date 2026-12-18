"""Windows 무한 반복 회귀 점검 (화면·Windows 없이 어디서나 실행): python3 tools/test_loops.py"""
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

os.environ["FIGMON_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pet_win
import server


def test_warning_run_settles():
    """커서가 옆 모니터에 있어도 벽에서 멈춰 기다림 (벽 ↔ 반대쪽을 끝없이 달리지 않음)"""
    p = pet_win.Pet.__new__(pet_win.Pet)
    p.W, p.x, p.mode, p.calm, p.facing = 300, 800.0, "penalty", False, 1
    p.target, p.speed, p.vx, p.rest_until, p.look_until, p.next_look, p.next_dust = None, 55.0, 0.0, 0, 0, 0, 0
    p.walking = p.running = False
    p.dust = lambda n: None
    xs, now = [], 1000.0
    for _ in range(60 * 40):
        now += 1 / 60
        p.think(now, 3000, 0, 1920, 1 / 60)
        xs.append(p.x)
    late = xs[60 * 15:]
    assert max(late) - min(late) < 5, f"계속 왕복함: {min(late):.0f}~{max(late):.0f}"


def test_broken_sprite_backs_off():
    """깨진 GIF는 캐시에서 지우고, 바로 다시 부르지 않음"""
    p = pet_win.Pet.__new__(pet_win.Pet)
    p.frames, p.cur, p.loading, p.fx, p.bad = {}, None, None, None, {}
    p.draw_ball = lambda: None
    f = Path(tempfile.mkdtemp()) / "25.gif"
    f.write_bytes(b"GIF89a\x01\x00\x01\x00\x80")
    p.build_frames(("25", 2), f)
    assert not f.exists() and p.bad[("25", 2)] > time.time() + 30
    p.build_frames(("26", 2), None)
    assert ("26", 2) in p.bad


def test_update_not_repeated():
    """같은 버전을 자동으로 다시 설치하지 않음. 직접 누르면 다시 시도"""
    calls = []
    server.STATE["update_try"] = {"tag": "v99.0.0", "t": time.time()}
    with mock.patch.object(server, "IS_WIN", True), mock.patch.object(sys, "frozen", True, create=True), \
            mock.patch.object(server, "latest_tag", lambda: "v99.0.0"), mock.patch.object(server, "notify", lambda *a: None), \
            mock.patch.object(server, "folder_writable", lambda f: True), \
            mock.patch.object(server.urllib.request, "urlopen", lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(OSError("x"))):
        server.win_update()
        assert not calls, "자동 업데이트가 같은 버전을 또 받음"
        server.win_update(True)
        assert calls


def test_failed_apply_waits():
    """교체에 실패해 옛 버전을 켤 때는 하루 뒤에 다시 확인하게 함 (이미 배포된 옛 버전에도 통함)"""
    runs = []
    with mock.patch("shutil.copy2", side_effect=OSError), mock.patch.object(server.time, "sleep", lambda s: None), \
            mock.patch.object(server, "notify", lambda *a: None), mock.patch.object(server.webbrowser, "open", lambda u: None), \
            mock.patch.object(server.subprocess, "Popen", lambda cmd, **k: runs.append(k)):
        server.apply_update("Figmon.exe")
    assert float(runs[0]["env"]["FIGMON_UPDATE_DELAY"]) >= 86400


def test_emotions_complete():
    """모든 상황의 감정에 그림·몸짓이 있고, 몸짓은 제자리에서 시작해 제자리로 끝남"""
    for m in pet_win.EMO_MODE:
        for _ in range(50):
            assert pet_win.pick_emotion(m, 23, "joy") in pet_win.EMO
    assert pet_win.pick_emotion("idle", 12) is None
    html = (Path(pet_win.__file__).parent / "pet.html").read_text(encoding="utf-8")
    for e in pet_win.EMO:
        assert f"  {e}: [" in html and f"@keyframes e-{e}{{" in html, e
        pts = [pet_win.sig_offset(e, k / 100, 1) for k in range(101)]
        assert max(abs(v) for pt in pts for v in pt) > 2, e   # 실제로 움직임
        assert max(abs(v) for v in pts[0] + pts[-1]) < 3, (e, pts[0], pts[-1])


if __name__ == "__main__":
    bad = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:
                bad += 1
                print("FAIL", name, repr(e))
    sys.exit(bad)
