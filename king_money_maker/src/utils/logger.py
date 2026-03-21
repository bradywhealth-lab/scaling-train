"""
logger.py - Logging setup for the bot.

Logs go to both the terminal AND a file in logs/.
This way you can watch the bot in real-time AND review history later.
"""
from loguru import logger
import sys
import os

# Remove default logger
logger.remove()

# Get log level from environment
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Log to terminal with colors
logger.add(
    sys.stdout,
    level=LOG_LEVEL,
    format="<green>{time:HH:mm:ss}</green> | "
           "<level>{level: <8}</level> | "
           "<cyan>{name}</cyan>:<cyan>{function}</cyan> | "
           "<level>{message}</level>",
)

# Log to file (rotates daily, keeps 30 days)
LOG_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'logs')
os.makedirs(LOG_DIR, exist_ok=True)

logger.add(
    os.path.join(LOG_DIR, "bot_{time:YYYY-MM-DD}.log"),
    level="DEBUG",
    rotation="1 day",
    retention="30 days",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function} | {message}",
)


def get_logger(name: str = "king_money_maker"):
    """Get a named logger instance."""
    return logger.bind(name=name)
