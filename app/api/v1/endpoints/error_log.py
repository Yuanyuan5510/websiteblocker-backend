import os
import re
from fastapi import APIRouter, HTTPException, Query
from app.core.logger import logger, get_logs_dir

router = APIRouter()

# 匹配日志格式: 2026-01-07 10:00:00 [ERROR] app.main: 错误信息
LOG_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) "
    r"\[(?P<level>[A-Z]+)\] (?P<module>[^:]+): (?P<message>.*)$"
)


@router.get("/error_log")
async def get_error_logs(limit: int = Query(100, ge=1, le=1000, description="返回的错误日志条数")):
    """
    获取系统中记录的错误日志

    Args:
        limit: 返回的最新错误条数

    Returns:
        dict: 包含错误日志的响应数据
    """
    try:
        log_file = os.path.join(get_logs_dir(), "website_blocker.log")
        if not os.path.exists(log_file):
            return {
                "status": "success",
                "message": "日志文件不存在",
                "data": []
            }

        logs = []
        with open(log_file, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if " [ERROR] " not in line and " [CRITICAL] " not in line:
                    continue

                match = LOG_PATTERN.match(line.rstrip("\n"))
                if match:
                    logs.append({
                        "timestamp": match.group("timestamp"),
                        "level": match.group("level"),
                        "message": match.group("message"),
                        "module": match.group("module")
                    })
                else:
                    # 无法解析的行（如 traceback 续行）按原始内容保留
                    logs.append({
                        "timestamp": "",
                        "level": "ERROR",
                        "message": line.rstrip("\n"),
                        "module": ""
                    })

        return {
            "status": "success",
            "message": "Error logs retrieved successfully",
            "data": list(reversed(logs[-limit:]))
        }
    except Exception as e:
        logger.error(f"Failed to retrieve error logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve error logs")
