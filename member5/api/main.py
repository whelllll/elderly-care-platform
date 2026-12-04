# -*- coding: utf-8 -*-
"""M5 接口独立运行入口（联调演示用）。

用法：
    set ELDERCARE_DB_NAME=ElderCareIntegration
    python -m uvicorn main:app --port 8600 --app-dir member5/api
文档：http://localhost:8600/docs

成员2 的统一 FastAPI 工程就绪后，m5_router.router 直接挂载进公共 app；
本 main.py 仅为 M5 独立自测入口，不作为公共后端基准。
"""
from fastapi import FastAPI

from m5_router import router  # 独立自测入口用顶层导入；并入公共工程时直接挂载 m5_router.router

app = FastAPI(title="颐养通 M5 补贴与质量 API（只读查询）", version="0.1.0")
app.include_router(router)
