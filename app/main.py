from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import uvicorn
import os
import sys
import ctypes
import hmac
import urllib.request
from datetime import datetime

# 添加包路径处理逻辑，解决相对导入问题
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 将相对导入改为绝对导入
from app.core.config import settings, get_appdata_path
from app.core.logger import logger
from app.core.error_handler import register_exception_handlers
from app.core.websocket_manager import websocket_manager
from app.core.scheduler_manager import scheduler_manager
from app.api.v1.api import api_router
from app.db.base import Base
from app.db.session import engine, SessionLocal


def run_as_admin():
    """检查当前进程是否具有管理员权限，如果没有则尝试提升权限"""
    try:
        # 检查是否在Windows系统上
        if os.name != 'nt':
            return True
        
        # 检查当前进程是否具有管理员权限
        if ctypes.windll.shell32.IsUserAnAdmin():
            return True
        
        # 尝试以管理员权限重新启动程序
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, " ".join(sys.argv), None, 1
        )
        return False
    except Exception as e:
        logger.error(f"Failed to check/elevate admin privileges: {e}")
        return False

def write_app_path_record() -> None:
    """启动时在配置目录写入当前 exe 路径，便于找回程序位置"""
    try:
        config_dir = get_appdata_path()
        os.makedirs(config_dir, exist_ok=True)
        record_path = os.path.join(config_dir, "Find back.txt")
        with open(record_path, "w", encoding="utf-8") as f:
            f.write(os.path.abspath(sys.executable))
        logger.info(f"程序路径已写入: {record_path}")
    except Exception as e:
        logger.error(f"写入程序路径记录失败: {str(e)}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理
    
    Args:
        app: FastAPI应用实例
    """
    # 启动时执行
    logger.info(f"Starting {settings.app_name} v{settings.app_version}...")
    
    # 记录当前 exe 路径，便于找回程序位置
    write_app_path_record()
    
    # 创建数据库表
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created successfully")
    
    # 初始化配置：首次启动写入默认配置，检测到旧版 config.json 时自动迁移
    db = SessionLocal()
    try:
        from app.core.config_manager import init_config_on_startup
        init_config_on_startup(db)
    except Exception as e:
        logger.error(f"配置初始化失败: {str(e)}")
    finally:
        db.close()
    
    # 启动调度器并加载数据库中的任务
    if settings.scheduler_enabled:
        try:
            scheduler_manager.start()
        except Exception as e:
            logger.error(f"调度器启动失败: {str(e)}")
    
    yield
    
    # 关闭时执行
    if scheduler_manager.is_running:
        try:
            scheduler_manager.stop()
        except Exception as e:
            logger.error(f"调度器停止失败: {str(e)}")
    logger.info(f"Shutting down {settings.app_name} v{settings.app_version}...")

# 创建FastAPI应用实例
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Website Access Restriction Tool API",
    debug=settings.debug,
    lifespan=lifespan
)

# 访问限制中间件
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse

# 全局 uvicorn Server 实例，供 /api/v1/app/shutdown 优雅停止服务
server_instance = None

# 不需要鉴权的路径前缀（健康检查、文档、WebSocket、前端轮询接口）
PUBLIC_PATH_PREFIXES = (
    "/health", "/version", "/ws", "/docs", "/redoc", "/openapi.json", "/favicon.ico",
    "/api/v1/notifications/config", "/api/v1/schedules", "/api/v1/error_log",
)

# 可信的本地地址
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}

@app.middleware("http")
async def check_allowed_browser(request: Request, call_next):
    """
    检查请求是否来自允许的浏览器/本地客户端

    鉴权优先级：
    1. 白名单路径直接放行
    2. 本地回环地址直接放行
    3. 配置了 api_key 时，校验 X-API-Key 请求头
    4. 配置了 allowed_user_agent 时，校验 User-Agent；留空则不限制
    """
    try:
        path = request.url.path
        client_host = request.client.host if request.client else ""
        user_agent = request.headers.get("user-agent", "")
        
        # 白名单路径或本地请求直接放行
        if path.startswith(PUBLIC_PATH_PREFIXES) or client_host in LOCAL_HOSTS:
            return await call_next(request)
        
        # 配置了 API 密钥时，优先校验密钥
        if settings.api_key:
            provided_key = request.headers.get("x-api-key", "")
            if not hmac.compare_digest(provided_key.encode("utf-8"), settings.api_key.encode("utf-8")):
                logger.warning(f"API密钥校验失败: IP={client_host}, path={path}")
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Access forbidden: invalid API key"}
                )
            return await call_next(request)
        
        # User-Agent 限制：未配置时不限制，配置后仅放行匹配的请求
        allowed_user_agent = (settings.allowed_user_agent or "").strip()
        if not allowed_user_agent or allowed_user_agent in user_agent:
            return await call_next(request)
        
        # 拒绝访问
        logger.warning(f"来自不允许的User-Agent的请求: User-Agent={user_agent}, IP={client_host}")
        return JSONResponse(
            status_code=403,
            content={"detail": "Access forbidden: Only allowed browser is permitted"}
        )
    except Exception as e:
        logger.error(f"访问限制中间件错误: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"}
        )

# 配置CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册异常处理器
register_exception_handlers(app)

# 注册API路由
app.include_router(api_router, prefix="/api")

# 挂载静态文件目录（前端构建后的 dist 目录）
frontend_dist_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend", "dist")
if os.path.exists(frontend_dist_path):
    app.mount("/assets", StaticFiles(directory=os.path.join(frontend_dist_path, "assets")), name="assets")

# WebSocket路由
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket端点，用于实时更新"""
    await websocket_manager.connect(websocket)
    try:
        # 发送连接成功消息
        await websocket_manager.send_personal_message({
            "type": "connection_established",
            "message": "WebSocket连接成功",
            "timestamp": datetime.now().isoformat(),
            "version": settings.app_version
        }, websocket)
        
        # 保持连接并处理客户端消息
        while True:
            # 接收客户端消息（如果需要）
            data = await websocket.receive_json()
            logger.info(f"Received WebSocket message: {data}")
            
            # 可以根据需要处理客户端消息
            if data.get("type") == "ping":
                await websocket_manager.send_personal_message({
                    "type": "pong",
                    "timestamp": datetime.now().isoformat()
                }, websocket)
    except WebSocketDisconnect:
        websocket_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket connection error: {str(e)}")
        websocket_manager.disconnect(websocket)

@app.get("/")
async def root():
    """根路径，服务前端 index.html"""
    frontend_dist_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend", "dist")
    index_html_path = os.path.join(frontend_dist_path, "index.html")
    if os.path.exists(index_html_path):
        return FileResponse(index_html_path)
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "status": "running"
    }

@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "version": settings.app_version
    }

@app.get("/version")
async def get_version():
    """获取应用版本"""
    return {
        "version": settings.app_version
    }

def main():
    """主函数，用于直接运行应用"""
    # 检查命令行参数，必须包含 -start 才能运行
    if "-start" not in sys.argv:
        print("Error: Application must be started with -start parameter")
        sys.exit(1)

    import logging
    
    # 配置日志，禁用终端相关功能，确保不使用uvicorn自带的格式化器
    logging_config = {
        "version": 1,
        "disable_existing_loggers": True,
        "formatters": {
            "file": {
                "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S"
            }
        },
        "handlers": {
            "file": {
                "formatter": "file",
                "class": "logging.FileHandler",
                "filename": "website_blocker.log",
                "mode": "a",
                "encoding": "utf-8"
            }
        },
        "root": {
            "level": "INFO",
            "handlers": ["file"]
        },
        "loggers": {
            "uvicorn": {
                "level": "INFO",
                "handlers": ["file"],
                "propagate": False
            },
            "uvicorn.access": {
                "level": "INFO",
                "handlers": ["file"],
                "propagate": False
            },
            "uvicorn.error": {
                "level": "INFO",
                "handlers": ["file"],
                "propagate": False
            }
        }
    }
    
    # 使用直接引用而不是字符串路径，确保打包后能正确识别
    global server_instance
    config = uvicorn.Config(
        app,
        host=settings.server_host,
        port=settings.server_port,
        reload=settings.debug,
        log_level="info",
        log_config=logging_config,  # 使用自定义日志配置
        access_log=True
    )
    server_instance = uvicorn.Server(config)
    server_instance.run()


def stop_running_instance() -> int:
    """通知正在运行的后端服务优雅退出"""
    url = f"http://{settings.server_host}:{settings.server_port}/api/v1/app/shutdown"
    try:
        request = urllib.request.Request(url, method="POST")
        with urllib.request.urlopen(request, timeout=5) as response:
            response.read()
        logger.info("已发送停止指令")
        return 0
    except Exception as e:
        logger.error(f"停止服务失败: {str(e)}")
        return 1

if __name__ == "__main__":
    # -stop：停止正在运行的后端实例（无需管理员权限）
    if "-stop" in sys.argv:
        sys.exit(stop_running_instance())
    if not run_as_admin():
        sys.exit(0)
    main()
