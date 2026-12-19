#!/usr/bin/env python
# schedule_echarts.py
# 用 ECharts 渲染甘特图（HTML 中通过 CDN 加载 echarts，含 custom 系列自渲染修复 blank screen）
# 结构：y 轴=M1~M10（category），x 轴=时间；每个订单一个水平条（从 start 到 end）。
# 每条条上额外显示订单号（custom 系列内绘制矩形与文本，浅色多色系）。
# 用法：python schedule_echarts.py
# -------------------------------------------------------------
import hashlib
import json
import sys
from pathlib import Path

# 复用 schedule_svg.py 中的数据生成、求解（同一奟模型与字典序目标）
sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_svg as ss

HORIZON = 360

# 浅色/柔和多色系调色板（适合深色文字与高辨识度）
PASTEL_PALETTE = [
    "#bae6fd",  # 浅天蓝
    "#bbf7d0",  # 浅薄荷绿
    "#fde68a",  # 浅琥珀黄
    "#fecdd3",  # 浅玫瑰粉
    "#ddd6fe",  # 浅薰衣草紫
    "#fed7aa",  # 浅蜜桃橙
    "#99f6e4",  # 浅青绿
    "#e9d5ff",  # 浅丁香紫
    "#d9f99d",  # 浅青柠绿
    "#bfdbfe",  # 浅冰蓝
    "#fbcfe8",  # 浅樱花粉
    "#fef08a",  # 浅柠檬黄
]


def color_for_job(job_id):
    """根据订单号稳定分配浅色系颜色"""
    digest = hashlib.md5(str(job_id).encode("utf-8")).hexdigest()
    idx = int(digest[:8], 16) % len(PASTEL_PALETTE)
    return PASTEL_PALETTE[idx]


def print_progress(pct, label, bar_len=30):
    """在终端显示单行进度条（百分比 + 状态说明）"""
    pct = max(0.0, min(100.0, float(pct)))
    filled = int(round(bar_len * pct / 100.0))
    bar = "#" * filled + "-" * (bar_len - filled)
    sys.stdout.write(f"\r[{bar}] {pct:5.1f}%  {label:<32}")
    sys.stdout.flush()
    if pct >= 100.0:
        sys.stdout.write("\n")


def build_option(schedule, machines):
    """构造 ECharts option（使用 custom 系列渲染甘特条与订单号）"""
    max_end = max((s["end"] for s in schedule), default=0)

    # [machine_idx, start, end, job_id, fill_color]
    gantt_data = []
    for s in schedule:
        idx = machines.index(s["machine"])
        fill = color_for_job(s["job_id"])
        gantt_data.append([idx, s["start"], s["end"], s["job_id"], fill])

    option = {
        "tooltip": {
            "trigger": "item",
        },
        "grid": {
            "left": 80,
            "right": 30,
            "top": 30,
            "bottom": 50,
        },
        "xAxis": {
            "type": "value",
            "min": 0,
            "max": max_end,
            "name": "Time (h)",
            "show": True,
        },
        "yAxis": {
            "type": "category",
            "data": machines,
            "inverse": True,  # M1 在最上方
            "show": True,
        },
        "series": [
            {
                "name": "Production Schedule",
                "type": "custom",
                "encode": {
                    "x": [1, 2],
                    "y": 0,
                },
                "data": gantt_data,
            }
        ],
    }
    return option


def main():
    horizon = HORIZON

    print_progress(5, "Generating data...")
    jobs, machines = ss.generate_data(200, 10, horizon)

    print_progress(25, "Solving schedule...")
    schedule, total_changeover, makespan = ss.solve_schedule(jobs, machines, horizon)

    print_progress(70, "Building ECharts option...")
    option = build_option(schedule, machines)
    option_json = json.dumps(option, ensure_ascii=False)

    print_progress(85, "Rendering HTML...")
    # 生成 HTML（ECharts 通过 CDN 加载，含 custom renderItem 修复 blank screen）
    html = '''<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Production Schedule (ECharts)</title>
<style>
body { font-family: Arial, sans-serif; padding: 20px; background: #fafafa; color: #111827; }
#chart { width: 100%; height: 600px; background: #ffffff; border: 1px solid #e5e7eb; border-radius: 6px; }
</style>
</head>
<body>
<h2>Production Schedule (ECharts)</h2>
<p>Makespan: ''' + str(makespan) + ''' hours | Total changeover: ''' + str(round(total_changeover, 2)) + ''' hours</p>
<div id="chart"></div>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<script>
const option = ''' + option_json + ''';

option.tooltip = {
  trigger: 'item',
  formatter: function (params) {
    const [mIdx, start, end, jobId, color] = params.value;
    const machine = option.yAxis.data[mIdx];
    return '<span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:' + color + ';border:1px solid #6b7280;margin-right:6px;"></span><b>' + jobId + '</b><br/>Machine: ' + machine + '<br/>Start: ' + start + 'h<br/>End: ' + end + 'h';
  }
};

option.series[0].renderItem = function (params, api) {
  const categoryIndex = api.value(0);
  const start = api.coord([api.value(1), categoryIndex]);
  const end = api.coord([api.value(2), categoryIndex]);
  const height = api.size([0, 1])[1] * 0.62;
  const width = Math.max(end[0] - start[0], 2);
  const fillColor = api.value(4) || '#bae6fd';
  const rect = echarts.graphic.clipRectByRect(
    { x: start[0], y: start[1] - height / 2, width: width, height: height },
    { x: params.coordSys.x, y: params.coordSys.y, width: params.coordSys.width, height: params.coordSys.height }
  );

  return rect && {
    type: 'group',
    children: [
      {
        type: 'rect',
        shape: Object.assign({ r: 3 }, rect),
        style: {
          fill: fillColor,
          stroke: '#4b5563',
          lineWidth: 0.75
        }
      },
      {
        type: 'text',
        style: {
          text: width > 28 ? String(api.value(3)) : '',
          x: rect.x + 5,
          y: rect.y + rect.height / 2,
          fill: '#1f2937',
          fontSize: 11,
          fontWeight: 500,
          textVerticalAlign: 'middle'
        }
      }
    ]
  }};
};

const chart = echarts.init(document.getElementById('chart'));
chart.setOption(option);
window.addEventListener('resize', () => chart.resize());
</script>
</body>
</html>'''

    with open("production_gantt_echarts.html", "w", encoding="utf-8") as f:
        f.write(html)

    print_progress(100, "Done")
    print("Jobs scheduled: " + str(len(schedule)))
    print("Makespan: " + str(makespan) + " hours | Changeover: " + str(round(total_changeover, 2)) + " hours")
    print("ECharts HTML saved: production_gantt_echarts.html")


if __name__ == "__main__":
    main()