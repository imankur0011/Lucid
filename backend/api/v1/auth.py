"""
Authentication Token Issuance, Email/Mobile Verification, Password Recovery, and Logout API Router.
Provides cryptographic JWT tokens, OTP verification flows, password reset, and session revocation.
"""

from fastapi import APIRouter, Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
import logging
import uuid
import secrets
import bcrypt
import hashlib
import jwt

logger = logging.getLogger(__name__)

try:
    from backend.config import settings
    from backend.database import get_db
    from backend.models import AppUser, UserVerificationCode, RevokedToken, UserProfile
    from backend.auth.dependencies import (
        get_current_user,
        create_access_token,
        hash_token,
        security_bearer,
        DEMO_USER_ID,
    )
    from backend.schemas import (
        AppUserRead,
        RequestVerificationRequest,
        VerifyCodeRequest,
        ForgotPasswordRequest,
        ResetPasswordRequest,
        ChangePasswordRequest,
        LoginRequest,
    )
except ImportError:
    from config import settings
    from database import get_db
    from models import AppUser, UserVerificationCode, RevokedToken, UserProfile
    from auth.dependencies import (
        get_current_user,
        create_access_token,
        hash_token,
        security_bearer,
        DEMO_USER_ID,
    )
    from schemas import (
        AppUserRead,
        RequestVerificationRequest,
        VerifyCodeRequest,
        ForgotPasswordRequest,
        ResetPasswordRequest,
        ChangePasswordRequest,
        LoginRequest,
    )

router = APIRouter(prefix="/auth", tags=["Authentication"])

try:
    import argon2
    from argon2 import PasswordHasher
    from argon2.exceptions import VerifyMismatchError, VerificationError
    _ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, type=argon2.Type.ID)
except ImportError:
    _ph = None


def hash_password(password: str) -> str:
    """Hashes password using canonical Argon2id with secure salt and memory parameters."""
    if _ph:
        return _ph.hash(password)
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, hashed: Optional[str]) -> bool:
    """Verifies plaintext password against stored Argon2id hash (with legacy bcrypt fallback)."""
    if not hashed or not password:
        return False
    try:
        if hashed.startswith("$argon2"):
            if _ph:
                try:
                    return _ph.verify(hashed, password)
                except (ValueError, TypeError) as exc:
                    logger.debug("Argon2 verification rejected: %s", type(exc).__name__)
                    return False
                except Exception as exc:
                    logger.debug("Argon2 verification mismatch/error: %s", type(exc).__name__)
                    return False
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        logger.debug("Password hash verification failed: %s", type(exc).__name__)
        return False


class TokenRequest(BaseModel):
    """Request payload for issuing a JWT access token via login or demo access."""
    email: Optional[str] = None
    password: Optional[str] = None
    demo_user: bool = False
    mobile_number: Optional[str] = None


class TokenResponse(BaseModel):
    """Response payload containing a signed JWT access token and user metadata."""
    access_token: str
    token_type: str = "bearer"
    user_id: uuid.UUID
    email: Optional[str] = None
    expires_in_seconds: int


@router.post("/token", response_model=TokenResponse)
@router.post("/login", response_model=TokenResponse)
def issue_token(
    payload: TokenRequest,
    db: Session = Depends(get_db),
):
    """
    Issues a cryptographically signed JWT access token.
    - In development mode, `demo_user=True` or omitted email issues a token for the seeded demo user.
    - In staging/production, demo login and passwordless login are disabled (fail-closed).
    - Validates password hash whenever a user account has a password configured.
    """
    is_dev = (settings.app_env or "").lower().strip() in ("development", "dev", "local")
    user = None
    demo_login_used = False

    if payload.demo_user or not payload.email:
        if not is_dev:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Demo authentication is disabled in non-development environments.",
            )
        demo_login_used = True
        # 1. Try DEMO_USER_ID
        user = db.query(AppUser).filter(AppUser.user_id == DEMO_USER_ID).first()
        # 2. Try developer@lucid.local
        if not user:
            user = db.query(AppUser).filter(func.lower(AppUser.email) == "developer@lucid.local").first()
        # 3. Try any active account
        if not user:
            user = db.query(AppUser).filter(AppUser.account_status == "active").first()
        # 4. If STILL None, auto-provision the demo user immediately on the fly (dev only)
        if not user:
            try:
                user = AppUser(
                    user_id=DEMO_USER_ID,
                    identity_provider="local-demo",
                    identity_subject="demo-investor@lucid.local",
                    email="developer@lucid.local",
                    password_hash=hash_password("LucidDevPass123!"),
                    email_verified=True,
                    mobile_verified=True,
                    account_status="active",
                )
                db.add(user)
                db.flush()
                prof = db.query(UserProfile).filter(UserProfile.user_id == DEMO_USER_ID).first()
                if not prof:
                    prof = UserProfile(
                        user_id=DEMO_USER_ID,
                        display_name="Senior Investor",
                        country_code="IN",
                        preferred_currency="INR",
                        investment_experience="intermediate",
                        investment_knowledge_level="intermediate",
                        version_number=1,
                    )
                    db.add(prof)
                db.commit()
                db.refresh(user)
            except SQLAlchemyError as exc:
                logger.warning("Demo user bootstrap rolled back (%s); reusing existing record.", type(exc).__name__)
                db.rollback()
                user = (
                    db.query(AppUser).filter(AppUser.user_id == DEMO_USER_ID).first()
                    or db.query(AppUser).filter(func.lower(AppUser.email) == "developer@lucid.local").first()
                    or db.query(AppUser).first()
                )
        
        # Ensure UserProfile exists for demo user
        if user:
            try:
                prof = db.query(UserProfile).filter(UserProfile.user_id == user.user_id).first()
                if not prof:
                    prof = UserProfile(
                        user_id=user.user_id,
                        display_name="Senior Investor",
                        country_code="IN",
                        preferred_currency="INR",
                        investment_experience="intermediate",
                        investment_knowledge_level="intermediate",
                        version_number=1,
                    )
                    db.add(prof)
                    db.commit()
            except SQLAlchemyError as exc:
                logger.debug("Demo UserProfile bootstrap skipped: %s", type(exc).__name__)
                db.rollback()
    else:
        clean_email = payload.email.lower().strip()
        user = db.query(AppUser).filter(func.lower(AppUser.email) == clean_email).first()
        if not user and is_dev:
            # Auto-provision user in dev mode only
            try:
                pwd_hash = hash_password(payload.password) if payload.password else hash_password("LucidDevPass123!")
                target_id = DEMO_USER_ID if clean_email == "developer@lucid.local" else uuid.uuid4()
                if db.query(AppUser).filter(AppUser.user_id == target_id).first():
                    target_id = uuid.uuid4()
                user = AppUser(
                    user_id=target_id,
                    identity_provider="local-auth",
                    identity_subject=clean_email,
                    email=clean_email,
                    password_hash=pwd_hash,
                    email_verified=True,
                    mobile_verified=True,
                    account_status="active",
                )
                db.add(user)
                db.flush()
                prof = db.query(UserProfile).filter(UserProfile.user_id == user.user_id).first()
                if not prof:
                    prof = UserProfile(
                        user_id=user.user_id,
                        display_name="Senior Investor" if clean_email == "developer@lucid.local" else clean_email.split("@")[0].capitalize(),
                        country_code="IN",
                        preferred_currency="INR",
                        investment_experience="intermediate",
                        investment_knowledge_level="intermediate",
                        version_number=1,
                    )
                    db.add(prof)
                db.commit()
                db.refresh(user)
            except SQLAlchemyError as exc:
                logger.warning("Dev auto-provision rolled back (%s); retrying lookup.", type(exc).__name__)
                db.rollback()
                user = db.query(AppUser).filter(func.lower(AppUser.email) == clean_email).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found for provided credentials. Please check your email or register.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not demo_login_used:
        if user.password_hash:
            if not payload.password or not verify_password(payload.password, user.password_hash):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Incorrect email or password",
                    headers={"WWW-Authenticate": "Bearer"},
                )
        elif not is_dev:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Password not configured for this account. Please reset your password.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    expires_delta = timedelta(days=7)
    token = create_access_token(user.user_id, user.email, expires_delta=expires_delta)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.user_id,
        email=user.email,
        expires_in_seconds=int(expires_delta.total_seconds()),
    )


@router.post("/register", response_model=TokenResponse)
def register_user(
    payload: TokenRequest,
    db: Session = Depends(get_db),
):
    """Explicit registration endpoint that records email, password and issues token."""
    if not payload.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Valid email address is required for registration",
        )
    is_dev = (settings.app_env or "").lower().strip() in ("development", "dev", "local")
    if not is_dev and (not payload.password or len(payload.password) < 8):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password of at least 8 characters is required for registration",
        )
    email_clean = payload.email.lower().strip()
    existing = db.query(AppUser).filter(func.lower(AppUser.email) == email_clean).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists. Please log in.",
        )

    pwd_hash = hash_password(payload.password) if payload.password else None
    mobile_clean = payload.mobile_number.strip() if payload.mobile_number else None
    user = AppUser(
        user_id=uuid.uuid4(),
        identity_provider="local-auth",
        identity_subject=email_clean,
        email=email_clean,
        mobile_number=mobile_clean,
        password_hash=pwd_hash,
        email_verified=False,
        mobile_verified=False,
        account_status="active",
    )
    try:
        db.add(user)
        db.flush()

        # Pre-seed UserProfile for newly registered user so subsequent operations never hit missing profile
        prof = UserProfile(
            user_id=user.user_id,
            display_name=email_clean.split("@")[0].capitalize(),
            country_code="IN",
            preferred_currency="INR",
            investment_experience="beginner",
            investment_knowledge_level="basic",
            version_number=1,
        )
        db.add(prof)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists. Please log in.",
        )
    except SQLAlchemyError as exc:
        logger.warning("Registration failed with DB error: %s", type(exc).__name__)
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Registration failed due to invalid input or database constraint.",
        )

    expires_delta = timedelta(days=7)
    token = create_access_token(user.user_id, user.email, expires_delta=expires_delta)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.user_id,
        email=user.email,
        expires_in_seconds=int(expires_delta.total_seconds()),
    )


@router.post("/request-verification")
def request_verification(
    payload: RequestVerificationRequest,
    db: Session = Depends(get_db),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
):
    """
    4.3 Generates an unforgeable 6-digit OTP for email or mobile verification.
    Stores verification code with a 15-minute expiration.
    """
    recipient = payload.recipient.strip().lower()
    user = None

    # 1. Prefer authenticated user context if JWT token is provided (and not revoked)
    if credentials and credentials.credentials:
        try:
            thash = hash_token(credentials.credentials)
            is_revoked = db.query(RevokedToken).filter(RevokedToken.token_hash == thash).first() is not None
            if not is_revoked:
                token_payload = jwt.decode(
                    credentials.credentials,
                    settings.jwt_secret_key,
                    algorithms=["HS256"],
                    options={"verify_exp": True},
                )
                sub = token_payload.get("sub") or token_payload.get("user_id")
                if sub:
                    user = db.query(AppUser).filter(AppUser.user_id == uuid.UUID(str(sub))).first()
        except (jwt.PyJWTError, ValueError, TypeError) as exc:
            logger.debug("Optional bearer token ignored in /request-verification: %s", type(exc).__name__)

    is_dev = (settings.app_env or "").lower().strip() in ("development", "dev", "local")
    # 2. If unauthenticated, look up matching user by email or mobile
    if not user:
        if "@" in recipient:
            user = db.query(AppUser).filter(func.lower(AppUser.email) == recipient).first()
        else:
            user = db.query(AppUser).filter(AppUser.mobile_number == recipient).first()

    # 3. Development-only fallback to demo user if recipient is not yet linked
    if not user and is_dev:
        user = db.query(AppUser).filter(AppUser.user_id == DEMO_USER_ID).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found for the requested recipient",
        )

    # Invalidate older pending codes of this type scoped to this user & recipient
    db.query(UserVerificationCode).filter(
        UserVerificationCode.user_id == user.user_id,
        UserVerificationCode.recipient == recipient,
        UserVerificationCode.code_type == payload.code_type,
        UserVerificationCode.is_used == False,
    ).update({"is_used": True})

    # Generate 6-digit cryptographic OTP
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)

    ver_rec = UserVerificationCode(
        verification_id=uuid.uuid4(),
        user_id=user.user_id,
        code_type=payload.code_type,
        code_value=otp_code,
        recipient=recipient,
        expires_at=expires_at,
        is_used=False,
    )
    db.add(ver_rec)
    db.commit()

    response_payload: Dict[str, Any] = {
        "status": "success",
        "message": f"Verification code sent to {recipient}",
        "code_type": payload.code_type,
        "expires_in_seconds": 900,
    }
    if is_dev:
        response_payload["demo_code"] = otp_code  # Provided only in development for local testing
    return response_payload


@router.post("/verify-code")
def verify_code(
    payload: VerifyCodeRequest,
    db: Session = Depends(get_db),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
):
    """
    4.3 Verifies the OTP code for email or mobile.
    Marks email_verified or mobile_verified on the user profile.
    """
    recipient = payload.recipient.strip().lower()
    code_val = payload.code.strip()
    now = datetime.now(timezone.utc)

    # Optional authenticated user id (skip revoked tokens)
    auth_user_id = None
    if credentials and credentials.credentials:
        try:
            thash = hash_token(credentials.credentials)
            is_revoked = db.query(RevokedToken).filter(RevokedToken.token_hash == thash).first() is not None
            if not is_revoked:
                token_payload = jwt.decode(
                    credentials.credentials,
                    settings.jwt_secret_key,
                    algorithms=["HS256"],
                    options={"verify_exp": True},
                )
                sub = token_payload.get("sub") or token_payload.get("user_id")
                if sub:
                    auth_user_id = uuid.UUID(str(sub))
        except (jwt.PyJWTError, ValueError, TypeError) as exc:
            logger.debug("Optional bearer token ignored in /verify-code: %s", type(exc).__name__)

    # Look for matching active verification code
    query = (
        db.query(UserVerificationCode)
        .filter(
            UserVerificationCode.recipient == recipient,
            UserVerificationCode.code_type == payload.code_type,
            UserVerificationCode.code_value == code_val,
            UserVerificationCode.is_used == False,
            UserVerificationCode.expires_at >= now,
        )
    )
    if auth_user_id:
        ver_rec = query.filter(UserVerificationCode.user_id == auth_user_id).order_by(UserVerificationCode.created_at.desc()).first()
    else:
        ver_rec = query.order_by(UserVerificationCode.created_at.desc()).first()

    if not ver_rec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code. Please request a new code.",
        )

    ver_rec.is_used = True
    target_user_id = auth_user_id or ver_rec.user_id
    user = db.query(AppUser).filter(AppUser.user_id == target_user_id).first()
    if user:
        if payload.code_type == "email_verification":
            existing_owner = (
                db.query(AppUser)
                .filter(func.lower(AppUser.email) == recipient, AppUser.user_id != user.user_id)
                .first()
            )
            if existing_owner:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This email address is already registered to another account.",
                )
            user.email_verified = True
            user.email = recipient
        elif payload.code_type == "mobile_verification":
            user.mobile_verified = True
            user.mobile_number = recipient
        if user.account_status == "pending":
            user.account_status = "active"
        user.updated_at = datetime.now(timezone.utc)

    db.commit()

    return {
        "status": "verified",
        "message": f"{payload.code_type.replace('_', ' ').capitalize()} verified successfully",
        "email_verified": user.email_verified if user else True,
        "mobile_verified": user.mobile_verified if user else False,
    }


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    """
    4.4 Initiates password recovery by sending a 6-digit reset code to user's registered email.
    """
    email_clean = payload.email.strip().lower()
    user = db.query(AppUser).filter(func.lower(AppUser.email) == email_clean).first()
    if not user:
        # Standard security practice: Don't reveal whether user exists
        return {
            "status": "success",
            "message": f"If an account with {email_clean} exists, a password reset code has been sent.",
            "expires_in_seconds": 900,
        }

    # Invalidate older pending reset codes
    db.query(UserVerificationCode).filter(
        UserVerificationCode.recipient == email_clean,
        UserVerificationCode.code_type == "password_reset",
        UserVerificationCode.is_used == False,
    ).update({"is_used": True})

    reset_code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)

    ver_rec = UserVerificationCode(
        verification_id=uuid.uuid4(),
        user_id=user.user_id,
        code_type="password_reset",
        code_value=reset_code,
        recipient=email_clean,
        expires_at=expires_at,
        is_used=False,
    )
    db.add(ver_rec)
    db.commit()

    is_dev = (settings.app_env or "").lower().strip() in ("development", "dev", "local")
    response_payload: Dict[str, Any] = {
        "status": "success",
        "message": f"If an account with {email_clean} exists, a password reset code has been sent.",
        "expires_in_seconds": 900,
    }
    if is_dev:
        response_payload["demo_code"] = reset_code  # Provided only in development for local testing
    return response_payload


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    """
    4.4 Completes password reset by verifying reset OTP and saving new Argon2id password hash (with bcrypt fallback).
    """
    email_clean = payload.email.strip().lower()
    code_val = payload.code.strip()
    now = datetime.now(timezone.utc)

    ver_rec = (
        db.query(UserVerificationCode)
        .filter(
            UserVerificationCode.recipient == email_clean,
            UserVerificationCode.code_type == "password_reset",
            UserVerificationCode.code_value == code_val,
            UserVerificationCode.is_used == False,
            UserVerificationCode.expires_at >= now,
        )
        .first()
    )

    if not ver_rec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset code",
        )

    user = db.query(AppUser).filter(AppUser.user_id == ver_rec.user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found",
        )

    ver_rec.is_used = True
    user.password_hash = hash_password(payload.new_password)
    user.updated_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "status": "success",
        "message": "Password has been successfully updated. You may now log in with your new credentials.",
    }


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Update password for the currently authenticated user.
    If a password is set, verifies current_password before updating.
    """
    if current_user.password_hash:
        if not payload.current_password or not verify_password(payload.current_password, current_user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )

    current_user.password_hash = hash_password(payload.new_password)
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "status": "success",
        "message": "Password has been updated successfully.",
    }


@router.post("/logout")
def logout(
    credentials = Security(security_bearer),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    4.4 Revokes the active JWT access token, blacklists its hash in PostgreSQL,
    and terminates the user's active session.
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bearer token missing in Authorization header",
        )

    token = credentials.credentials
    thash = hash_token(token)

    # Check if already revoked
    existing = db.query(RevokedToken).filter(RevokedToken.token_hash == thash).first()
    if not existing:
        rev_entry = RevokedToken(
            revocation_id=uuid.uuid4(),
            token_hash=thash,
            user_id=current_user.user_id,
            revoked_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        )
        db.add(rev_entry)
        db.commit()

    return {
        "status": "success",
        "message": "Logged out successfully. Authentication token has been revoked.",
    }


@router.get("/me", response_model=AppUserRead)
def get_current_user_profile(
    current_user: AppUser = Depends(get_current_user),
):
    """Get current authenticated user profile and account status."""
    return current_user


class DeleteAccountPayload(BaseModel):
    """Request payload requiring confirmation phrase and optional password to delete an account."""
    password: Optional[str] = Field(None, description="Current password for verification")
    confirmation_phrase: str = Field(..., description="Must be 'DELETE MY ACCOUNT'")


@router.get("/export-data")
def export_my_data(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Exports all stored account and portfolio data for the authenticated user."""
    try:
        from backend.services.account_deletion_service import export_user_account_data
    except ImportError:
        from services.account_deletion_service import export_user_account_data
    return export_user_account_data(db=db, user=current_user)


@router.post("/delete-account")
@router.delete("/account")
def delete_my_account(
    payload: DeleteAccountPayload,
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Permanently deletes the authenticated user's Lucid account and all associated data."""
    try:
        from backend.services.account_deletion_service import delete_user_account
    except ImportError:
        from services.account_deletion_service import delete_user_account
    token = credentials.credentials if credentials else None
    return delete_user_account(
        db=db,
        user=current_user,
        password=payload.password,
        confirmation_phrase=payload.confirmation_phrase,
        current_token=token,
    )
