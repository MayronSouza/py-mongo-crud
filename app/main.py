from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from  bson import ObjectId
from bson.errors import InvalidId
from fastapi import FastAPI, HTTPException, Query, Request, status
from pymongo import ReturnDocument
from app.db import create_mongo_client, get_database
from app.schemas import TaskCreate, TaskResponse, TaskUpdate

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    client = create_mongo_client()
    await client.admin.command("ping")
    db = get_database(client)
    tasks = db["tasks"]
    await tasks.create_index([("done", 1), ("created_at", -1)])

    app.state.mongo_client = client
    app.state.tasks = tasks
    try:
        yield
    finally:
        await client.close()


app = FastAPI(title="Tasks API", lifespan=lifespan)

def parse_object_id(task_id: str) -> ObjectId:
    try:
        return ObjectId(task_id)
    except InvalidId as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ID inválido"
        ) from exc

def serialize_task(doc: dict) -> TaskResponse:
    return TaskResponse(
        _id=str(doc["_id"]),
        title=doc["title"],
        priority=doc["priority"],
        done=doc["done"],
        created_at=doc["created_at"]
    )

@app.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(payload: TaskCreate, request: Request) -> TaskResponse:
    col = request.app.state.tasks
    doc = {
        "title": payload.title,
        "priority": payload.priority,
        "done": False,
        "created_at": datetime.now(timezone.utc)
    }
    result = await col.insert_one(doc)
    doc["_id"] = result.inserted_id
    return serialize_task(doc)

@app.get("/tasks", response_model=list[TaskResponse])
async def list_tasks(
    request: Request,
    only_open: bool = Query(default=False)
) -> list[TaskResponse]:
    col = request.app.state.tasks
    query = {"done": False} if only_open else {}
    cursor = col.find(query).sort("created_at", -1)
    docs = await cursor.to_list(length=100)
    return [serialize_task(doc) for doc in docs]

@app.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: str,
    payload: TaskUpdate,
    request: Request
) -> TaskResponse:
    oid = parse_object_id(task_id)
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nenhum campo para atualizar"
        )

    col = request.app.state.tasks
    updated = await col.find_one_and_update(
        {"_id": oid},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    ) 
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tarefa não encontrada"
        )
    return serialize_task(updated)

@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: str, request: Request) -> None:
    oid = parse_object_id(task_id)
    col = request.app.state.tasks
    result = await col.delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tarefa não encontrada")