from datetime import date
import base64
import hashlib
import os
import secrets
import time
from typing import Protocol
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field


class Movie(BaseModel):
    id: str
    title: str
    year: int
    genre: str
    prompt: str
    poster_url: str | None = None


class GuessRequest(BaseModel):
    movie_id: str
    watched: bool


class GuessResponse(BaseModel):
    movie: Movie
    next_movie: Movie | None
    guesses: int
    watched: int
    finished: bool
    estimated_age: int | None = Field(default=None, ge=13, le=100)


class MovieProvider(Protocol):
    def get_movies(self, access_token: str | None = None, username: str | None = None) -> list[Movie]: ...


class LetterboxdProvider:
    """Load a user's films from a configured Letterboxd-compatible API.

    Letterboxd API access is credentialed and not enabled for every account. The
    app therefore remains usable without credentials and falls back to the
    curated deck when the integration is not configured or is unavailable.
    """

    def __init__(self) -> None:
        self.api_url = os.getenv("LETTERBOXD_API_URL", "https://api.letterboxd.com/api/v0").rstrip("/")
        self.username = os.getenv("LETTERBOXD_USERNAME", "").strip()
        self.api_key = os.getenv("LETTERBOXD_API_KEY", "").strip()
        self.films_path = os.getenv("LETTERBOXD_FILMS_PATH", "/users/{username}/films")
        self._movies: list[Movie] | None = None
        self._user_movies: dict[str, list[Movie]] = {}

    def get_movies(self, access_token: str | None = None, username: str | None = None) -> list[Movie]:
        if access_token:
            if access_token in self._user_movies:
                return self._user_movies[access_token]
            movies = self._request_movies(access_token, username)
            self._user_movies[access_token] = movies or CURATED_MOVIES
            return self._user_movies[access_token]
        if self._movies is not None:
            return self._movies
        if not self.username or not self.api_key:
            self._movies = CURATED_MOVIES
            return self._movies

        self._movies = self._request_movies(self.api_key, self.username)
        if not self._movies:
            self._movies = CURATED_MOVIES
        return self._movies

    def _request_movies(self, access_token: str, username: str | None) -> list[Movie]:
        try:
            path = self.films_path.format(username=username or self.username)
            response = httpx.get(
                f"{self.api_url}/{path.lstrip('/')}",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"perPage": 100},
                timeout=8,
            )
            response.raise_for_status()
            movies = self._parse_movies(response.json())
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            return []
        return movies

    def _parse_movies(self, payload: object) -> list[Movie]:
        """Normalize common Letterboxd API film payload shapes for the UI."""
        if isinstance(payload, dict):
            items = payload.get("films", payload.get("items", payload.get("results", [])))
        else:
            items = payload
        if not isinstance(items, list):
            return []

        movies: list[Movie] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = item.get("title") or item.get("name")
            movie_id = item.get("id") or item.get("slug")
            if not title or not movie_id:
                continue
            year_value = item.get("year") or item.get("releaseYear") or 0
            try:
                year = int(year_value)
            except (TypeError, ValueError):
                year = 0
            genres = item.get("genres") or item.get("genre") or "Film"
            if isinstance(genres, list):
                genre = ", ".join(str(value) for value in genres[:2]) or "Film"
            else:
                genre = str(genres)
            poster = item.get("posterUrl")
            if not poster and isinstance(item.get("poster"), dict):
                poster = item["poster"].get("url")
            movies.append(Movie(
                id=str(movie_id),
                title=str(title),
                year=year,
                genre=genre,
                prompt="A film from your Letterboxd library",
                poster_url=str(poster) if poster else None,
            ))
        return movies


CURATED_MOVIES = [
    Movie(id="back-to-the-future", title="Back to the Future", year=1985, genre="Adventure", prompt="A time-travel classic"),
    Movie(id="the-matrix", title="The Matrix", year=1999, genre="Sci-fi", prompt="A reality-bending favorite"),
    Movie(id="mean-girls", title="Mean Girls", year=2004, genre="Comedy", prompt="A quotable high-school classic"),
    Movie(id="parasite", title="Parasite", year=2019, genre="Thriller", prompt="A modern genre-bender"),
    Movie(id="toy-story", title="Toy Story", year=1995, genre="Animation", prompt="A childhood comfort watch"),
    Movie(id="get-out", title="Get Out", year=2017, genre="Horror", prompt="A sharp social thriller"),
]

provider: MovieProvider = LetterboxdProvider()
app = FastAPI(title="Age by Favorite Movie API", version="0.1.0")
app.state.sessions = {}
app.state.oauth_states = {}
LETTERBOXD_AUTH_URL = os.getenv("LETTERBOXD_AUTH_URL", "https://api.letterboxd.com/api/v0/auth/authorize")
LETTERBOXD_TOKEN_URL = os.getenv("LETTERBOXD_TOKEN_URL", "https://api.letterboxd.com/api/v0/auth/token")
LETTERBOXD_CLIENT_ID = os.getenv("LETTERBOXD_CLIENT_ID", "").strip()
LETTERBOXD_CLIENT_SECRET = os.getenv("LETTERBOXD_CLIENT_SECRET", "").strip()
LETTERBOXD_REDIRECT_URI = os.getenv("LETTERBOXD_REDIRECT_URI", "http://localhost:8000/api/auth/callback")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:4173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "date": date.today().isoformat()}


@app.get("/api/auth/login")
def login(response: Response) -> dict[str, str]:
    if not LETTERBOXD_CLIENT_ID:
        raise HTTPException(status_code=503, detail="Letterboxd OAuth is not configured")
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    app.state.oauth_states[state] = time.time()
    response.set_cookie("letterboxd_oauth_verifier", verifier, httponly=True, secure=False, samesite="lax", max_age=600)
    params = {"client_id": LETTERBOXD_CLIENT_ID, "redirect_uri": LETTERBOXD_REDIRECT_URI, "response_type": "code", "scope": "identity:read films:read", "state": state, "code_challenge_method": "S256", "code_challenge": challenge}
    return {"authorization_url": f"{LETTERBOXD_AUTH_URL}?{urlencode(params)}"}


@app.get("/api/auth/callback")
def oauth_callback(code: str, state: str, request: Request, response: Response) -> Response:
    issued_at = app.state.oauth_states.pop(state, None)
    if issued_at is None or time.time() - issued_at > 600:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state")
    verifier = request.cookies.get("letterboxd_oauth_verifier")
    if not verifier:
        raise HTTPException(status_code=400, detail="Missing OAuth verifier")
    try:
        token_response = httpx.post(
            LETTERBOXD_TOKEN_URL,
            data={"grant_type": "authorization_code", "code": code, "redirect_uri": LETTERBOXD_REDIRECT_URI, "client_id": LETTERBOXD_CLIENT_ID, "client_secret": LETTERBOXD_CLIENT_SECRET, "code_verifier": verifier},
            timeout=8,
        )
        token_response.raise_for_status()
        token_data = token_response.json()
        access_token = token_data["access_token"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(status_code=502, detail="Letterboxd token exchange failed")

    session_id = secrets.token_urlsafe(32)
    app.state.sessions[session_id] = {"access_token": str(access_token), "username": str(token_data.get("username", ""))}
    response = Response(status_code=307, headers={"Location": f"{FRONTEND_URL}/?logged_in=1"})
    response.set_cookie("letterboxd_session", session_id, httponly=True, secure=False, samesite="lax", max_age=60 * 60 * 24 * 7)
    response.delete_cookie("letterboxd_oauth_verifier")
    return response


@app.get("/api/auth/me")
def current_user(request: Request) -> dict[str, bool | str]:
    session = app.state.sessions.get(request.cookies.get("letterboxd_session", ""))
    return {"authenticated": bool(session), "username": session.get("username", "") if session else ""}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    session_id = request.cookies.get("letterboxd_session", "")
    app.state.sessions.pop(session_id, None)
    response.delete_cookie("letterboxd_session")
    return {"authenticated": False}


def session_for(request: Request) -> dict[str, str] | None:
    return app.state.sessions.get(request.cookies.get("letterboxd_session", ""))


@app.get("/api/movies", response_model=list[Movie])
def get_movies(request: Request) -> list[Movie]:
    session = session_for(request)
    return provider.get_movies(session["access_token"], session.get("username")) if session else provider.get_movies()


@app.post("/api/guess", response_model=GuessResponse)
def submit_guess(payload: GuessRequest, request: Request) -> GuessResponse:
    session = session_for(request)
    movies = provider.get_movies(session["access_token"], session.get("username")) if session else provider.get_movies()
    current = next((movie for movie in movies if movie.id == payload.movie_id), movies[0])
    index = next((i for i, movie in enumerate(movies) if movie.id == current.id), 0)
    next_movie = movies[index + 1] if index + 1 < len(movies) else None
    guesses = index + 1
    watched = guesses if payload.watched else max(0, guesses - 1)
    finished = next_movie is None
    estimated_age = (18 + watched * 5 + (guesses - watched) * 2) if finished else None
    return GuessResponse(movie=current, next_movie=next_movie, guesses=guesses, watched=watched, finished=finished, estimated_age=estimated_age)


# The Docker image copies the Vite build here, allowing one Uvicorn process to
# serve the API and the browser app. In local API-only development this folder
# does not exist, so the mount is skipped. It is mounted last so /api routes
# remain ahead of the catch-all frontend route.
from pathlib import Path

frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")

