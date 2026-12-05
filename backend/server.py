"""受控单 Worker 启动入口：python -m backend.server。"""
import argparse
import multiprocessing
import os

from .runtime import RuntimeConfigurationError


def ensure_single_worker():
    # Uvicorn 多 Worker 使用 multiprocessing.spawn；在连接数据库之前拒绝子进程。
    if multiprocessing.parent_process() is not None:
        raise RuntimeConfigurationError("进程内 SessionStore 仅支持单 Worker 主进程。")
    if os.environ.get("WEB_CONCURRENCY", "1") != "1":
        raise RuntimeConfigurationError("进程内 SessionStore 要求 WEB_CONCURRENCY=1。")


def main(argv=None):
    parser = argparse.ArgumentParser(description="ElderCare 单 Worker 服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--workers", type=int, choices=(1,), default=1)
    args = parser.parse_args(argv)
    try:
        ensure_single_worker()
    except RuntimeConfigurationError as exc:
        parser.error(str(exc))

    import uvicorn

    uvicorn.run("backend.app:create_app", factory=True, host=args.host, port=args.port,
                workers=1, reload=False, lifespan="on", access_log=False)


if __name__ == "__main__":
    main()
