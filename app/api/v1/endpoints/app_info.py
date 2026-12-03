import os
import struct
import sys
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.core.config import settings

router = APIRouter()


def get_app_path() -> str:
    """获取当前应用所在目录"""
    if getattr(sys, "frozen", False):
        # 打包后的可执行文件，取 exe 所在目录
        return os.path.dirname(os.path.abspath(sys.executable))
    # 源码运行，取 backend 目录
    return str(Path(__file__).resolve().parents[4])


@router.get("")
async def get_app_info():
    """获取应用信息：当前应用路径、版本、程序位数"""
    return {
        "app_path": get_app_path(),
        "version": settings.app_version,
        "bitness": struct.calcsize("P") * 8,
    }


@router.post("/shutdown")
async def shutdown_app():
    """停止后端服务（供 -stop 命令调用）"""
    from app import main as main_module

    server = getattr(main_module, "server_instance", None)
    if server is None:
        raise HTTPException(status_code=503, detail="服务未在可控制模式下运行")

    def _shutdown():
        # 等待响应返回后再退出，避免客户端收不到结果
        time.sleep(0.5)
        server.should_exit = True

    threading.Thread(target=_shutdown, daemon=True).start()
    return {"success": True, "message": "服务正在停止"}
