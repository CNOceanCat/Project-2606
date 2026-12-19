"""装配系统（商店→库存→Refit）回归测试。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def item_index(mod, item_id):
    for i, it in enumerate(mod.SHOP_CFG["items"]):
        if it["id"] == item_id:
            return i
    raise KeyError(item_id)


def main():
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    p = g.player
    p.gold = 100000

    # --- 购买武器 → 库存，不直接生效 ---
    assert not p.ballistic_weapons, "开局不应自带实弹武器"
    g.buy_item(item_index(mod, "railgun_light"))
    g.finish_production()
    assert p.owned_weapons.get("railgun_light") == 1
    assert not p.ballistic_weapons, "购买后不应直接装备"
    g.buy_item(item_index(mod, "railgun_light"))
    g.finish_production()
    assert p.owned_weapons["railgun_light"] == 2

    # --- 装配 ---
    g.open_refit()
    assert g.state == "refit"
    medium_ballistic = None
    for i, m in enumerate(p.mounts):
        if m["type"] == "BALLISTIC" and m["size"] == 1:
            medium_ballistic = i
    assert medium_ballistic is not None
    g.refit_sel = medium_ballistic
    g.refit_try_install("railgun_light")
    assert p.mounts[medium_ballistic]["occupied"] == "railgun_light"
    assert len(p.ballistic_weapons) == 1
    assert p.used_op == mod.WEAPON_SPEC["railgun_light"]["op"]
    # 槽位已占用 → 再次安装失败
    g.refit_try_install("railgun_light")
    assert p.mounts[medium_ballistic]["occupied"] == "railgun_light"
    # 卸下 → 回到库存
    p.uninstall_mount(medium_ballistic)
    assert p.owned_weapons["railgun_light"] == 2
    assert not p.ballistic_weapons
    assert p.used_op == 0
    # 重新装回
    g.refit_try_install("railgun_light")
    assert len(p.ballistic_weapons) == 1

    # --- 不兼容槽位 ---
    small_energy = None
    for i, m in enumerate(p.mounts):
        if m["type"] == "ENERGY" and m["size"] == 1:
            small_energy = i
    g.refit_sel = small_energy
    before = len(p.ballistic_weapons)
    g.refit_try_install("railgun_light")
    assert len(p.ballistic_weapons) == before, "不兼容槽位不应安装成功"

    # --- OP 上限 ---
    p.max_op = 0
    p.uninstall_mount(medium_ballistic)
    g.refit_sel = medium_ballistic
    g.refit_try_install("railgun_light")
    assert p.used_op == 0 and not p.ballistic_weapons
    p.max_op = 80
    g.refit_try_install("railgun_light")
    assert len(p.ballistic_weapons) == 1

    # --- HullMod：装/卸不漂移，且不与商店加成冲突 ---
    g.buy_item(item_index(mod, "armor_up"))          # 生产 +5 装甲
    g.finish_production()
    base_armor = p.armor
    g.buy_item(item_index(mod, "hm_heavy_armor"))    # 解锁
    g.finish_production()
    assert "hm_heavy_armor" in p.owned_hullmods
    for _ in range(5):
        g.refit_try_toggle("hm_heavy_armor")
        assert abs(p.armor - (base_armor + 15)) < 1e-6, p.armor
        g.refit_try_toggle("hm_heavy_armor")
        assert abs(p.armor - base_armor) < 1e-6, p.armor

    # --- HP 上限裁剪 ---
    g.refit_try_toggle("hm_bulkhead") if "hm_bulkhead" in p.owned_hullmods else None
    g.buy_item(item_index(mod, "hm_bulkhead"))
    g.finish_production()
    old_max = p.max_hp
    p.hp = p.max_hp
    g.refit_try_toggle("hm_bulkhead")
    assert abs(p.max_hp - (old_max + 60)) < 1e-6
    g.refit_try_toggle("hm_bulkhead")
    assert abs(p.max_hp - old_max) < 1e-6
    assert p.hp <= p.max_hp

    # --- 绘制装配界面 ---
    g.refit_sel = 0
    g.draw(mod.screen)

    # --- 存/读档 ---
    g.close_refit()
    assert g.state == "playing"
    g.save_game(silent=True)
    g2 = mod.Game()
    assert g2.load_game(), "读档失败"
    p2 = g2.player
    assert p2.mounts == p.mounts
    assert p2.owned_weapons == p.owned_weapons
    assert abs(p2.used_op - p.used_op) < 1e-6
    assert len(p2.ballistic_weapons) == len(p.ballistic_weapons)
    assert abs(p2.armor - p.armor) < 1e-6
    print("[refit] ok  mounts={} op={:.0f}/{:.0f} owned={}".format(
        len(p2.mounts), p2.used_op, p2.max_op, p2.owned_weapons))


if __name__ == "__main__":
    main()
