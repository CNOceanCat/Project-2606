"""单局科研系统回归测试。

覆盖：实验室产出/补给不足减产、研究队列计时与自动研究暂停/续研、
可移除研究中项目并保留进度、理论对商店升级的限制、蓝图解锁装备、
玩家增益与模块化船坞 OP 实时结算、新三页签科研界面、存档兼容。

全部使用临时存档，不触碰玩家真实进度。

用法：python tools/research_test.py
"""
import atexit
import copy
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402


def approx(a, b, tol=1e-6):
    return abs(float(a) - float(b)) <= tol


def main():
    mod = load_module()
    pygame = mod.pygame
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    tmp_save = os.path.join(root, "_tmp_research_test_save.json")
    orig_save = mod.SAVE_FILE
    mod.SAVE_FILE = tmp_save

    def cleanup():
        mod.SAVE_FILE = orig_save
        try:
            os.remove(tmp_save)
        except OSError:
            pass

    atexit.register(cleanup)

    def read_save():
        with open(tmp_save, "r", encoding="utf-8") as f:
            return json.load(f)

    def write_save(data):
        with open(tmp_save, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.enemies.clear()
    g.read_move_input = lambda: mod.Vector2(0, 0)

    def set_research(done=(), queue=None, paused=None, data=1000.0,
                     auto=True, running=True):
        """把科研状态拨到指定值，并同步玩家科研增益/OP。"""
        g.research_done = set(done)
        g.research_queue = [dict(e) for e in (queue or [])]
        g.research_paused = dict(paused or {})
        g.research_data = float(data)
        g.research_auto = bool(auto)
        g.research_running = bool(running)
        g._research_last_click = (None, 0.0)
        g.sync_research_effects(force=True)

    # ---- 1. 初始状态与配置 ----
    assert g.research_data == 0.0 and not g.research_done and not g.research_queue
    assert g.research_auto is True and g.research_running is True
    assert g.research_paused == {}
    assert "laboratory" in mod.COLONY_CFG["facilities"]
    assert not mod.COLONY_CFG["facilities"]["laboratory"].get("income"), \
        "实验室只产出数据，不应额外产出金币"
    assert "supplies" in mod.COLONY_RES_ORDER, "实验室补给消耗需要出现在资源顺序中"
    tabs = mod.RESEARCH_TAB_IDS
    assert len(mod.RESEARCH_IDS) == 37
    assert len(tabs["theory"]) == 12 and len(tabs["applied"]) == 20 \
        and len(tabs["equipment"]) == 5
    assert set(tabs["theory"]) | set(tabs["applied"]) | set(tabs["equipment"]) \
        == set(mod.RESEARCH_IDS)
    assert len(mod.UPGRADE_BASE_CAPS) == 16 and "heal" not in mod.UPGRADE_BASE_CAPS
    bp_ids = set(tabs["equipment"])
    gear = [gid for nid in bp_ids for gid in mod.RESEARCH_NODES[nid].get("unlocks", [])]
    assert len(gear) == len(set(gear)) == 10, gear
    shop_by_id = {it["id"]: it for it in mod.SHOP_CFG["items"]}
    for gid in gear:
        it = shop_by_id.get(gid)
        assert it is not None and it.get("blueprint") in bp_ids, gid
        assert mod.TEXTS["shop_items"].get(gid, {}).get("name"), gid
    print("[init] ok")

    # ---- 2. 实验室建造：需要殖民地、消耗资金并进入施工 ----
    c = mod.Colony(mod.Vector2(2400.0, 2000.0), "LABCOL", [])
    c.dev = 3
    c.hp = c.max_hp
    g.colonies.append(c)
    g.player.gold = 100000
    gold0 = g.player.gold
    assert g.build_facility("laboratory", c), "实验室无法排入施工"
    assert c.facilities.get("laboratory", 0) == 0
    assert g.player.gold < gold0
    assert c.facility_construction("laboratory") is not None
    for _ in range(1000):
        if c.facility_construction("laboratory") is None:
            break
        g.update_colony_construction(10.0)
    assert c.facilities.get("laboratory", 0) == 1, "实验室施工未完成"
    print("[build] ok")

    # ---- 3. 实验室产出：消耗补给 -> 全殖民地共享的数据 ----
    g.research_data = 0.0
    g.research_done = set()
    c.stock["supplies"] = 800.0
    g.colony_laboratory_tick(c)
    assert approx(g.research_data, 8.0), g.research_data
    assert approx(c.stock["supplies"], 0.0), c.stock["supplies"]
    assert approx(c.production["laboratory"]["ratio"], 1.0)
    g.research_data = 0.0
    c.stock["supplies"] = 800.0
    g.colony_production_tick(c)
    assert g.research_data > 0.0, "colony_production_tick 未调用实验室结算"
    g.research_data = 0.0
    c.stock["supplies"] = 400.0
    g.colony_laboratory_tick(c)
    assert approx(c.stock["supplies"], 0.0)
    assert approx(g.research_data, 4.0), g.research_data
    assert approx(c.production["laboratory"]["ratio"], 0.5)
    assert c.production["laboratory"]["missing"] == ["supplies"]
    g.research_data = 0.0
    c.lost = True
    c.stock["supplies"] = 100.0
    g.colony_laboratory_tick(c)
    assert g.research_data == 0.0 and c.stock["supplies"] == 100.0
    c.lost = False
    g.open_colony()
    g._colony_open_detail(c)
    g.colony_sel = "laboratory"
    g.draw(mod.screen)
    g.close_colony()
    print("[lab] ok")

    # ---- 4. 研究队列：移除保留进度、自动研究暂停/续研、重排、无自动补项 ----
    set_research(data=1000.0)
    assert not g.research_enqueue("rail_prefab"), "前置未完成时不应能研究"
    assert g.research_data == 1000.0
    assert g.research_enqueue("standard")
    standard_cost = float(mod.RESEARCH_NODES["standard"]["cost"])
    assert approx(g.research_data, 1000.0 - standard_cost)
    assert g.research_node_state("standard") == "active"
    assert g.research_node_state("rail_prefab") == "locked"
    g.update_research(5.0)
    assert approx(g.research_queue[0]["remaining"], 15.0)
    data_before = g.research_data
    # 用户确认：正在研究的项目可以移除，但保留进度且不退数据。
    assert g.research_cancel_waiting("standard"), "正在研究的项目现在应可移除"
    assert approx(g.research_data, data_before), "移除研究中项目不退款"
    assert not g.research_queue
    assert g.research_node_state("standard") == "paused"
    assert approx(g.research_paused["standard"], 15.0)
    # 再次入队从原进度继续，不重复扣数据。
    assert g.research_enqueue("standard")
    assert approx(g.research_data, data_before)
    assert approx(g.research_queue[0]["remaining"], 15.0)
    g.update_research(15.0)
    assert "standard" in g.research_done and not g.research_queue
    assert g.research_node_state("rail_prefab") == "available"
    assert not g.research_queue, "队列清空后不应自动补入新项目"

    # 等待中的项目移除：全额返还。
    assert g.research_enqueue("rail_prefab")
    assert g.research_enqueue("colonial_academy")
    assert [e["id"] for e in g.research_queue] == ["rail_prefab", "colonial_academy"]
    data_before = g.research_data
    colonial_cost = float(mod.RESEARCH_NODES["colonial_academy"]["cost"])
    assert g.research_cancel_waiting("colonial_academy")
    assert approx(g.research_data, data_before + colonial_cost)
    assert [e["id"] for e in g.research_queue] == ["rail_prefab"]
    assert g.research_enqueue("colonial_academy")
    # 大 dt 会依次完成队列中的多个项目。
    g.update_research(1000.0)
    assert {"standard", "rail_prefab", "colonial_academy"} <= g.research_done
    assert not g.research_queue

    # 自动研究只推进现有队列；关闭后在完成处暂停，等待续研。
    set_research(done={"standard"}, auto=False)
    assert g.research_enqueue("rail_prefab")
    assert g.research_enqueue("colonial_academy")
    g.update_research(1000.0)
    assert "rail_prefab" in g.research_done
    assert "colonial_academy" not in g.research_done
    assert [e["id"] for e in g.research_queue] == ["colonial_academy"]
    assert g.research_running is False
    assert g.research_node_state("colonial_academy") == "queued"
    remaining = g.research_queue[0]["remaining"]
    g.update_research(75.0)
    assert approx(g.research_queue[0]["remaining"], remaining), "暂停时不应推进队列"
    assert g._research_continue_queue()
    assert g.research_running is True
    g.update_research(1000.0)
    assert "colonial_academy" in g.research_done and not g.research_queue

    # 重排队列：正在研究的首项固定，等待项可改顺序。
    set_research(done={"standard", "rail_prefab", "colonial_academy"})
    ordered = ("efficient_production", "pop_management", "research_collab")
    for nid in ordered:
        assert g.research_node_state(nid) == "available", nid
        assert g.research_enqueue(nid), nid
    assert g._research_reorder_queue("research_collab", 1)
    assert [e["id"] for e in g.research_queue] == [
        "efficient_production", "research_collab", "pop_management"]
    assert not g._research_reorder_queue("efficient_production", 3)
    g.update_research(1000.0)
    assert set(ordered) <= g.research_done and not g.research_queue
    print("[queue] ok")

    # ---- 5. 科技效果真实接入既有系统 ----
    set_research(data=1000.0)
    c.facilities["population"] = 1
    c.pop = 100.0
    c.famine = False
    c.unrest = False
    c.living = 0.6
    c.accessibility = 1.0
    c.stability = 1.0
    g.colony_recompute_stats(c)
    base_time = g.facility_construction_time("laboratory", c)
    base_cost = g.facility_cost("laboratory", c)
    base_dev = g.colony_development_time(c)
    base_industry = g.colony_industry_efficiency(c, "light_industry")
    base_lab = g.research_lab_data(1)
    base_goods = g.colony_pop_demands(c)["goods"]
    base_growth = g.colony_pop_growth(c)[0]
    assert base_growth > 0, base_growth

    g.research_done = {"rail_prefab"}
    assert approx(g.facility_construction_time("laboratory", c), base_time * 0.90)
    assert approx(g.colony_development_time(c), base_dev * 0.90)
    g.research_done = {"orbital_industry"}
    assert approx(g.facility_cost("laboratory", c), base_cost * 0.85, 1.0)
    g.research_done = {"colonial_academy", "efficient_production",
                       "pop_management", "livelihood"}
    assert approx(g.colony_industry_efficiency(c, "light_industry"), base_industry * 1.15)
    assert approx(g.research_lab_data(1), base_lab * 1.25)
    assert approx(g.colony_pop_demands(c)["goods"], base_goods * 0.85)
    assert approx(g.colony_pop_growth(c)[0], base_growth * 1.10, 1e-4)
    # 新增增益科技：科研协作 / 工业自动化 / 殖民管理
    g.research_done.add("research_collab")
    g.research_done.add("industrial_auto")
    g.research_done.add("colony_admin")
    assert approx(g.research_lab_data(1), base_lab * 1.40)
    assert approx(g.colony_industry_efficiency(c, "light_industry"), base_industry * 1.25)
    assert approx(g.colony_pop_growth(c)[0], base_growth * 1.20, 1e-4)
    # 三阶应用科技：智能工厂 / 轨道农业
    g.research_done.add("smart_factory")
    g.research_done.add("orbital_farming")
    assert approx(g.colony_industry_efficiency(c, "light_industry"), base_industry * 1.35)
    assert approx(g.colony_pop_demands(c)["goods"], base_goods * 0.75)

    # 玩家战斗科技实时加成。
    set_research()
    p = g.player
    base_ballistic_dmg = p.ballistic_damage_mult
    base_ballistic_cd = p.ballistic_cd_mult
    base_lpc_dmg = p.lpc_damage_mult
    base_shield_regen = p.shield_regen
    base_armor = p.armor
    base_cr_decay = p.cr_decay_mult
    g.research_done = {"fire_control", "rapid_reload", "fighter_control",
                       "shield_flow", "armor_craft", "readiness_drill"}
    g.sync_research_effects(force=True)
    assert approx(p.ballistic_damage_mult, base_ballistic_dmg * 1.05)
    assert approx(p.ballistic_cd_mult, base_ballistic_cd * (1.0 / 1.05))
    assert approx(p.lpc_damage_mult, base_lpc_dmg * 1.08)
    assert approx(p.shield_regen, base_shield_regen * 1.10)
    assert approx(p.armor, base_armor + 6.0)
    assert approx(p.cr_decay_mult, base_cr_decay * 0.90)

    # 模块化船坞：+2 OP 由科研状态实时结算，旧存档不重复加。
    set_research(done={"standard", "rail_prefab", "efficient_production"})
    assert p.research_op_applied == 0
    max_op0 = p.max_op
    g.research_complete("modular_shipyard")
    assert p.max_op == max_op0 + 2, (max_op0, p.max_op)
    g.research_done.discard("modular_shipyard")
    g.sync_research_effects(force=True)
    assert p.max_op == max_op0
    # 模拟旧存档：max_op 已含 +2，但没有 research_op_applied 字段。
    p.research_op_applied = None
    p.max_op = max_op0 + 2
    g.research_done.add("modular_shipyard")
    g.sync_research_effects(force=True)
    assert p.max_op == max_op0 + 2, "旧存档不应重复增加 OP"
    assert p.research_op_applied == 2
    print("[effects] ok")

    # ---- 6. 理论限制与蓝图商店 ----
    g.production_queue = []
    set_research()
    p.shop_purchases.pop("hp_up", None)
    assert g.research_upgrade_cap("heal") is None
    for item_id, base_cap in mod.UPGRADE_BASE_CAPS.items():
        assert g.research_upgrade_cap(item_id) == base_cap, item_id
    hp_item = g.shop_item_by_id("hp_up")
    p.shop_purchases["hp_up"] = 4
    assert g.item_maxed(hp_item), "无理论时 hp_up 应卡在 4 级"
    g.research_done = {"survival_theory"}
    g.sync_research_effects(force=True)
    assert g.research_upgrade_cap("hp_up") == 7
    assert not g.item_maxed(hp_item)
    g.research_done.add("survival_theory_ii")
    g.sync_research_effects(force=True)
    assert g.research_upgrade_cap("hp_up") == 10
    assert g.research_upgrade_cap("shield_regen") == 6
    assert g.research_next_cap_node("hp_up")["id"] == "survival_theory_iii"
    g.research_done.add("survival_theory_iii")
    g.sync_research_effects(force=True)
    assert g.research_upgrade_cap("hp_up") == 13
    assert g.research_upgrade_cap("shield_regen") == 8
    assert g.research_upgrade_cap("armor_up") == 10
    assert g.research_next_cap_node("hp_up") is None
    # 旧存档已有超过当前理论上限的等级：保留等级，但暂时不能再买。
    set_research()
    p.shop_purchases["hp_up"] = 9
    assert g.item_maxed(hp_item), "旧档超上限的等级应被保留"
    assert g.research_upgrade_cap("hp_up") == 4
    g.research_done = {"survival_theory"}
    g.sync_research_effects(force=True)
    assert g.item_maxed(hp_item), "旧档 9 级 > 一阶 7 级，仍不能买"
    g.research_done.add("survival_theory_ii")
    g.sync_research_effects(force=True)
    assert not g.item_maxed(hp_item), "升到 10 级上限后可以继续买到 10 级"
    assert p.shop_purchases["hp_up"] == 9
    # 不在 16 项内的升级不受理论限制。
    heal_item = g.shop_item_by_id("heal")
    p.shop_purchases["heal"] = 10
    assert not g.item_maxed(heal_item)
    # 下一理论提示。
    set_research()
    p.shop_purchases.pop("hp_up", None)
    assert g.research_next_cap_node("hp_up")["id"] == "survival_theory"

    # 蓝图未完成 -> 锁定且不扣钱；完成后可生产。
    set_research()
    g.production_queue = []
    p.gold = 100000
    locked_item = g.shop_item_by_id("decree_railgun")
    assert g.item_blueprint_locked(locked_item)
    gold_before = p.gold
    assert not g.enqueue_production(locked_item)
    assert p.gold == gold_before and not g.production_queue
    g.research_done = {"bp_ballistics"}
    g.sync_research_effects(force=True)
    assert not g.item_blueprint_locked(locked_item)
    assert g.enqueue_production(locked_item)
    assert [o["item"] for o in g.production_queue] == ["decree_railgun"]
    assert p.gold < gold_before
    # 所有 10 件新装备都能被对应蓝图解锁。
    for gid in gear:
        it = shop_by_id[gid]
        assert (it.get("blueprint") in mod.RESEARCH_NODES), gid
    print("[caps] ok")
    print("[blueprints] ok")

    # 商店 UI 冒烟：新蓝图锁定卡片和老商品都能在分组/子页下绘制。
    g.production_queue = []
    g.state = "playing"
    g.open_shop()
    for gi, (_group, subs) in enumerate(g.SHOP_GROUPS):
        for si in range(len(subs)):
            g.shop_tab = gi
            g.shop_sub = si
            g.shop_sel = 0
            g.shop_scroll = 0
            g.draw(mod.screen)
    g.close_shop()
    print("[shop-ui] ok")

    # ---- 7. 科研界面：三页签、单击/双击、按钮、X 移除、自动开关、搜索 ----
    set_research(data=1000.0)
    g.state = "playing"
    g.research_tab = "applied"
    g.research_search = ""
    g.research_search_focus = False
    g.research_sel = "standard"
    g._research_last_click = (None, 0.0)
    assert g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
    assert g.state == "research"
    g.draw(mod.screen)
    assert [k for k, _r in g.research_tab_rects] == ["theory", "applied", "equipment"]
    assert g.research_tab == "applied"
    assert set(dict(g.research_node_rects)) == set(tabs["applied"])
    assert g.research_btn_rect.w > 0
    assert g.research_close_rect.w > 0

    # 单击选中，双击（0.4s 内）让可用项入队。
    g._research_last_click = (None, 0.0)
    rect = dict(g.research_node_rects)["standard"]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=rect.center))
    assert g.research_sel == "standard"
    assert not g.research_queue, "第一次点击只应选中"
    # 用连续两次点击的真实事件路径模拟双击。
    rect = dict(g.research_node_rects)["standard"]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=rect.center))
    assert g.research_queue and g.research_queue[0]["id"] == "standard"
    gg_done_expected = 1000.0 - standard_cost
    assert approx(g.research_data, gg_done_expected)
    g.update_research(1000.0)
    assert "standard" in g.research_done and not g.research_queue

    # 选择 rail_prefab 后点“开始研究”按钮。
    g.draw(mod.screen)
    rail_rect = dict(g.research_node_rects)["rail_prefab"]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=rail_rect.center))
    assert g.research_sel == "rail_prefab"
    g.draw(mod.screen)
    btn = g.research_btn_rect.copy()
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=btn.center))
    assert [e["id"] for e in g.research_queue] == ["rail_prefab"]
    # 再选择一个可用项加入队列。
    g.draw(mod.screen)
    colonial_rect = dict(g.research_node_rects)["colonial_academy"]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=colonial_rect.center))
    g.draw(mod.screen)
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=g.research_btn_rect.center))
    assert [e["id"] for e in g.research_queue] == ["rail_prefab", "colonial_academy"]
    assert g.research_auto is True and g.research_running is True

    # 关闭自动研究：只影响完成后的自动接续，不应立刻中止当前项目。
    g.draw(mod.screen)
    auto_rect = g.research_auto_rect.copy()
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=auto_rect.center))
    assert g.research_auto is False
    assert g.research_running is True

    # 自动研究关闭时从队列 X 移除正在研究的项目：不退数据、保留进度、队列暂停。
    data_before = g.research_data
    g.draw(mod.screen)
    rem_rect = g.research_queue_remove_rects[0]
    assert rem_rect is not None
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=rem_rect.center))
    assert approx(g.research_data, data_before), "UI 移除研究中项目不应退款"
    assert [e["id"] for e in g.research_queue] == ["colonial_academy"]
    assert g.research_running is False
    assert g.research_node_state("rail_prefab") == "paused"
    assert approx(g.research_paused["rail_prefab"],
                  float(mod.RESEARCH_NODES["rail_prefab"]["time"]))
    g.draw(mod.screen)
    assert g.research_continue_rect.w > 0
    cont_rect = g.research_continue_rect.copy()
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=cont_rect.center))
    assert g.research_running is True
    g.update_research(1000.0)
    assert "colonial_academy" in g.research_done and not g.research_queue

    # 搜索框使用 TEXTINPUT；Esc 只退出输入；切换页签会清空搜索。
    g.draw(mod.screen)
    search_rect = g.research_search_rect.copy()
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=search_rect.center))
    assert g.research_search_focus is True
    g.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="rail"))
    assert g.research_search == "rail"
    assert g.research_sel == "rail_prefab"
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.research_search_focus is False and g.state == "research"
    g.draw(mod.screen)
    theory_tab = dict(g.research_tab_rects)["theory"]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=theory_tab.center))
    assert g.research_tab == "theory"
    assert g.research_search == ""
    g.draw(mod.screen)
    assert set(dict(g.research_node_rects)) == set(tabs["theory"])
    equip_tab = dict(g.research_tab_rects)["equipment"]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=equip_tab.center))
    assert g.research_tab == "equipment"
    g.draw(mod.screen)
    assert set(dict(g.research_node_rects)) == set(tabs["equipment"])
    bp_rect = dict(g.research_node_rects)["bp_ballistics"]
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=bp_rect.center))
    assert g.research_sel == "bp_ballistics"
    g.draw(mod.screen)  # 绘制蓝图解锁列表中的装备图标与名称
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert g.state == "playing"

    # 关闭按钮与右键都能关闭。
    assert g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
    assert g.state == "research"
    g.draw(mod.screen)
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                      pos=g.research_close_rect.center))
    assert g.state == "playing"
    assert g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3,
                                      pos=(400, 300)))
    assert g.state == "playing"
    print("[ui] ok")

    # ---- 8. 存档：新字段、旧存档默认值、旧 OP 存档迁移 ----
    g.state = "playing"
    set_research(done={"standard", "survival_theory", "bp_ballistics",
                       "research_collab", "fire_control"},
                 queue=[{"id": "rail_prefab", "remaining": 33.5},
                        {"id": "colonial_academy", "remaining": 50.0}],
                 paused={"rapid_reload": 42.0}, data=321.5,
                 auto=False, running=False)
    assert g.save_game(silent=True)
    saved = read_save()
    sr = saved["research"]
    assert sr["auto"] is False and sr["running"] is False
    assert sr["paused"]["rapid_reload"] == 42.0
    assert sr["data"] == 321.5
    assert set(sr["done"]) == {"standard", "survival_theory", "bp_ballistics",
                               "research_collab", "fire_control"}
    # 破坏当前状态后读档，确认自动/运行/暂停/队列均恢复。
    g.research_auto = True
    g.research_running = True
    g.research_paused = {}
    g.research_data = 0.0
    g.research_queue = []
    g.research_done = set()
    assert g.load_game()
    assert g.research_auto is False and g.research_running is False
    assert approx(g.research_data, 321.5)
    assert [e["id"] for e in g.research_queue] == ["rail_prefab", "colonial_academy"]
    assert approx(g.research_queue[0]["remaining"], 33.5)
    assert g.research_node_state("rail_prefab") == "queued"
    assert g.research_node_state("rapid_reload") == "paused"

    # 旧存档缺少 auto/running/paused：默认自动研究开启、队列运行、无暂停项。
    old = copy.deepcopy(saved)
    for _key in ("auto", "running", "paused"):
        old["research"].pop(_key, None)
    write_save(old)
    assert g.load_game()
    assert g.research_auto is True and g.research_running is True
    assert g.research_paused == {}
    assert [e["id"] for e in g.research_queue] == ["rail_prefab", "colonial_academy"]

    # 更旧的存档完全没有 research 字段：保持新局默认值。
    old = copy.deepcopy(saved)
    old.pop("research", None)
    write_save(old)
    assert g.load_game()
    assert g.research_data == 0.0 and not g.research_done and not g.research_queue
    assert g.research_auto is True and g.research_running is True
    assert g.research_paused == {}

    # 旧存档 max_op 已含模块化船坞 +2，但没有 research_op_applied：不能重复加。
    set_research(done={"standard", "rail_prefab", "efficient_production",
                       "modular_shipyard"},
                 queue=[], paused={}, data=50.0, auto=True, running=True)
    max_op_with_bonus = g.player.max_op
    assert g.player.research_op_applied == 2
    g.state = "playing"
    assert g.save_game(silent=True)
    legacy = read_save()
    assert legacy["player"].pop("research_op_applied", None) == 2
    write_save(legacy)
    g.player.research_op_applied = None
    g.player.max_op = max_op_with_bonus - 2
    g.research_done = set()
    assert g.load_game()
    assert g.player.max_op == max_op_with_bonus, "旧存档不应重复增加模块化船坞 OP"
    assert g.player.research_op_applied == 2
    print("[save] ok")


if __name__ == "__main__":
    main()
