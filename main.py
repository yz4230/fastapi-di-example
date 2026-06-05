from fastapi.concurrency import asynccontextmanager
from pydantic import BaseModel
import os
from typing import Optional
import json
import dataclasses
import abc
from fastapi import FastAPI, Depends, status, HTTPException, Request


@dataclasses.dataclass(frozen=True)
class User:
    id: int
    name: str


class UserRepository(abc.ABC):
    @abc.abstractmethod
    def get_user(self, user_id: int) -> Optional[User]:
        pass

    @abc.abstractmethod
    def list_users(self) -> list[User]:
        pass

    @abc.abstractmethod
    def create_user(self, user_name: str) -> User:
        pass

    @abc.abstractmethod
    def update_user(self, user_id: int, user_name: str) -> User:
        pass

    @abc.abstractmethod
    def delete_user(self, user_id: int) -> None:
        pass


class InMemoryUserRepository(UserRepository):
    def __init__(self):
        self.users = {}
        self.next_id = 1

    def get_user(self, user_id: int) -> Optional[User]:
        return self.users.get(user_id)

    def list_users(self) -> list[User]:
        return list(self.users.values())

    def create_user(self, user_name: str) -> User:
        user = User(id=self.next_id, name=user_name)
        self.users[self.next_id] = user
        self.next_id += 1
        return user

    def update_user(self, user_id: int, user_name: str) -> User:
        if user_id in self.users:
            user = User(id=user_id, name=user_name)
            self.users[user_id] = user
            return user
        else:
            raise ValueError("User not found")

    def delete_user(self, user_id: int) -> None:
        if user_id in self.users:
            del self.users[user_id]
        else:
            raise ValueError("User not found")


class JSONUserRepository(UserRepository):
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.users = self.__load_users()

    def __load_users(self) -> list[User]:
        try:
            with open(self.file_path, "r") as f:
                data = json.load(f)
                return [User(**user) for user in data]
        except FileNotFoundError:
            return []

    def __save_users(self) -> None:
        with open(self.file_path, "w") as f:
            json.dump([dataclasses.asdict(user) for user in self.users], f)

    def get_user(self, user_id: int) -> Optional[User]:
        for user in self.users:
            if user.id == user_id:
                return user
        return None

    def list_users(self) -> list[User]:
        return self.users

    def create_user(self, user_name: str) -> User:
        user_id = max((user.id for user in self.users), default=0) + 1
        user = User(id=user_id, name=user_name)
        self.users.append(user)
        self.__save_users()
        return user

    def update_user(self, user_id: int, user_name: str) -> User:
        for i, user in enumerate(self.users):
            if user.id == user_id:
                updated_user = User(id=user_id, name=user_name)
                self.users[i] = updated_user
                self.__save_users()
                return updated_user
        raise ValueError("User not found")

    def delete_user(self, user_id: int) -> None:
        for i, user in enumerate(self.users):
            if user.id == user_id:
                del self.users[i]
                self.__save_users()
                return
        raise ValueError("User not found")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.user_repository = create_user_repository()
    yield


def get_user_repository(request: Request) -> UserRepository:
    return request.app.state.user_repository


app = FastAPI(lifespan=lifespan)


class UserCreateRequest(BaseModel):
    name: str


@app.post("/users/")
def create_user(
    req: UserCreateRequest,
    repo: UserRepository = Depends(get_user_repository),
):
    return repo.create_user(req.name)


@app.get("/users/{user_id}")
def read_user(user_id: int, repo: UserRepository = Depends(get_user_repository)):
    user = repo.get_user(user_id)
    if user:
        return user
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")


@app.get("/users/")
def list_users(repo: UserRepository = Depends(get_user_repository)):
    return repo.list_users()


class UserUpdateRequest(BaseModel):
    name: str


@app.put("/users/{user_id}")
def update_user(
    user_id: int,
    req: UserUpdateRequest,
    repo: UserRepository = Depends(get_user_repository),
):
    try:
        return repo.update_user(user_id, req.name)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )


@app.delete("/users/{user_id}")
def delete_user(user_id: int, repo: UserRepository = Depends(get_user_repository)):
    try:
        repo.delete_user(user_id)
        return {"detail": "User deleted"}
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )


def create_user_repository() -> UserRepository:
    provider = os.getenv("USER_REPOSITORY_PROVIDER")
    if provider == "json":
        return JSONUserRepository(file_path="users.json")
    return InMemoryUserRepository()
