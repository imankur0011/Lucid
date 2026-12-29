# What this file is for: Web API routes for reading/updating a user's profile,
# turning plain-English text into a profile draft, confirming it, and exporting or deleting data.
"""
Investor Profile API endpoints (GET, PATCH, versioning, stateless NLP extraction drafts,
explicit continuation, saved-profile diff preview, confirmation, export, and deletion).
"""

from datetime import datetime, timezone
import logging
from typing import List, Optional, Dict, Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, status, Security
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

try:
    from backend.database import get_db
    from backend.models import (
        AppUser,
        UserProfile,
        UserProfileVersion,
        InvestorProfileDraft,
        FinancialGoal,
        RiskAssessment,
        RiskAssessmentAnswer,
        Sector,
        Security as SecurityModel,
        InstrumentListing,
        UserSectorPreference,
        UserSecurityPreference,
    )
    from backend.auth.dependencies import get_current_user, security_bearer
    from backend.api.v1.risk_assessments import calculate_risk_scores
    from backend.schemas import (
        UserProfileRead,
        UserProfileUpdate,
        UserProfileVersionRead,
        NaturalLanguageProfileRequest,
        NaturalLanguageProfileResponse,
        ProfileDraftConfirmRequest,
        ProfileDraftSaveRequest,
        RiskAnswerSubmit,
    )
    from backend.schemas.nlp_profile import (
        ProfileCompletionStatus,
        RiskAssessmentStatus,
        RiskCategoryEnum,
        StructuredInvestorProfile,
    )
    from backend.portfolio_engine.nlp_profile_extractor import (
        extract_investor_profile_nlp,
        merge_profile_with_extracted_data,
        compute_input_fingerprint,
        apply_continuation_update,
        compute_saved_profile_diff,
        LLMExtractionUnavailableError,
    )
    from backend.portfolio_engine.nlp_normalizers import extract_sectors_detailed
    from backend.services.account_deletion_service import (
        export_user_account_data,
        delete_user_account,
    )
except ImportError:
    from database import get_db
    from models import (
        AppUser,
        UserProfile,
        UserProfileVersion,
        InvestorProfileDraft,
        FinancialGoal,
        RiskAssessment,
        RiskAssessmentAnswer,
        Sector,
        Security as SecurityModel,
        InstrumentListing,
        UserSectorPreference,
        UserSecurityPreference,
    )
    from auth.dependencies import get_current_user, security_bearer
    from api.v1.risk_assessments import calculate_risk_scores
    from schemas import (
        UserProfileRead,
        UserProfileUpdate,
        UserProfileVersionRead,
        NaturalLanguageProfileRequest,
        NaturalLanguageProfileResponse,
        ProfileDraftConfirmRequest,
        ProfileDraftSaveRequest,
        RiskAnswerSubmit,
    )
    from schemas.nlp_profile import (
        ProfileCompletionStatus,
        RiskAssessmentStatus,
        RiskCategoryEnum,
        StructuredInvestorProfile,
    )
    from portfolio_engine.nlp_profile_extractor import (
        extract_investor_profile_nlp,
        merge_profile_with_extracted_data,
        compute_input_fingerprint,
        apply_continuation_update,
        compute_saved_profile_diff,
        LLMExtractionUnavailableError,
    )
    from portfolio_engine.nlp_normalizers import extract_sectors_detailed
    from services.account_deletion_service import (
        export_user_account_data,
        delete_user_account,
    )

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/profile", tags=["Investor Profile"])


# Saves a profile change as a brand-new version so older profile history is never lost.
def _apply_profile_versioned_update(
    db: Session,
    current_user: AppUser,
    update_data: Dict[str, Any],
    *,
    change_summary_prefix: str = "Updated attributes",
    commit: bool = True,
) -> UserProfile:
    """Safely versions existing UserProfile into UserProfileVersion before mutating fields."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.user_id).first()
    if not profile:
        profile = UserProfile(
            user_id=current_user.user_id,
            version_number=1,
            country_code="IN",
            preferred_currency="INR",
            investment_experience="beginner",
            investment_knowledge_level="basic",
        )
        db.add(profile)
        db.flush()

    if "mobile_number" in update_data:
        current_user.mobile_number = update_data.pop("mobile_number")
        current_user.updated_at = datetime.now(timezone.utc)
        db.add(current_user)

    if "investment_experience" in update_data:
        if update_data["investment_experience"] not in ("beginner", "intermediate", "experienced"):
            update_data.pop("investment_experience", None)
    if "investment_knowledge_level" in update_data:
        if update_data["investment_knowledge_level"] not in ("basic", "intermediate", "advanced"):
            update_data.pop("investment_knowledge_level", None)

    if update_data:
        for attempt in range(3):
            try:
                max_ver = (
                    db.query(func.max(UserProfileVersion.version_number))
                    .filter(UserProfileVersion.user_id == profile.user_id)
                    .scalar()
                    or 0
                )
                next_ver = max(max_ver + 1, getattr(profile, "version_number", 1) or 1)
                snapshot = UserProfileVersion(
                    profile_version_id=uuid.uuid4(),
                    user_id=profile.user_id,
                    version_number=next_ver,
                    display_name=profile.display_name or "Investor",
                    country_code=profile.country_code or "IN",
                    preferred_currency=profile.preferred_currency or "INR",
                    investment_experience=profile.investment_experience or "beginner",
                    investment_knowledge_level=profile.investment_knowledge_level or "basic",
                    change_summary=f"{change_summary_prefix}: {', '.join(update_data.keys())}",
                    created_at=profile.updated_at or datetime.now(timezone.utc),
                )
                db.add(snapshot)

                for field, val in update_data.items():
                    if val is not None:
                        setattr(profile, field, val)

                profile.version_number = next_ver + 1
                profile.updated_at = datetime.now(timezone.utc)
                if commit:
                    db.commit()
                    db.refresh(profile)
                else:
                    db.flush()
                break
            except Exception:
                if not commit:
                    raise
                db.rollback()
                if attempt == 2:
                    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.user_id).first()
                    for field, val in update_data.items():
                        if val is not None:
                            setattr(profile, field, val)
                    profile.updated_at = datetime.now(timezone.utc)
                    db.commit()
                    db.refresh(profile)
    else:
        if commit:
            db.commit()
            db.refresh(profile)
        else:
            db.flush()

    return profile


# Packs the extracted profile draft, warnings, and missing questions into one clean JSON reply.
def _build_nlp_response(
    *,
    profile: StructuredInvestorProfile,
    draft_id: Optional[str],
    request_id: str,
    input_revision: int,
    input_fingerprint: str,
    analysis_mode: str,
    db: Session,
    current_user: AppUser,
    extraction_status: str = "completed",
    saved_goal_id: Optional[str] = None,
    saved_risk_assessment_id: Optional[str] = None,
    draft_confirmed: bool = False,
) -> NaturalLanguageProfileResponse:
    """Formats a canonical, non-fabricated NaturalLanguageProfileResponse from a validated draft."""
    summary_parts: List[str] = []
    if profile.capital.initial_lump_sum is not None:
        summary_parts.append(f"₹{profile.capital.initial_lump_sum:,.0f} lump sum")
    if profile.capital.monthly_contribution is not None:
        summary_parts.append(f"₹{profile.capital.monthly_contribution:,.0f}/month SIP")
    if profile.capital.quarterly_contribution is not None:
        summary_parts.append(f"₹{profile.capital.quarterly_contribution:,.0f}/quarter")
    if profile.capital.annual_contribution is not None:
        summary_parts.append(f"₹{profile.capital.annual_contribution:,.0f}/year")
    if profile.horizon_months is not None:
        summary_parts.append(f"over {round(profile.horizon_months / 12, 1)} years")
    if profile.risk.assessed_risk_category != RiskCategoryEnum.UNASSESSED:
        summary_parts.append(f"assessed {profile.risk.assessed_risk_category.value.replace('_', ' ')} risk")
    else:
        summary_parts.append("risk assessment pending")

    extracted_dict = profile.to_extracted_profile_dict()
    prefilled = {
        "portfolioName": extracted_dict.get("portfolio_name"),
        "investmentAmount": extracted_dict.get("investment_amount"),
        "horizonMonths": profile.horizon_months,
        "riskCategory": profile.risk.assessed_risk_category.value,
        "experience": profile.experience.experience_level if profile.experience.experience_level != "unspecified" else None,
        "knowledge": profile.experience.knowledge_level if profile.experience.knowledge_level != "unspecified" else None,
        "excludedSectors": profile.preferences.excluded_sectors,
        "preferredSectors": profile.preferences.preferred_sectors,
        "answers": {a.question_id: a.selected_option_id for a in profile.mapped_questionnaire_answers},
    }
    resolved_list = [
        {
            "question_id": a.question_id,
            "question_code": a.question_code,
            "question_text": a.question_text,
            "selected_option_id": a.selected_option_id,
            "selected_option_code": a.selected_option_code,
            "selected_option_label": a.selected_option_label,
            "score": a.score,
        }
        for a in profile.mapped_questionnaire_answers
    ]
    mapped_codes = {a.question_code: a.selected_option_code for a in profile.mapped_questionnaire_answers}
    saved_diff = compute_saved_profile_diff(db, current_user, profile)

    sector_prefs = {
        "include_sectors": profile.preferences.preferred_sectors,
        "exclude_sectors": profile.preferences.excluded_sectors,
        "sector_preference_mode": profile.preferences.sector_preference_mode.value,
        "conditional_constraints": [c.model_dump() for c in profile.preferences.conditional_constraints],
        "sector_constraints": [sc.model_dump() for sc in profile.preferences.sector_constraints],
    }

    return NaturalLanguageProfileResponse(
        extraction_id=profile.extraction_id,
        draft_id=draft_id,
        request_id=request_id,
        input_revision=input_revision,
        input_fingerprint=input_fingerprint,
        analysis_mode="continue" if analysis_mode == "continue" else "replace",
        extraction_status=extraction_status,
        completion_status=profile.completion_status,
        risk_assessment_status=profile.risk.risk_assessment_status,
        eligible_for_portfolio_generation=profile.eligible_for_portfolio_generation,
        eligibility_blocking_reasons=profile.eligibility_blocking_reasons,
        missing_fields=profile.missing_mandatory_fields,
        ambiguous_fields=profile.ambiguous_fields,
        conflicting_fields=profile.conflicting_fields,
        clarification_questions=profile.clarification_questions,
        clarification_items=profile.clarification_items,
        validation_warnings=profile.validation_warnings,
        unsupported_requirements=profile.unsupported_requirements,
        sector_preferences=sector_prefs,
        investor_profile_draft=profile,
        profile=profile,
        saved_profile_diff=saved_diff,
        extraction_metadata=profile.extraction_metadata,
        summary_text="Lucid parsed: " + ", ".join(summary_parts),
        prefilled_questionnaire=prefilled,
        extracted_profile=extracted_dict,
        mapped_option_codes=mapped_codes,
        fiduciary_notes=profile.fiduciary_audit_notes,
        confidence_score=profile.confidence_score,
        extraction_method=profile.extraction_method,
        resolved_questionnaire_answers=resolved_list,
        saved_goal_id=saved_goal_id,
        saved_risk_assessment_id=saved_risk_assessment_id,
        draft_confirmed=draft_confirmed,
    )


# Returns the logged-in user's currently saved investor profile (creates an empty one if missing).
@router.get("", response_model=UserProfileRead)
def get_profile(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve the authenticated investor's profile."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.user_id).first()
    if not profile:
        profile = UserProfile(
            user_id=current_user.user_id,
            version_number=1,
            display_name=current_user.email.split("@")[0] if current_user.email else "Investor",
            country_code="IN",
            preferred_currency="INR",
            investment_experience="beginner",
            investment_knowledge_level="basic",
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


# Updates basic profile details sent from a form and records a new profile version.
@router.patch("", response_model=UserProfileRead)
def update_profile(
    payload: UserProfileUpdate,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Update profile fields for the authenticated investor.
    Automatically versions the prior profile state into UserProfileVersion.
    """
    update_data = payload.model_dump(exclude_unset=True)
    return _apply_profile_versioned_update(db, current_user, update_data)


# Lists every past version of the user's saved profile from newest to oldest.
@router.get("/versions", response_model=List[UserProfileVersionRead])
def get_profile_version_history(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns complete version history of confirmed profile updates for the authenticated investor."""
    return (
        db.query(UserProfileVersion)
        .filter(UserProfileVersion.user_id == current_user.user_id)
        .order_by(UserProfileVersion.version_number.desc())
        .all()
    )


# Main NLP endpoint: reads the user's plain-English text, extracts facts (replace or continue mode),
# and saves the result as a draft while blocking older slow requests from overwriting newer edits.
@router.post("/extract-from-text", response_model=NaturalLanguageProfileResponse)
def extract_profile_from_natural_language(
    payload: NaturalLanguageProfileRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Extracts structured investor information from natural language text.
    - analysis_mode='replace' (default): full stateless replacement from current input snapshot.
      Unmentioned fields become None / NOT_PROVIDED / UNASSESSED; never merges old drafts!
    - analysis_mode='continue': combines explicit follow-up answers with user's referenced base_draft_id.
    - Strictly isolated per authenticated current_user.user_id.
    """
    req_id = payload.request_id or str(uuid.uuid4())
    rev = int(payload.input_revision or 1)
    mode = payload.analysis_mode or "replace"
    input_fp = payload.input_fingerprint or compute_input_fingerprint(
        payload.text,
        analysis_mode=mode,
        base_draft_id=payload.base_draft_id,
        structured_overrides=payload.structured_overrides,
    )

    try:
        # 1. Deduplicate identical unchanged requests ONLY for exact matching fingerprint + mode
        if mode == "replace" and not payload.force_refresh and payload.text.strip():
            cached = (
                db.query(InvestorProfileDraft)
                .filter(
                    InvestorProfileDraft.user_id == current_user.user_id,
                    InvestorProfileDraft.input_fingerprint == input_fp,
                    InvestorProfileDraft.analysis_mode == "replace",
                    InvestorProfileDraft.draft_status.in_(["draft", "awaiting_clarification", "awaiting_confirmation"]),
                )
                .order_by(InvestorProfileDraft.created_at.desc())
                .first()
            )
            if cached and cached.structured_payload:
                cached_prof = StructuredInvestorProfile.model_validate(cached.structured_payload)
                cached_prof.request_id = req_id
                cached_prof.input_revision = rev
                return _build_nlp_response(
                    profile=cached_prof,
                    draft_id=str(cached.draft_id),
                    request_id=req_id,
                    input_revision=rev,
                    input_fingerprint=input_fp,
                    analysis_mode=mode,
                    db=db,
                    current_user=current_user,
                )

        # 2. Extract according to explicit mode BEFORE updating draft table rows (handles slow LLM concurrency cleanly)
        parent_draft_uuid: Optional[uuid.UUID] = None
        if mode == "continue":
            base_prof: Optional[StructuredInvestorProfile] = None
            if payload.base_draft_id:
                try:
                    base_uuid = uuid.UUID(str(payload.base_draft_id))
                except ValueError:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid base_draft_id format.")
                base_draft = (
                    db.query(InvestorProfileDraft)
                    .filter(
                        InvestorProfileDraft.draft_id == base_uuid,
                        InvestorProfileDraft.user_id == current_user.user_id,
                    )
                    .first()
                )
                if not base_draft:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Base profile draft not found for current user.")
                parent_draft_uuid = base_draft.draft_id
                base_prof = StructuredInvestorProfile.model_validate(base_draft.structured_payload)

            follow_txt = (payload.followup_text or payload.text or "").strip()
            follow_prof = extract_investor_profile_nlp(
                follow_txt,
                db=db,
                request_id=req_id,
                input_revision=rev,
                analysis_mode="continue",
                require_llm=payload.require_llm,
                user_id=str(current_user.user_id),
            )
            _, _, _, _, _, _, lifted_excl = extract_sectors_detailed(follow_txt)
            if base_prof is not None:
                profile = apply_continuation_update(
                    base_prof,
                    follow_prof,
                    lifted_exclusions=lifted_excl,
                    structured_overrides=payload.structured_overrides,
                    db=db,
                )
            elif payload.existing_profile:
                profile = merge_profile_with_extracted_data(payload.existing_profile, follow_prof)
            else:
                profile = follow_prof
        else:
            # DEFAULT FULL-REPLACEMENT SEMANTICS: completely ignores any payload.existing_profile or prior draft!
            profile = extract_investor_profile_nlp(
                payload.text,
                db=db,
                request_id=req_id,
                input_revision=rev,
                analysis_mode="replace",
                require_llm=payload.require_llm,
                user_id=str(current_user.user_id),
            )

        # 3. Lock the user row and refresh transaction snapshot AFTER extraction finishes
        # so out-of-order concurrent requests serialize and higher input_revision ALWAYS wins!
        db.query(AppUser).filter(AppUser.user_id == current_user.user_id).with_for_update().first()
        db.expire_all()
        latest_active = (
            db.query(InvestorProfileDraft)
            .filter(
                InvestorProfileDraft.user_id == current_user.user_id,
                InvestorProfileDraft.draft_status.in_(["draft", "awaiting_clarification", "awaiting_confirmation"]),
            )
            .order_by(InvestorProfileDraft.input_revision.desc(), InvestorProfileDraft.created_at.desc())
            .first()
        )
        is_stale_req = bool(latest_active and latest_active.input_revision > rev)
        if not is_stale_req:
            db.query(InvestorProfileDraft).filter(
                InvestorProfileDraft.user_id == current_user.user_id,
                InvestorProfileDraft.input_revision <= rev,
                InvestorProfileDraft.draft_status.in_(["draft", "awaiting_clarification", "awaiting_confirmation"]),
            ).update({InvestorProfileDraft.draft_status: "superseded"}, synchronize_session=False)

        # 4. Persist immutable draft snapshot for user isolation & explicit confirmation workflow
        draft_status_val = (
            "superseded"
            if is_stale_req
            else (
                "awaiting_confirmation"
                if profile.eligible_for_portfolio_generation
                else "awaiting_clarification"
            )
        )
        new_draft = InvestorProfileDraft(
            draft_id=uuid.uuid4(),
            user_id=current_user.user_id,
            request_id=req_id,
            input_revision=rev,
            input_fingerprint=input_fp,
            analysis_mode=mode,
            parent_draft_id=parent_draft_uuid,
            raw_prompt_text=profile.cleaned_user_prompt,
            draft_status=draft_status_val,
            completion_status=profile.completion_status.value,
            risk_assessment_status=profile.risk.risk_assessment_status.value,
            eligible_for_portfolio_generation=bool(profile.eligible_for_portfolio_generation),
            structured_payload=profile.model_dump(mode="json"),
        )
        db.add(new_draft)
        db.commit()
        db.refresh(new_draft)

        return _build_nlp_response(
            profile=profile,
            draft_id=str(new_draft.draft_id),
            request_id=req_id,
            input_revision=rev,
            input_fingerprint=input_fp,
            analysis_mode=mode,
            db=db,
            current_user=current_user,
        )
    except HTTPException:
        raise
    except LLMExtractionUnavailableError as llm_err:
        db.rollback()
        # Supersede stale unconfirmed drafts when replacement fails so old extraction cannot look active!
        if mode == "replace":
            try:
                db.query(InvestorProfileDraft).filter(
                    InvestorProfileDraft.user_id == current_user.user_id,
                    InvestorProfileDraft.draft_status.in_(["draft", "awaiting_clarification", "awaiting_confirmation"]),
                ).update({InvestorProfileDraft.draft_status: "superseded"}, synchronize_session=False)
                db.commit()
            except Exception:
                db.rollback()
        logger.warning("Strict NLP extraction unavailable for user_id=%s rev=%s reason=%s", current_user.user_id, rev, llm_err.reason)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(llm_err),
        )
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as exc:
        db.rollback()
        logger.error("NLP extraction failed for user_id=%s req=%s: %s", current_user.user_id, req_id, type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process natural language profile. Your text has been preserved; please retry.",
        )


# Fetches the user's most recent active NLP profile draft so they can pick up where they left off.
@router.get("/drafts/latest", response_model=NaturalLanguageProfileResponse)
def get_latest_profile_draft(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieves the authenticated user's latest non-superseded NLP profile draft."""
    draft = (
        db.query(InvestorProfileDraft)
        .filter(
            InvestorProfileDraft.user_id == current_user.user_id,
            InvestorProfileDraft.draft_status.in_(["draft", "awaiting_clarification", "awaiting_confirmation", "confirmed"]),
        )
        .order_by(InvestorProfileDraft.input_revision.desc(), InvestorProfileDraft.created_at.desc())
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No profile draft found for investor.")
    prof = StructuredInvestorProfile.model_validate(draft.structured_payload)
    return _build_nlp_response(
        profile=prof,
        draft_id=str(draft.draft_id),
        request_id=draft.request_id,
        input_revision=draft.input_revision,
        input_fingerprint=draft.input_fingerprint,
        analysis_mode=draft.analysis_mode,
        db=db,
        current_user=current_user,
    )


# Loads one specific NLP profile draft (only if it belongs to the logged-in user).
@router.get("/drafts/{draft_id}", response_model=NaturalLanguageProfileResponse)
def get_profile_draft_by_id(
    draft_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieves a specific NLP profile draft owned strictly by the authenticated user."""
    draft = (
        db.query(InvestorProfileDraft)
        .filter(
            InvestorProfileDraft.draft_id == draft_id,
            InvestorProfileDraft.user_id == current_user.user_id,
        )
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile draft not found.")
    prof = StructuredInvestorProfile.model_validate(draft.structured_payload)
    return _build_nlp_response(
        profile=prof,
        draft_id=str(draft.draft_id),
        request_id=draft.request_id,
        input_revision=draft.input_revision,
        input_fingerprint=draft.input_fingerprint,
        analysis_mode=draft.analysis_mode,
        db=db,
        current_user=current_user,
    )


# Lets the user save a half-finished NLP draft and finish answering questions later.
@router.post("/drafts/{draft_id}/save", response_model=NaturalLanguageProfileResponse)
def save_incomplete_profile_draft(
    draft_id: uuid.UUID,
    payload: ProfileDraftSaveRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Saves a preliminary or undecided-capital profile draft without overwriting confirmed records or fabricating amounts."""
    draft = (
        db.query(InvestorProfileDraft)
        .filter(
            InvestorProfileDraft.draft_id == draft_id,
            InvestorProfileDraft.user_id == current_user.user_id,
        )
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile draft not found.")
    prof = StructuredInvestorProfile.model_validate(draft.structured_payload)
    if payload.notes:
        prof.additional_context = payload.notes
    if draft.draft_status == "superseded":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Draft has been superseded by a newer analysis.")
    draft.draft_status = "awaiting_confirmation" if prof.eligible_for_portfolio_generation else "awaiting_clarification"
    draft.structured_payload = prof.model_dump(mode="json")
    db.commit()
    db.refresh(draft)
    return _build_nlp_response(
        profile=prof,
        draft_id=str(draft.draft_id),
        request_id=draft.request_id,
        input_revision=draft.input_revision,
        input_fingerprint=draft.input_fingerprint,
        analysis_mode=draft.analysis_mode,
        db=db,
        current_user=current_user,
    )


# Saves the user's approved NLP draft into real profile, goal, and risk-assessment tables
# (refuses to confirm if mandatory facts or conflicts are still unresolved).
@router.post("/drafts/{draft_id}/confirm", response_model=NaturalLanguageProfileResponse)
def confirm_profile_draft(
    draft_id: uuid.UUID,
    payload: ProfileDraftConfirmRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Explicit user confirmation of a reviewed draft:
    1. Rejects stale/superseded drafts cleanly (HTTP 409).
    2. Applies any final manual field edits via continuation helper.
    3. Persists versioned UserProfile (and optionally goal / deterministic RiskAssessment) ONLY upon explicit confirmation.
    """
    draft = (
        db.query(InvestorProfileDraft)
        .filter(
            InvestorProfileDraft.draft_id == draft_id,
            InvestorProfileDraft.user_id == current_user.user_id,
        )
        .with_for_update()
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile draft not found.")
    if draft.draft_status == "confirmed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This profile draft has already been confirmed.")
    if draft.draft_status == "superseded":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot confirm a superseded draft; analyze current input first.")
    if payload.input_revision < draft.input_revision:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Stale revision cannot confirm newer draft.")

    prof = StructuredInvestorProfile.model_validate(draft.structured_payload)
    if payload.manual_edits:
        prof = apply_continuation_update(prof, prof, structured_overrides=payload.manual_edits, db=db)

    if prof.contradictions:
        raise HTTPException(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            detail=(
                "Cannot confirm profile draft with unresolved contradictions: "
                + "; ".join(c.title for c in prof.contradictions)
            ),
        )
    if not prof.eligible_for_portfolio_generation and not payload.allow_incomplete_confirmation:
        reasons = prof.eligibility_blocking_reasons or ["Required investor profile fields remain incomplete."]
        raise HTTPException(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            detail=(
                "Cannot confirm an incomplete profile draft for portfolio generation. "
                "Use /save to store a draft for later, or complete missing details: "
                + " ".join(reasons)
            ),
        )

    if prof.eligible_for_portfolio_generation:
        prof.completion_status = ProfileCompletionStatus.ELIGIBLE_FOR_PORTFOLIO_GENERATION
    else:
        prof.completion_status = ProfileCompletionStatus.INVESTOR_PROFILE_INCOMPLETE

    # Persist UserProfile ONLY when confirmed
    profile_updates: Dict[str, Any] = {}
    if prof.personal_details.full_name:
        profile_updates["display_name"] = prof.personal_details.full_name[:120]
    if prof.experience.experience_level in ("beginner", "intermediate", "experienced"):
        profile_updates["investment_experience"] = prof.experience.experience_level
    if prof.experience.knowledge_level in ("basic", "intermediate", "advanced"):
        profile_updates["investment_knowledge_level"] = prof.experience.knowledge_level
    if profile_updates:
        _apply_profile_versioned_update(
            db,
            current_user,
            profile_updates,
            change_summary_prefix="Confirmed from NLP draft",
            commit=False,
        )

    # Persist confirmed sector & security preferences into normalized relational tables
    try:
        from backend.portfolio_engine.candidate_selection import _expand_sector_terms
    except ImportError:
        from portfolio_engine.candidate_selection import _expand_sector_terms

    db.query(UserSectorPreference).filter(UserSectorPreference.user_id == current_user.user_id).delete(synchronize_session=False)
    all_sectors = db.query(Sector).all()
    if all_sectors:
        excl_expanded = _expand_sector_terms(prof.preferences.excluded_sectors)
        pref_expanded = _expand_sector_terms(prof.preferences.preferred_sectors)
        for sec_row in all_sectors:
            code_u = (sec_row.sector_code or "").upper()
            name_u = (sec_row.sector_name or "").upper()
            if code_u in excl_expanded or name_u in excl_expanded:
                db.add(UserSectorPreference(user_id=current_user.user_id, sector_id=sec_row.sector_id, preference_type="exclude"))
            elif code_u in pref_expanded or name_u in pref_expanded:
                db.add(UserSectorPreference(user_id=current_user.user_id, sector_id=sec_row.sector_id, preference_type="include"))

    db.query(UserSecurityPreference).filter(UserSecurityPreference.user_id == current_user.user_id).delete(synchronize_session=False)
    seen_sec_pref_ids = set()
    for p_sec, p_type in (
        [(x, "exclude") for x in (prof.preferences.excluded_securities or [])]
        + [(x, "include") for x in (prof.preferences.preferred_securities or [])]
    ):
        sym_up = (getattr(p_sec, "resolved_symbol", None) or "").strip().upper()
        isin_up = (getattr(p_sec, "isin", None) or "").strip().upper()
        matched_sec = None
        if isin_up:
            matched_sec = db.query(SecurityModel).filter(SecurityModel.isin == isin_up).first()
        if not matched_sec and sym_up:
            lst = db.query(InstrumentListing).filter(func.upper(InstrumentListing.symbol) == sym_up).first()
            if lst:
                matched_sec = db.query(SecurityModel).filter(SecurityModel.security_id == lst.security_id).first()
        if matched_sec and matched_sec.security_id not in seen_sec_pref_ids:
            seen_sec_pref_ids.add(matched_sec.security_id)
            db.add(
                UserSecurityPreference(
                    user_id=current_user.user_id,
                    security_id=matched_sec.security_id,
                    preference_type=p_type,
                    reason=(getattr(p_sec, "source_span", None) or "Confirmed via NLP onboarding")[:250],
                )
            )

    saved_goal_id_str: Optional[str] = None
    if payload.save_goal and prof.goals:
        primary_g = prof.goals[0]
        target_amt = primary_g.target_amount or (
            round(prof.effective_investable_capital() * 2.0, 2)
            if prof.effective_investable_capital()
            else None
        )
        if target_amt and target_amt > 0:
            new_goal_id = uuid.uuid4()
            db.add(
                FinancialGoal(
                    goal_id=new_goal_id,
                    user_id=current_user.user_id,
                    goal_name=primary_g.goal_name[:120],
                    goal_type=primary_g.goal_type[:40],
                    target_amount=target_amt,
                    currency_code="INR",
                    priority=1,
                    goal_status="active",
                )
            )
            saved_goal_id_str = str(new_goal_id)

    saved_ra_id_str: Optional[str] = None
    if payload.save_risk_assessment and len(prof.mapped_questionnaire_answers) >= 4:
        ans_objs = [
            RiskAnswerSubmit(
                question_id=uuid.UUID(a.question_id),
                selected_option_id=uuid.UUID(a.selected_option_id),
            )
            for a in prof.mapped_questionnaire_answers
        ]
        tol_score, cap_score, category = calculate_risk_scores(db, ans_objs)
        now = datetime.now(timezone.utc)
        ra = RiskAssessment(
            risk_assessment_id=uuid.uuid4(),
            user_id=current_user.user_id,
            questionnaire_version="nlp-assisted-v2",
            assessment_status="completed",
            risk_tolerance_score=tol_score,
            risk_capacity_score=cap_score,
            risk_category=category,
            started_at=now,
            completed_at=now,
        )
        db.add(ra)
        db.flush()
        saved_ra_id_str = str(ra.risk_assessment_id)
        for a_obj in ans_objs:
            db.add(
                RiskAssessmentAnswer(
                    answer_id=uuid.uuid4(),
                    risk_assessment_id=ra.risk_assessment_id,
                    question_id=a_obj.question_id,
                    selected_option_id=a_obj.selected_option_id,
                )
            )

    draft.draft_status = "confirmed"
    draft.confirmed_at = datetime.now(timezone.utc)
    draft.completion_status = prof.completion_status.value
    draft.risk_assessment_status = prof.risk.risk_assessment_status.value
    draft.eligible_for_portfolio_generation = bool(prof.eligible_for_portfolio_generation)
    draft.structured_payload = prof.model_dump(mode="json")
    db.commit()
    db.refresh(draft)

    return _build_nlp_response(
        profile=prof,
        draft_id=str(draft.draft_id),
        request_id=draft.request_id,
        input_revision=draft.input_revision,
        input_fingerprint=draft.input_fingerprint,
        analysis_mode=draft.analysis_mode,
        db=db,
        current_user=current_user,
        saved_goal_id=saved_goal_id_str,
        saved_risk_assessment_id=saved_ra_id_str,
        draft_confirmed=True,
    )


class DeleteAccountRequest(BaseModel):
    """Request payload requiring confirmation phrase and optional password to delete a profile account."""
    password: Optional[str] = Field(None, description="Current password for verification (required for password accounts)")
    confirmation_phrase: str = Field(..., description="Must exactly match 'DELETE MY ACCOUNT'")


# Downloads a copy of all personal data stored for the logged-in user.
@router.get("/export")
def export_investor_data(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Exports all investor profile, preferences, financial goals, risk assessments,
    portfolios, holdings, drafts, and diagnoses as structured JSON (DPDP / data portability).
    """
    return export_user_account_data(db=db, user=current_user)


# Permanently deletes the logged-in user's account and associated personal records.
@router.post("/delete-account")
@router.delete("")
def delete_account(
    payload: DeleteAccountRequest,
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Permanently deletes the investor account and initiates complete deletion or
    anonymization of all associated personal information, drafts, portfolios, goals,
    risk profiles, and session credentials.
    """
    token = credentials.credentials if credentials else None
    return delete_user_account(
        db=db,
        user=current_user,
        password=payload.password,
        confirmation_phrase=payload.confirmation_phrase,
        current_token=token,
    )
