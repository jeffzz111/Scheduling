# Production Schedule Gantt

Python script that generates an interactive Gantt chart for a production scheduling problem, solved with OR-Tools CP-SAT.

## Background

The task: schedule 200 orders (`J001`–`J200`) on 10 machines (`M1`–`M10`) over a 360-hour horizon. Each order has a random duration (1–8 hours) and a random color (1–6). A changeover matrix is given (diagonal = 0). The goal is lexicographic:

1. Minimize the makespan (max end time).
2. Among solutions with that minimal makespan, minimize the total changeover (sum of changeover times between consecutive jobs on each machine).

The resulting Gantt chart has the structure: left side = machines M1~M10 (one row each), each machine row contains horizontal bars for its orders, x-axis = time (ticks every 1 hour). Each order label shows its job ID, with the text color chosen to contrast the bar color (dark text on light bar colors, light text on dark bar colors).

## Mathematical model (CP-SAT)

- Variables: integer `start[j]`, `end[j]` (scaled ×100 so changeover values like 0.75, 1.5, 0.9 become integers).
- `end[j] = start[j] + duration[j] × 100`.
- Machine assignment is fixed: job `j` → `M(j mod 10)`.
- Per machine: `AddNoOverlap` on the job intervals.
- Per machine: a circuit constraint sequences the jobs; for a consecutive pair `i → j`, `start[j] >= end[i] + setup(i,j)`, where `setup(i,j)` is the changeover matrix value between the colors of `i` and `j` (scaled ×100).
- Objective: phase 1 `Minimize(makespan)`; phase 2 adds `makespan <= M*` and `Minimize(total changeover)`, where total changeover = sum of `setup(i,j)` over selected consecutive arcs (divide by 100 to get hours).

## Tech stack

- Python 3.12, OR-Tools (CP-SAT)
- Pure SVG output (HTML with embedded SVG) + a small vanilla-JS zoom/pan script (no external JS library)
- `docx` was generated via hand-written OOXML + zipfile (python-docx was unavailable)

## Dataset

- 200 orders, 10 machines, horizon 360 h, durations random 1–8, colors random 1–6, changeover matrix as in `schedule_svg.py`.

## Notes

- The changeover matrix contains two-decimal values (e.g., 0.75), so it is scaled by ×100.
- Phase 1 (min makespan) was not proven optimal within 60 s (bound 113.0 h vs found ~115.75 h); total changeover 26.00 h is minimal subject to the found makespan.
- Files: `schedule_svg.py` (main script), `production_gantt.html` (output), `Production_Schedule_Summary.docx` (detailed summary), `Production_Schedule_Package.zip` (package), `LICENSE` (MIT), `schedule_echarts.py` (ECharts 版脚本), `production_gantt_echarts.html` (ECharts 版输出).

## ECharts 版本

`schedule_echarts.py` 会输出 `production_gantt_echarts.html`（ECharts Gantt：y 轴 M1~M10，x 轴时间，每条条上通过 text 系列显示订单号）。HTML 通过 CDN 加载 echarts（需要网络）。

Created by 周峥 with SubQ Savant 1.4

## Usage

Run `schedule_svg.py` with the PyCharm venv Python; it prints the schedule summary and writes `production_gantt.html` (opening it in a browser).
