# -*- coding: utf-8 -*-
"""校区解析：三层策略 + 多校区支持，越用越准。

1. 显式   addr 里出现「连江/马尾/鼓楼/仓山」→ 全部命中（可能多个）
2. 楼宇表 从「连江校区诚信楼205」学到「诚信楼 → 连江」
3. 学院表 从单校区样本里学到「信息工程学院 → 连江」
4. 兜不住 → 空列表（面板里可人工指定，写回学习表）
"""
import re

CAMPUSES = ("连江", "马尾", "鼓楼", "仓山")

# 人工确认过的映射，初始化时写入（INSERT OR IGNORE，不覆盖后续学习结果）
BUILDING_SEED = {
    "青春礼堂": "连江",   # 校团委活动，已确认
    "青春广场": "连江",
}

RE_BUILDING = re.compile(r"([\u4e00-\u9fa5]{2,6}(?:楼|馆|场|厅|中心|广场|礼堂|教室))")


def _strip_campus(text):
    t = text or ""
    for c in CAMPUSES:
        t = t.replace(c + "校区", "").replace(c, "")
    return t.replace("福建商学院", "")


def explicit_campuses(activity):
    """地址里显式出现的校区（可能有多个）。"""
    addr = activity.get("addr") or ""
    return [c for c in CAMPUSES if c in addr]


def building_of(activity):
    m = RE_BUILDING.search(_strip_campus(activity.get("addr")))
    return m.group(1) if m else None


def resolve(activity, building_map, dept_map):
    """返回 (校区列表, 依据)。"""
    cs = explicit_campuses(activity)
    if cs:
        return cs, "addr"

    b = building_of(activity)
    if b and b in building_map:
        return [building_map[b]], "楼宇:" + b

    dept = activity.get("departmentName") or ""
    if dept in dept_map:
        return [dept_map[dept]], "学院:" + dept

    return [], "未标注"


def learn(activities, building_map, dept_map):
    """从带显式校区的样本里学习楼宇→校区、学院→校区。"""
    changed = False
    for a in activities:
        cs = explicit_campuses(a)
        if not cs:
            continue
        b = building_of(a)
        if b:
            # 楼宇归属：多校区时取第一个（通常是主校区）
            if building_map.get(b) != cs[0]:
                building_map[b] = cs[0]
                changed = True
        dept = a.get("departmentName")
        if dept and len(cs) == 1 and dept_map.get(dept) != cs[0]:
            dept_map[dept] = cs[0]
            changed = True
    return changed