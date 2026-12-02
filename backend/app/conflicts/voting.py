from __future__ import annotations

import json
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from backend.app.db.unit_of_work import UnitOfWork
from backend.app.domain.enums import ConflictStatus, ConflictType, RiskLevel
from backend.app.domain.models import Conflict
from backend.app.llm.interface import LLMProvider
from backend.app.llm.providers import get_llm_provider


class ToolResultCandidate(BaseModel):
    tool_id: str
    reliability: float
    output: Dict[str, Any]


class ResultConflictResolution(BaseModel):
    conflict_id: str
    status: ConflictStatus
    chosen_output: Optional[Dict[str, Any]]
    confidence: float
    rationale: str


class ResultConflictResolver:
    """Resolves disagreements between redundant tool outputs via weighted voting & LLM judge."""

    def __init__(self, llm: Optional[LLMProvider] = None, confidence_threshold: float = 0.70) -> None:
        self.llm = llm or get_llm_provider()
        self.confidence_threshold = confidence_threshold

    async def resolve(
        self,
        uow: UnitOfWork,
        run_id: str,
        task_node_id: Optional[str],
        question: str,
        candidates: List[ToolResultCandidate],
    ) -> ResultConflictResolution:
        if not candidates:
            raise ValueError("At least one candidate is required")

        # 1. Reliability-weighted voting on canonicalized JSON outputs
        vote_weights: Dict[str, float] = {}
        payload_by_sig: Dict[str, Dict[str, Any]] = {}
        total_weight = sum(max(0.01, c.reliability) for c in candidates)

        for c in candidates:
            sig = json.dumps(c.output, sort_keys=True, default=str)
            vote_weights[sig] = vote_weights.get(sig, 0.0) + max(0.01, c.reliability)
            payload_by_sig[sig] = c.output

        # Unanimous agreement
        if len(vote_weights) == 1:
            only_sig = next(iter(vote_weights))
            return ResultConflictResolution(
                conflict_id="no_conflict",
                status=ConflictStatus.RESOLVED,
                chosen_output=payload_by_sig[only_sig],
                confidence=1.0,
                rationale="All redundant tools returned identical output.",
            )

        # Check if a clear quorum exists (> 50% weighted vote)
        sorted_votes = sorted(vote_weights.items(), key=lambda x: x[1], reverse=True)
        top_sig, top_weight = sorted_votes[0]
        vote_confidence = top_weight / total_weight

        cand_a = candidates[0]
        cand_b = candidates[1] if len(candidates) > 1 else candidates[0]

        if vote_confidence >= 0.65 and len(candidates) >= 3:
            conflict = Conflict(
                run_id=run_id,
                task_node_id=task_node_id,
                conflict_type=ConflictType.RESULT.value,
                severity=RiskLevel.MEDIUM.value,
                status=ConflictStatus.RESOLVED.value,
                candidate_a={"tool_id": cand_a.tool_id, "reliability": cand_a.reliability, "output": cand_a.output},
                candidate_b={"tool_id": cand_b.tool_id, "reliability": cand_b.reliability, "output": cand_b.output},
                resolution_strategy="reliability_weighted_quorum",
                resolution_outcome={"chosen": payload_by_sig[top_sig], "confidence": round(vote_confidence, 4)},
                resolved_by="voting_engine",
            )
            await uow.conflicts.create(conflict)
            await uow.commit()
            return ResultConflictResolution(
                conflict_id=conflict.id,
                status=ConflictStatus.RESOLVED,
                chosen_output=payload_by_sig[top_sig],
                confidence=round(vote_confidence, 4),
                rationale=f"Quorum reached via reliability-weighted voting (confidence={vote_confidence:.2f}).",
            )

        # 2. Invoke LLM Judge to adjudicate between top 2 candidates
        adj = await self.llm.adjudicate_conflict(
            question=question,
            candidate_a={"tool_id": cand_a.tool_id, "confidence": cand_a.reliability, **cand_a.output},
            candidate_b={"tool_id": cand_b.tool_id, "confidence": cand_b.reliability, **cand_b.output},
        )

        chosen_cand = cand_a if adj.chosen_candidate == "a" else cand_b
        if adj.confidence < self.confidence_threshold:
            # Escalate to human!
            conflict = Conflict(
                run_id=run_id,
                task_node_id=task_node_id,
                conflict_type=ConflictType.RESULT.value,
                severity=RiskLevel.HIGH.value,
                status=ConflictStatus.ESCALATED.value,
                candidate_a={"tool_id": cand_a.tool_id, "reliability": cand_a.reliability, "output": cand_a.output},
                candidate_b={"tool_id": cand_b.tool_id, "reliability": cand_b.reliability, "output": cand_b.output},
                resolution_strategy="human_escalation",
                resolution_outcome={"llm_confidence": adj.confidence, "rationale": adj.rationale},
                resolved_by=None,
            )
            await uow.conflicts.create(conflict)
            await uow.commit()
            return ResultConflictResolution(
                conflict_id=conflict.id,
                status=ConflictStatus.ESCALATED,
                chosen_output=None,
                confidence=adj.confidence,
                rationale=f"Escalated to human: confidence {adj.confidence:.2f} < threshold {self.confidence_threshold:.2f}. {adj.rationale}",
            )

        conflict = Conflict(
            run_id=run_id,
            task_node_id=task_node_id,
            conflict_type=ConflictType.RESULT.value,
            severity=RiskLevel.MEDIUM.value,
            status=ConflictStatus.RESOLVED.value,
            candidate_a={"tool_id": cand_a.tool_id, "reliability": cand_a.reliability, "output": cand_a.output},
            candidate_b={"tool_id": cand_b.tool_id, "reliability": cand_b.reliability, "output": cand_b.output},
            resolution_strategy="llm_judge",
            resolution_outcome={"chosen": chosen_cand.output, "confidence": adj.confidence, "rationale": adj.rationale},
            resolved_by="llm_judge",
        )
        await uow.conflicts.create(conflict)
        await uow.commit()
        return ResultConflictResolution(
            conflict_id=conflict.id,
            status=ConflictStatus.RESOLVED,
            chosen_output=chosen_cand.output,
            confidence=adj.confidence,
            rationale=adj.rationale,
        )
