"""On-device local price and portfolio allocation drift alert evaluator."""

from __future__ import annotations

from src.models.portfolio_models import (
    AlertCondition,
    AlertRule,
    PortfolioSummary,
    QuoteSnapshot,
    TriggeredAlert,
)
from src.utils.config import format_pct, format_usd


class LocalAlertEngine:
    """Evaluates local target-price and concentration-drift alert rules without external servers."""

    def evaluate_alerts(
        self,
        rules: list[AlertRule],
        quotes: dict[str, QuoteSnapshot],
        summary: PortfolioSummary,
    ) -> list[TriggeredAlert]:
        """Return all enabled alert rules whose current market or portfolio values breach thresholds."""
        holdings_by_ticker = {h.ticker: h for h in summary.holdings}
        triggered: list[TriggeredAlert] = []

        for rule in rules:
            if not rule.enabled:
                continue

            ticker = rule.ticker.strip().upper()
            note_suffix = f" — {rule.note}" if rule.note.strip() else ""

            if rule.condition in (AlertCondition.PRICE_ABOVE, AlertCondition.PRICE_BELOW):
                quote = quotes.get(ticker)
                if quote is not None:
                    current_price = quote.price
                elif ticker in holdings_by_ticker:
                    current_price = holdings_by_ticker[ticker].current_price
                else:
                    continue

                if rule.condition == AlertCondition.PRICE_ABOVE and current_price >= rule.threshold:
                    triggered.append(
                        TriggeredAlert(
                            rule=rule,
                            current_value=current_price,
                            message=(
                                f"{ticker} reached {format_usd(current_price)} "
                                f"(target >= {format_usd(rule.threshold)}){note_suffix}"
                            ),
                        )
                    )
                elif rule.condition == AlertCondition.PRICE_BELOW and current_price <= rule.threshold:
                    triggered.append(
                        TriggeredAlert(
                            rule=rule,
                            current_value=current_price,
                            message=(
                                f"{ticker} fell to {format_usd(current_price)} "
                                f"(target <= {format_usd(rule.threshold)}){note_suffix}"
                            ),
                        )
                    )

            elif rule.condition == AlertCondition.ALLOCATION_OVER_PCT:
                holding = holdings_by_ticker.get(ticker)
                if holding is None:
                    continue
                if holding.allocation_pct >= rule.threshold:
                    triggered.append(
                        TriggeredAlert(
                            rule=rule,
                            current_value=holding.allocation_pct,
                            message=(
                                f"{ticker} allocation is {format_pct(holding.allocation_pct, signed=False)} "
                                f"(limit >= {format_pct(rule.threshold, signed=False)}){note_suffix}"
                            ),
                        )
                    )

        return triggered
