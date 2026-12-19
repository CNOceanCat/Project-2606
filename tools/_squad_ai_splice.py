# -*- coding: utf-8 -*-
"""把 tools/_squad_ai_new.py 并入主文件（锚点插入，带幂等检查）。

用法：
    python tools/_squad_ai_splice.py --dry   # 只生成预览并编译检查
    python tools/_squad_ai_splice.py        # 写入主文件（先备份）
"""
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, "Project 2606 ver.0.1.py")
SRC = os.path.join(ROOT, "tools", "_squad_ai_new.py")
PREVIEW = os.path.join(ROOT, "tools", "_patched_preview.py")


def load_src():
    txt = open(SRC, encoding="utf-8").read()
    sep = "#  Game 上的小队方法（并入 Game 类）"
    i = txt.index(sep)
    core = txt[:txt.rindex("# ===", 0, i)].rstrip() + "\n"
    j = txt.index("def attach_squad", i)
    methods = txt[j:].rstrip() + "\n"
    return core, methods


def indent(txt):
    out = []
    for line in txt.splitlines():
        out.append(("    " + line) if line.strip() else "")
    return "\n".join(out) + "\n"


def sub(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"[FAIL] {label}: 期望 1 处，实际 {n} 处")
    return text.replace(old, new, 1)


MOV_OLD = '''                else:
                    d = target_pos - e.pos
                    if d.length_squared() > 1:
                        d.normalize_ip()
                        e.dash_cd -= dt
                        if (e.has_player_info and e.dash_cd <= 0
                                and e.pos.distance_to(p.pos) < BALANCE["dash_range"]):
                            e.dash_cd = random.uniform(BALANCE["dash_cd_min"], BALANCE["dash_cd_max"])
                            e.dash_dir = d.copy()
                            e.dashing = BALANCE["dash_duration"]
                        else:
                            e.pos += d * e.speed * speed_mult * dt'''

MOV_NEW = '''                else:
                    if (getattr(e, "ai_target", None) is not None
                            and getattr(e, "combat_target", None) is None):
                        target_pos = e.ai_target
                    d = target_pos - e.pos
                    dd = d.length()
                    if dd > 1:
                        d /= dd
                        e.dash_cd -= dt
                        squad_hold = (getattr(e, "ai_target", None) is not None
                                      and getattr(e, "combat_target", None) is None
                                      and dd < SQUAD_CFG["slot_reach"])
                        if squad_hold:
                            pass
                        elif (e.has_player_info and e.dash_cd <= 0
                                and e.pos.distance_to(p.pos) < BALANCE["dash_range"]):
                            e.dash_cd = random.uniform(BALANCE["dash_cd_min"], BALANCE["dash_cd_max"])
                            e.dash_dir = d.copy()
                            e.dashing = BALANCE["dash_duration"]
                        else:
                            smult = getattr(e, "ai_speed_mult", 1.0)
                            if getattr(e, "overrun", False):
                                smult = max(smult, SQUAD_CFG["overrun_speed"])
                            e.pos += d * e.speed * speed_mult * smult * dt
                    if getattr(e, "ai_sep", None) is not None:
                        e.pos += e.ai_sep * min(1.0, dt * 4.0)'''


def build(text):
    core, methods = load_src()

    if "SQUAD_CFG = {" in text:
        raise SystemExit("[FAIL] 已包含 SQUAD_CFG，疑似重复打补丁")

    anchor = "class Enemy(Entity):"
    if text.count(anchor) != 1:
        raise SystemExit("[FAIL] class Enemy 锚点不唯一")
    text = text.replace(anchor, core + "\n\n" + anchor, 1)

    anchor2 = '    def spawn_trooper(self, pos, key="normal"):'
    if text.count(anchor2) != 1:
        raise SystemExit("[FAIL] spawn_trooper 锚点不唯一")
    text = text.replace(anchor2, indent(methods) + "\n" + anchor2, 1)

    text = sub(text,
               "        self.update_enemies(dt); self.update_projectiles(dt); self.update_arty_shells(dt)",
               "        self.update_squads(dt)\n"
               "        self.update_enemies(dt); self.update_projectiles(dt); self.update_arty_shells(dt)",
               "update 调用")

    text = sub(text, MOV_OLD, MOV_NEW, "squad 移动分支")

    text = sub(text,
               '''                if any(tdist <= w.range for w in e.weapons):
                    e.ammo = max(0.0, e.ammo - dt)''',
               '''                if any(tdist <= w.range for w in e.weapons):
                    e.ammo = max(0.0, e.ammo - dt)
                    if e.ammo <= 0:
                        self.on_enemy_ammo_out(e)''',
               "弹药耗尽触发")

    text = sub(text,
               '''                    if getattr(pr, "vs_air", False) and getattr(e, "is_aircraft", False):
                        hit_dmg *= COMBAT_CFG["vs_air_damage_mult"]
                    self.damage_enemy(e, hit_dmg, shield_break=pr.shield_break,''',
               '''                    if getattr(pr, "vs_air", False) and getattr(e, "is_aircraft", False):
                        hit_dmg *= COMBAT_CFG["vs_air_damage_mult"]
                    blocker = self.cover_intercept(e, pr)
                    if blocker is not None:
                        e = blocker
                        hit_dmg *= (1.0 - SQUAD_CFG["cover_reduction"])
                    self.damage_enemy(e, hit_dmg, shield_break=pr.shield_break,''',
               "掩体挡弹")

    text = sub(text,
               '''            e.ammo = e.max_ammo
        self.enemies.append(e)
        return e''',
               '''            e.ammo = e.max_ammo
        self.enemies.append(e)
        self.attach_squad(e)
        return e''',
               "spawn_trooper 编队")

    text = sub(text,
               '''                e.ammo = e.max_ammo
            self.enemies.append(e)
            return e''',
               '''                e.ammo = e.max_ammo
            self.enemies.append(e)
            self.attach_squad(e)
            return e''',
               "spawn_enemy._finish 编队")

    text = sub(text,
               '''            e.fleet_id = fid
            e.anchor = anchor.copy()
            e.formation_role = "support" if kind in ("artillery", "s300") else "line"''',
               '''            e.fleet_id = fid
            e.anchor = anchor.copy()
            e.formation_role = "support" if kind in ("artillery", "s300") else "line"
            self.attach_squad(e, anchor, fid)''',
               "patrol 主力编队")

    text = sub(text,
               '''                e2.fleet_id = fid
                e2.anchor = pos2.copy()
                e2.formation_role = "skirmish"''',
               '''                e2.fleet_id = fid
                e2.anchor = pos2.copy()
                e2.formation_role = "skirmish"
                self.attach_squad(e2, anchor, fid)''',
               "patrol 散兵编队")

    text = sub(text,
               '''        self.fleet_seq = 0
        self.fleets = {}''',
               '''        self.fleet_seq = 0
        self.fleets = {}
        self.squads = []
        self._squad_seq = 0
        self.learn = {"t": 0.0, "dmg": {}, "dist_sum": 0.0, "dist_n": 0, "hits": 0,
                      "close_dmg": 0.0, "kills": 0,
                      "beliefs": {"kite": 0.5, "brawler": 0.0, "burst": 0.0},
                      "doctrine": ("SCREEN", "LINE"), "last_switch": -999.0, "version": 0}''',
               "reset_world 小队容器")

    text = sub(text,
               '''        real = compute_damage(dmg, armor_eff)
        e.hp -= real; e.flash = 0.12
        if e.hp <= 0: e.dead = True''',
               '''        real = compute_damage(dmg, armor_eff)
        e.hp -= real; e.flash = 0.12
        if e.hp <= 0: e.dead = True
        if by_player:
            self.learn_observe(e, real, dtype)''',
               "学习观测：HP 伤害")

    text = sub(text,
               '''            if sd < e.shield:
                e.shield -= sd; e.flash = 0.12; return''',
               '''            if sd < e.shield:
                e.shield -= sd; e.flash = 0.12
                if by_player:
                    self.learn_observe(e, sd, dtype)
                return''',
               "学习观测：护盾伤害")

    text = sub(text,
               "        self.draw_enemies(surf, cam, zoom, p)",
               "        self.draw_enemies(surf, cam, zoom, p)\n"
               "        self.draw_squad_debug(surf, cam, zoom)",
               "调试层绘制")

    return text


def main():
    dry = "--dry" in sys.argv
    text = open(MAIN, encoding="utf-8", newline="").read()
    crlf = "\r\n" in text[:2000]
    if crlf:
        text = text.replace("\r\n", "\n")
    out = build(text)
    if crlf:
        out = out.replace("\n", "\r\n")
    if dry:
        open(PREVIEW, "w", encoding="utf-8", newline="").write(out)
        print(f"[OK] 预览已写入 {PREVIEW}")
    else:
        bak = MAIN + ".bak_squad_" + time.strftime("%H%M%S")
        shutil.copy2(MAIN, bak)
        tmp = MAIN + ".tmp"
        open(tmp, "w", encoding="utf-8", newline="").write(out)
        os.replace(tmp, MAIN)
        print(f"[OK] 已写入主文件；备份 {bak}")


if __name__ == "__main__":
    main()
