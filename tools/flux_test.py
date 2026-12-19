"""幅能 / 伤害类型 / 船插 回归测试。"""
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
    g.read_move_input = lambda: mod.Vector2(0, 0)
    p = g.player

    # ---------- 幅能开关 ----------
    g.modules["flux"] = False
    p.flux = 0
    g.add_flux(50)
    assert p.flux == 0, "关闭时不应累计幅能"
    g.modules["flux"] = True

    # ---------- 开火产生幅能 ----------
    p.flux = 0
    g.add_flux(12)
    assert abs(p.flux - 12) < 1e-6
    assert p.flux_delay_timer == mod.FLUX_CFG["delay"]
    # 延迟内不耗散
    g.update_flux(0.3)
    assert p.flux > 11.9, "延迟内不应耗散"
    # 延迟后按 dissipation 耗散
    before = p.flux
    g.update_flux(1.0)
    assert p.flux < before, "应开始耗散"

    # ---------- 过载 ----------
    p.flux = p.flux_capacity - 1
    g.add_flux(10)
    assert p.flux <= p.flux_capacity
    assert p.overload_timer > 0, "幅能满应过载"
    assert not g.can_fire()
    g.update_flux(mod.FLUX_CFG["overload_time"] + 0.1)
    assert p.flux == 0 and g.can_fire(), "过载结束后幅能清零"
    assert p.speed_mult == 1.0

    # ---------- 护盾受击转幅能 ----------
    g.dev.god_mode = False
    p.flux = 0
    p.hurt_cd = 0
    p.invuln = 0.0
    p.shield = p.max_shield
    sh0 = p.shield
    g.hurt_player(20, dtype="energy")
    assert p.shield < sh0
    assert p.flux > 0, "护盾吸收应产生幅能"
    print("[flux] ok  capacity={:.0f} dissipation={:.0f}/s".format(
        p.flux_capacity, p.flux_dissipation))

    # ---------- 伤害类型倍率 ----------
    e = g.spawn_unit("phalanx", p.pos + mod.Vector2(200, 0))
    e.shield = 1000.0
    e.hp = 1000.0
    g.damage_enemy(e, 10, dtype="kinetic")
    kin_shield_loss = 1000.0 - e.shield
    e.shield = 1000.0
    g.damage_enemy(e, 10, dtype="HE")
    he_shield_loss = 1000.0 - e.shield
    assert kin_shield_loss > he_shield_loss * 2, (kin_shield_loss, he_shield_loss)
    # 对装甲：高爆更强
    e.shield = 0.0
    e.armor = 20.0; e.hp = 1000.0
    g.damage_enemy(e, 10, dtype="kinetic")
    kin_armor = 1000.0 - e.hp
    e.hp = 1000.0
    g.damage_enemy(e, 10, dtype="HE")
    he_armor = 1000.0 - e.hp
    assert he_armor > kin_armor, (kin_armor, he_armor)
    print("[dtype] ok  kinetic-vs-shield={:.1f} HE-vs-shield={:.1f} "
          "kinetic-vs-armor={:.1f} HE-vs-armor={:.1f}".format(
              kin_shield_loss, he_shield_loss, kin_armor, he_armor))

    # ---------- 船插：图标 + 幅能属性 ----------
    hm = mod.HULLMOD_CFG["hm_flux_coil"]
    assert hm.get("icon") and os.path.exists(os.path.join(
        os.path.dirname(os.path.abspath(mod.__file__)), "resource", "graphics",
        "hullmods", hm["icon"]))
    icon = g.hullmod_icon("hm_flux_coil", 26)
    assert icon is not None and icon.get_size() == (26, 26), "船插图标未加载"
    p.owned_hullmods.append("hm_flux_coil")
    p.max_op = 99
    cap0 = p.flux_capacity
    g.refit_try_toggle("hm_flux_coil")
    assert p.flux_capacity > cap0, "通量线圈应提高幅能上限"
    g.refit_try_toggle("hm_flux_coil")
    assert abs(p.flux_capacity - cap0) < 1e-6, "卸下应还原"
    print("[hullmod] ok  icon=26x26 flux_capacity={:.0f}".format(p.flux_capacity))


if __name__ == "__main__":
    main()
