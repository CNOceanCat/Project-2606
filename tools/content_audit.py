# -*- coding: utf-8 -*-
"""内容盘点工具（只读，不启动游戏）。

静态解析 `Project 2606 ver.0.1.py`，输出策划需要的三类事实：
  1. 内容池数量与分布（武器 / LPC / 船插 / 单位 / 殖民地 / 事件 / 商店 / 档案）
  2. 机制多样性（武器按 伤害类型 × 弹形 × 连发数 聚成多少"机制族"）
  3. 内容断链（商品落在未声明的商店分类等）

用法：
    python tools/content_audit.py            # 人读报告
    python tools/content_audit.py --json     # 机器可读（便于对比两次改动）

不依赖 pygame，不会 import 游戏本体（那边 import 就会开窗口）。
"""

import ast
import collections
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "Project 2606 ver.0.1.py")


# ----------------------------------------------------------------------
#  AST 读取层
# ----------------------------------------------------------------------
def load_tree(path):
    with io.open(path, encoding="utf-8") as f:
        return ast.parse(f.read())


def collect_assigns(tree):
    """顶层 `NAME = ...` 与 `NAME.update({...})` 都收进来。"""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out.setdefault(t.id, []).append(node.value)
        elif isinstance(node, ast.Expr):
            v = node.value
            if (isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute)
                    and v.func.attr == "update"):
                base = getattr(v.func.value, "id", None)
                if base:
                    out.setdefault("__upd__" + base, []).append(
                        v.args[0] if v.args else None)
    return out


def dict_items(node):
    if isinstance(node, ast.Dict):
        return [(k.value, v) for k, v in zip(node.keys, node.values)
                if isinstance(k, ast.Constant)]
    return []


def merged_dict(assigns, name):
    out = collections.OrderedDict()
    for n in assigns.get(name, []) + assigns.get("__upd__" + name, []):
        if n is not None:
            for k, v in dict_items(n):
                out[k] = v
    return out


def const(node, field, default=None):
    for k, v in dict_items(node):
        if k == field and isinstance(v, ast.Constant):
            return v.value
    return default


def literal(assigns, name):
    for n in assigns.get(name, []):
        try:
            return ast.literal_eval(n)
        except (ValueError, TypeError):
            continue
    return None


# ----------------------------------------------------------------------
#  盘点
# ----------------------------------------------------------------------
def audit():
    tree = load_tree(SRC)
    A = collect_assigns(tree)
    rep = collections.OrderedDict()

    # ---- 武器 ----
    cfg = merged_dict(A, "WEAPON_CFG")
    spec = merged_dict(A, "WEAPON_SPEC")
    weapons = {k: v for k, v in cfg.items()
               if isinstance(v, ast.Dict) and const(v, "damage") is not None}

    by_type = collections.Counter()
    by_size = collections.Counter()
    by_dtype = collections.Counter()
    shapes = collections.Counter()
    bursts = collections.Counter()
    families = collections.Counter()
    no_tags, no_spec = [], []
    for k, v in weapons.items():
        s = spec.get(k)
        if s is None:
            by_type["<无 SPEC>"] += 1
            no_spec.append(k)
        else:
            by_type[const(s, "type")] += 1
            by_size[const(s, "size")] += 1
        dt = const(v, "dtype")
        by_dtype[dt] += 1
        shapes[const(v, "bullet_shape", "无")] += 1
        bursts[const(v, "burst", 1)] += 1
        families[(dt, const(v, "bullet_shape", "无"), const(v, "burst", 1))] += 1
        if const(v, "tags") is None:
            no_tags.append(k)

    rep["weapons"] = collections.OrderedDict([
        ("total", len(weapons)),
        ("by_slot_type", dict(by_type)),
        ("by_size", dict(by_size)),
        ("by_dtype", {str(k): v for k, v in by_dtype.items()}),
        ("by_shape", dict(shapes)),
        ("by_burst", {str(k): v for k, v in sorted(bursts.items())}),
        ("mechanic_families", len(families)),
        ("families", {"%s/%s/burst%s" % k: v for k, v in
                      families.most_common()}),
        ("missing_tags", no_tags),
        ("missing_spec", no_spec),
        ("spec_without_cfg", [k for k in spec if k not in weapons]),
    ])

    # ---- 其它内容池 ----
    lpc = merged_dict(A, "LPC_CFG")
    rep["lpc"] = {"total": len(lpc),
                  "by_role": dict(collections.Counter(
                      const(v, "role") for v in lpc.values()))}

    hm = merged_dict(A, "HULLMOD_CFG")

    def _hm_has(node, key):
        return any(k == key for k, _ in dict_items(node))

    def _hm_effects(node):
        for k, v in dict_items(node):
            if k == "effects" and isinstance(v, (ast.List, ast.Tuple)):
                return len(v.elts)
        return 0

    rep["hullmod"] = {
        "total": len(hm),
        "with_effects": sum(1 for v in hm.values() if _hm_effects(v)),
        "with_flags": sum(1 for v in hm.values() if _hm_has(v, "flags")),
        "flags_only": sum(1 for v in hm.values()
                          if _hm_has(v, "flags") and not _hm_effects(v)),
    }

    # UNIT_CFG 是 CSG_CFG 派生 + update，需要手工还原
    csg = literal(A, "CSG_CFG") or {}
    units = [k for k, v in csg.items() if isinstance(v, dict) and "hp" in v]
    units += [k for k in merged_dict(A, "UNIT_CFG") if k not in units]
    rep["units"] = {"total": len(units), "keys": units}

    col = literal(A, "COLONY_CFG") or {}
    rep["colony"] = {
        "levels": len(col.get("levels", [])),
        "facilities": list(col.get("facilities", {})),
        "station_turrets": col.get("station_cfg", {}).get("turrets"),
    }
    rep["colony_items"] = list(merged_dict(A, "COLONY_ITEM_CFG"))
    rep["ai_cores"] = list(merged_dict(A, "AI_CORE_CFG"))
    rep["skills"] = list(merged_dict(A, "SKILL_CFG"))
    rep["nukes"] = [k for k in merged_dict(A, "NUKE_CFG")
                    if k not in ("hotkey", "enemy_warn_time")]

    ev = literal(A, "EVENT_CFG") or {}
    rep["events"] = {"total": len(ev.get("kinds", {})),
                     "kinds": list(ev.get("kinds", {}))}
    rep["event_archive"] = len(literal(A, "EVENT_ARCHIVE") or [])

    # ---- 商店 ----
    shop_node = A["SHOP_CFG"][0]
    items = []
    for node in ast.walk(shop_node):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "_mk_shop"):
            items.append([a.value if isinstance(a, ast.Constant) else None
                          for a in node.args])
    cats = collections.Counter(a[5] for a in items if len(a) > 5)
    declared = None
    for k, v in dict_items(shop_node):
        if k == "categories":
            declared = [e.value for e in v.elts]
    rep["shop"] = {
        "total_skus": len(items),
        "by_category": dict(cats),
        "declared_categories": declared,
        "undeclared_categories": [c for c in cats if c not in (declared or [])],
        "empty_categories": [c for c in (declared or []) if c not in cats],
    }

    # ---- 档案：与 archive_entries() 同源推算 ----
    log_dir = os.path.join(ROOT, "resource", "data", "LOGS")
    try:
        logs = [f for f in os.listdir(log_dir) if f.lower().endswith(".txt")]
    except OSError:
        logs = []
    rep["archive"] = {
        "UNIT": len(units), "WPN": len(weapons), "HM": len(hm),
        "LPC": len(lpc), "FACILITY": len(col.get("facilities", {})),
        "EVENT": len(literal(A, "EVENT_ARCHIVE") or []), "FILE": len(logs),
        "TOTAL": (len(units) + len(weapons) + len(hm) + len(lpc)
                  + len(col.get("facilities", {}))
                  + len(literal(A, "EVENT_ARCHIVE") or []) + len(logs)),
        "log_files": sorted(logs),
    }

    # ---- 死链检查：这些函数名在全文只应出现一次（定义本身）----
    text = io.open(SRC, encoding="utf-8").read()
    dead = collections.OrderedDict()
    for name in ("award_research", "load_research", "buy_research",
                 "apply_unlocks", "save_research"):
        dead[name] = text.count(name)
    rep["dead_links"] = {"call_sites_excluding_definition": dead,
                         "note": "计数 1 = 只有定义、没有任何调用点"}
    rep["menu_items"] = [e.value for e in A["MENU"][0].elts]
    rep["research_items"] = len((literal(A, "RESEARCH_CFG") or {}).get("items", []))

    # ---- 源码规模 ----
    rep["source"] = {
        "lines": text.count("\n") + 1,
        "functions": sum(1 for n in ast.walk(tree)
                         if isinstance(n, ast.FunctionDef)),
        "classes": [n.name for n in tree.body if isinstance(n, ast.ClassDef)],
    }
    return rep


# ----------------------------------------------------------------------
#  输出
# ----------------------------------------------------------------------
def as_text(r):
    w = r["weapons"]
    L = []
    add = L.append
    add("PROJECT 2606 · 内容盘点")
    add("=" * 60)
    add("源码 %d 行 / %d 函数 / %d 类"
        % (r["source"]["lines"], r["source"]["functions"],
           len(r["source"]["classes"])))
    add("")
    add("武器 %d ｜ 尺寸 %s ｜ 类型 %s"
        % (w["total"], w["by_size"], w["by_slot_type"]))
    add("  伤害类型 %s" % w["by_dtype"])
    add("  弹形 %s ｜ 连发 %s" % (w["by_shape"], w["by_burst"]))
    add("  机制族 %d 个（同族 = 同一机制换数值）" % w["mechanic_families"])
    for k, v in list(w["families"].items())[:6]:
        add("    %-28s %d" % (k, v))
    if w["missing_tags"]:
        add("  缺四维标签：%s" % ", ".join(w["missing_tags"]))
    if w["spec_without_cfg"]:
        add("  有 SPEC 无 CFG（不进档案）：%s" % ", ".join(w["spec_without_cfg"]))
    add("")
    add("舰载机 %d %s" % (r["lpc"]["total"], r["lpc"]["by_role"]))
    add("船插 %d（有效果 %d / 仅 flags %d）"
        % (r["hullmod"]["total"], r["hullmod"]["with_effects"],
           r["hullmod"]["flags_only"]))
    add("单位 %d：%s" % (r["units"]["total"], ", ".join(r["units"]["keys"])))
    add("殖民地 %d 级 / %d 产业（满级炮台 %s）/ 物品 %d / AI 核心 %d"
        % (r["colony"]["levels"], len(r["colony"]["facilities"]),
           r["colony"]["station_turrets"], len(r["colony_items"]),
           len(r["ai_cores"])))
    add("技能 %d ｜ 核弹 %d ｜ 事件 %d ｜ 事件档案 %d"
        % (len(r["skills"]), len(r["nukes"]), r["events"]["total"],
           r["event_archive"]))
    add("")
    add("商店 %d 件 / 声明 %d 类"
        % (r["shop"]["total_skus"], len(r["shop"]["declared_categories"] or [])))
    if r["shop"]["undeclared_categories"]:
        add("  !! 落在未声明分类（会被并进 装备/改装）：%s"
            % ", ".join(r["shop"]["undeclared_categories"]))
    add("  %s" % r["shop"]["by_category"])
    add("")
    add("档案 %d 条  %s" % (r["archive"]["TOTAL"],
                          {k: v for k, v in r["archive"].items()
                           if k in ("UNIT", "WPN", "HM", "LPC",
                                    "FACILITY", "EVENT", "FILE")}))
    add("  LOGS 文件：%s" % ", ".join(r["archive"]["log_files"]))
    add("")
    add("主菜单：%s" % " / ".join(r["menu_items"]))
    add("研究点解锁项：%d 项（菜单无入口）" % r["research_items"])
    for k, v in r["dead_links"]["call_sites_excluding_definition"].items():
        add("  %-16s 出现 %d 次%s" % (k, v, "  ← 死链" if v <= 1 else ""))
    return "\n".join(L)


def main():
    rep = audit()
    if "--json" in sys.argv:
        print(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
    else:
        print(as_text(rep))


if __name__ == "__main__":
    main()
