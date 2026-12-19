"""敌方基地 / 敌方武库舰 / 殖民地自动核反击 / 核坦协同 冒烟测试。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def main():
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.enemies.clear()
    g.enemy_bases = []
    c = mod.Colony(mod.Vector2(0.0, 0.0), "阿刻戎", [])
    c.dev = 5
    c.facilities.update({"population": 2, "silo": 1, "ground_defense": 1,
                         "patrol": 1})   # NC3 指挥节点：自动反击立即发射而非 AUTONOMOUS 延迟
    g.colony_recompute_stats(c)
    c.silo_ammo = 1
    g.colonies = [c]
    g.spawn_enemy_bases(count=1)
    b = g.enemy_bases[0]
    b.pos = mod.Vector2(1800, 0)
    b.anchor = b.pos.copy()
    assert b.is_base and b.base_fac.get("silo", 0) >= 1, "base spawn"

    # 非核战争阶段：敌方武库舰不应装订/发射核弹
    ar_pre = g.spawn_enemy_arsenal(mod.Vector2(900, 0), anchor=mod.Vector2(900, 0))
    assert ar_pre is not None
    ar_pre.pos = mod.Vector2(900, 0)     # 生成点可能被殖民地辖区推远，测试里固定回射程内
    ar_pre.anchor = ar_pre.pos.copy()
    ar_pre.base_arsenal_cd = 0.0
    g.nuclear["phase"] = 0
    g.nuclear["unrestricted"] = False
    g.update_enemy_arsenal(ar_pre, 0.1)
    assert ar_pre.arsenal_prep == 0.0, "非核战争时敌方武库舰不应开始核齐射装订"
    assert not any(n["owner"] == "enemy" for n in g.incoming_nukes), \
        "非核战争时不应出现敌方武库舰核弹"
    print("arsenal pre-war standby ok")

    # 玩家殖民地自动核反击
    g.nuclear["phase"] = 2
    g.nuclear["auto_exchange_cd"] = 0.0
    g.update_nuclear_auto_exchange(0.1)
    assert any(n["owner"] == "player" for n in g.incoming_nukes), "auto strike"
    assert c.silo_ammo == 0, "silo ammo consumed"
    print("auto strike ok")

    # 敌方基地核打击 + 核坦协同
    g.incoming_nukes.clear()
    b.base_nuke_cd = 0.0
    g.nuclear["enemy_budget"] = 4.0
    g.update_enemy_base(b, 0.1)
    assert any(n["owner"] == "enemy" for n in g.incoming_nukes), "base strike"
    assert any(getattr(e, "nuke_push_target", None) is not None
               for e in g.enemies), "armor push"
    print("base strike ok")

    # 敌方武库舰：准备 → 齐射
    ar = g.spawn_enemy_arsenal(mod.Vector2(900, 0), anchor=mod.Vector2(900, 0))
    assert ar is not None
    ar.pos = mod.Vector2(900, 0)
    ar.anchor = ar.pos.copy()
    g.incoming_nukes.clear()
    g.nuclear["enemy_budget"] = 4.0
    ar.base_arsenal_cd = 0.0
    g.update_enemy_arsenal(ar, 0.1)
    assert ar.arsenal_prep > 0.0, "arsenal prep"
    g.update_enemy_arsenal(ar, ar.arsenal_prep + 0.1)
    assert any(n["owner"] == "enemy" for n in g.incoming_nukes), "arsenal volley"
    print("arsenal ok")

    # 人口上限已取消
    assert g.colony_pop_cap(c) >= 1e11, "no pop cap"
    print("no pop cap ok")
    print("ALL OK")


if __name__ == "__main__":
    main()
