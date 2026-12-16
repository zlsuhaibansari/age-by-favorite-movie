# Age by Favorite Movie

An interactive movie-guessing experience that estimates a player's age from the films they recognize and have watched.

## Stack

- `frontend/`: React + Vite + TypeScript
- `backend/`: FastAPI + Uvicorn
- `Dockerfile`: production-style container for the FastAPI service and built React app

The app can load a user's films through a credentialed Letterboxd-compatible API. Without credentials it uses a small curated movie set so the product can still be explored immediately. No database is required yet.

## Letterboxd API

Set these variables before starting the backend:

```bash
export LETTERBOXD_USERNAME=your_username
export LETTERBOXD_API_KEY=your_api_key
export LETTERBOXD_CLIENT_ID=your_oauth_client_id
export LETTERBOXD_CLIENT_SECRET=your_oauth_client_secret
export LETTERBOXD_REDIRECT_URI=http://localhost:8000/api/auth/callback
```

The frontend's “Log in with Letterboxd” button starts an OAuth authorization-code flow with PKCE. FastAPI validates the callback state, exchanges the code, and stores the access token in a server-side session. Set `LETTERBOXD_AUTH_URL` and `LETTERBOXD_TOKEN_URL` if your Letterboxd developer application uses different OAuth endpoints. The in-memory session store is suitable for local development; use a shared database or Redis-backed store before deploying multiple workers.

`LETTERBOXD_API_URL` defaults to `https://api.letterboxd.com/api/v0`, and the default films route is `/users/{username}/films`. If your Letterboxd API account uses a different route, set `LETTERBOXD_FILMS_PATH` as well. The endpoint response may be a list or an object containing `films`, `items`, or `results`; the backend maps the common title, year, genre, and poster fields into the app's movie model. If the request fails, the app falls back to the curated set.

## Run locally

Requirements: Node.js 20+, npm, Python 3.11+, and `uv`.

```bash
cd frontend
npm install
npm run dev
```

In another terminal:

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

The Vite dev server proxies `/api` to `http://localhost:8000`.

## Run with Docker

Build and run the backend/API container:

```bash
docker build -t age-by-favorite-movie .
docker run --rm -p 8000:8000 age-by-favorite-movie
```

Then open `http://localhost:8000`. The container serves the built React frontend and the FastAPI API from one process.

## GitHub Desktop

The project is initialized as a local Git repository. To publish it with GitHub Desktop:

1. Open GitHub Desktop and choose **File → Add Local Repository**.
2. Select this `age-by-favorite-movie` folder.
3. Choose **Publish repository**, set the repository name to `age-by-favorite-movie`, and publish.

