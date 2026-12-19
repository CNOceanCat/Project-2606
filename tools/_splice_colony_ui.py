# -*- coding: utf-8 -*-
"""把殖民地 3.0 草稿拼接进主文件。执行前会自动备份。"""
import os
import shutil

ROOT = r"G:\python\Ver 1"
SRC = os.path.join(ROOT, "Project 2606 ver.0.1.py")
SNIP = os.path.join(ROOT, "tools", "_colony_ui_new.txt")
MOD = os.path.join(ROOT, "tools", "_colony_ui_module.txt")
BACKUP = os.path.join(ROOT, "tools", "_backup_project_before_colony_ui.py")

src = open(SRC, encoding="utf-8").read()
snip = open(SNIP, encoding="utf-8").read()
mod = open(MOD, encoding="utf-8").read()
shutil.copyfile(SRC, BACKUP)

# ---- 切分草稿 ----
link_i = snip.index("    def colony_link_rows(self, c):")
ev_marker = snip.index("    #  交互：列表 / 详情 / 滚轮 / 管理按钮")
ev_i = snip.rfind("    # --------------------------------------------------------", 0, ev_marker)
assert link_i < ev_i, (link_i, ev_i)
part_a = snip[:link_i].rstrip()
part_b = snip[link_i:ev_i].rstrip()
part_c = snip[ev_i:].rstrip()
assert "def colony_income_parts" in part_a
assert "def draw_colony_list_view" in part_b
assert "def _handle_colony_event" in part_c

# ---- 1. 模块级文本工具，插在 tui_panel 前 ----
anchor = 'def tui_panel(surf, rect, title="", level=0.8, color=None):'
assert src.count(anchor) == 1
src = src.replace(anchor, mod.rstrip() + "\n\n\n" + anchor, 1)

# ---- 2. 替换 colony_income ----
i = src.index("    def colony_income(self, c=None):")
j = src.index("    def apply_facility_effect(self):")
assert j > i
src = src[:i] + part_a + "\n\n" + src[j:]

# ---- 3. 替换列表页 + 详情页 ----
i = src.index("    # --------------------------------------------------------\n"
              "    #  列表页：每座殖民地的大致情况 + 待定建设地址")
j = src.index("    def draw_colony_menu(self, surf):")
assert j > i
src = src[:i] + part_b + "\n\n" + src[j:]

# ---- 4. 替换事件处理 ----
i = src.index("    def _handle_colony_event(self, event):")
j = src.index("    DB_TABS = [")
assert j > i
src = src[:i] + part_c + "\n\n" + src[j:]

# ---- 5. 标题只在列表页画（列表页自己画），面板顶部不再重复 ----
old_title = ('        draw_text(surf, "C O L O N Y   N E T W O R K", FONT_MONO_L, VISUAL["accent"],\n'
             '                  panel.centerx, panel.top + 16, center=True)\n')
assert old_title in src
src = src.replace(old_title, "", 1)

# ---- 6. open_colony 增加滚动 / 管理按钮状态 ----
old_open = ('        self.colony_found_rect = pygame.Rect(0, 0, 0, 0)\n'
            '        self.colony_detail_uid = 0')
new_open = ('        self.colony_found_rect = pygame.Rect(0, 0, 0, 0)\n'
            '        self.colony_manage_rect = pygame.Rect(0, 0, 0, 0)\n'
            '        self.colony_list_scroll = 0\n'
            '        self.colony_site_scroll = 0\n'
            '        self.colony_list_scroll_max = 0\n'
            '        self.colony_site_scroll_max = 0\n'
            '        self.colony_detail_uid = 0')
assert old_open in src
src = src.replace(old_open, new_open, 1)

open(SRC, "w", encoding="utf-8", newline="").write(src)
print("spliced ok")
print("lines:", src.count("\n") + 1)
