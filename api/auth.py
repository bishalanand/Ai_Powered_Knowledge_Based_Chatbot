
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
import logging

from api.models import (
    UserRegister,
    UserLogin,
    UserResponse,
    TokenResponse,
)
from src.core.dependencies import get_current_user
from src.database.models import User
from src.database.connection import get_db
from src.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

# --------------------------------------------------
# USER REGISTRATION
# --------------------------------------------------

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    user_data: UserRegister,
    db: Session = Depends(get_db),
):
    # Normalize email to avoid duplicate accounts caused
    # by differences in capitalization or surrounding spaces.
    email = str(user_data.email).strip().lower()

    # Check whether the email is already registered.
    existing_user = db.execute(
        select(User).where(User.email == email)
    ).scalar_one_or_none()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    # Hash the password before storing it.
    password_hash = hash_password(user_data.password)

    # Create the new user.
    new_user = User(
        name=user_data.name,
        email=email,
        password_hash=password_hash,
        profession=user_data.profession,
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)

    except IntegrityError:
        # Handles a possible duplicate-email race condition.
        # Another request may register the same email after
        # our initial existence check.
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    except SQLAlchemyError:
        db.rollback()

        logger.exception(
            "Database error occurred during user registration."
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to register user at this time.",
        )

    logger.info("User registration completed successfully.")

    return new_user

# --------------------------------------------------
# USER LOGIN
# --------------------------------------------------

@router.post(
    "/login",
    response_model=TokenResponse,
)
def login_user(
    user_data: UserLogin,
    db: Session = Depends(get_db),
):
    email = str(user_data.email).strip().lower()

    try:
        user = db.execute(
            select(User).where(User.email == email)
        ).scalar_one_or_none()

    except SQLAlchemyError:
        db.rollback()

        logger.exception(
            "Database error occurred during user login."
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to log in at this time.",
        )

    # Use the same generic response for an unknown email
    # and an incorrect password.
    if user is None or not verify_password(
        user_data.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # The JWT subject identifies the authenticated user.
    access_token = create_access_token(
        data={"sub": str(user.id)}
    )

    logger.info("User login completed successfully.")

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
    )
    
@router.get(
    "/me",
    response_model=UserResponse,
)
def get_me(
    current_user: User = Depends(get_current_user),
):
    return current_user