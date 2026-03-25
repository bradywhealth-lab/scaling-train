"""
Discord notification formatter for King Money Maker v2.
High-conviction signals (8/10+) are designed to be impossible to miss.
"""

import httpx
from datetime import datetime
from typing import Optional

# BDUBB's Discord user ID — gets pinged on high-conviction signals
BDUBB_USER_ID = "1485655077447401573"


def _score_bar(score: float, out_of: float = 10.0) -> str:
    filled = int(round(score))
    return "█" * filled + "░" * (10 - filled) + f"  {score:.1f}/{out_of:.0f}"


def _conviction_tier(score: float) -> dict:
    """Visual config by conviction score. 8+ catches your eye. 10 is impossible to miss."""
    if score >= 10:
        return {
            "color": 0xFF0000,
            "banner": "🚨🚨🚨  10/10 — MAXIMUM CONVICTION  🚨🚨🚨",
            "label": "TIER S — EXECUTE NOW",
            "ping": f"🚨 **10/10 signal. This is as good as it gets. Execute now.**\n<@{BDUBB_USER_ID}>",
        }
    elif score >= 9:
        return {
            "color": 0xFF4500,
            "banner": "🔥🔥  9/10 — HIGH CONVICTION  🔥🔥",
            "label": "TIER A — STRONG SIGNAL",
            "ping": f"🔥 **9/10 conviction. Strong edge. Act fast.**\n<@{BDUBB_USER_ID}>",
        }
    elif score >= 8:
        return {
            "color": 0xFF8C00,
            "banner": "⚡  8/10 — CONVICTION SIGNAL  ⚡",
            "label": "TIER B — ACT ON THIS",
            "ping": None,  # No ping for 8/10, just visual
        }
    elif score >= 6:
        return {
            "color": 0x00D9FF,
            "banner": None,
            "label": f"Signal — {score:.1f}/10",
            "ping": None,
        }
    else:
        return {
            "color": 0x808080,
            "banner": None,
            "label": f"Low conviction — {score:.1f}/10",
            "ping": None,
        }


async def send_signal(
    webhook_url: str,
    question: str,
    platform: str,
    action: str,
    price: float,
    edge: float,
    kelly_size: float,
    score: float,
    strategy: str,
    analysis: str = "",
    expires: Optional[str] = None,
) -> bool:
    """Send a trading signal to Discord with conviction-based formatting."""
    if not webhook_url:
        return False

    tier = _conviction_tier(score)
    bar = _score_bar(score)

    title = tier["banner"] if tier["banner"] else f"📈 SIGNAL | {strategy.upper()} | {score:.1f}/10"

    fields = []

    # Score display
    if tier["label"]:
        fields.append({
            "name": "🏆 Conviction",
            "value": f"**{tier['label']}**\n`{bar}`",
            "inline": False
        })
    else:
        fields.append({"name": "Signal Strength", "value": f"`{bar}`", "inline": False})

    fields += [
        {"name": "📋 Market", "value": question[:120] + "..." if len(question) > 120 else question, "inline": False},
        {"name": "🏛️ Platform", "value": platform.upper(), "inline": True},
        {"name": "🎯 Action", "value": f"**{action}**", "inline": True},
        {"name": "💲 Price", "value": f"**{price:.1%}**", "inline": True},
        {"name": "📊 Edge", "value": f"**{edge:+.1%}**", "inline": True},
        {"name": "💵 Kelly Size", "value": f"**${kelly_size:.2f}**", "inline": True},
        {"name": "⚙️ Strategy", "value": strategy, "inline": True},
    ]

    if expires:
        fields.append({"name": "⏰ Resolves", "value": expires, "inline": True})

    if analysis:
        fields.append({
            "name": "🧠 Analysis",
            "value": analysis[:350] + "..." if len(analysis) > 350 else analysis,
            "inline": False
        })

    payload: dict = {
        "embeds": [{
            "title": title,
            "color": tier["color"],
            "fields": fields,
            "footer": {"text": f"King Money Maker v2 | {datetime.utcnow().strftime('%H:%M UTC')}"},
            "timestamp": datetime.utcnow().isoformat()
        }]
    }

    if tier["ping"]:
        payload["content"] = tier["ping"]

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(webhook_url, json=payload)
            return r.status_code == 204
    except Exception as e:
        print(f"[Discord] Failed to send signal: {e}")
        return False


async def send_trade_executed(
    webhook_url: str,
    question: str,
    action: str,
    price: float,
    size: float,
    dry_run: bool = True,
) -> bool:
    """Confirmation when a trade actually executes (or would in dry run)."""
    if not webhook_url:
        return False

    mode_tag = "🔵 DRY RUN" if dry_run else "✅ LIVE TRADE"
    color = 0x0099FF if dry_run else 0x00FF00

    payload = {
        "embeds": [{
            "title": f"💼 TRADE {'SIMULATED' if dry_run else 'EXECUTED'} | {mode_tag}",
            "color": color,
            "fields": [
                {"name": "📋 Market", "value": question[:120], "inline": False},
                {"name": "🎯 Action", "value": f"**{action}**", "inline": True},
                {"name": "💲 Price", "value": f"**{price:.1%}**", "inline": True},
                {"name": "💵 Size", "value": f"**${size:.2f}**", "inline": True},
            ],
            "timestamp": datetime.utcnow().isoformat()
        }]
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(webhook_url, json=payload)
            return r.status_code == 204
    except Exception as e:
        print(f"[Discord] Failed to send trade confirmation: {e}")
        return False


async def send_bot_status(
    webhook_url: str,
    status: str,
    markets_scanned: int,
    signals_found: int,
    dry_run: bool = True,
    bankroll: float = 0.0,
) -> bool:
    """Periodic heartbeat / status ping."""
    if not webhook_url:
        return False

    mode = "🔵 DRY RUN" if dry_run else "🟢 LIVE"
    payload = {
        "embeds": [{
            "title": f"📈 KING BOT STATUS | {mode}",
            "color": 0x0099FF if dry_run else 0x00FF00,
            "fields": [
                {"name": "Status", "value": status, "inline": True},
                {"name": "Markets Scanned", "value": str(markets_scanned), "inline": True},
                {"name": "Signals Found", "value": str(signals_found), "inline": True},
                {"name": "Bankroll", "value": f"${bankroll:.2f}", "inline": True},
            ],
            "timestamp": datetime.utcnow().isoformat()
        }]
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(webhook_url, json=payload)
            return r.status_code == 204
    except Exception as e:
        print(f"[Discord] Failed to send status: {e}")
        return False
