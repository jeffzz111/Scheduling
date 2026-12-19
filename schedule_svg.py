#!/usr/bin/env python
# production_scheduler_svg.py
# 用纯 SVG 生成甘特图（HTML 内嵌 SVG，不依赖任何 JS 库）
# 结构：左侧纵轴 M1~M10，每行一个机器；每个订单一个水平矩形（从 start 到 end）
# x轴：时间 0~360小时
# 用法与之前相同：python this_script.py
# -------------------------------------------------------------
import random
import webbrowser
import os
from ortools.sat.python import cp_model

CHANGEOVER_MATRIX = [
    [0,   1,   1.5, 0.9, 0.4, 2],
    [1,   0,   0.9, 1.3, 1.1, 0.5],
    [0.5, 0.75, 0,   0.9, 1,   0.3],
    [0.8, 1.2, 1,   0,   0.6, 2],
    [0.3, 0.8, 0.3, 0.4, 0,   0.5],
    [1,   2,   0.8, 2,   3,   0],
]

COLOR_NAMES = ['red', 'blue', 'purple', 'yellow', 'cyan', 'black']

# 将 changeover 矩阵放大到整数（0.75 -> 75, 1.5 -> 150, 0.9 -> 90, 2 -> 200）
SCALE = 100

# 订单号字体的默认大小（可修改以调整字体大小）
JOB_FONT = 12


def scaled_changeover_matrix():
    """将 changeover 矩阵放大到整数（单位：SCALE 分之一小时）"""
    return [[int(round(v * SCALE)) for v in row] for row in CHANGEOVER_MATRIX]


def generate_data(num_orders=200, num_machines=10, horizon=360):
    random.seed(12345)
    machines = [f"M{i+1}" for i in range(num_machines)]
    job_ids = [f"J{i+1:03d}" for i in range(num_orders)]
    jobs = []
    for i in range(num_orders):
        duration = random.randint(1, 8)
        due_date = min(duration + random.randint(0, 50), horizon)
        priority = random.randint(1, 3)
        color = random.randint(1, 6)
        jobs.append({
            "job_id": job_ids[i],
            "duration": duration,
            "due_date": due_date,
            "priority": priority,
            "color": color,
        })
    return jobs, machines


def build_model(jobs, horizon, machines):
    """构建 CP-SAT 模型（作业固定分配到 M(i mod num_machines)）：
    - 同一机器上，用 AddCircuit 建序列，且相邻作业 i->j 必须满足
      start[j] >= end[i] + setup(i,j)（setup 来自 changeover 矩阵，已放大 SCALE）。
    - 目标（两次求解，字典序）：
      第1步：Minimize(makespan)；第2步：在 makespan 最优的解中
      Minimize(总切换时间 = sum of setup(i,j) over consecutive pairs)。
    """
    model = cp_model.CpModel()
    num_jobs = len(jobs)
    horizon_s = horizon * SCALE

    start = [model.NewIntVar(0, horizon_s, f's_{j}') for j in range(num_jobs)]
    end = [model.NewIntVar(0, horizon_s, f'e_{j}') for j in range(num_jobs)]
    for j in range(num_jobs):
        model.Add(end[j] == start[j] + jobs[j]["duration"] * SCALE)

    # 固定机器分配：作业 j -> M(j mod num_machines)
    machine_jobs = {m: [] for m in range(len(machines))}
    for j in range(num_jobs):
        machine_jobs[j % len(machines)].append(j)

    # 同一机器 NoOverlap
    for m in range(len(machines)):
        intervals = [model.NewIntervalVar(
            start[j], jobs[j]["duration"] * SCALE, end[j], f'iv_{j}')
            for j in machine_jobs[m]]
        model.AddNoOverlap(intervals)

    # makespan = max(end)
    makespan = model.NewIntVar(0, horizon_s, 'makespan')
    model.AddMaxEquality(makespan, end)

    setup_scaled = scaled_changeover_matrix()
    transition_terms = []  # (lit, coeff) for total changeover

    for m in range(len(machines)):
        js = machine_jobs[m]
        k = len(js)
        arcs = []
        # 首弧：dummy(0) -> 第 idx+1 节点
        for idx in range(k):
            lit = model.NewBoolVar(f'first_{m}_{idx}')
            arcs.append((0, idx + 1, lit))
        # 尾弧：第 idx+1 节点 -> dummy(0)
        for idx in range(k):
            lit = model.NewBoolVar(f'last_{m}_{idx}')
            arcs.append((idx + 1, 0, lit))
        # 转移弧：idx+1 -> jdx+1（idx 后 jdx 在同一机器），且 start[j] >= end[i] + setup(i,j)
        for idx in range(k):
            for jdx in range(k):
                if idx == jdx:
                    continue
                lit = model.NewBoolVar(f'trans_{m}_{idx}_{jdx}')
                i = js[idx]
                j = js[jdx]
                co = setup_scaled[jobs[i]["color"] - 1][jobs[j]["color"] - 1]
                model.Add(start[j] >= end[i] + co).OnlyEnforceIf(lit)
                arcs.append((idx + 1, jdx + 1, lit))
                transition_terms.append((lit, co))

        model.AddCircuit(arcs)

    # 总切换时间（缩放单位）= sum of setup(i,j) over selected consecutive arcs
    total = model.NewIntVar(0, 1000000, 'total_changeover_scaled')
    total_expr = sum([coeff * lit for (lit, coeff) in transition_terms])
    model.Add(total == total_expr)

    return model, start, end, makespan, total


def solve_schedule(jobs, machines, horizon, time_limit=60):
    """两阶段求解（字典序）：
    第1阶段：Minimize(makespan)
    第2阶段：在 makespan 最优的解中，Minimize(总切换时间)
    """
    model, start, end, makespan, total = build_model(jobs, horizon, machines)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = 8

    # 阶段1：最小化 makespan
    model.Minimize(makespan)
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"Phase 1 failed: {solver.StatusName(status)}")
    M_opt = solver.Value(makespan)

    # 阶段2：在 makespan <= M_opt 的约束下，最小化总切换时间
    model.Add(makespan <= M_opt)
    model.Minimize(total)
    status2 = solver.Solve(model)
    if status2 not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"Phase 2 failed: {solver.StatusName(status2)}")

    # 提取 schedule（作业 j -> M(j mod num_machines)）
    schedule = []
    for j in range(len(jobs)):
        m = j % len(machines)
        schedule.append({
            "job_id": jobs[j]["job_id"],
            "machine": machines[m],
            "start": solver.Value(start[j]) / SCALE,
            "end": solver.Value(end[j]) / SCALE,
            "duration": jobs[j]["duration"],
            "color": jobs[j]["color"],
        })

    total_changeover_hours = solver.Value(total) / SCALE
    makespan_hours = M_opt / SCALE
    return schedule, total_changeover_hours, makespan_hours


def svg_gantt(schedule, horizon, machines):
    """生成纯 SVG 甘特图"""
    total_width = 1400
    left_margin = 80
    right_margin = 40
    top_margin = 40
    bottom_margin = 40
    plot_width = total_width - left_margin - right_margin
    row_height = 45
    plot_height = row_height * len(machines)
    height = top_margin + plot_height + bottom_margin

    max_end = max((s["end"] for s in schedule), default=horizon)
    scale = plot_width / max_end  # 按实际结束时间缩放，使条形更长

    parts = []
    # SVG 声明
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="%d" style="background:#fff;">' % height)

    # 标题
    parts.append('<text x="700" y="30" text-anchor="middle" font-size="20" font-weight="bold">Production Schedule (OR-Tools CP-SAT)</text>')

    # 背景底板
    parts.append('<rect x="0" y="0" width="1400" height="%d" fill="#ffffff"/>' % height)

    # x 轴线
    plot_bottom = top_margin + plot_height
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333" stroke-width="1"/>' %
                  (left_margin, plot_bottom, left_margin + plot_width, plot_bottom))

    # x 轴刻度（每 1 小时）
    tick_vals = list(range(0, int(max_end) + 1))
    for t in tick_vals:
        x = left_margin + t * scale
        parts.append('<line x1="%s" y1="%d" x2="%s" y2="%d" stroke="#eee" stroke-width="1"/>' % (f"{x:.1f}", plot_bottom, f"{x:.1f}", plot_bottom))
        parts.append('<text x="%s" y="%d" font-size="11" text-anchor="middle">%d</text>' % (f"{x:.1f}", plot_bottom + 20, t))

    # x 轴标题
    parts.append('<text x="%d" y="%d" text-anchor="middle" font-size="14">Time (hours)</text>' %
                  (left_margin + plot_width / 2, plot_bottom + 35))

    # 机器行
    for i, m in enumerate(machines):
        y = top_margin + i * row_height
        # 机器名
        parts.append('<text x="%d" y="%d" font-size="14" text-anchor="end">%s</text>' % (left_margin - 8, y + row_height / 2 + 4, m))
        # 行分隔线
        if i > 0:
            parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#eee" stroke-width="1"/>' %
                          (left_margin, y, left_margin + plot_width, y))
        # 该机器的订单
        on_m = sorted([s for s in schedule if s["machine"] == m], key=lambda x: x["start"])
        for j in on_m:
            rx = left_margin + j["start"] * scale
            rw = (j["end"] - j["start"]) * scale
            ry = y + 6
            rh = row_height - 12
            col = COLOR_NAMES[j["color"] - 1]
            # 矩形
            parts.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s" stroke="#333" stroke-width="0.5"/>' % (rx, ry, rw, rh, col))
            # 订单号（每条订单都显示），文字颜色与条形颜色对比（浅色条→深色字，深色条→浅色字）
            text_color = '#000000' if col in ('red', 'yellow', 'cyan') else '#ffffff'
            parts.append('<text class="job-label" x="%.2f" y="%.2f" font-size="%d" text-anchor="middle" fill="%s">%s</text>' %
                          (rx + rw / 2, ry + rh / 2 + 3, JOB_FONT, text_color, j["job_id"]))

    # 图例（颜色对应编号）
    legend_y = top_margin + plot_height + 15
    colors = COLOR_NAMES
    for idx, col in enumerate(colors):
        lx = left_margin + idx * 80
        parts.append('<rect x="%d" y="%d" width="16" height="16" fill="%s" stroke="#333" stroke-width="0.5"/>' % (lx, legend_y - 11, col))
        parts.append('<text x="%d" y="%d" font-size="12">%d</text>' % (lx + 20, legend_y, idx + 1))

    parts.append('</svg>')

    return "\n".join(parts)


def plot_svg(schedule, horizon, machines, total_changeover, makespan):
    svg = svg_gantt(schedule, horizon, machines)
    wrapped = '<div id="gantt-wrap" style="display:inline-block;">\n' + svg + '\n</div>'
    script = """<script>
(function () {
  var wrap = document.getElementById('gantt-wrap');
  if (!wrap) return;
  var scale = 1, tx = 0, ty = 0;
  function update() {
    wrap.style.transform = 'translate(' + tx + 'px,' + ty + 'px) scale(' + scale + ')';
  }
  wrap.addEventListener('wheel', function (e) {
    e.preventDefault();
    var factor = e.deltaY < 0 ? 1.15 : 1 / 1.15;
    var s = scale;
    var ux = (e.clientX - tx) / s;
    var uy = (e.clientY - ty) / s;
    scale = s * factor;
    tx = e.clientX - scale * ux;
    ty = e.clientY - scale * uy;
    update();
  }, { passive: false });
  var drag = null;
  wrap.addEventListener('mousedown', function (e) {
    drag = { x: e.clientX, y: e.clientY };
  });
  document.addEventListener('mousemove', function (e) {
    if (!drag) return;
    var dx = e.clientX - drag.x;
    var dy = e.clientY - drag.y;
    tx += dx;
    ty += dy;
    drag.x = e.clientX;
    drag.y = e.clientY;
    update();
  });
  document.addEventListener('mouseup', function () { drag = null; });
})();
</script>"""
    html_lines = [
        '<!DOCTYPE html>',
        '<html><head><meta charset="utf-8"><title>Production Schedule</title></head>',
        '<body>',
        '<h2>Production Schedule (OR-Tools CP-SAT)</h2>',
        '<p>Makespan: ' + str(makespan) + ' hours | Total changeover: ' + str(round(total_changeover, 2)) + ' hours</p>',
        wrapped,
        script,
        '</body></html>',
    ]
    html = "\n".join(html_lines)
    path = os.path.abspath("production_gantt.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print("Gantt HTML saved (SVG) to: " + path)
    import webbrowser
    try:
        webbrowser.open("file://" + path)
    except Exception:
        pass


def main():
    horizon = 360
    jobs, machines = generate_data(200, 10, horizon)
    print("Generating data...")
    schedule, total_changeover, makespan = solve_schedule(jobs, machines, horizon)
    print("Jobs scheduled: " + str(len(schedule)))
    print("Makespan: " + str(makespan) + " hours | Changeover: " + str(round(total_changeover, 2)) + " hours")
    m1 = sorted([s for s in schedule if s["machine"] == "M1"], key=lambda x: x["start"])
    print("M1 orders (" + str(len(m1)) + "): " + ", ".join(s["job_id"] for s in m1))
    plot_svg(schedule, horizon, machines, total_changeover, makespan)


if __name__ == "__main__":
    main()
