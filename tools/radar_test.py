"""雷达系统测试（超屏搜索范围 / 雷达转速升级 / 相控阵雷达 / 存档 / 绘制）。

用法: python tools/radar_test.py
"""
import math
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
    g.option_index = 1
    g.start_new_game()
    g.dev.god_mode = True
    V = mod.Vector2
    p = g.player
    radar = mod.EQUIP_CFG["radar"]

    # ---- 1. 搜索范围超出屏幕（最小缩放时屏幕半对角线以内全部可见）----
    half_diag = math.hypot(mod.WIDTH / 2.0 / mod.PLAYER_CFG["zoom_min"],
                           mod.HEIGHT / 2.0 / mod.PLAYER_CFG["zoom_min"])
    assert p.radar_range == radar["range"]
    assert p.radar_range > half_diag, (p.radar_range, half_diag)
    print("range beyond screen ok (%.0f > %.0f)" % (p.radar_range, half_diag))

    # ---- 2. 雷达转速升级：每级加速，满级转为相控阵 ----
    item = next(it for it in mod.SHOP_CFG["items"] if it["id"] == "radar_sweep")
    assert item["max"] == radar["phased_level"]
    assert mod.TEXTS["shop_items"]["radar_sweep"]["name"] == "雷达转速"
    # 雷达转速现在属于后勤理论限制的 16 项升级；测试满级效果前先完成基础/高等后勤理论。
    g.research_done = {"logistics_theory", "logistics_theory_ii"}
    g.player.gold = 10 ** 9
    idx = mod.SHOP_CFG["items"].index(item)
    a0 = p.radar_angle
    g.update_radar(1.0)
    base_step = (p.radar_angle - a0) % math.tau
    for _ in range(item["max"] - 1):
        g.buy_item(idx)
        g.finish_production()
        assert not bool(p.radar_phased), "未满级不应转相控阵"
    g.buy_item(idx)
    g.finish_production()
    assert p.shop_purchases["radar_sweep"] == radar["phased_level"]
    assert p.shop_purchases["radar_sweep"] == item["max"]
    assert bool(p.radar_phased) == True
    expect_mult = radar["sweep_up_mult"] ** item["max"]
    assert abs(p.radar_sweep_mult - expect_mult) < 1e-6, p.radar_sweep_mult
    # 满级后再买应被拒绝
    g.buy_item(idx)
    assert p.shop_purchases["radar_sweep"] == item["max"]
    print("upgrade ok mult=%.3f" % p.radar_sweep_mult)

    # ---- 3. 相控阵旋转速度与全向锁定（不依赖扫描线角度）----
    p.radar_locked.clear()
    p.radar_angle = math.pi / 2.0
    e = mod.Enemy(p.pos + V(300.0, 0.0), 30.0, 0.0, 12.0, (255, 0, 0), 0.0, 0.0,
                  kind="frigate")
    e.is_stealthed = True
    g.enemies.append(e)
    a0 = p.radar_angle
    g.update_radar(0.5)
    aesa_step = (p.radar_angle - a0) % math.tau
    expected = (radar["sweep_speed"] * p.radar_sweep_mult
                * radar["phased_sweep_mult"] * 0.5) % math.tau
    assert abs(aesa_step - expected) < 1e-6, (aesa_step, expected)
    assert aesa_step > (radar["sweep_speed"] * 0.5) % math.tau, "相控阵旋转应快于基础"
    assert e.id in p.radar_locked, "相控阵应全向锁定隐形目标"
    assert p.radar_locked[e.id] > radar["lock_duration"]
    print("phased array ok")

    # ---- 4. 绘制路径（普通 + 相控阵）----
    g.state = "playing"
    g.draw(mod.screen)
    p.radar_phased = 0.0
    p.radar_locked.clear()
    p.radar_angle = 0.3
    g.update_radar(0.1)
    assert e.id not in p.radar_locked, "非相控阵下扫描线未对准不应锁定"
    g.draw(mod.screen)
    p.radar_phased = 1.0
    g.draw(mod.screen)
    print("draw ok")

    # ---- 5. 存档往返：转速倍率 / 相控阵 / 射程 ----
    g.state = "playing"
    tpath = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "radar_test_save_tmp.json")
    orig_save = mod.SAVE_FILE
    mod.SAVE_FILE = tpath
    try:
        g.buy_item(idx)  # 已满级，不应改变
        g.save_game(silent=True)
        assert g.load_game()
        p2 = g.player
        assert abs(p2.radar_sweep_mult - p.radar_sweep_mult) < 1e-6
        assert bool(p2.radar_phased)
        assert abs(p2.radar_range - p.radar_range) < 1e-6
    finally:
        mod.SAVE_FILE = orig_save
        try:
            os.remove(tpath)
        except OSError:
            pass
    print("save/load ok")

    print("ALL OK")


if __name__ == "__main__":
    main()
