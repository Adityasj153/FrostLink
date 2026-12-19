"""Optional read-only Strands Agents coordinator assistant for administrators.

Safety guardrails:
- Read-only tools only: summarizes pending emergencies, priority drivers,
  and resource shortages.
- Never assigns volunteers autonomously.
- Never mutates emergency statuses.
- Never fabricates weather observations or medical decisions.
- Degrades cleanly to a deterministic rule-based briefing if Strands Agents
  is disabled or not installed.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.authentication.permissions import ensure_role
from backend.config.logging_config import get_logger
from backend.config.settings import get_settings
from backend.database.models import EmergencyStatus, User, UserRole
from backend.services.analytics_service import get_dashboard_analytics
from backend.services.emergency_service import list_emergencies
from backend.services.inventory_service import identify_resource_shortages

logger = get_logger("agents.emergency_agent")


def build_operational_briefing(
    actor: User,
    session: Session | None = None,
) -> dict[str, Any]:
    """Generate a factual, read-only operational briefing for an ADMIN user."""
    ensure_role(actor, {UserRole.ADMIN})

    pending = list_emergencies(
        actor=actor,
        status=EmergencyStatus.PENDING,
        recalculate_waiting_time=True,
        limit=25,
        session=session,
    )
    analytics = get_dashboard_analytics(session=session)
    shortages = identify_resource_shortages(session=session)

    high_priority = [r for r in pending if r["priority_score"] >= 80]
    recommended_actions: list[str] = []

    if high_priority:
        top = high_priority[0]
        recommended_actions.append(
            f"Prioritize manual volunteer assignment for critical request {top['id']} "
            f"(score {top['priority_score']}/100)."
        )
    if shortages:
        worst = shortages[0]
        recommended_actions.append(
            f"Replenish {worst['item_type']} at {worst['shelter_name']} "
            f"(current={worst['quantity']}, threshold={worst['threshold']})."
        )
    if analytics["shelters"]["occupancy_pct"] >= 85.0:
        recommended_actions.append(
            f"Shelter occupancy is high ({analytics['shelters']['occupancy_pct']}%). "
            "Prepare overflow capacity."
        )
    if not recommended_actions:
        recommended_actions.append("No critical escalations detected in current queue.")

    return {
        "mode": "READ_ONLY_DECISION_SUPPORT",
        "pending_count": len(pending),
        "critical_pending_ids": [r["id"] for r in high_priority],
        "shelter_occupancy_pct": analytics["shelters"]["occupancy_pct"],
        "shortage_count": len(shortages),
        "recommended_actions": recommended_actions,
    }


def run_coordinator_agent(
    prompt: str,
    actor: User,
    session: Session | None = None,
) -> dict[str, Any]:
    """Run the optional Strands coordinator agent, or return a deterministic briefing."""
    ensure_role(actor, {UserRole.ADMIN})
    briefing = build_operational_briefing(actor=actor, session=session)
    cfg = get_settings()

    if not cfg.strands_agent_enabled:
        return {
            "agent_used": "DETERMINISTIC_FALLBACK",
            "reason": "STRANDS_AGENT_ENABLED=false",
            "prompt": prompt,
            "briefing": briefing,
        }

    try:
        from strands import Agent, tool  # type: ignore[import-not-found]
    except ImportError:
        logger.info("strands-agents package not installed; using deterministic briefing.")
        return {
            "agent_used": "DETERMINISTIC_FALLBACK",
            "reason": "strands-agents package not installed",
            "prompt": prompt,
            "briefing": briefing,
        }

    @tool
    def fetch_operational_briefing() -> dict[str, Any]:
        """Read-only snapshot of pending emergencies, occupancy, and shortages."""
        return briefing

    agent = Agent(
        system_prompt=(
            "You are FrostLink's read-only emergency coordination assistant. "
            "Summarize facts strictly from tool outputs. Never claim to assign "
            "volunteers, alter statuses, or make medical diagnoses."
        ),
        tools=[fetch_operational_briefing],
    )
    response = agent(prompt)
    return {
        "agent_used": "STRANDS_AGENT",
        "prompt": prompt,
        "response": str(response),
        "briefing": briefing,
    }
