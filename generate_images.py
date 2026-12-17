'''
Author: HDJ @https://github.com/Goodnameisfordoggy
LastEditTime: 2025-09-05 16:42:16
FilePath: \pythond:\LocalUsers\Goodnameisfordoggy-Gitee\Goodnameisfordoggy\generate_images.py
Description: @VSCode
根据统计数据生成展示图片
				|	早岁已知世事艰，仍许飞鸿荡云间；
				|	曾恋嘉肴香绕案，敲键弛张荡波澜。
				|					 
				|	功败未成身无畏，坚持未果心不悔；
				|	皮囊终作一抔土，独留屎山贯寰宇。

Copyright (c) 2024-2025 by HDJ, All Rights Reserved. 
'''
import os
import re
import asyncio
import base64
import aiohttp
from collections import deque
from datetime import datetime
from html import escape
from github_stats import Stats


def generate_output_folder() -> None:
    """
    如果输出文件夹尚不存在，则创建它。
    """
    if not os.path.isdir("generated"):
        os.mkdir("generated")


async def generate_overview(s: Stats) -> None:
    """
    生成一个包含概要统计数据的 SVG 图片
    :param s: 展示用户的 GitHub 统计信息
    """
    with open("templates/overview.svg", "r") as f:
        output = f.read()
    
    # 填充模版信息
    output = re.sub("{{ name }}", await s.name, output)
    output = re.sub("{{ stars }}", f"{await s.stargazers:,}", output)
    output = re.sub("{{ forks }}", f"{await s.forks:,}", output)
    output = re.sub("{{ contributions }}", f"{await s.total_contributions:,}", output)
    changed = (await s.lines_changed)[0] + (await s.lines_changed)[1]
    output = re.sub("{{ lines_changed }}", f"{changed:,}", output)
    output = re.sub("{{ views }}", f"{await s.views:,}", output)
    output = re.sub("{{ repos }}", f"{len(await s.repos):,}", output)

    # 输出到储存库
    generate_output_folder()
    with open("generated/overview.svg", "w", encoding="utf-8") as f:
        f.write(output)


async def generate_languages(s: Stats) -> None:
    """
    生成一个包含所使用编程语言统计的 SVG 图片
    :param s: 展示用户的 GitHub 统计信息
    """
    with open("templates/languages.svg", "r") as f:
        output = f.read()

    progress = ""
    lang_list = ""
    sorted_languages = sorted(
        (await s.languages).items(), reverse=True, key=lambda t: t[1].get("size")
    )
    delay_between = 150
    for i, (lang, data) in enumerate(sorted_languages):
        color = data.get("color")
        color = color if color is not None else "#000000"
        progress += (
            f'<span style="background-color: {color};'
            f'width: {data.get("prop", 0):0.3f}%;" '
            f'class="progress-item"></span>'
        )
        lang_list += f"""
<li style="animation-delay: {i * delay_between}ms;">
<svg xmlns="http://www.w3.org/2000/svg" class="octicon" style="fill:{color};"
viewBox="0 0 16 16" version="1.1" width="16" height="16"><path
fill-rule="evenodd" d="M8 4a4 4 0 100 8 4 4 0 000-8z"></path></svg>
<span class="lang">{lang}</span>
<span class="percent">{data.get("prop", 0):0.2f}%</span>
</li>

"""
    # 填充模版信息
    output = re.sub(r"{{ progress }}", progress, output)
    output = re.sub(r"{{ lang_list }}", lang_list, output)

    # 输出到储存库
    generate_output_folder()
    with open("generated/languages.svg", "w", encoding="utf-8") as f:
        f.write(output)


# 贡献日历热力图布局参数（单位：px）
CELL = 11
GAP = 3
PITCH = CELL + GAP  # 14
GRID_LEFT = 21
GRID_TOP = 56
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
LEVEL_COLORS = ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]

# 贪吃蛇动画参数
SNAKE_LEN = 6        # 蛇总长度（头 + 身体段数）
STEP_MS = 180        # 每步（每格）时长
TRAIL = SNAKE_LEN    # 吃完最后一个后蛇再前进几格，让尾部自然滑出
HEAD_COLOR = "#0969da"
BODY_END_COLOR = "#dbeafe"  # 尾部最浅色（头到尾渐变色）

DIRS = [(0, -1), (1, 0), (0, 1), (-1, 0)]  # 上、右、下、左（列, 行）


def lerp_color(c1: str, c2: str, t: float) -> str:
    """在两种 #rrggbb 颜色之间线性插值，t=0 取 c1，t=1 取 c2"""
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


async def generate_calendar(s: Stats) -> None:
    """
    生成一整年（当前年份）的贡献日历热力图，并叠加一条贪吃蛇：
    蛇从左上角出发，朝最近的贡献格子直冲，边走边吃，吃光后循环重放。
    :param s: 展示用户的 GitHub 统计信息
    """
    with open("templates/calendar.svg", "r") as f:
        output = f.read()

    calendar = await s.contribution_calendar
    total = calendar.get("totalContributions", 0) or 0
    weeks = calendar.get("weeks", [])
    year = datetime.now().year
    num_weeks = len(weeks)

    # 用真实数据填充 num_weeks x 7 网格，首尾缺失处留空
    grid = [[None] * 7 for _ in range(num_weeks)]
    for c, week in enumerate(weeks):
        for day in week.get("contributionDays", []):
            w = day.get("weekday", 0)
            if 0 <= w <= 6:
                grid[c][w] = day

    # 所有贡献格子坐标
    food_set = set()
    for c in range(num_weeks):
        for w in range(7):
            day = grid[c][w]
            if day is not None and day.get("contributionCount", 0) > 0:
                food_set.add((c, w))

    # 贪吃蛇：只能直行/左转/右转（禁止 180° 掉头），用 BFS 朝最近贡献格子寻路，边走边吃
    def next_moves(c: int, r: int, h: int):
        for hh in (h, (h - 1) % 4, (h + 1) % 4):  # 直行、左转、右转
            dc, dw = DIRS[hh]
            nc, nr = c + dc, r + dw
            if 0 <= nc < num_weeks and 0 <= nr < 7:
                yield nc, nr, hh

    def bfs_nearest(c: int, r: int, h):
        q = deque()
        parent = {}
        for hh in (range(4) if h is None else (h,)):
            st = (c, r, hh)
            q.append(st)
            parent[st] = None
        while q:
            cur = q.popleft()
            cc, rr, hh = cur
            if (cc, rr) in food_set:
                cells = []
                node = cur
                while node is not None:
                    cells.append((node[0], node[1]))
                    node = parent[node]
                cells.reverse()
                return cells, hh
            for ns in next_moves(cc, rr, hh):
                if ns not in parent:
                    parent[ns] = cur
                    q.append(ns)
        return None, None

    path = [(0, 0)]
    head = (0, 0)
    heading = None
    step = 0
    eaten = {}
    if head in food_set:
        food_set.discard(head)
        eaten[head] = 0

    while food_set:
        cells, heading = bfs_nearest(head[0], head[1], heading)
        if cells is None:
            break
        for cell in cells[1:]:  # cells[0] 即当前头位置
            head = cell
            step += 1
            path.append(cell)
            if head in food_set:
                food_set.discard(head)
                eaten[head] = step

    # 吃完后原地停留几格，让蛇身滑到位
    final = path[-1]
    for _ in range(TRAIL):
        path.append(final)

    M = len(path)

    step_dur = STEP_MS / 1000.0
    D = M * step_dur
    key_times = ";".join(f"{i / M:.6f}" for i in range(M))

    # 热力图格子（贡献格带“被吃消失”动画）
    cells = []
    for c in range(num_weeks):
        for w in range(7):
            day = grid[c][w]
            x = GRID_LEFT + c * PITCH
            y = GRID_TOP + w * PITCH
            is_food = day is not None and day.get("contributionCount", 0) > 0
            color = day.get("color", "#ebedf0") if is_food else "#ebedf0"
            eat_step = eaten.get((c, w))
            if eat_step is None:
                cells.append(
                    f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{color}"/>'
                )
                continue
            kt = eat_step / M
            if kt <= 0:
                # 起步就被吃，直接画成空
                cells.append(
                    f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="#ebedf0"/>'
                )
            else:
                cells.append(
                    f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{color}">'
                    f'<animate attributeName="fill" values="{color};#ebedf0" '
                    f'keyTimes="0;{kt:.6f}" calcMode="discrete" dur="{D:.3f}s" repeatCount="indefinite"/>'
                    f'</rect>'
                )
    calendar_grid = "\n".join(cells)

    # 蛇：头 + 身体，用 SMIL 离散动画逐格移动
    def seg_rect(k: int) -> str:
        t = k / (SNAKE_LEN - 1)
        color = lerp_color(HEAD_COLOR, BODY_END_COLOR, t)
        x_vals = ";".join(str(GRID_LEFT + path[max(0, i - k)][0] * PITCH) for i in range(M))
        y_vals = ";".join(str(GRID_TOP + path[max(0, i - k)][1] * PITCH) for i in range(M))
        x0 = GRID_LEFT + path[0][0] * PITCH
        y0 = GRID_TOP + path[0][1] * PITCH
        return (
            f'<rect x="{x0}" y="{y0}" width="{CELL}" height="{CELL}" rx="2" fill="{color}">'
            f'<animate attributeName="x" values="{x_vals}" keyTimes="{key_times}" calcMode="discrete" dur="{D:.3f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="y" values="{y_vals}" keyTimes="{key_times}" calcMode="discrete" dur="{D:.3f}s" repeatCount="indefinite"/>'
            f'</rect>'
        )

    snake_segments = [seg_rect(k) for k in range(SNAKE_LEN)]
    snake = "\n".join(snake_segments)

    # 月份标签
    month_col = {}
    for c, week in enumerate(weeks):
        for day in week.get("contributionDays", []):
            date = day.get("date", "")
            if len(date) >= 7:
                month_col.setdefault(int(date[5:7]), c)
    month_labels = "\n".join(
        f'<text class="label" x="{GRID_LEFT + c * PITCH}" y="{GRID_TOP - 10}">{MONTHS[m - 1]}</text>'
        for m, c in sorted(month_col.items())
    )

    # 图例（Less → More）
    legend_y = GRID_TOP + 7 * PITCH + 8
    legend = f'<text class="label" x="{GRID_LEFT}" y="{legend_y + CELL - 1}">Less</text>'
    sx = GRID_LEFT + 34
    for i, color in enumerate(LEVEL_COLORS):
        legend += (
            f'<rect x="{sx + i * PITCH}" y="{legend_y}" width="{CELL}" height="{CELL}" rx="2" fill="{color}"/>'
        )
    mx = sx + len(LEVEL_COLORS) * PITCH + 4
    legend += f'<text class="label" x="{mx}" y="{legend_y + CELL - 1}">More</text>'

    width = GRID_LEFT + num_weeks * PITCH + 16
    height = legend_y + CELL + 16

    output = output.replace("{{ width }}", str(width))
    output = output.replace("{{ height }}", str(height))
    output = output.replace("{{ bg_width }}", str(width - 10))
    output = output.replace("{{ bg_height }}", str(height - 10))
    output = output.replace("{{ title }}", f"{total:,} contributions in {year}")
    output = output.replace("{{ month_labels }}", month_labels)
    output = output.replace("{{ calendar_grid }}", calendar_grid)
    output = output.replace("{{ snake }}", snake)
    output = output.replace("{{ legend }}", legend)

    generate_output_folder()
    with open("generated/calendar.svg", "w", encoding="utf-8") as f:
        f.write(output)


async def _avatar_data_uri(url: str, session: aiohttp.ClientSession) -> str:
    """将头像 URL 拉取为 base64 data URI，避免 SVG 作为 <img> 渲染时无法加载外链图片"""
    try:
        async with session.get(url) as resp:
            if resp.status == 200:
                data = await resp.read()
                mime = resp.headers.get("Content-Type", "image/jpeg")
                return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    except Exception:
        pass
    return url


async def generate_panel(s: Stats, session: aiohttp.ClientSession) -> None:
    """
    生成信息面板（4 列统计）
    :param s: 展示用户的 GitHub 统计信息
    :param session: 用于拉取头像图片的 aiohttp 会话
    """
    with open("templates/panel.svg", "r", encoding="utf-8") as f:
        output = f.read()

    data = await s.panel
    avatar = data.get("avatar", "")
    if avatar and not avatar.startswith("data:"):
        data["avatar"] = await _avatar_data_uri(avatar, session)
    for key, value in data.items():
        output = output.replace("{{ " + key + " }}", escape(str(value), quote=True))

    generate_output_folder()
    with open("generated/panel.svg", "w", encoding="utf-8") as f:
        f.write(output)


################################################################################
# Main Function
################################################################################


async def main() -> None:
    """
    生成所有徽章
    """
    access_token = os.getenv("ACCESS_TOKEN")
    if not access_token:
        raise Exception("A personal access token is required to proceed!")
    user = os.getenv("GITHUB_ACTOR")  # GitHub Actions 自动注入的内置环境变量
    if user is None:
        raise RuntimeError("Environment variable GITHUB_ACTOR must be set.")
    exclude_repos = os.getenv("EXCLUDED")
    excluded_repos = (
        {x.strip() for x in exclude_repos.split(",")} if exclude_repos else None
    )
    exclude_langs = os.getenv("EXCLUDED_LANGS")
    excluded_langs = (
        {x.strip() for x in exclude_langs.split(",")} if exclude_langs else None
    )
    # 将一个真值转换为布尔值
    raw_ignore_forked_repos = os.getenv("EXCLUDE_FORKED_REPOS")
    ignore_forked_repos = (
        not not raw_ignore_forked_repos
        and raw_ignore_forked_repos.strip().lower() != "false"
    )
    async with aiohttp.ClientSession() as session:
        s = Stats(
            user,
            access_token,
            session,
            exclude_repos=excluded_repos,
            exclude_langs=excluded_langs,
            ignore_forked_repos=ignore_forked_repos,
        )
        await asyncio.gather(
            generate_languages(s), generate_overview(s), generate_calendar(s), generate_panel(s, session)
        )


if __name__ == "__main__":
    asyncio.run(main())