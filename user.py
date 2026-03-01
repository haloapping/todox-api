import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, StrictStr, model_validator

from auth import verify_token
from db import pool

load_dotenv()

user_router = APIRouter(prefix="/users", tags=["users"])


class UserRegisterReq(BaseModel):
    username: StrictStr
    password: StrictStr
    confirm_password: StrictStr

    @model_validator(mode="after")
    def validator(self):
        validation_err = {}

        password_errs = []
        n_uppercase = 0
        n_lowercase = 0
        n_special_char = 0
        if len(self.password) < 8:
            password_errs.append("at least 8 characters")
        for c in self.password:
            if c.isupper():
                n_uppercase += 1
            if c.islower():
                n_lowercase += 1
            if c.isalnum():
                n_special_char += 1
        if n_uppercase == 0:
            password_errs.append("at least one uppercase letter")
        if n_lowercase == 0:
            password_errs.append("at least one lowercase letter")
        if n_special_char == 0:
            password_errs.append("at least one special character")
        if self.password != self.password:
            password_errs.append("confirm password and password is not match")
        if password_errs:
            validation_err["password"] = password_errs

        confirm_password_errs = []
        n_uppercase = 0
        n_lowercase = 0
        n_special_char = 0
        if len(self.confirm_password) < 8:
            confirm_password_errs.append("at least 8 characters")
        for c in self.confirm_password:
            if c.isupper():
                n_uppercase += 1
            if c.islower():
                n_lowercase += 1
            if c.isalnum():
                n_special_char += 1
        if n_uppercase == 0:
            confirm_password_errs.append("at least one uppercase letter")
        if n_lowercase == 0:
            confirm_password_errs.append("at least one lowercase letter")
        if n_special_char == 0:
            confirm_password_errs.append("at least one special character")

        if self.password != self.confirm_password:
            confirm_password_errs.append("confirm password and password is not match")
        if confirm_password_errs:
            validation_err["confirm_password"] = confirm_password_errs

        if validation_err != {}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=validation_err,
            )

        return self


class UserRegisterResp(BaseModel):
    message: StrictStr
    username: StrictStr


@user_router.post("/register", response_model=UserRegisterResp)
def register(req: UserRegisterReq):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            user = cur.execute(
                """
                INSERT INTO users(username, password)
                VALUES (%s, %s)
                RETURNING username, password;
                """,
                (
                    req.username,
                    bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode(),
                ),
            ).fetchone()

        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={
                "message": "user is registered",
                "username": user["username"],
            },
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=e.__str__(),
        )


class UserLoginReq(BaseModel):
    username: StrictStr
    password: StrictStr

    @model_validator(mode="after")
    def validator(self):
        validation_err = {}

        if len(self.username) == 0:
            validation_err["username"] = ["username is empty"]

        if len(self.password) == 0:
            validation_err["password"] = ["pasword is empty"]

        if validation_err != {}:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=validation_err,
            )

        return self


@user_router.post("/login")
def login(req: UserLoginReq):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            row = cur.execute(
                "SELECT id, password FROM users WHERE username = %s",
                (req.username,),
            ).fetchone()

            if row is None:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"message": "username or password invalid"},
                )
            else:
                isPasswordValid = bcrypt.checkpw(
                    req.password.encode(), row["password"].encode()
                )

                if not isPasswordValid:
                    return JSONResponse(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        content={"message": "username or password invalid"},
                    )

                jwt_token = jwt.encode(
                    payload={
                        "user_id": str(row["id"]),
                        "exp": datetime.now(tz=timezone.utc) + timedelta(minutes=30),
                    },
                    key=os.getenv("JWT_SECRET"),
                )

                return JSONResponse(
                    status_code=status.HTTP_200_OK,
                    content={
                        "token": jwt_token,
                    },
                )
    except HTTPException as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=e.__str__(),
        )


@user_router.get("/account")
def account(payload=Depends(verify_token)):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            row = cur.execute(
                "SELECT id, username FROM users WHERE id = %s",
                (payload["user_id"],),
            ).fetchone()

            if row is None:
                return JSONResponse(
                    status_code=status.HTTP_404_NOT_FOUND,
                    content={"message": "something wrong..."},
                )
            else:
                return JSONResponse(
                    status_code=status.HTTP_200_OK,
                    content=jsonable_encoder(row),
                )
    except HTTPException as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=e.__str__(),
        )


@user_router.patch("/account")
def update_account(payload=Depends(verify_token)):
    pass


@user_router.delete("/user_id")
def remove_account(payload=Depends(verify_token)):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            row = cur.execute(
                "DELETE FROM users WHERE id = %s RETURNING id, username",
                (payload["user_id"],),
            ).fetchone()

            if row is None:
                return JSONResponse(
                    status_code=status.HTTP_404_NOT_FOUND,
                    content={"message": "not found..."},
                )
            else:
                return JSONResponse(
                    status_code=status.HTTP_200_OK,
                    content=jsonable_encoder(row),
                )
    except HTTPException as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=e.__str__(),
        )
