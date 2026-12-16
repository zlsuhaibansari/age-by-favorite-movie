import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { ArrowRight, Film, RotateCcw, Sparkles } from "lucide-react";
import "./styles.css";

type Movie = { id: string; title: string; year: number; genre: string; prompt: string };
type GuessResponse = { next_movie: Movie | null; guesses: number; watched: number; finished: boolean; estimated_age: number | null };

function App() {
  const [movies, setMovies] = useState<Movie[]>([]);
  const [current, setCurrent] = useState(0);
  const [watched, setWatched] = useState(0);
  const [result, setResult] = useState<GuessResponse | null>(null);
  const [username, setUsername] = useState("");

  useEffect(() => {
    fetch("/api/auth/me").then((response) => response.json()).then((data) => setUsername(data.username || ""));
    fetch("/api/movies").then((response) => response.json()).then(setMovies);
  }, []);
  const login = async () => { const response = await fetch("/api/auth/login"); const data = await response.json(); if (data.authorization_url) window.location.href = data.authorization_url; };
  const logout = async () => { await fetch("/api/auth/logout", { method: "POST" }); window.location.reload(); };
  const movie = movies[current];
  const answer = async (hasWatched: boolean) => {
    if (!movie) return;
    const response = await fetch("/api/guess", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ movie_id: movie.id, watched: hasWatched }) });
    const data: GuessResponse = await response.json();
    setWatched(data.watched);
    setResult(data);
    if (!data.finished) setCurrent((value) => value + 1);
  };
  const restart = () => { setCurrent(0); setWatched(0); setResult(null); };

  if (!movie) return <main className="shell"><p>Loading your movie deck…</p></main>;
  const finished = result?.finished;
  return <main className="shell">
    <nav><div className="brand"><span className="brand-mark"><Film size={18} /></span> age by favorite movie</div><span className="nav-note">{username ? <button className="account" onClick={logout}>Log out @{username}</button> : <button className="account" onClick={login}>Log in with Letterboxd</button>}</span></nav>
    <section className="hero"><p className="eyebrow"><Sparkles size={14} /> powered by your movie memory</p><h1>How old is your<br /><em>movie soul?</em></h1><p className="intro">Tell us which films you’ve seen. We’ll make a wildly unscientific estimate based on your cinematic DNA.</p></section>
    {finished ? <section className="result-card"><p className="eyebrow">your cinematic age</p><div className="age">{result.estimated_age}<span> years</span></div><p>You’ve watched {watched} of {movies.length} picks. That’s a beautifully opinionated movie history.</p><button className="secondary" onClick={restart}><RotateCcw size={16} /> Start over</button></section> : <section className="quiz-card"><div className="progress-row"><span>film {current + 1} of {movies.length}</span><span>{Math.round((current / movies.length) * 100)}% complete</span></div><div className="progress"><div style={{ width: `${(current / movies.length) * 100}%` }} /></div><div className="movie-prompt"><span className="ticket">{movie.year}</span><p className="eyebrow">{movie.genre}</p><h2>{movie.title}</h2><p>{movie.prompt}. Have you watched it?</p></div><div className="actions"><button className="yes" onClick={() => answer(true)}>Yes, I’ve seen it <ArrowRight size={18} /></button><button className="no" onClick={() => answer(false)}>Not yet</button></div></section>}
    <footer>Not a scientific measurement. Just a good excuse to talk about movies.</footer>
  </main>;
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);

