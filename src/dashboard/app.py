# -*- coding: utf-8 -*-
"""可视化程序版 · FastAPI 后端（角色 D / 第5周 · 任务4+5）

这是"程序版可视化"的入口：运行时直接 import 并调用仓库中的脚本，
而不是把数据固化在静态 HTML 里。

调用的仓库脚本
--------------
    charts.build_all()          —— 队友聚合数据 → 9 张 pyecharts 图
    charts.dump_options...      —— 序列化图表为 ECharts option JSON
    data_loader.load_kpi()      —— KPI 数据
    filter_engine               —— 按筛选条件实时重算（复用 clean_data.csv）

接口
----
    GET  /                   前端联动大屏页面
    GET  /api/charts         全部图表 option JSON
    GET  /api/charts/{id}    单张图 option JSON
    GET  /api/kpi            KPI 数据
    GET  /api/filters        筛选器选项
    GET  /api/filter         按条件重算聚合（city/education/category/ai）
    GET  /api/assets/{name}  本地静态资源（echarts/词云/地图）
    WS   /ws/realtime        WebSocket 实时推送聚合结果（≥2 项实时计算）

启动
----
    python -m src.dashboard.app
    或 uvicorn src.dashboard.app:app --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import charts as C
from . import data_loader as dl
from . import filter_engine as fe

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
STATIC = HERE / "static"

app = FastAPI(title="就业市场可视化大屏 API", version="1.0")

# 本地静态资源：ECharts / 词云插件 / 中国地图（离线可用）
app.mount("/api/assets", StaticFiles(directory=str(ASSETS)), name="assets")


# ---------------------------------------------------------------------------
# 基础接口：调用仓库脚本输出图表 JSON
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok", "time": datetime.now().isoformat(timespec="seconds")}


@app.get("/api/charts")
def get_all_charts():
    """调用 charts.build_all()，返回每张图的 ECharts option（JSON 对象）。"""
    result = {}
    for cid, chart in C.build_all().items():
        result[cid] = json.loads(chart.dump_options())
    return {"charts": result, "count": len(result)}


@app.get("/api/charts/{chart_id}")
def get_one_chart(chart_id: str):
    all_charts = C.build_all()
    if chart_id not in all_charts:
        return JSONResponse({"error": f"未知图表 {chart_id}"}, status_code=404)
    return json.loads(all_charts[chart_id].dump_options())


@app.get("/api/kpi")
def get_kpi():
    df = dl.load_kpi()
    records = df.to_dict(orient="records")
    # 岗位总数应为整数（pandas 数值列转 dict 会带 .0）
    for r in records:
        if r["metric_name"] == "岗位总数":
            r["value"] = int(r["value"])
    return {"kpi": records}


@app.get("/api/filters")
def get_filters():
    return fe.get_filter_options()


@app.get("/api/filter")
def get_filtered(
    city: str = "",
    education: str = "",
    category: str = "all",
    ai: str = "all",
):
    """按筛选条件实时重算聚合结果（调用 filter_engine，复用清洗数据）。"""
    return fe.compute_filtered(city, education, category, ai)


# ---------------------------------------------------------------------------
# WebSocket 实时监控：推送"聚合结果"，不是透传原始记录
# ---------------------------------------------------------------------------
def _realtime_snapshot() -> dict:
    """构造一帧实时监控聚合结果（≥2 项实时计算）。"""
    df = fe.load_clean()
    # 实时计算 1：命中岗位数、AI 占比、平均技能数
    n = len(df)
    ai_share = round(float(df["is_ai_num"].mean()) * 100, 2)
    avg_skills = round(float(pd_numeric_mean(df["skill_count"])), 2)
    # 实时计算 2：城市 Top5 岗位分布（聚合，非原始记录）
    top_cities = df["city_std"].value_counts().head(5)
    # 实时计算 3：日薪 / 月薪中位数
    daily = pd_numeric(df.loc[df["salary_type"] == "daily", "salary_mid"]).median()
    monthly = pd_numeric(df.loc[df["salary_type"] == "monthly", "salary_mid"]).median()
    return {
        "ts": datetime.now().strftime("%H:%M:%S"),
        "total_jobs": int(n),
        "ai_share": ai_share,
        "avg_skills": avg_skills,
        "daily_median": float(daily) if daily == daily else 0.0,
        "monthly_median": float(monthly) if monthly == monthly else 0.0,
        "city_top": [{"city": c, "count": int(v)} for c, v in top_cities.items()],
    }


def pd_numeric(series):
    import pandas as pd
    return pd.to_numeric(series, errors="coerce").dropna()


def pd_numeric_mean(series):
    s = pd_numeric(series)
    return float(s.mean()) if len(s) else 0.0


@app.websocket("/ws/realtime")
async def websocket_realtime(ws: WebSocket):
    await ws.accept()
    try:
        tick = 0
        while True:
            # 每帧叠加一个"模拟实时批次"扰动，演示平滑滚动更新；
            # 实际项目中这里替换为真实数据源的增量聚合即可。
            import random
            base = _realtime_snapshot()
            jitter = random.randint(-3, 3)
            base["live_delta"] = jitter
            base["total_jobs"] = max(0, base["total_jobs"] + jitter)
            await ws.send_text(json.dumps(base, ensure_ascii=False))
            tick += 1
            await asyncio.sleep(1.0)  # 1s 推送间隔，前端做 500ms~1s 节流
    except WebSocketDisconnect:
        pass


# ---------------------------------------------------------------------------
# 前端页面
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def index():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.dashboard.app:app", host="0.0.0.0", port=8000, reload=False)
