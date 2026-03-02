import uuid

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, StrictInt, StrictStr

from auth import verify_token
from db import pool

load_dotenv()

task_router = APIRouter(prefix="/tasks", tags=["tasks"])


class NewTaskReq(BaseModel):
    title: StrictStr
    description: StrictStr


class NewTaskResp(BaseModel):
    message: StrictStr
    data: dict


@task_router.post("/", response_model=NewTaskResp | dict)
def add_new_task(req: NewTaskReq, payload=Depends(verify_token)):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            new_task = cur.execute(
                """
                INSERT INTO tasks(created_by_id, title, description)
                VALUES (%s, %s, %s)
                RETURNING created_by_id, title, description;
                """,
                (uuid.UUID(payload["user_id"]), req.title, req.description),
            ).fetchone()

        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={
                "message": "task is added",
                "data": {
                    "title": new_task["title"],
                    "description": new_task["description"],
                },
            },
        )
    except HTTPException as e:
        raise HTTPException(
            status_code=status,
            detail=e.__str__(),
        )


class BaseTask(BaseModel):
    id: StrictStr
    created_by_id: StrictStr
    created_at: StrictStr
    updated_at: StrictStr


class AllTaskResp(BaseModel):
    count: StrictInt
    data: list[BaseTask]


@task_router.get("/", response_model=AllTaskResp | dict)
def get_all_task(payload=Depends(verify_token)):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            tasks = cur.execute(
                """
                SELECT * FROM tasks;
                """
            ).fetchall()

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "count": len(tasks),
                "data": tasks,
            },
        )
    except HTTPException as e:
        raise HTTPException(
            status_code=status,
            detail=e.__str__(),
        )


@task_router.get("/task_id", response_model=BaseTask | dict)
def get_task_by_id(task_id: str, payload=Depends(verify_token)):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            task = cur.execute(
                """
                SELECT * FROM tasks WHERE id = %s;
                """,
                (task_id,),
            ).fetchone()

        if task is None:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={
                    "message": f"task with id {task_id} not found",
                },
            )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=task,
        )
    except HTTPException as e:
        raise HTTPException(
            status_code=status,
            detail=e.__str__(),
        )


class UpdateTaskReq(BaseModel):
    title: StrictStr | None = None
    description: StrictStr | None = None


@task_router.patch("/task_id")
def update_task_by_id(task_id: str, req: UpdateTaskReq, payload=Depends(verify_token)):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            clauses = []
            params = []
            if req.title is not None:
                clauses.append("title = %s")
                params.append(req.title)

            if req.description is not None:
                clauses.append("description = %s")
                params.append(req.description)

            params.extend([task_id, payload["user_id"]])

            task = cur.execute(
                f"""
                UPDATE tasks
                SET {", ".join(clauses)}
                WHERE id = %s and created_by_id = %s
                RETURNING created_by_id, title, description;
                """,
                params,
            ).fetchone()

        if task is None:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={
                    "message": f"task with id {task_id} not found",
                },
            )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=jsonable_encoder(task),
        )
    except HTTPException as e:
        raise HTTPException(
            status_code=status,
            detail=e.__str__(),
        )


@task_router.delete("/task_id")
def delete_task_by_id(task_id: str, payload=Depends(verify_token)):
    try:
        with (
            pool.connection() as conn,
            conn.transaction(),
            conn.cursor(row_factory=dict_row) as cur,
        ):
            task = cur.execute(
                """
                DELETE FROM tasks WHERE id = %s AND created_by_id = %s
                RETURNING created_by_id, title, description;
                """,
                (task_id, payload["user_id"]),
            ).fetchone()

        if task is None:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={
                    "message": f"task with id {task_id} not found",
                },
            )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=task,
        )
    except HTTPException as e:
        raise HTTPException(
            status_code=status,
            detail=e.__str__(),
        )
