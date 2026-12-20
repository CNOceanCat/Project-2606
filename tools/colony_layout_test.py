"""殖民地行政区 / 外围小聚落 / 产业等级布局回归测试。

检查：
  1. 加权 Voronoi 行政区互不重叠，相邻区边界贴合；
  2. 行政区色块轮廓明显不规则；
  3. 小聚落按迷你殖民地布局生成，连接路为弯折链路，带同类型微型工业；
  4. 缩远后聚落不会整片消失（只让细节让位于色块）；
  5. 产业随等级放大且互不重叠；
  6. 相邻殖民地的城区贴图沿行政区边界裁剪，不互相覆盖。
"""
import math
import os
import random
import sys

import pygame

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PROJECT2606_HEADLESS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke_test import load_module  # noqa: E402

FIDS = ("farming", "mining", "refining", "heavy_industry", "light_industry",
        "fuel_production", "spaceport", "patrol", "station")


def point_seg_dist(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    wx, wy = p[0] - a[0], p[1] - a[1]
    ll = vx * vx + vy * vy
    if ll < 1e-12:
        return math.hypot(wx, wy)
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / ll))
    return math.hypot(p[0] - (a[0] + vx * t), p[1] - (a[1] + vy * t))


def point_poly_dist(p, poly):
    return min(point_seg_dist(p, poly[i], poly[(i + 1) % len(poly)])
               for i in range(len(poly)))


def add_colony(g, pos, name, dev, pop, facilities):
    site = g._make_colony_site(mod.Vector2(pos))
    site.name = name
    site.surveyed = True
    g.sites.append(site)
    g.player.pos = site.pos.copy()
    assert g.found_colony(site), "建立殖民地失败"
    c = g.colonies[-1]
    c.dev = dev
    c.pop = float(pop)
    for f in facilities:
        c.facilities[f] = 1
    g.colony_recompute_stats(c)
    c.hp = c.max_hp
    c.shield = c.max_shield
    return c


def main():
    global mod
    mod = load_module()
    g = mod.Game()
    g.start_new_game()
    g.dev.god_mode = True
    g.enemies.clear()
    g.sites.clear()
    g.player.gold = 99999999
    g.read_move_input = lambda: mod.Vector2(0, 0)

    a = add_colony(g, (0, 0), "白鸦", 5, 2300, FIDS)
    b = add_colony(g, (1400, 0), "灰烬湾", 4, 700,
                   ("farming", "mining", "light_industry", "refining"))
    g.recompute_colony_links()
    g.enemies.clear()

    # ---------- 行政区：不重叠 + 相邻贴合 ----------
    polys = g._colony_territory_polygons()
    pa, pb = polys[a.uid], polys[b.uid]
    nseg = mod.COLONY_TERRITORY_CFG["segments"]
    assert len(pa) == nseg and len(pb) == nseg
    rng = random.Random(2606)
    overlap = 0
    for _ in range(5000):
        x = rng.uniform(-1500, 2600)
        y = rng.uniform(-1500, 1500)
        if mod.point_in_polygon(x, y, pa) and mod.point_in_polygon(x, y, pb):
            overlap += 1
    assert overlap == 0, "相邻行政区不应重叠：%d" % overlap
    # 两区心连线上的加权平分点应同时落近两区边界
    d = a.pos.distance_to(b.pos)
    ra = g._colony_influence_radius(a)
    rb = g._colony_influence_radius(b)
    delta = max(-0.9 * d * d, min(0.9 * d * d,
                mod.COLONY_TERRITORY_CFG["weight_scale"] * (ra - rb)))
    tmid = (d * d + delta) / (2.0 * d)
    midp = (a.pos.x + tmid, a.pos.y)
    # 所有行政区共享同一套域扭曲；先把原始平分点映射到扭曲后的位置。
    mean_r = sum(g._colony_influence_radius(cc) for cc in g.colonies) / len(g.colonies)
    amp = mod.COLONY_TERRITORY_CFG["warp_amp"] * mean_r
    wdx, wdy = g._territory_warp_offset(midp[0], midp[1])
    wmid = (midp[0] + wdx * amp, midp[1] + wdy * amp)
    assert point_poly_dist(wmid, pa) < 4.0, "A 区边界没有贴合平分线"
    assert point_poly_dist(wmid, pb) < 4.0, "B 区边界没有贴合平分线"
    # 两中心连线上 A / B 两区应连续覆盖，不应出现缝隙
    line_gaps = 0
    for k in range(1, 200):
        tt = d * k / 200.0
        pt = (a.pos.x + tt, a.pos.y)
        if not mod.point_in_polygon(pt[0], pt[1], pa) \
                and not mod.point_in_polygon(pt[0], pt[1], pb):
            line_gaps += 1
    assert line_gaps == 0, "相邻行政区之间出现 %d 个采样缝隙" % line_gaps
    # 单区外形应明显不规则（最大 / 最小半径、方向各向异性）
    radii = [math.hypot(px - a.pos.x, py - a.pos.y) for px, py in pa]
    assert max(radii) / max(1.0, min(radii)) > 1.10, "行政区轮廓过于规则"
    print("[territory] ok  %d 段边界，无重叠，贴合(域扭曲后的)平分线，轮廓不规则" % nseg)

    # ---------- 敌人刷新：生成点不能落在任何行政区色块内 ----------
    for c in (a, b):
        for ang in (0.0, 1.1, 2.7, 4.9):
            q = g.push_out_of_colony(
                c.pos + mod.Vector2(math.cos(ang), math.sin(ang)) * c.radius() * 0.45)
            assert not any(mod.point_in_polygon(q.x, q.y, poly)
                           for poly in polys.values()), \
                "敌人生成点仍在行政区 %s 内" % c.name
    q = g.push_out_of_colony(a.pos)
    assert not any(mod.point_in_polygon(q.x, q.y, poly)
                   for poly in polys.values()), "中心点没有被推出行政区"
    print("[spawn] ok  行政区内的敌人生成点会被推到所有辖区外")

    # ---------- 小聚落：与殖民地本体同构的迷你城区 + 环状肌理 ----------
    g.camera = a.pos.copy()
    g.player.camera_zoom = 1.0
    g.player.pos = a.pos + mod.Vector2(0, -2000)
    g.draw(mod.screen)
    lay = getattr(a, "_settlement_cache", (None, None))[1]
    assert lay is not None and lay["sites"], "没有生成小聚落"
    central = [s for s in lay["sites"] if s["kind"] == "central"]
    sats = [s for s in lay["sites"] if s["kind"] == "sat"]
    assert len(central) >= 2, len(central)
    assert sats, "没有生成附属小聚落"
    # 中心聚落比附属聚落更大；每个聚落都有本体的迷你城区与街区贴图
    assert max(s["su"] for s in central) > max(s["su"] for s in sats)
    for s in lay["sites"]:
        assert s.get("surface") is not None, "缺少聚落贴图"
        assert s["surface"].get_size() == (s["frad"] * 2, s["frad"] * 2)
        assert s["core"] >= 8 and s["ring"] > 0
    kinds = {r["kind"] for r in lay["roads"]}
    for k in ("link", "county", "stub", "branch"):
        assert k in kinds, "路网缺少 %s，现有 %s" % (k, kinds)
    # 与殖民地之间 / 聚落之间的连接路应是弯折链路，而不是直线
    for r in lay["roads"]:
        if r["kind"] in ("link", "county", "branch"):
            assert len(r["pts"]) > 2, r["kind"]
    # 小聚落带微型工业，且类型必须来自母殖民地已建产业
    for s in lay["sites"]:
        inds = s.get("industries") or []
        assert inds, "%s 聚落没有微型工业" % s["kind"]
        for ind in inds:
            assert ind[0] in FIDS, ind[0]
    # 聚落中心必须在自己的行政区里
    outside = 0
    for s in lay["sites"]:
        wx = a.pos.x + s["x"]
        wy = a.pos.y + s["y"]
        if not mod.point_in_polygon(wx, wy, pa):
            outside += 1
    assert outside == 0, "有 %d 个聚落越出行政区" % outside
    print("[settlement] ok  中心=%d 附属=%d 路=%d 全部带迷你城区/环状街区" % (
        len(central), len(sats), len(lay["roads"])))

    # ---------- 规模系数 / 人口门槛：人口不超过 2000 不生成小聚落 ----------
    assert g._colony_network_extra() >= 1
    _saved_colonies = g.colonies
    try:
        g.colonies = [object()] * 20
        assert g._colony_network_extra() == 19, "候选地可无限补充，殖民地数量档不应封顶"
    finally:
        g.colonies = _saved_colonies
    assert g._colony_meta_scale(a) > 1.0
    for f in mod.COLONY_FACILITY_ORDER:
        a.facilities[f] = 1
    a.pop = 2000.0
    g.player.camera_zoom = 1.0
    g.player.pos = a.pos + mod.Vector2(0, -2000)
    g.draw(mod.screen)
    assert not getattr(a, "_settlement_cache")[1]["sites"], \
        "人口 2000 时不应生成小聚落"
    a.pop = 2100.0
    g.draw(mod.screen)
    assert getattr(a, "_settlement_cache")[1]["sites"], \
        "人口超过 2000 后应重新生成小聚落"
    a.pop = 2300.0
    print("[meta] ok  殖民地数量档=%d（不封顶），规模系数=%.2f；人口<=2000 不生成、2100 生成" % (
        g._colony_network_extra(), g._colony_meta_scale(a)))

    # ---------- 远景 LOD：缩远后仍保留聚落（恢复常规产业配置，避免测试
    # 把全部战略设施都塞进一座殖民地、把主城撑得没有外围空间）----------
    for f in list(a.facilities):
        a.facilities[f] = 0
    for f in FIDS:
        a.facilities[f] = 1
    g.player.camera_zoom = 0.5
    g.player.pos = a.pos + mod.Vector2(0, -2000)
    g.draw(mod.screen)
    lay2 = getattr(a, "_settlement_cache", (None, None))[1]
    assert len(lay2["sites"]) > 0, "缩远后小聚落不应整片消失"
    print("[lod] ok  zoom=0.50 仍有 %d 个聚落 / %d 路" % (
        len(lay2["sites"]), len(lay2["roads"])))

    # ---------- 产业等级：体型随等级增长，且不同产业互不重叠 ----------
    for f in mod.COLONY_FACILITY_ORDER:
        a.facilities[f] = 5 if f == "ground_defense" else 3
    a.pop = 900.0
    g.colony_recompute_stats(a)
    a.hp = a.max_hp
    g.player.camera_zoom = 1.0
    g.player.pos = a.pos + mod.Vector2(0, -2000)
    g.draw(mod.screen)
    fc = getattr(a, "_facility_slot_cache", None)
    assert fc is not None, "没有生成产业布局缓存"
    slots = fc[1]
    pn = min(3.0, a.pop / 950.0)
    u = (9.5 + 12.5 * pn) * 1.0
    overlap = 0
    for i in range(len(slots)):
        for j in range(i + 1, len(slots)):
            sa, sb = slots[i], slots[j]
            ca, aa, hxa, hya = mod.Game._facility_box(sa[3], sa[2], sa[4], u)
            cb, ab, hxb, hyb = mod.Game._facility_box(sb[3], sb[2], sb[4], u)
            if mod.Game._obb_mtv(ca, aa, hxa, hya, cb, ab, hxb, hyb):
                overlap += 1
    assert overlap == 0, "有 %d 对产业地坪重叠" % overlap
    assert mod.Game._facility_growth(3) > mod.Game._facility_growth(1)
    assert mod.Game._facility_growth(5) > mod.Game._facility_growth(3)
    # 小幅人口增长不应重排产业（避免“工业在抖”）
    sig = tuple((round(sl[2], 5), round(sl[3], 3)) for sl in slots)
    a.pop += 1.0
    g.draw(mod.screen)
    slots2 = getattr(a, "_facility_slot_cache", (None, None))[1]
    assert tuple((round(sl[2], 5), round(sl[3], 3)) for sl in slots2) == sig, \
        "小幅人口增长不应重排产业（抖动）"
    # 居住区：必须包住全部工业，且半径随人口增加
    ind_outer = max(sl[3] + 3.85 * u * sl[4] for sl in slots)
    h1 = g._colony_housing_radius(a, u, slots)
    assert h1 >= ind_outer, "居住区没有包围工业：%.1f < %.1f" % (h1, ind_outer)
    u2 = (9.5 + 12.5 * min(3.0, 4000.0 / 950.0)) * 1.0
    h2 = g._colony_housing_radius(a, u2, slots)
    assert h2 > h1, "居住区半径没有随人口增长：%.1f -> %.1f" % (h1, h2)
    # 缩放不应改变居住区的世界尺寸（0.55 / 1.0 / 2.0 三个镜头档）
    zoom_h = []
    for zm in (0.55, 1.0, 2.0):
        g.camera = a.pos.copy()
        g.player.camera_zoom = zm
        g.player.pos = a.pos + mod.Vector2(0, -3000)
        g.draw(mod.screen)
        pnz = min(3.0, a.pop / 950.0)
        uu = (9.5 + 12.5 * pnz) * zm
        ssz = getattr(a, "_facility_slot_cache", (None, None))[1]
        zoom_h.append(g._colony_housing_radius(a, uu, ssz) / zm)
    assert max(zoom_h) / min(zoom_h) < 1.05, \
        "居住区世界半径随缩放变化：%s" % [round(v, 1) for v in zoom_h]
    print("[zoom] ok  居住区世界半径稳定：%s" % [round(v, 1) for v in zoom_h])
    print("[facility] ok  %d 个产业，等级放大 %s，重叠对=%d，居住区 %.0f >= 工业外沿 %.0f" % (
        len(slots), [(lv, round(mod.Game._facility_growth(lv), 2))
                     for lv in (1, 3, 5)], overlap, h1, ind_outer))
    # ---------- 调试指令：pop 修改殖民地人口 ----------
    g.console.run_text("pop 2500 1")
    assert abs(g.colonies[0].pop - 2500.0) < 1e-6, g.colonies[0].pop
    assert g.colonies[0].facilities["population"] == g.colonies[0].housing_level()
    g.console.run_text("pop +500 1")
    assert abs(g.colonies[0].pop - 3000.0) < 1e-6, g.colonies[0].pop
    g.console.run_text("pop 1900 2")
    assert abs(g.colonies[1].pop - 1900.0) < 1e-6, g.colonies[1].pop
    g.console.run_text("pop")
    assert any("殖民地人口" in line for _, line in g.console.log), "pop 无参数应列出人口"
    print("[pop] ok  pop 2500 / pop +500 / pop 1900 <序号> 均生效")

    # ---------- 多殖民地高人口：辖区超出旧拒止圈时仍要被推出 ----------
    for pos, name in (((3000, 0), "远星"), ((0, 1700), "北岭"),
                      ((1600, 1700), "旧港"), ((-1700, 700), "西荒"),
                      ((3000, 1800), "东原")):
        add_colony(g, pos, name, 5, 10000,
                   ("farming", "mining", "light_industry", "patrol", "station"))
    for cc in g.colonies:
        cc.pop = 10000.0
    polys2 = g._colony_territory_polygons()
    c0 = g.colonies[0]
    poly0 = polys2[c0.uid]
    limit = c0.radius() + mod.PATROL_CFG["denial_offset"] + 120.0
    maxr = max(math.hypot(px - c0.pos.x, py - c0.pos.y) for px, py in poly0)
    assert maxr > limit, "测试场景下辖区没有超出旧拒止圈：%.0f <= %.0f" % (maxr, limit)
    cand = None
    for deg in range(0, 360, 3):
        ang = math.radians(deg)
        for rr in range(int(limit) + 5, int(maxr) + 1, 5):
            x = c0.pos.x + math.cos(ang) * rr
            y = c0.pos.y + math.sin(ang) * rr
            if mod.point_in_polygon(x, y, poly0):
                cand = (x, y)
                break
        if cand is not None:
            break
    assert cand is not None, "找不到旧拒止圈内、辖区外的采样点"
    q = g.push_out_of_colony(mod.Vector2(cand))
    assert not any(mod.point_in_polygon(q.x, q.y, p) for p in polys2.values()), \
        "辖区超出旧拒止圈时，刷新点仍落在辖区内"
    g.player.pos = c0.pos.copy()
    before = len(g.enemies)
    g.spawn_enemy()
    g.spawn_patrol_squad(5)
    fresh = g.enemies[before:]
    assert fresh, "测试刷新没有生成敌人"
    assert not any(mod.point_in_polygon(e.pos.x, e.pos.y, p)
                   for e in fresh for p in polys2.values()), \
        "常规刷新生成的敌人落进了行政区"
    print("[spawn] ok  7 座高人口殖民地：辖区超出旧拒止圈的部分同样会推出刷新点")

    # ---------- 同城效应：相邻殖民地城区按各自行政区裁剪，互不覆盖 ----------
    # 七座殖民地都已调成 10000 人口；放大城区波瓣后，如果只按圆形范围绘制，
    # 城区贴图会互相压住。这里直接比较各城区贴图的 alpha 掩码。
    g.player.camera_zoom = 1.0
    g.player.pos = c0.pos + mod.Vector2(0, -3000)
    g.draw(mod.screen)
    masks = []
    for cc in g.colonies:
        cache = getattr(cc, "_fabric_cache", None)
        assert cache is not None, "缺少城区肌理缓存：%s" % cc.name
        masks.append((cc, pygame.mask.from_surface(cache[1], 1), cache[2]))
    fabric_overlaps = []
    for i in range(len(masks)):
        for j in range(i + 1, len(masks)):
            c1, m1, f1 = masks[i]
            c2, m2, f2 = masks[j]
            off = (int(round((c2.pos.x - c1.pos.x) * 1.0 + f1 - f2)),
                   int(round((c2.pos.y - c1.pos.y) * 1.0 + f1 - f2)))
            area = m1.overlap_area(m2, off)
            if area:
                fabric_overlaps.append((c1.name, c2.name, area))
    assert not fabric_overlaps, "城区贴图互相覆盖：%s" % fabric_overlaps
    print("[cityfit] ok  7 座高人口殖民地的城区贴图两两没有覆盖")

    print("colony layout test passed")


if __name__ == "__main__":
    main()
