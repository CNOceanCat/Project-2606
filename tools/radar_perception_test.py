"""雷达感知测试：雷达侦测范围 × 被雷达侦测范围（双向 min 规则）。

规则：距离 ≤ min(侦测方.雷达侦测范围, 被侦测方.被雷达侦测范围) 才会被发现。

用法: python tools/radar_perception_test.py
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
    g.option_index = 1
    g.start_new_game()
    g.dev.god_mode = True
    V = mod.Vector2
    p = g.player
    g.phase = 0

    # ---- 1. 配置与属性 ----
    radar = mod.EQUIP_CFG["radar"]
    assert radar["detected_range"] > 0
    assert abs(p.radar_detected_range - radar["detected_range"]) < 1e-6
    assert "radar_detected_range" in p.base_attrs
    e_probe = mod.Enemy(p.pos + V(2000.0, 0.0), 100.0, 0.0, 16.0,
                        (255, 0, 0), 0.0, 0.0, kind="frigate")
    assert abs(e_probe.radar_detected_range
               - mod.BALANCE["enemy_detected_range"]["frigate"]) < 1e-6
    e_probe.radar_detect_range = 777.0
    assert abs(e_probe.detection_range - 777.0) < 1e-6, "雷达侦测范围别名应写回 detection_range"
    print("[cfg] ok  player detected=%.0f / enemy by kind" % p.radar_detected_range)

    # ---- 2. 敌人 → 玩家：取 min(敌雷达范围, 玩家被侦测范围) ----
    def enemy_sees(distance, detector, p_detected, set_player=True):
        g.enemies.clear()
        e = mod.Enemy(p.pos + V(distance, 0.0), 100.0, 0.0, 16.0,
                      (255, 0, 0), 0.0, 0.0, kind="frigate")
        e.detection_range = detector
        g.enemies.append(e)
        if set_player:
            p.radar_detected_range = p_detected
        g.update_enemy_perception(0.1)
        return bool(e.has_player_info)

    # 敌雷达 1000 > 玩家被侦测 600：800m 处不应发现，500m 处应发现
    assert not enemy_sees(800.0, 1000.0, 600.0), "被侦测范围应压制敌方雷达"
    assert enemy_sees(500.0, 1000.0, 600.0), "进入双向交集内应被发现"
    # 敌雷达 400 < 玩家被侦测 1000：500m 处不应发现，300m 处应发现
    assert not enemy_sees(500.0, 400.0, 1000.0), "侦测方雷达范围不足时不应发现"
    assert enemy_sees(300.0, 400.0, 1000.0), "进入敌雷达范围后应被发现"
    # 旧存档 / 无该属性的目标：回退到仅按侦测方范围判定
    del p.radar_detected_range
    assert enemy_sees(800.0, 1000.0, 600.0, set_player=False), \
        "缺少被侦测范围时应按侦测方范围判定"
    p.radar_detected_range = radar["detected_range"]
    print("[enemy->player] ok  min(detector, target)")

    # ---- 3. 玩家 → 敌人：雷达接触与隐形锁定受敌人被侦测范围限制 ----
    g.enemies.clear()
    p.radar_phased = 1.0
    p.radar_range = 1500.0
    p.radar_locked.clear()
    p.radar_contacts.clear()
    p.radar_scan_timer = 0.0
    e = mod.Enemy(p.pos + V(900.0, 0.0), 100.0, 0.0, 16.0,
                  (255, 0, 0), 0.0, 0.0, kind="frigate")
    e.is_stealthed = True
    g.enemies.append(e)
    g.update_radar(0.02)
    assert e.id not in p.radar_locked, "超出敌人被侦测范围不应锁定"
    assert e.id not in p.radar_contacts, "超出敌人被侦测范围不应产生接触"
    e.pos = p.pos + V(300.0, 0.0)
    p.radar_scan_timer = 0.0
    g.update_radar(0.02)
    assert e.id in p.radar_locked, "进入双向交集内应锁定"
    assert e.id in p.radar_contacts, "进入双向交集内应产生接触"
    # 玩家自身雷达范围不足时，敌人被侦测范围再大也不应发现
    p.radar_range = 400.0
    p.radar_locked.clear()
    p.radar_contacts.clear()
    e.pos = p.pos + V(500.0, 0.0)
    e.is_stealthed = True
    p.radar_scan_timer = 0.0
    g.update_radar(0.02)
    assert e.id not in p.radar_locked, "玩家雷达范围不足时不应锁定"
    assert e.id not in p.radar_contacts, "玩家雷达范围不足时不应产生接触"
    e.pos = p.pos + V(300.0, 0.0)
    p.radar_scan_timer = 0.0
    g.update_radar(0.02)
    assert e.id in p.radar_contacts, "进入玩家雷达范围后应产生接触"
    print("[player->enemy] ok  lock/contacts capped by target signature")

    # ---- 4. 存档往返：玩家被雷达侦测范围 ----
    p.radar_range = 1500.0
    p.bump("radar_detected_range", 120.0)
    saved = p.radar_detected_range
    tpath = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "radar_perception_save_tmp.json")
    orig_save = mod.SAVE_FILE
    mod.SAVE_FILE = tpath
    try:
        g.state = "playing"
        g.save_game(silent=True)
        assert g.load_game()
        p2 = g.player
        assert abs(p2.radar_detected_range - saved) < 1e-6, p2.radar_detected_range
        assert abs(p2.base_attrs["radar_detected_range"] - saved) < 1e-6
        assert abs(p2.radar_range - 1500.0) < 1e-6
    finally:
        mod.SAVE_FILE = orig_save
        try:
            os.remove(tpath)
        except OSError:
            pass
    print("[save] ok  radar_detected_range round-trip")

    print("ALL OK")


if __name__ == "__main__":
    main()
