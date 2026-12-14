"""复现成员1离线验证；不启动服务、不读取连接串、不连接数据库。

用法：python member1/verify_public_integration.py --backend-root <9797052参考工作树>
浏览器交互另见 browser_public_api.py；本脚本只生成 HTTP/Node 输出及公共 OpenAPI。
"""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "member1/evidence/public-integration-20261205"
BACKEND_COMMIT = "9797052251916ee8222803eb118c593a12f15b96"
FRONTEND_COMMIT = "d55010dcd6c29dbb5a85f465675f89f93410244d"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-root", required=True, type=Path)
    args = parser.parse_args()
    backend = args.backend_root.resolve()
    actual = subprocess.check_output(["git", "-C", str(backend), "rev-parse", "HEAD"], text=True).strip()
    if actual != BACKEND_COMMIT:
        raise SystemExit("参考公共后端必须为 9797052；新版本需先重新核对契约，禁止静默替换验证基准。")
    # 不使用本机连接环境变量构造任何 Runtime；测试内禁止引擎创建及 ODBC 连接。
    env = {**os.environ, "PYTHONPATH": os.pathsep.join((str(ROOT),str(backend))), "PYTHONIOENCODING":"utf-8"}
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    commands = [
        ("http-raw.txt", [sys.executable,"-m","pytest","member1/api/test_public_router.py",
                         "member1/api/test_api.py","-q","--junitxml="+str(OUT/"http-junit.xml")]),
        ("node-raw.txt", ["node","--test","member1/test_frontend.cjs","member1/test_m2_contract.cjs",
                         "member1/test_public_api_bridge.cjs"]),
    ]
    for name, command in commands:
        result = subprocess.run(command,cwd=ROOT,env=env,encoding="utf-8",errors="replace",
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (OUT/name).write_text(result.stdout,encoding="utf-8")
        print(result.stdout,end="")
        results.append(dict(log=name,exit_code=result.returncode))
        if result.returncode:
            raise SystemExit(result.returncode)
    # 只生成 OpenAPI，不进入 lifespan；使用公共工厂和真正的 M1 provider。
    sys.path[:0] = [str(ROOT),str(backend)]
    from backend.app import create_app
    from backend.config import Settings
    from member1.api.public_router import provider
    spec = create_app(Settings(profile="test",enabled_modules=("m1",)),router_providers=(provider,)).openapi()
    (ROOT/"member1/api/public-openapi.json").write_text(json.dumps(spec,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    manifest = dict(backend_commit=BACKEND_COMMIT,public_api_commit=FRONTEND_COMMIT,
                    python=sys.version.split()[0],
                    dependencies={p:importlib.metadata.version(p) for p in
                                  ("fastapi","starlette","pydantic","sqlalchemy","pyodbc","pytest","httpx")},
                    commands=results,database_connections=0,
                    scope="公共工厂/HTTP依赖与客户端源码验证；资源为替身，不是SQL Server验收")
    (OUT/"environment.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
