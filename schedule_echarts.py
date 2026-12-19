#!/usr/bin/env python
# schedule_echarts.py
# 用 ECharts 渲染甘特图（HTML 中通过 CDN 加载 echarts）
# 结构：y 轴=M1~M10（category），x 轴=时间；每个订单一个水平条（从 start 到 end）。
# 每条条上额外显示订单号（text 系列）。
# 用法：python schedule_echarts.py
# -------------------------------------------------------------
import json
import os
import sys

# 复用 schedule_svg.py 中的数据生成、求解（同一套模型与字典序目标）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import schedule_svg as ss

HORIZON = 360


def build_option(schedule, machines):
    """构造 ECharts option"""
    # yAxis：category，显示机器名 M1~M10（从上到下）
    y_axis = {
        "type": "category",
        "data": machines,
        "show": True,
    }
    # xAxis：value，时间范围 0 ~ max_end
    max_end = max(s["end"] for s in schedule)
    x_axis = {
        "type": "value",
        "min": 0,
        "max": max_end,
        "show": True,
    }

    gantt_data = []
    text_data = []
    for s in schedule:
        idx = machines.index(s["machine"])
        # gantt 数据项：{name, value: [start, end]}
        gantt_data.append({
            "name": s["job_id"],
            "value": [s["start"], s["end"]],
        })
        # text 数据项：{x, y, value}，x=start, y=机器行索引，value=订单号
        text_data.append({
            "x": s["start"],
            "y": idx,
            "value": s["job_id"],
        })

    option = {
        "tooltip": {
            "trigger": "item",
        },
        "xAxis": x_axis,
        "yAxis": y_axis,
        "series": [
            {
                "type": "gantt",
                "data": gantt_data,
                "name": "Production Schedule",
            },
            {
                "type": "text",
                "data": text_data,
                "name": "Order Labels",
                "symbol": "auto",
            },
        ],
    }
    return option


def main():
    horizon = HORIZON
    jobs, machines = ss.generate_data(200, 10, horizon)
    print("Generating data...")
    schedule, total_changeover, makespan = ss.solve_schedule(jobs, machines, horizon)
    print("Jobs scheduled: " + str(len(schedule)))
    print("Makespan: " + str(makespan) + " hours | Changeover: " + str(round(total_changeover, 2)) + " hours")

    option = build_option(schedule, machines)

    # 生成 HTML（ECharts 通过 CDN 加载）
    html = (
        '<!DOCTYPE html>\n'
        '<html>\n'
        '<head>\n'
        '<meta charset="utf-8">\n'
        '<title>Production Schedule (ECharts)</title>\n'
        '<style>\n'
        'body{font-family:Arial;padding:20px;}\n'
        '#chart{width:100%;height:600px;}\n'
        '</style>\n'
        '</head>\n'
        '<body>\n'
        '<h2>Production Schedule (ECharts)</h2>\n'
        '<p>Makespan: ' + str(makespan) + ' hours | Total changeover: ' + str(round(total_changeover, 2)) + ' hours</p>\n'
        '<div id="chart"></div>\n'
        '<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>\n'
        '<script>\n'
        'var option = ' + json.dumps(option, ensure_ascii=False) + ';\n'
        "echarts.init(document.getElementById('chart'), option).setOption(option);\n"
        '</script>\n'
        '</body>\n'
        '</html>'
    )

    path = os.path.abspath("production_gantt_echarts.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print("ECharts HTML saved: " + path)


if __name__ == "__main__":
    main()
