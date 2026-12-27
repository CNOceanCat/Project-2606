"""两套操控方式（船 / 普通）回归测试：手感差异、设置切换、存档。
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def main():
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    dt = 1 / 60.0

    # ---------- 普通（街机）----------
    g.player.control_mode = "arcade"
    g.read_move_input = lambda: mod.Vector2(1, 0)
    g.update(dt)
    p = g.player
    # 街机模式的最速还要乘 CR/燃料等外部倍率；p.speed 只是基础巡航速度。
    assert abs(p.velocity.length() - p.speed * p.external_speed_mult) < 1e-6, p.velocity
    assert abs(p.facing.x - 1) < 1e-6 and abs(p.facing.y) < 1e-6
    x0 = p.pos.x
    g.update(dt)
    assert p.pos.x > x0, "街机模式应立即移动"
    # 松开 → 立即停
    g.read_move_input = lambda: mod.Vector2(0, 0)
    g.update(dt)
    assert p.velocity.length() == 0, "街机模式松手应立即停"
    # 换向 → 立即换向
    g.read_move_input = lambda: mod.Vector2(0, -1)
    g.update(dt)
    assert abs(p.facing.y + 1) < 1e-6 and \
        abs(p.velocity.y + p.speed * p.external_speed_mult) < 1e-6
    print("[arcade] ok  即时速度 / 即时转向 / 松手即停")

    # ---------- 勘探母舰（惯性）----------
    g.player.control_mode = "ship"
    g.player.velocity.update(0, 0)
    g.read_move_input = lambda: mod.Vector2(1, 0)
    for _ in range(6):                      # 0.1s
        g.update(dt)
    v_after = p.velocity.length()
    assert 0 < v_after < p.speed, f"母舰模式应先加速而不是瞬时满速 ({v_after})"
    for _ in range(180):                    # 3s 加速
        g.update(dt)
    assert p.velocity.length() > v_after * 1.5
    # 松开 → 惯性滑行
    g.read_move_input = lambda: mod.Vector2(0, 0)
    v_before = p.velocity.length()
    g.update(dt)
    v_now = p.velocity.length()
    assert v_now > v_before * 0.5, "母舰模式松手后应继续滑行"
    # 转向有延迟
    g.player.velocity.update(0, 0)
    g.read_move_input = lambda: mod.Vector2(0, 1)
    g.update(dt)
    assert p.facing.y < 0.5, "母舰模式不应瞬时转向"
    print("[ship] ok  惯性滑行 / 加速曲线 / 转向延迟  v={:.0f}".format(v_now))

    # ---------- 目标识别（TID） ----------
    tid_range = mod.BALANCE["target_id_range"]
    g.player.control_mode = "arcade"
    g.target_id = True
    near = g.spawn_unit("phalanx", g.player.pos + mod.Vector2(200, 0))
    far = g.spawn_unit("phalanx", g.player.pos + mod.Vector2(tid_range + 200, 0))
    assert g.contact_identified(near), "近距目标应被识别"
    assert not g.contact_identified(far), "超出识别范围应为 UNKNOWN"
    g.target_id = False
    assert not g.contact_identified(near), "关闭识别后不应显示型号"
    g.target_id = True
    g.draw(mod.screen)                   # UNKNOWN 绘制路径
    print("[tid] ok  range={:.0f}".format(tid_range))

    # ---------- 设置界面切换 + 持久化 ----------
    g.read_move_input = lambda: mod.Vector2(0, 0)
    g.state = "menu"
    g.show_options = True
    g.control_mode = "ship"
    g.options_sel = 0
    g.draw(mod.screen)                       # 计算列表行矩形
    assert len(getattr(g, "options_rows", [])) >= 2
    # 键盘：↓ 选中“操控方式”，→ 切换
    g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN, {"key": mod.pygame.K_DOWN}))
    g.handle_event(mod.pygame.event.Event(mod.pygame.KEYDOWN, {"key": mod.pygame.K_RIGHT}))
    assert g.control_mode == "arcade", g.control_mode
    # 鼠标：点“CRT 滤镜”行切换
    rows = dict((k, r) for k, r in g.options_rows)
    crt_before = g.crt
    ev = mod.pygame.event.Event(mod.pygame.MOUSEBUTTONDOWN,
                                {"pos": rows["crt"].center, "button": 1})
    g.handle_event(ev)
    assert g.crt != crt_before, "点击列表行未切换设置"
    # 新开一局仍保持设置（操控方式 + 模块开关都不应被世界重置清掉）
    g.state = "playing"
    g.modules["nuke"] = True
    g.start_new_game()
    assert g.player.control_mode == "arcade", "新游戏未继承操控设置"
    assert g.modules["nuke"] is True, "新游戏未继承模块设置"
    # 存/读档
    g.save_game(silent=True)
    g2 = mod.Game()
    assert g2.load_game()
    assert g2.control_mode == "arcade" and g2.player.control_mode == "arcade"
    # 读档后真的生效
    g2.read_move_input = lambda: mod.Vector2(-1, 0)
    g2.update(dt)
    assert abs(g2.player.velocity.length()
               - g2.player.speed * g2.player.external_speed_mult) < 1e-6
    print("[settings] ok  选项切换 / 新局继承 / 存读档")


if __name__ == "__main__":
    main()
