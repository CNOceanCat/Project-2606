"""殖民地经济验收：14 种物品 / 产业链 / 人口生活水平 / 重型机械与重武器加成。

覆盖用户规格：
- 物品名称与 cargo 贴图一一对应；
- 采矿 / 农业 / 燃料 / 冶炼 / 轻工业 / 重工业配方；
- 巡逻队总部与空间站的补给、重型机械需求，巡逻舰队燃料消耗；
- 日用品 / 奢侈品 / 药物 / 食物的人口需求与生活水平；
- 重型机械提升其他工业效率，重武器提升巡逻队、空间站、殖民地本体火力与攻速。
"""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from smoke_test import load_module  # noqa: E402

EXPECTED_GOODS = (
    ("ore", "矿石", "ore.png"),
    ("rare", "稀有矿石", "rareore.png"),
    ("organics", "有机物", "organics.png"),
    ("goods", "日用品", "goods.png"),
    ("fuel", "燃料", "fuel.png"),
    ("food", "食物", "food.png"),
    ("heavymachinery", "重型机械", "heavymachinery.png"),
    ("heavyweapons", "重武器", "heavyweapons.png"),
    ("volatiles", "挥发物", "volatiles.png"),
    ("metal", "金属", "refined_metal.png"),
    ("raremetals", "稀有金属", "raremetals.png"),
    ("drugs", "药物", "recdrugs.png"),
    ("supplies", "补给", "supplies.png"),
    ("luxurygoods", "奢侈品", "luxurygoods.png"),
)


def new_game():
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.enemies.clear()
    g.allies.clear()
    g.projectiles.clear()
    g.player.gold = 10 ** 9
    return mod, g


def add_colony(g, mod, name="经济测试", traits=None, pos=(0.0, 0.0)):
    c = mod.Colony(mod.Vector2(*pos), name, list(traits or []))
    g.colonies.append(c)
    g.colony_recompute_stats(c)
    c.stock = {rid: 0.0 for rid in mod.COLONY_RES_ORDER}
    for fid in c.facilities:
        c.facilities[fid] = 0
    c.facilities["population"] = 1
    c.pop = 0.0
    g.colony_estimate_living(c)
    return c


def zero_stock(c, mod):
    for rid in mod.COLONY_RES_ORDER:
        c.stock[rid] = 0.0


def run_facility(g, mod, c, fid, inputs=None, lv=1, preserve=()):
    """清空设施 / 库存后只跑一座设施，返回结算后的库存。"""
    for f in c.facilities:
        c.facilities[f] = 0
    c.facilities["population"] = 1
    c.facilities[fid] = lv
    for rid in mod.COLONY_RES_ORDER:
        if rid not in preserve:
            c.stock[rid] = 0.0
    for rid, amt in (inputs or {}).items():
        c.stock[rid] = float(amt)
    c.production = {}
    c.offline = False
    c.lost = False
    g.colony_production_tick(c)
    return c


def test_goods_and_icons(mod):
    assert tuple(rid for rid, _, _ in EXPECTED_GOODS) == mod.COLONY_RES_ORDER
    cargo = os.path.join(mod.RESOURCE_DIR, "graphics", "cargo")
    for rid, name, art in EXPECTED_GOODS:
        assert mod.COLONY_RES_CFG[rid]["name"] == name, (rid, mod.COLONY_RES_CFG[rid])
        assert mod.COLONY_RES_ART[rid] == art, (rid, mod.COLONY_RES_ART[rid])
        assert os.path.isfile(os.path.join(cargo, art)), art
    assert len(mod.COLONY_RES_ORDER) == 14
    print("[goods] ok  14 种物品的名称与贴图一一对应")


def test_production_chain(mod, g):
    # 采矿：矿石 / 稀有矿石 / 有机物 / 挥发物（正常设施产出以千计）
    c = add_colony(g, mod, pos=(3000, 0))
    run_facility(g, mod, c, "mining")
    for rid in ("ore", "rare", "organics", "volatiles"):
        assert c.stock[rid] >= 1000.0, (rid, c.stock)

    # 农业：食物 / 有机物
    run_facility(g, mod, c, "farming")
    assert c.stock["food"] >= 1000.0 and c.stock["organics"] > 0.0, c.stock

    # 燃料生产：挥发物 + 有机物 → 燃料（满产 500 批）
    run_facility(g, mod, c, "fuel_production",
                 {"volatiles": 1000.0, "organics": 1000.0})
    assert c.stock["fuel"] > 0.0
    assert c.stock["volatiles"] < 1000.0 and c.stock["organics"] < 1000.0
    assert c.production["fuel_production"]["ratio"] >= 0.99
    assert abs(c.stock["fuel"] - 1500.0) < 1e-6, c.stock["fuel"]

    # 冶炼厂：矿石 → 金属；稀有矿石 → 稀有金属；两者满足其一即可
    run_facility(g, mod, c, "refining", {"ore": 2400.0, "rare": 0.0})
    assert c.stock["metal"] > 0.0 and c.stock["raremetals"] == 0.0, c.stock
    assert c.production["refining"]["ratio"] >= 0.99
    assert abs(c.stock["metal"] - 1800.0) < 1e-6, c.stock["metal"]

    run_facility(g, mod, c, "refining", {"ore": 0.0, "rare": 1050.0})
    assert c.stock["metal"] == 0.0 and c.stock["raremetals"] > 0.0, c.stock
    assert c.production["refining"]["ratio"] >= 0.99

    run_facility(g, mod, c, "refining", {"ore": 2400.0, "rare": 1050.0})
    assert c.stock["metal"] > 0.0 and c.stock["raremetals"] > 0.0, c.stock
    assert c.production["refining"]["ratio"] >= 0.99

    # 加工产出随实际投入折算：只给一半矿石时，批次数与金属产出减半。
    run_facility(g, mod, c, "refining", {"ore": 1200.0, "rare": 0.0})
    assert abs(c.production["refining"]["ratio"] - 0.5) < 1e-6, c.production
    assert abs(c.stock["metal"] - 900.0) < 1e-6, c.stock["metal"]

    run_facility(g, mod, c, "refining", {"ore": 0.0, "rare": 0.0})
    assert c.production["refining"]["ratio"] == 0.0, c.production

    # 轻工业：金属 + 有机物 → 日用品 / 奢侈品（满产 600 批）
    run_facility(g, mod, c, "light_industry", {"metal": 1200.0, "organics": 1200.0})
    assert c.stock["goods"] > 0.0 and c.stock["luxurygoods"] > 0.0, c.stock
    assert c.stock["metal"] < 1200.0 and c.stock["organics"] < 1200.0
    assert c.production["light_industry"]["ratio"] >= 0.99

    # 重工业：金属 / 稀有金属 / 有机物 / 挥发物 → 补给 / 重型机械 / 重武器 / 药物
    run_facility(g, mod, c, "heavy_industry",
                 {"metal": 1800.0, "raremetals": 600.0,
                  "organics": 1200.0, "volatiles": 1200.0})
    for rid in ("supplies", "heavymachinery", "heavyweapons", "drugs"):
        assert c.stock[rid] > 0.0, (rid, c.stock)
    assert c.production["heavy_industry"]["ratio"] >= 0.99
    print("[chain] ok  采矿/农业/燃料/冶炼/轻工业/重工业配方全部生效，加工按实际投入折算")


def test_condition_yields(mod, g):
    base = add_colony(g, mod, "普通", [], pos=(5000, 0))
    rich = add_colony(g, mod, "富集", ["rich_veins", "volatile_geology", "organic_rich"],
                      pos=(6000, 0))
    run_facility(g, mod, base, "mining")
    run_facility(g, mod, rich, "mining")
    for rid in ("ore", "rare", "organics", "volatiles"):
        assert rich.stock[rid] > base.stock[rid] > 0.0, (
            rid, rich.stock[rid], base.stock[rid])
    print("[trait] ok  星球特性改变采矿四类产物产量")


def test_upkeep_and_fuel(mod, g):
    c = add_colony(g, mod, "后勤", pos=(7000, 0))
    for f in c.facilities:
        c.facilities[f] = 0
    c.facilities["population"] = 1
    c.facilities["patrol"] = 1
    c.facilities["station"] = 1
    zero_stock(c, mod)
    g.colony_production_tick(c)
    assert c.production["patrol"]["ratio"] == 0.0, c.production
    assert c.production["station"]["ratio"] == 0.0, c.production

    c.stock["supplies"] = 2000.0
    c.stock["heavymachinery"] = 2000.0
    g.colony_production_tick(c)
    assert c.production["patrol"]["ratio"] >= 0.99, c.production
    assert c.production["station"]["ratio"] >= 0.99, c.production
    assert abs(c.stock["supplies"] - 800.0) < 1e-6, c.stock
    assert abs(c.stock["heavymachinery"] - 800.0) < 1e-6, c.stock

    # 巡逻舰队按在编舰船消耗燃料；缺油时战备下降。
    a = mod.Ally(c.pos + mod.Vector2(80, 0), "frigate")
    a.home_colony = c
    a.home_colony_uid = c.uid
    g.allies.append(a)
    c.stock["supplies"] = 2000.0
    c.stock["heavymachinery"] = 2000.0
    c.stock["fuel"] = 0.0
    g.colony_production_tick(c)
    assert c.patrol_fuel_need > 0.0 and c.patrol_fuel_ratio == 0.0, (
        c.patrol_fuel_need, c.patrol_fuel_ratio)
    assert g.colony_combat_readiness(c, "patrol") == 0.0
    assert c.production["patrol"]["ratio"] >= 0.99
    c.stock["supplies"] = 2000.0
    c.stock["heavymachinery"] = 2000.0
    c.stock["fuel"] = 1000.0
    g.colony_production_tick(c)
    assert c.patrol_fuel_ratio >= 0.99, c.patrol_fuel_ratio
    assert c.patrol_fuel_need == 100.0, c.patrol_fuel_need
    assert abs(c.stock["fuel"] - (1000.0 - c.patrol_fuel_need)) < 1e-6, c.stock["fuel"]
    print("[upkeep] ok  巡逻队总部/空间站要吃补给与重型机械，巡逻舰队另耗燃料")


def test_population_demands_and_living(mod):
    _mod, g = new_game()
    c = add_colony(g, _mod, "人口", pos=(0, 0))
    c.pop = 500.0
    zero_stock(c, _mod)
    c.stock["food"] = 4000.0
    c.stock["goods"] = 2000.0
    c.stock["luxurygoods"] = 1000.0
    c.stock["drugs"] = 500.0
    g.colony_production_tick(c)
    assert not c.famine and not c.unrest
    assert not c.short_luxury and not c.short_drugs
    assert abs(c.living - 1.0) < 1e-6, c.living
    need = g.colony_pop_demands(c)
    assert c.stock["food"] < 4000.0 and c.stock["goods"] < 2000.0
    assert c.stock["luxurygoods"] < 1000.0 and c.stock["drugs"] < 500.0
    assert need["food"] > need["goods"] > need["luxurygoods"] > 0.0

    zero_stock(c, _mod)
    g.colony_production_tick(c)
    assert c.famine and c.unrest and c.short_luxury and c.short_drugs
    assert c.living < 0.05, c.living

    # 生活水平让正向增长更快、让负向减少更慢。
    c2 = add_colony(g, _mod, "生活", pos=(4000, 0))
    c2.pop = 1000.0
    c2.famine = False
    c2.unrest = False
    c2.living = 0.0
    low_pos = g.colony_pop_growth(c2)[0]
    c2.living = 1.0
    high_pos = g.colony_pop_growth(c2)[0]
    assert low_pos > 0.0 and high_pos > low_pos, (low_pos, high_pos)
    assert c2.pop_flows["出生"] > 0.0 and c2.pop_flows["迁入"] > 0.0
    assert c2.pop_flows["死亡"] == 0.0 and c2.pop_flows["迁出"] == 0.0

    # 交战时仍能缓慢增长，而不是被直接压成负增长。
    c2.alert = 3.0
    alert_pos = g.colony_pop_growth(c2)[0]
    assert 0.0 < alert_pos < high_pos, (alert_pos, high_pos)
    c2.alert = 0.0

    c2.famine = True
    c2.living = 0.0
    low_neg = g.colony_pop_growth(c2)[0]
    c2.living = 1.0
    high_neg = g.colony_pop_growth(c2)[0]
    assert low_neg < 0.0 and high_neg < 0.0 and high_neg > low_neg, (low_neg, high_neg)
    assert set(c2.pop_flows) == {"出生", "迁入", "死亡", "迁出"}
    # 未本体受击时只产生迁出（多殖民地）；死亡只来自本体被攻击。
    assert c2.pop_flows["死亡"] == 0.0 and c2.pop_flows["迁出"] < 0.0
    assert c2.pop_flows["出生"] == 0.0 and c2.pop_flows["迁入"] == 0.0

    # 生活水平还会拖累殖民地生产效率（归零时工业产出 -25%）。
    _m2, g2 = new_game()
    c3 = add_colony(g2, _m2, "效率", pos=(0, 0))
    c3.pop = 100.0
    for f in c3.facilities:
        c3.facilities[f] = 0
    c3.facilities["population"] = 1
    c3.facilities["refining"] = 1
    zero_stock(c3, _m2)
    c3.stock["ore"] = 100.0
    c3.living = 0.0
    g2.colony_production_tick(c3)
    low_eff_metal = c3.stock["metal"]
    zero_stock(c3, _m2)
    c3.stock["ore"] = 100.0
    c3.living = 1.0
    g2.colony_production_tick(c3)
    high_eff_metal = c3.stock["metal"]
    assert low_eff_metal > 0.0
    assert abs(high_eff_metal / low_eff_metal - 1.0 / 0.75) < 1e-6, (
        low_eff_metal, high_eff_metal)
    print("[pop] ok  四项人口需求 / 生活水平 / 增长与减少的双向修正 / 工业效率生效")


def test_heavy_machinery_bonus(mod, g):
    c = add_colony(g, mod, "重机", pos=(8000, 0))
    run_facility(g, mod, c, "refining", {"ore": 100.0})
    base_metal = c.stock["metal"]
    assert base_metal > 0.0
    c.stock["heavymachinery"] = 20000.0
    assert abs(g.colony_heavy_machinery_bonus(c) - 0.5) < 1e-9
    run_facility(g, mod, c, "refining", {"ore": 100.0}, preserve=("heavymachinery",))
    boosted_metal = c.stock["metal"]
    assert boosted_metal > base_metal, (base_metal, boosted_metal)
    assert abs(boosted_metal / base_metal - 1.5) < 1e-6, (base_metal, boosted_metal)

    # 重工业自身不吃重型机械加成，避免自举。
    run_facility(g, mod, c, "heavy_industry",
                 {"metal": 100.0, "raremetals": 100.0,
                  "organics": 100.0, "volatiles": 100.0})
    base_supplies = c.stock["supplies"]
    c.stock["heavymachinery"] = 20000.0
    run_facility(g, mod, c, "heavy_industry",
                 {"metal": 100.0, "raremetals": 100.0,
                  "organics": 100.0, "volatiles": 100.0},
                 preserve=("heavymachinery",))
    assert abs(c.stock["supplies"] - base_supplies) < 1e-6, (
        base_supplies, c.stock["supplies"])
    assert abs(g.colony_heavy_machinery_bonus(c) - 0.5) < 1e-9  # 上限 50%
    print("[heavy-machinery] ok  其他工业效率 +50%，重工业自身不加成")


def _spawn_enemy(mod, g, pos, kind="frigate"):
    e = g.spawn_unit(kind, pos)
    assert e is not None
    return e


def test_heavy_weapons_bonus(mod):
    _mod, g = new_game()
    c = add_colony(g, _mod, "重武", pos=(0, 0))
    assert abs(g.colony_heavy_weapons_bonus(c)) < 1e-9
    c.stock["heavyweapons"] = 20000.0
    assert abs(g.colony_heavy_weapons_bonus(c) - 0.5) < 1e-9

    # 殖民地本体：地面防御的防空伤害随重武器提升。
    for f in c.facilities:
        c.facilities[f] = 0
    c.facilities["population"] = 1
    c.facilities["ground_defense"] = 1
    base_dmg = []
    for n in (0.0, 20000.0):
        c.stock["heavyweapons"] = n
        g.enemies.clear()
        g.projectiles.clear()
        _spawn_enemy(_mod, g, c.pos + _mod.Vector2(120, 0))
        c.gd_cd = 0.0
        c.gd_int_cd = 0.0
        g.update_ground_defense(c, 0.01)
        dmg = max((p.damage for p in g.projectiles if p.owner == "player"),
                  default=0.0)
        base_dmg.append(dmg)
    assert base_dmg[0] > 0.0 and abs(base_dmg[1] / base_dmg[0] - 1.5) < 1e-6, base_dmg

    # 空间站：火力和射速随重武器提升（station_fire 收到的 dmg_mult 与冷却）。
    for f in c.facilities:
        c.facilities[f] = 0
    c.facilities["population"] = 1
    c.facilities["station"] = 1
    c.production = {"station": {"ratio": 1.0, "missing": []}}
    c.station_lv = 1
    station_dmg = []
    station_cd = []
    g.enemies.clear()
    _spawn_enemy(_mod, g, c.pos + _mod.Vector2(200, 0))
    orig_fire = g.station_fire
    for n in (0.0, 20000.0):
        c.stock["heavyweapons"] = n
        c.turrets = [{"ang": 0.0, "wid": "lmg", "cd": 0.0}]
        c.main_guns = []
        c.station_lv = 1
        gotten = []
        g.station_fire = lambda origin, wid, tgt, mult, spread=None: \
            gotten.append(mult) or True
        c.pd_cd = 0.0
        g.update_station_defense(c, 0.01)
        assert gotten, "空间站没有开火"
        station_dmg.append(gotten[0])
        station_cd.append(c.turrets[0]["cd"])
    g.station_fire = orig_fire
    assert abs(station_dmg[1] / station_dmg[0] - 1.5) < 1e-6, station_dmg
    assert station_cd[1] < station_cd[0], station_cd

    # 巡逻队：直接的舰炮伤害与开火间隔随重武器提升。
    for f in c.facilities:
        c.facilities[f] = 0
    c.facilities["population"] = 1
    c.facilities["patrol"] = 1
    c.production = {"patrol": {"ratio": 1.0, "missing": []}}
    c.patrol_fuel_ratio = 1.0
    c.patrol_timer = 999.0
    patrol_dmg = []
    patrol_cd = []
    for n in (0.0, 20000.0):
        c.stock["heavyweapons"] = n
        g.allies.clear()
        g.enemies.clear()
        g.projectiles.clear()
        _spawn_enemy(_mod, g, c.pos + _mod.Vector2(180, 0))
        a = _mod.Ally(c.pos + _mod.Vector2(0, 80), "frigate")
        a.home_colony = c
        a.home_colony_uid = c.uid
        a.is_leader = False
        a.cd = 0.0
        a.expire = 1000.0
        a.hp = a.max_hp
        g.allies.append(a)
        g.update_allies(0.01)
        dmg = max((p.damage for p in g.projectiles if p.owner == "player"),
                  default=0.0)
        patrol_dmg.append(dmg)
        patrol_cd.append(a.cd)
    assert patrol_dmg[0] > 0.0, patrol_dmg
    assert abs(patrol_dmg[1] / patrol_dmg[0] - 1.5) < 1e-6, patrol_dmg
    assert patrol_cd[1] < patrol_cd[0], patrol_cd
    print("[heavy-weapons] ok  巡逻队 / 空间站 / 殖民地本体伤害与攻速 +50%")


def test_colony_self_defense(mod):
    _mod, g = new_game()
    c = add_colony(g, _mod, "自卫", pos=(0, 0))
    c.dev = 1
    c.pop = 0.0
    assert g.colony_self_gun_count(c) == 2
    c.dev = 5
    c.pop = 8000.0
    assert g.colony_self_gun_count(c) == 10
    c.dev = 1
    c.pop = 0.0
    c.facilities["station"] = 0
    c.facilities["ground_defense"] = 0

    # 没有空间站 / 地面防御时，城区自卫炮也会开火。
    g.enemies.clear()
    g.projectiles.clear()
    _spawn_enemy(_mod, g, c.pos + _mod.Vector2(150, 0))
    c.self_guns = []
    c._self_gun_n = -1
    g.update_colony_self_defense(c, 0.001)
    for gun in c.self_guns:
        gun["cd"] = 0.0
    g.projectiles.clear()
    g.update_colony_self_defense(c, 0.001)
    shots = [p for p in g.projectiles if p.owner == "player"]
    assert shots, "殖民地在无空间站时没有自卫炮火"
    # 重武器库存同样强化本体自卫炮：伤害 +50%。
    self_dmg = []
    for n in (0.0, 20000.0):
        c.stock["heavyweapons"] = n
        g.enemies.clear()
        g.projectiles.clear()
        _spawn_enemy(_mod, g, c.pos + _mod.Vector2(150, 0))
        c.self_guns = []
        c._self_gun_n = -1
        g.update_colony_self_defense(c, 0.001)
        for gun in c.self_guns:
            gun["cd"] = 0.0
        g.projectiles.clear()
        g.update_colony_self_defense(c, 0.001)
        self_dmg.append(max((p.damage for p in g.projectiles if p.owner == "player"),
                            default=0.0))
    assert self_dmg[0] > 0.0, self_dmg
    assert abs(self_dmg[1] / self_dmg[0] - 1.5) < 1e-6, self_dmg

    # 超出本体自卫射程的目标不触发开火。
    c.stock["heavyweapons"] = 0.0
    g.enemies.clear()
    g.projectiles.clear()
    _spawn_enemy(_mod, g, c.pos + _mod.Vector2(560, 0))
    c.self_guns = []
    c._self_gun_n = -1
    g.update_colony_self_defense(c, 0.001)
    for gun in c.self_guns:
        gun["cd"] = 0.0
    g.projectiles.clear()
    g.update_colony_self_defense(c, 0.001)
    assert not [p for p in g.projectiles if p.owner == "player"], "殖民地自卫炮打了射程外的目标"
    print("[self-defense] ok  无空间站也开火；2 / 10 座炮位随开发/人口增长；伤害受重武器 +50%")


def test_colony_trade(mod):
    _mod, g = new_game()
    g.colonies.clear()
    g.allies.clear()
    a = add_colony(g, _mod, "出口港", pos=(0, 0))
    b = add_colony(g, _mod, "进口港", pos=(900, 0))
    g.recompute_colony_links()
    assert any(l["to"] == b.uid for l in a.links), "测试殖民地之间没有链路"
    a.pop = 0.0
    b.pop = 1000.0
    a.stock["food"] = 100000.0
    for o in (a, b):
        o.trade_in = {rid: 0.0 for rid in _mod.COLONY_RES_ORDER}
        o.trade_out = {rid: 0.0 for rid in _mod.COLONY_RES_ORDER}

    # A 有多余食物，B 有口粮需求：B 自动进口，A 只出口余量。
    g.colony_trade_tick(b)
    assert b.stock["food"] > 0.0, b.stock
    assert a.stock["food"] < 100000.0, a.stock
    assert b.trade_in.get("food", 0.0) > 0.0, b.trade_in
    assert a.trade_out.get("food", 0.0) > 0.0, a.trade_out

    # B 有冶炼厂却缺矿石：按生产投入进口，而不是只搬人口口粮。
    b.facilities["refining"] = 1
    a.stock["ore"] = 100000.0
    for o in (a, b):
        o.trade_in = {rid: 0.0 for rid in _mod.COLONY_RES_ORDER}
        o.trade_out = {rid: 0.0 for rid in _mod.COLONY_RES_ORDER}
    g.colony_trade_tick(b)
    assert b.stock["ore"] > 0.0, b.stock
    assert b.trade_in.get("ore", 0.0) > 0.0, b.trade_in
    assert a.trade_out.get("ore", 0.0) > 0.0, a.trade_out

    # 商船到港也按目的港缺口装货，不会把已满足的口粮再塞过去。
    b.stock["food"] = 7000.0
    b.stock["ore"] = 0.0
    a.stock["ore"] = 100000.0
    for o in (a, b):
        o.trade_in = {rid: 0.0 for rid in _mod.COLONY_RES_ORDER}
        o.trade_out = {rid: 0.0 for rid in _mod.COLONY_RES_ORDER}
    g._freighter_deliver(None, b, a)
    assert b.trade_in.get("ore", 0.0) > 0.0, b.trade_in
    assert b.trade_in.get("food", 0.0) == 0.0, b.trade_in
    print("[trade] ok  需求进口 / 余量出口 / 商船按缺口卸货")


def test_save_roundtrip(mod):
    c = mod.Colony(mod.Vector2(0, 0), "存档", [])
    for i, rid in enumerate(mod.COLONY_RES_ORDER):
        c.stock[rid] = float(i + 1)
    c.production = {"refining": {"ratio": 0.5, "missing": ["ore"],
                                 "variants": [0.5, 0.0],
                                 "processing": True, "batches": 300.0,
                                 "max_batches": 1300.0,
                                 "produced": {"metal": 900.0}}}
    c.living = 0.6
    c.goods_sat = 0.5
    c.short_luxury = True
    c.patrol_fuel_ratio = 0.75
    d = c.to_dict()
    json.dumps(d, ensure_ascii=False)       # 必须能直接写入 savegame JSON
    c2 = mod.Colony.from_dict(d)
    for rid in mod.COLONY_RES_ORDER:
        assert abs(c2.stock[rid] - c.stock[rid]) < 1e-9, (rid, c2.stock[rid], c.stock[rid])
    assert c2.production["refining"]["variants"] == [0.5, 0.0]
    assert c2.production["refining"]["processing"] is True
    assert abs(c2.production["refining"]["produced"]["metal"] - 900.0) < 1e-9
    assert abs(c2.living - 0.6) < 1e-6 and c2.short_luxury
    assert abs(c2.patrol_fuel_ratio - 0.75) < 1e-6
    print("[save] ok  14 种库存 / 生产状态 / 生活水平可随殖民地存档往返")


def test_ui_smoke(mod):
    _mod, g = new_game()
    c = add_colony(g, _mod, "界面", pos=(0, 0))
    c.dev = 4
    c.pop = 900.0
    for fid in ("mining", "farming", "refining", "light_industry",
                "heavy_industry", "fuel_production", "patrol", "station"):
        c.facilities[fid] = 1
    for rid in _mod.COLONY_RES_ORDER:
        c.stock[rid] = 32.0
    g.colony_production_tick(c)
    g.open_colony()
    g._colony_open_detail(c)
    g.draw(_mod.screen)
    # 设施详情逐个绘制，覆盖替代配方与无产出需求配方。
    for fid in ("refining", "patrol", "station", "heavy_industry", "population"):
        g.colony_sel = fid
        g.draw(_mod.screen)
    g.close_colony()
    print("[ui] ok  14 种库存与全部新配方可绘制")


def main():
    mod, g = new_game()
    test_goods_and_icons(mod)
    test_production_chain(mod, g)
    test_condition_yields(mod, g)
    test_upkeep_and_fuel(mod, g)
    test_population_demands_and_living(mod)
    test_heavy_machinery_bonus(mod, g)
    test_heavy_weapons_bonus(mod)
    test_colony_self_defense(mod)
    test_colony_trade(mod)
    test_save_roundtrip(mod)
    test_ui_smoke(mod)
    print("colony economy test passed")


if __name__ == "__main__":
    main()
