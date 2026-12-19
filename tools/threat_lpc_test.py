"""威胁等级 + 战机（LPC）系统回归测试。"""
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
    g.player.gold = 99999

    # ---------- 威胁等级 ----------
    g.time = 2100.0
    g.kills = 200
    g.threat["last_kill_count"] = g.kills   # 避免一次性击杀触发 30 杀降级
    g.update_threat(0.02)
    assert g.threat["level"] >= 4, g.threat
    assert g.threat_mult("spawn") > 1.5
    assert g.threat_mult("drop") > 2.0
    assert g.threat_mult("elite") > 0.3
    # 击杀预警机 → 降级
    lv = g.threat["level"]
    aw = g.spawn_unit("awacs", g.player.pos + mod.Vector2(400, 0))
    aw.dead = True
    g.cleanup()
    assert g.threat["level"] == lv - 1, g.threat
    print("[threat] ok  level={} spawn={:.1f} drop={:.1f} elite={:.2f}".format(
        lv - 1, g.threat_mult("spawn"), g.threat_mult("drop"), g.threat_mult("elite")))

    # ---------- 战机（LPC）----------
    idx = [i for i, it in enumerate(mod.SHOP_CFG["items"])
           if it["id"] == "lpc_interceptor"][0]
    g.buy_item(idx)
    g.finish_production()
    assert g.player.owned_weapons.get("lpc_interceptor") == 1
    bay = [i for i, m in enumerate(g.player.mounts) if m["type"] == "LPC"][0]
    g.open_refit()
    g.refit_sel = bay
    g.refit_try_install("lpc_interceptor")
    assert g.player.mounts[bay]["occupied"] == "lpc_interceptor"
    assert g.player.used_op >= mod.LPC_CFG["lpc_interceptor"]["op"], g.player.used_op
    g.close_refit()

    assert g.launch_lpc()
    assert len(g.fighters) == mod.LPC_CFG["lpc_interceptor"]["wing"], len(g.fighters)
    assert not g.launch_lpc(), "冷却中不应再次放飞"
    for _ in range(60):
        g.update(1 / 60)
    assert g.fighters, "战机应仍在场"
    # 弹药耗尽 → 返航回收
    for f in g.fighters:
        f.ammo = 0
        f.state = "return"
    for _ in range(300):
        g.update(1 / 60)
    assert not g.fighters, "返航后应回收"
    print("[lpc] ok  op={:.0f} wing=2 回收正常".format(g.player.used_op))


if __name__ == "__main__":
    main()
