"""Authenticated API for the read-only Quality Team Assistant."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from enterprise_flow_ai_api.ai.exceptions import AIConfigurationError, AIError, AITimeoutError
from enterprise_flow_ai_api.ai.embedding_factory import create_embedding_gateway
from enterprise_flow_ai_api.ai.factory import create_ai_gateway
from enterprise_flow_ai_api.api.dependencies import AuthenticatedPrincipal, get_current_principal
from enterprise_flow_ai_api.api.schemas.quality_assistant import QualityAssistantInvestigationRequest, QualityAssistantInvestigationResponse
from enterprise_flow_ai_api.db.session import get_db
from enterprise_flow_ai_api.services.documents.quality_evidence_retrieval_service import QualityEvidenceRetrievalError
from enterprise_flow_ai_api.services.mqt.quality_assistant_orchestration_service import investigate_quality_sample

router = APIRouter(prefix="/quality/assistant", tags=["Quality Assistant"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentPrincipal = Annotated[AuthenticatedPrincipal, Depends(get_current_principal)]

@router.post("/investigations", response_model=QualityAssistantInvestigationResponse)
async def create_quality_assistant_investigation(
    request: QualityAssistantInvestigationRequest, db: DatabaseSession, principal: CurrentPrincipal,
) -> QualityAssistantInvestigationResponse:
    """Answer one bounded question about an authorized quality sample."""
    try:
        return await investigate_quality_sample(
            db, principal=principal, request=request,
            ai_gateway=create_ai_gateway(), embedding_gateway=create_embedding_gateway(),
        )
    except HTTPException:
        db.rollback()
        raise
    except AITimeoutError as exc:
        db.rollback()
        raise HTTPException(status_code=504, detail="The Quality Team Assistant request timed out.") from exc
    except AIConfigurationError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="The Quality Team Assistant is not configured.") from exc
    except (AIError, QualityEvidenceRetrievalError) as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail="The Quality Team Assistant could not complete the investigation.") from exc
    except Exception:
        db.rollback()
        raise
