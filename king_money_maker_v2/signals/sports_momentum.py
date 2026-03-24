"""
Sports momentum signal source.

Uses ESPN scoreboard data to estimate whether a team with strong recent form is
undervalued in its next Polymarket win market.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import httpx

from core.models import Market
from utils.logger import get_logger

logger = get_logger(__name__)

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard"
DEFAULT_LEAGUES = [
    ("basketball", "nba"),
    ("football", "nfl"),
    ("baseball", "mlb"),
    ("hockey", "nhl"),
]


class SportsMomentumClient:
    """Estimate next-game win probabilities from recent ESPN results."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                headers={"User-Agent": "KingMoneyMaker/2.0"},
            )
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def get_recent_results(
        self,
        team_name: str,
        lookback_days: int = 21,
    ) -> list[dict[str, Any]]:
        """Get recent results for a team across supported ESPN leagues."""
        results: list[dict[str, Any]] = []

        for sport, league in DEFAULT_LEAGUES:
            for day_offset in range(lookback_days):
                date_str = (datetime.now(timezone.utc) - timedelta(days=day_offset)).strftime("%Y%m%d")
                url = ESPN_SCOREBOARD_URL.format(sport=sport, league=league)
                try:
                    response = await self.client.get(url, params={"dates": date_str})
                    response.raise_for_status()
                except Exception:
                    continue

                for event in response.json().get("events", []):
                    competition = (event.get("competitions") or [{}])[0]
                    competitors = competition.get("competitors", [])
                    for competitor in competitors:
                        display_name = competitor.get("team", {}).get("displayName", "")
                        if team_name.lower() not in display_name.lower():
                            continue

                        score = Decimal(str(competitor.get("score", "0")))
                        opponent = next((c for c in competitors if c is not competitor), {})
                        opponent_score = Decimal(str(opponent.get("score", "0")))
                        results.append({
                            "team": display_name,
                            "league": league,
                            "date": date_str,
                            "won": competitor.get("winner", False),
                            "margin": score - opponent_score,
                        })

        results.sort(key=lambda row: row["date"], reverse=True)
        return results

    def calculate_momentum_score(self, results: list[dict[str, Any]]) -> dict[str, Decimal]:
        """Calculate a momentum score from recent wins and margins."""
        streak = 0
        margin_total = Decimal("0")
        for result in results:
            if not result["won"]:
                break
            streak += 1
            margin_total += result["margin"]

        average_margin = margin_total / Decimal(str(streak)) if streak else Decimal("0")
        momentum = min(Decimal("0.95"), Decimal("0.50") + (Decimal(str(streak)) * Decimal("0.05")) + (average_margin * Decimal("0.005")))
        return {
            "streak": Decimal(str(streak)),
            "average_margin": average_margin,
            "win_probability": max(Decimal("0.05"), momentum),
        }

    async def find_opportunities(self, markets: list[Market]) -> list[dict[str, Any]]:
        """Compare momentum-derived win probabilities against market pricing."""
        opportunities: list[dict[str, Any]] = []
        open_markets = [market for market in markets if market.is_open]

        for market in open_markets:
            if "will" not in market.question.lower() or "win" not in market.question.lower():
                continue

            team_name = self._extract_team_name(market.question)
            if not team_name:
                continue

            recent_results = await self.get_recent_results(team_name)
            if not recent_results:
                continue

            momentum = self.calculate_momentum_score(recent_results)
            if momentum["streak"] < 5:
                continue

            market_price = market.best_yes_price or Decimal("0.5")
            our_probability = momentum["win_probability"]
            edge = our_probability - market_price
            if edge <= Decimal("0.10"):
                continue

            opportunities.append({
                "market_id": market.market_id,
                "question": market.question,
                "team": team_name,
                "market_price": market_price,
                "estimated_probability": our_probability,
                "edge": edge,
                "confidence": min(Decimal("0.90"), Decimal("0.60") + (momentum["streak"] * Decimal("0.03"))),
                "streak": int(momentum["streak"]),
                "average_margin": momentum["average_margin"],
            })

        return opportunities

    def _extract_team_name(self, question: str) -> str | None:
        """Extract the team name from a 'will TEAM win' market."""
        match = re.search(r"will\s+(.+?)\s+win", question, re.IGNORECASE)
        if not match:
            return None
        return match.group(1).strip()
