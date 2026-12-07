import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, time
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from Data import database
from . import accounts, operations as ops
from .security import session_user


@asynccontextmanager
async def lifespan(app):
    database.initialize()
    yield


app = FastAPI(title="CFB Live Predictions", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        v.strip()
        for v in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if v.strip()
    ],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Exception)
async def database_error(request: Request, exc: Exception):
    # Never return connection strings, passwords, SQL statements, or query strings.
    message = str(exc)
    if isinstance(exc, sqlite3.IntegrityError) or "23000" in message:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "That record already exists or references an invalid record."
            },
        )
    if "50001" in message:
        # Procedure messages are application-defined; strip ODBC driver decoration.
        import re

        match = re.search(r"\[SQL Server\](.*?)\s*\(50001\)", message)
        return JSONResponse(
            status_code=400,
            content={
                "detail": match.group(1)
                if match
                else "The database rejected this operation. Check the inputs and game status."
            },
        )
    logging.getLogger("football").error(
        "Database operation failed: %s", type(exc).__name__
    )
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database unavailable. Check the connection settings and apply the database migration."
        },
    )


def current_user(authorization: Annotated[str | None, Header()] = None):
    return session_user(authorization)


User = Annotated[dict, Depends(current_user)]


def owned(user, app_user_id):
    if user["AppUserID"] != app_user_id:
        raise HTTPException(403, "You can only access your own account.")


def admin(user):
    if user["AppUserRole"] != "Admin":
        raise HTTPException(403, "An admin account is required.")


@app.get("/health")
def health():
    database.query("SELECT 1 AS Ready")
    return {"status": "ok", "database": database.backend()}


@app.get("/get_all_teams_by_conference")
def get_all_teams_by_conference(conference: str | None = None):
    return ops.get_all_teams_by_conference(conference)


@app.post("/register_user")
def register_user(
    first_name: Annotated[str, Query(min_length=1, max_length=50)],
    last_name: Annotated[str, Query(min_length=1, max_length=50)],
    app_user_email: Annotated[str, Query(max_length=50)],
    app_user_password: Annotated[str, Query(min_length=10, max_length=128)],
    app_user_role: Literal["User", "Admin"] = "User",
    admin_code: str | None = None,
):
    return accounts.register_user(
        first_name,
        last_name,
        app_user_email,
        app_user_password,
        app_user_role,
        admin_code,
    )


@app.post("/authenticate_user")
def authenticate_user(
    app_user_email: Annotated[str, Query(max_length=50)],
    app_user_password: Annotated[str, Query(max_length=128)],
):
    return accounts.authenticate_user(app_user_email, app_user_password)


@app.get("/me")
def me(user: User):
    return user


@app.post("/logout")
def logout(authorization: Annotated[str | None, Header()] = None):
    return accounts.logout(authorization)


@app.get("/get_favorite_teams")
def get_favorite_teams(app_user_id: int, user: User):
    owned(user, app_user_id)
    return ops.get_favorite_teams(app_user_id)


@app.post("/add_favorite_team")
def add_favorite_team(app_user_id: int, team_id: int, user: User):
    owned(user, app_user_id)
    return ops.add_favorite_team(app_user_id, team_id)


@app.post("/remove_favorite_team")
def remove_favorite_team(app_user_id: int, team_id: int, user: User):
    owned(user, app_user_id)
    return ops.remove_favorite_team(app_user_id, team_id)


@app.get("/get_games")
def get_games(season_year: Annotated[int | None, Query(ge=1900, le=2200)] = None):
    return ops.get_games(season_year)


@app.get("/get_game_results")
def get_game_results(team_id: int):
    return ops.get_game_results(team_id)


@app.get("/get_team_schedule")
def get_team_schedule(
    team_id: int,
    season_year: Annotated[int | None, Query(ge=1900, le=2200)] = None,
    home_away: Literal["Home", "Away"] | None = None,
):
    return ops.get_team_schedule(team_id, season_year, home_away)


@app.get("/get_stadiums")
def get_stadiums():
    return ops.get_stadiums()


@app.post("/schedule_game")
def schedule_game(
    home_team_id: int,
    away_team_id: int,
    game_date: date,
    game_start_time: time,
    stadium_id: int,
    user: User,
):
    admin(user)
    if game_start_time.tzinfo:
        raise HTTPException(
            400, "Enter game time in Eastern time without a timezone suffix."
        )
    return ops.schedule_game(
        home_team_id, away_team_id, game_date, game_start_time, stadium_id
    )


@app.post("/update_game_scores")
def update_game_scores(
    game_id: int,
    home_team_score: Annotated[int, Query(ge=0, le=200)],
    away_team_score: Annotated[int, Query(ge=0, le=200)],
    user: User,
):
    admin(user)
    return ops.update_game_scores(game_id, home_team_score, away_team_score)


@app.post("/submit_prediction")
def submit_prediction(
    app_user_id: int,
    game_id: int,
    predicted_winner_team_id: int,
    predicted_margin: Annotated[int, Query(ge=1, le=200)],
    user: User,
):
    owned(user, app_user_id)
    return ops.submit_prediction(
        app_user_id, game_id, predicted_winner_team_id, predicted_margin
    )


@app.get("/get_predictions")
def get_predictions(app_user_id: int, user: User):
    owned(user, app_user_id)
    return ops.get_predictions(app_user_id)


@app.get("/leaderboard")
def leaderboard():
    return ops.leaderboard()


# Production serves the built React UI from the same origin. Dev uses Vite :5173.
dist = Path(__file__).resolve().parents[1] / "UI" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
