import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowUpRight,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Search,
  Star,
  Trophy,
  CalendarDays,
  Flag,
  LayoutGrid,
  ShieldCheck,
  LogOut,
  X,
  RefreshCw,
} from "lucide-react";
import { request } from "./api";
import "./styles.css";

const kickoff = (g) => new Date(g.KickoffUTC);
const final = (g) => g.HomeScore !== null && g.AwayScore !== null;
const locked = (g) => final(g) || kickoff(g) <= new Date();
const when = (g) =>
  kickoff(g).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const initials = (name) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((x) => x[0])
    .join("");
const safeStored = () => {
  try {
    return JSON.parse(sessionStorage.getItem("football-user") || "null");
  } catch {
    return null;
  }
};

function Modal({ title, children, onClose }) {
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
      aria-labelledby="modal-title"
    >
      <div className="modal-head">
        <h2 id="modal-title">{title}</h2>
        <button
          className="icon-button"
          aria-label="Close dialog"
          onClick={onClose}
        >
          <X size={19} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
function Empty({ title, text, action, actionText }) {
  return (
    <div className="empty">
      <Flag size={29} strokeWidth={1} />
      <h3>{title}</h3>
      <p>{text}</p>
      {action && (
        <button className="button" onClick={action}>
          {actionText}
          <ArrowRight size={16} />
        </button>
      )}
    </div>
  );
}
function SignInPrompt({ open }) {
  return (
    <Empty
      title="Sign in to continue"
      text="Sign in to follow teams and keep track of your picks."
      action={open}
      actionText="Sign in or register"
    />
  );
}

function PredictionBar({ game }) {
  const home = Number(game.HomeVotes || 0);
  const away = Number(game.AwayVotes || 0);
  const total = home + away;
  const homePercent = total ? (home / total) * 100 : 50;
  const awayPercent = total ? 100 - homePercent : 50;
  return (
    <section
      className="prediction-summary"
      aria-label={`User predictions for ${game.AwayUniversity} at ${game.HomeUniversity}`}
    >
      <div className="prediction-summary-heading">
        <span>User predictions</span>
        <span>
          {total} {total === 1 ? "user" : "users"}
        </span>
      </div>
      <div className="prediction-labels">
        <div className="vote-label-home">
          <span>HOME · {game.HomeUniversity}</span>
          <strong className="prediction-count-home">
            {home} <small>{home === 1 ? "user" : "users"}</small>
          </strong>
        </div>
        <div className="vote-label-away">
          <span>AWAY · {game.AwayUniversity}</span>
          <strong className="prediction-count-away">
            {away} <small>{away === 1 ? "user" : "users"}</small>
          </strong>
        </div>
      </div>
      <div
        className={`prediction-bar ${total ? "" : "no-votes"}`}
        role="img"
        aria-label={`Home: ${game.HomeUniversity}, ${home} users. Away: ${game.AwayUniversity}, ${away} users.`}
      >
        <span className="prediction-home" style={{ width: `${homePercent}%` }}>
          {total > 0 && homePercent >= 15 ? `${Math.round(homePercent)}%` : ""}
        </span>
        <span className="prediction-away" style={{ width: `${awayPercent}%` }}>
          {total > 0 && awayPercent >= 15 ? `${Math.round(awayPercent)}%` : ""}
        </span>
      </div>
      {!total && <small className="no-predictions">No predictions yet.</small>}
    </section>
  );
}

function App() {
  const [votesLive, setVotesLive] = useState(true);
  const [user, setUser] = useState(null),
    [view, setView] = useState("games");
  const [games, setGames] = useState([]),
    [teams, setTeams] = useState([]),
    [stadiums, setStadiums] = useState([]),
    [board, setBoard] = useState([]);
  const [favorites, setFavorites] = useState([]),
    [predictions, setPredictions] = useState([]),
    [loading, setLoading] = useState(true),
    [busy, setBusy] = useState("");
  const [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [mode, setMode] = useState(""),
    [modal, setModal] = useState(null);
  const [search, setSearch] = useState(""),
    [conference, setConference] = useState(""),
    [status, setStatus] = useState("Upcoming");
  const [year, setYear] = useState(String(new Date().getFullYear())),
    [page, setPage] = useState(1);
  const userRef = useRef(null),
    refreshId = useRef(0);
  useEffect(() => {
    userRef.current = user;
  }, [user]);
  const clearSession = () => {
    sessionStorage.removeItem("football-user");
    userRef.current = null;
    setUser(null);
    setFavorites([]);
    setPredictions([]);
    setView((v) => (v === "admin" ? "games" : v));
  };
  async function refresh(person = userRef.current) {
    const id = ++refreshId.current;
    const [g, t, s, b, h] = await Promise.all([
      request("/get_games"),
      request("/get_all_teams_by_conference"),
      request("/get_stadiums"),
      request("/leaderboard"),
      request("/health"),
    ]);
    if (id !== refreshId.current) return;
    setGames(g);
    setTeams(t);
    setStadiums(s);
    setBoard(b);
    setMode(h.database);
    if (person) {
      const [f, p] = await Promise.all([
        request(
          "/get_favorite_teams",
          { app_user_id: person.AppUserID },
          "GET",
          person.SessionToken,
        ),
        request(
          "/get_predictions",
          { app_user_id: person.AppUserID },
          "GET",
          person.SessionToken,
        ),
      ]);
      if (
        id !== refreshId.current ||
        person.AppUserID !== userRef.current?.AppUserID
      )
        return;
      setFavorites(f);
      setPredictions(p);
    }
  }
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const stored = safeStored();
        if (stored) {
          try {
            await request("/me", {}, "GET", stored.SessionToken);
            if (alive) {
              userRef.current = stored;
              setUser(stored);
            }
          } catch {
            clearSession();
          }
        }
        await refresh(userRef.current);
      } catch (e) {
        if (alive) setError(e.message);
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);
  useEffect(() => {
    if (loading) return;
    let active = true;
    let pending = false;
    async function updateVotes() {
      if (document.visibilityState !== "visible" || pending) return;
      pending = true;
      const version = refreshId.current;
      try {
        const latestGames = await request("/get_games");
        if (active && version === refreshId.current) {
          setGames(latestGames);
          setVotesLive(true);
        }
      } catch {
        if (active) setVotesLive(false);
      } finally {
        pending = false;
      }
    }
    const timer = setInterval(updateVotes, 10000);
    document.addEventListener("visibilitychange", updateVotes);
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", updateVotes);
    };
  }, [loading]);
  useEffect(() => {
    setPage(1);
  }, [search, conference, status, year, view]);
  async function act(key, fn, message) {
    if (busy) return;
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await fn();
      await refresh();
      if (message) setNotice(message);
    } catch (e) {
      setError(e.message);
      if (e.status === 401) clearSession();
    } finally {
      setBusy("");
    }
  }
  function signed(person) {
    sessionStorage.setItem("football-user", JSON.stringify(person));
    userRef.current = person;
    setUser(person);
    setModal(null);
    return refresh(person);
  }
  async function teamDetails(team, type) {
    setModal({ type: "details", team, kind: type, rows: null });
    setError("");
    try {
      const rows = await request(
        type === "schedule" ? "/get_team_schedule" : "/get_game_results",
        { team_id: team.TeamID },
      );
      setModal((m) =>
        m?.type === "details" && m.team.TeamID === team.TeamID
          ? { ...m, rows }
          : m,
      );
    } catch (e) {
      setError(e.message);
      setModal(null);
    }
  }
  const conferences = [...new Set(teams.map((t) => t.ConferenceName))].sort();
  const years = [
    ...new Set([
      String(new Date().getFullYear()),
      ...games.map((g) => String(g.GameDate).slice(0, 4)),
    ]),
  ]
    .sort()
    .reverse();
  const favoriteIds = new Set(favorites.map((t) => t.TeamID));
  const myPrediction = (g) => predictions.find((p) => p.GameID === g.GameID);
  const correct = predictions.filter((p) => p.Outcome === "Correct").length;
  const filtered = games.filter(
    (g) =>
      (!year || String(g.GameDate).startsWith(year)) &&
      (!search ||
        `${g.HomeUniversity} ${g.AwayUniversity} ${g.HomeTeam} ${g.AwayTeam}`
          .toLowerCase()
          .includes(search.toLowerCase())) &&
      (!conference ||
        teams.some(
          (t) =>
            t.ConferenceName === conference &&
            (t.TeamID === g.HomeTeamID || t.TeamID === g.AwayTeamID),
        )) &&
      (status === "All games" ||
        (status === "Final" ? final(g) : !final(g) && kickoff(g) > new Date())),
  );
  const nav = [
    ["games", "Game center", LayoutGrid],
    ["teams", "My teams", Star],
    ["picks", "My predictions", Flag],
    ["leaderboard", "Leaderboard", Trophy],
    ...(user?.AppUserRole === "Admin"
      ? [["admin", "Admin desk", ShieldCheck]]
      : []),
  ];
  const titles = {
    games: [
      "Game center",
      "College football schedules, scores, and predictions.",
    ],
    teams: ["My teams", "Follow teams and view their schedules and results."],
    picks: ["My predictions", "Review your picks and results."],
    leaderboard: [
      "Leaderboard",
      "Rankings by correct predictions and winning-margin accuracy.",
    ],
    admin: ["Game administration", "Schedule games and update final scores."],
  };
  function gameCard(g) {
    const pred = myPrediction(g);
    return (
      <article className="game-card" key={g.GameID}>
        <div className="game-meta">
          <span className={final(g) ? "tag final" : "tag"}>
            {final(g) ? "FINAL" : locked(g) ? "PICKS CLOSED" : "UPCOMING"}
          </span>
          <span>{when(g)}</span>
        </div>
        <div className="matchup-scoreboard">
          <div className="matchup-side home-side">
            <span className="side-label">HOME</span>
            <span className="team-mark home">{initials(g.HomeUniversity)}</span>
            <h3>{g.HomeUniversity}</h3>
            <small>{g.HomeTeam}</small>
            <strong
              className={g.WinnerTeamID === g.HomeTeamID ? "winning" : ""}
            >
              {final(g) ? g.HomeScore : "—"}
            </strong>
          </div>
          <div className="matchup-versus">VS</div>
          <div className="matchup-side away-side">
            <span className="side-label">AWAY</span>
            <span className="team-mark">{initials(g.AwayUniversity)}</span>
            <h3>{g.AwayUniversity}</h3>
            <small>{g.AwayTeam}</small>
            <strong
              className={g.WinnerTeamID === g.AwayTeamID ? "winning" : ""}
            >
              {final(g) ? g.AwayScore : "—"}
            </strong>
          </div>
        </div>
        <div className="venue">
          <CalendarDays size={13} />
          <span>{g.StadiumName}</span>
        </div>
        <PredictionBar game={g} />
        <div className="card-footer">
          {pred ? (
            <span className="saved">
              <Check size={14} /> {pred.PredictedWinner} +{pred.PredictedMargin}
            </span>
          ) : (
            <span className="muted">
              {final(g)
                ? "Final score"
                : locked(g)
                  ? "Kickoff has passed."
                  : "Choose a winner"}
            </span>
          )}
          {!locked(g) && (
            <button
              className="text-button"
              aria-label={`${pred ? "Edit pick" : "Make a pick"} for ${g.AwayUniversity} at ${g.HomeUniversity}`}
              onClick={() =>
                setModal(
                  user ? { type: "pick", game: g, pred } : { type: "auth" },
                )
              }
            >
              {pred ? "Edit pick" : "Make a pick"}
              <ArrowUpRight size={16} />
            </button>
          )}
          {final(g) && (
            <span className="result-label">
              {g.Winner ? `${g.Winner} wins` : "Tie game"}
            </span>
          )}
        </div>
      </article>
    );
  }
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setView("games");
          }}
        >
          <span className="brand-symbol">CFB</span>
          <span className="brand-wordmark">
            Live Predictions<small>College football</small>
          </span>
        </a>
        <nav aria-label="Main navigation">
          {nav.map(([id, label, Icon]) => (
            <button
              key={id}
              aria-label={label}
              title={label}
              className={view === id ? "nav-item selected" : "nav-item"}
              aria-current={view === id ? "page" : undefined}
              onClick={() => {
                setView(id);
                setError("");
                setNotice("");
              }}
            >
              <Icon size={19} strokeWidth={1.7} />
              <span>{label}</span>
              {id === "teams" && favorites.length > 0 && (
                <small>{favorites.length}</small>
              )}
            </button>
          ))}
        </nav>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div>
            <span className="live-dot" />{" "}
            {mode === "sqlite" ? "DEMO DATA" : "COLLEGE FOOTBALL"}
            <span className="top-divider">/</span>
            <span className="season-label">{year || "ALL"} SEASON</span>
          </div>
          <div className="account">
            {user ? (
              <>
                <span className="avatar">
                  {initials(user.FirstName + " " + user.LastName)}
                </span>
                <span>
                  {user.FirstName}
                  <small>
                    {user.AppUserRole === "Admin" ? "Admin" : "Fan"}
                  </small>
                </span>
                <button
                  className="icon-button"
                  aria-label="Sign out"
                  disabled={!!busy}
                  onClick={() =>
                    act(
                      "logout",
                      async () => {
                        await request("/logout", {}, "POST", user.SessionToken);
                        clearSession();
                      },
                      "Signed out.",
                    )
                  }
                >
                  <LogOut size={17} />
                </button>
              </>
            ) : (
              <button
                className="button small"
                onClick={() => setModal({ type: "auth" })}
              >
                Sign in
                <ArrowRight size={15} />
              </button>
            )}
          </div>
        </header>
        <main id="main">
          <div className="page-heading">
            <div>
              <h1>{titles[view][0]}</h1>
              <p>{titles[view][1]}</p>
            </div>
            <button
              className="icon-button refresh"
              aria-label="Refresh data"
              disabled={!!busy || loading}
              onClick={() =>
                act("refresh", () => Promise.resolve(), "Data refreshed.")
              }
            >
              <RefreshCw size={17} />
              <span>Refresh</span>
            </button>
          </div>
          {error && (
            <div className="message error" role="alert">
              {error}
              <button
                className="text-button"
                onClick={() => act("retry", () => Promise.resolve())}
              >
                Retry
              </button>
            </div>
          )}
          {notice && (
            <div className="message success" role="status">
              {notice}
              <button
                className="icon-button"
                aria-label="Dismiss notification"
                onClick={() => setNotice("")}
              >
                <X size={15} />
              </button>
            </div>
          )}
          {loading ? (
            <div className="loading" role="status">
              Loading games…
            </div>
          ) : (
            <>
              <section className="stats" aria-label="Season at a glance">
                <div>
                  <span>{year || "ALL"} SEASON</span>
                  <strong>
                    {
                      games.filter(
                        (g) => !year || String(g.GameDate).startsWith(year),
                      ).length
                    }
                    <small>scheduled games</small>
                  </strong>
                </div>
                <div>
                  <span>FOLLOWING</span>
                  <strong>
                    {favorites.length.toString().padStart(2, "0")}
                    <small>teams followed</small>
                  </strong>
                </div>
                <div>
                  <span>PREDICTIONS</span>
                  <strong>
                    {predictions.length.toString().padStart(2, "0")}
                    <small>predictions made</small>
                  </strong>
                </div>
                <div className="stat-accent">
                  <span>CORRECT PICKS</span>
                  <strong>
                    {correct.toString().padStart(2, "0")}
                    <small>correct predictions</small>
                  </strong>
                </div>
              </section>
              {view === "games" && (
                <>
                  <div className="section-title">
                    <div>
                      <h2>Games</h2>
                      <span>
                        Predictions close at kickoff.{" "}
                        {votesLive
                          ? "Vote counts update every 10 seconds."
                          : "Vote updates paused. Use Refresh to retry."}
                      </span>
                    </div>
                    <label className="season-select">
                      <span className="sr-only">Season</span>
                      <select
                        aria-label="Season"
                        value={year}
                        onChange={(e) => setYear(e.target.value)}
                      >
                        <option value="">All seasons</option>
                        {years.map((y) => (
                          <option key={y}>{y}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div className="filters">
                    <div className="tabs" role="group" aria-label="Game status">
                      {["Upcoming", "Final", "All games"].map((s) => (
                        <button
                          key={s}
                          className={status === s ? "active" : ""}
                          aria-pressed={status === s}
                          onClick={() => setStatus(s)}
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                    <div className="filter-inputs">
                      <label className="search">
                        <Search size={16} />
                        <input
                          aria-label="Search teams"
                          placeholder="Search games"
                          value={search}
                          onChange={(e) => setSearch(e.target.value)}
                        />
                      </label>
                      <select
                        aria-label="Filter conference"
                        value={conference}
                        onChange={(e) => setConference(e.target.value)}
                      >
                        <option value="">All conferences</option>
                        {conferences.map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                      </select>
                    </div>
                  </div>
                  {filtered.length ? (
                    <>
                      <div className="game-grid">
                        {filtered
                          .slice((page - 1) * 12, page * 12)
                          .map(gameCard)}
                      </div>
                      <div className="pagination">
                        <span>{filtered.length} matchups</span>
                        <div>
                          <button
                            className="icon-button"
                            aria-label="Previous page"
                            disabled={page === 1}
                            onClick={() => setPage((p) => p - 1)}
                          >
                            <ChevronLeft size={17} />
                          </button>
                          <span>
                            {page} / {Math.ceil(filtered.length / 12)}
                          </span>
                          <button
                            className="icon-button"
                            aria-label="Next page"
                            disabled={page * 12 >= filtered.length}
                            onClick={() => setPage((p) => p + 1)}
                          >
                            <ChevronRight size={17} />
                          </button>
                        </div>
                      </div>
                    </>
                  ) : (
                    <Empty
                      title="No games match your filters."
                      text="Try another season, conference, or the Final tab."
                    />
                  )}
                </>
              )}
              {view === "teams" &&
                (!user ? (
                  <SignInPrompt open={() => setModal({ type: "auth" })} />
                ) : (
                  <>
                    <div className="section-title">
                      <div>
                        <h2>Followed teams</h2>
                        <span>Schedules and results for your teams.</span>
                      </div>
                    </div>
                    {favorites.length ? (
                      <div className="favorite-grid">
                        {favorites.map((t) => (
                          <article className="favorite-card" key={t.TeamID}>
                            <span className="team-mark home">
                              {initials(t.UniversityName)}
                            </span>
                            <div>
                              <small>{t.ConferenceName}</small>
                              <h3>{t.UniversityName}</h3>
                              <p>{t.TeamName}</p>
                            </div>
                            <div className="team-links">
                              <button
                                onClick={() => teamDetails(t, "schedule")}
                              >
                                Schedule
                                <ArrowUpRight size={14} />
                              </button>
                              <button onClick={() => teamDetails(t, "results")}>
                                Results
                                <ArrowUpRight size={14} />
                              </button>
                            </div>
                          </article>
                        ))}
                      </div>
                    ) : (
                      <Empty
                        title="No followed teams"
                        text="Follow a team below to see its schedule and results."
                      />
                    )}
                    <div className="section-title">
                      <div>
                        <h2>All teams</h2>
                        <span>{teams.length} teams available.</span>
                      </div>
                      <label className="search">
                        <Search size={16} />
                        <input
                          aria-label="Search all teams"
                          placeholder="Search teams"
                          value={search}
                          onChange={(e) => setSearch(e.target.value)}
                        />
                      </label>
                    </div>
                    <div className="team-list">
                      {teams
                        .filter((t) =>
                          `${t.UniversityName} ${t.TeamName}`
                            .toLowerCase()
                            .includes(search.toLowerCase()),
                        )
                        .map((t) => (
                          <div className="team-row" key={t.TeamID}>
                            <span className="team-mark">
                              {initials(t.UniversityName)}
                            </span>
                            <div>
                              <h3>{t.UniversityName}</h3>
                              <small>
                                {t.TeamName} · {t.ConferenceName}
                              </small>
                            </div>
                            <button
                              className={
                                favoriteIds.has(t.TeamID)
                                  ? "follow following"
                                  : "follow"
                              }
                              disabled={!!busy}
                              aria-label={`${favoriteIds.has(t.TeamID) ? "Unfollow" : "Follow"} ${t.UniversityName}`}
                              onClick={() =>
                                act(`follow-${t.TeamID}`, () =>
                                  request(
                                    favoriteIds.has(t.TeamID)
                                      ? "/remove_favorite_team"
                                      : "/add_favorite_team",
                                    {
                                      app_user_id: user.AppUserID,
                                      team_id: t.TeamID,
                                    },
                                    "POST",
                                    user.SessionToken,
                                  ),
                                )
                              }
                            >
                              <Star
                                size={15}
                                fill={
                                  favoriteIds.has(t.TeamID)
                                    ? "currentColor"
                                    : "none"
                                }
                              />
                              {favoriteIds.has(t.TeamID)
                                ? "Following"
                                : "Follow"}
                            </button>
                          </div>
                        ))}
                    </div>
                  </>
                ))}
              {view === "picks" &&
                (!user ? (
                  <SignInPrompt open={() => setModal({ type: "auth" })} />
                ) : predictions.length ? (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Matchup</th>
                          <th>Your pick</th>
                          <th>Margin</th>
                          <th>Outcome</th>
                        </tr>
                      </thead>
                      <tbody>
                        {predictions.map((p) => {
                          const g = games.find((g) => g.GameID === p.GameID);
                          return (
                            <tr key={p.GamePredictionID}>
                              <td>
                                {g
                                  ? `${g.AwayUniversity} at ${g.HomeUniversity}`
                                  : `Game ${p.GameID}`}
                                <small>{g && when(g)}</small>
                              </td>
                              <td>{p.PredictedWinner}</td>
                              <td>+{p.PredictedMargin}</td>
                              <td>
                                <span
                                  className={`outcome ${p.Outcome.toLowerCase()}`}
                                >
                                  {p.Outcome}
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <Empty
                    title="No predictions yet"
                    text="Choose an upcoming game to make a prediction."
                    action={() => setView("games")}
                    actionText="Find a matchup"
                  />
                ))}
              {view === "leaderboard" && (
                <>
                  <div className="leader-note">
                    <Trophy size={22} />
                    <p>
                      Most correct winners takes the lead. Tied? The closest
                      combined margin wins.
                      <small>
                        Pending games do not count as correct predictions. Tied
                        games have no winning pick.
                      </small>
                    </p>
                  </div>
                  {board.length ? (
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Rank</th>
                            <th>Fan</th>
                            <th>Correct</th>
                            <th>Settled</th>
                            <th>Accuracy</th>
                            <th>Margin error</th>
                          </tr>
                        </thead>
                        <tbody>
                          {board.map((p, i) => (
                            <tr
                              key={p.AppUserID}
                              className={
                                p.AppUserID === user?.AppUserID ? "my-row" : ""
                              }
                            >
                              <td>
                                <span className={i < 3 ? "rank top" : "rank"}>
                                  {String(i + 1).padStart(2, "0")}
                                </span>
                              </td>
                              <td>
                                {p.FirstName} {p.LastName}
                                {p.AppUserID === user?.AppUserID && (
                                  <span className="you">YOU</span>
                                )}
                              </td>
                              <td>
                                <strong>{p.Correct}</strong>
                              </td>
                              <td>{p.Settled}</td>
                              <td>
                                {p.Settled
                                  ? Math.round((p.Correct / p.Settled) * 100)
                                  : 0}
                                %
                              </td>
                              <td>{p.MarginError}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <Empty
                      title="No rankings yet"
                      text="Rankings appear after fans submit predictions."
                    />
                  )}
                </>
              )}
              {view === "admin" && user?.AppUserRole === "Admin" && (
                <Admin
                  teams={teams}
                  stadiums={stadiums}
                  games={games}
                  busy={busy}
                  run={(path, params, message) =>
                    act(
                      path,
                      () => request(path, params, "POST", user.SessionToken),
                      message,
                    )
                  }
                />
              )}
            </>
          )}
          <footer>
            <span>CFB Live Predictions</span>
            <span>Game times shown in your local timezone.</span>
          </footer>
        </main>
      </div>
      {modal?.type === "auth" && (
        <Auth onClose={() => setModal(null)} onSigned={signed} mode={mode} />
      )}
      {modal?.type === "pick" && (
        <Prediction
          error={error}
          game={modal.game}
          prediction={modal.pred}
          busy={busy}
          onClose={() => setModal(null)}
          onSave={(params) =>
            act(
              "pick",
              async () => {
                await request(
                  "/submit_prediction",
                  { app_user_id: user.AppUserID, ...params },
                  "POST",
                  user.SessionToken,
                );
                setModal(null);
              },
              "Prediction saved.",
            )
          }
        />
      )}
      {modal?.type === "details" && (
        <Modal
          title={`${modal.team.UniversityName} · ${modal.kind === "schedule" ? "Schedule" : "Results"}`}
          onClose={() => setModal(null)}
        >
          {modal.rows === null ? (
            <p role="status">Loading…</p>
          ) : modal.rows.length ? (
            <div className="schedule-list">
              {modal.rows.map((g) => (
                <div key={g.GameID}>
                  <div>
                    <strong>
                      {modal.kind === "schedule"
                        ? `${g.HomeAway === "Home" ? "vs." : "at"} ${g.OpponentUniversity}`
                        : `${g.AwayUniversity} at ${g.HomeUniversity}`}
                    </strong>
                    <small>
                      {when(g)} · {g.StadiumName}
                    </small>
                  </div>
                  <b>
                    {modal.kind === "schedule"
                      ? g.TeamScore === null
                        ? "—"
                        : `${g.TeamScore}–${g.OpponentScore}`
                      : `${g.AwayScore}–${g.HomeScore}`}
                  </b>
                </div>
              ))}
            </div>
          ) : (
            <Empty
              title="No games to show yet."
              text="Games will appear here when the schedule or final scores are available."
            />
          )}
        </Modal>
      )}
    </div>
  );
}

function Auth({ onClose, onSigned, mode }) {
  const [register, setRegister] = useState(false),
    [role, setRole] = useState("User"),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const data = Object.fromEntries(new FormData(e.currentTarget));
    try {
      const person = await request(
        register ? "/register_user" : "/authenticate_user",
        data,
        "POST",
      );
      await onSigned(person);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={register ? "Create an account" : "Sign in"} onClose={onClose}>
      <p className="modal-intro">CFB Live Predictions</p>
      {error && (
        <div className="message error" role="alert">
          {error}
        </div>
      )}
      <form onSubmit={submit}>
        {register && (
          <div className="form-grid">
            <label>
              First name
              <input
                name="first_name"
                autoComplete="given-name"
                required
                maxLength={50}
              />
            </label>
            <label>
              Last name
              <input
                name="last_name"
                autoComplete="family-name"
                required
                maxLength={50}
              />
            </label>
          </div>
        )}
        <label>
          Email
          <input
            name="app_user_email"
            type="email"
            autoComplete="email"
            required
            maxLength={50}
          />
        </label>
        <label>
          Password
          <input
            aria-label="Password"
            name="app_user_password"
            type="password"
            autoComplete={register ? "new-password" : "current-password"}
            required
            minLength={register ? 10 : 1}
            maxLength={128}
          />
          {register && <small>At least 10 characters.</small>}
        </label>
        {register && (
          <>
            <label>
              Account type
              <select
                aria-label="Account type"
                name="app_user_role"
                value={role}
                onChange={(e) => setRole(e.target.value)}
              >
                <option value="User">Fan</option>
                <option value="Admin">Admin</option>
              </select>
            </label>
            {role === "Admin" && (
              <label>
                Admin setup code
                <input name="admin_code" type="password" required />
                <small>Provided by the app owner.</small>
              </label>
            )}
          </>
        )}
        <button className="button full" disabled={busy}>
          {busy ? "One moment…" : register ? "Create account" : "Sign in"}
          <ArrowRight size={17} />
        </button>
      </form>
      <p className="auth-switch">
        {register ? "Already have an account?" : "Need an account?"}{" "}
        <button
          className="text-button"
          onClick={() => {
            setRegister((v) => !v);
            setError("");
          }}
        >
          {register ? "Sign in" : "Create an account"}
        </button>
      </p>
      {mode === "sqlite" && (
        <div className="demo-note">
          Local demo: <b>fan@example.com</b> / FootballDemo123!
          <br />
          Admin: <b>admin@example.com</b> / FootballAdmin123!
        </div>
      )}
    </Modal>
  );
}
function Prediction({ game, prediction, onClose, onSave, busy, error }) {
  const [winner, setWinner] = useState(
    prediction?.PredictedWinnerTeamID || game.HomeTeamID,
  );
  return (
    <Modal title="Game prediction" onClose={onClose}>
      {error && (
        <div className="message error" role="alert">
          {error}
        </div>
      )}
      <p className="modal-intro">
        {game.AwayUniversity} at {game.HomeUniversity}
        <br />
        <small>{when(game)} · Picks lock at kickoff.</small>
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSave({
            game_id: game.GameID,
            predicted_winner_team_id: winner,
            predicted_margin: new FormData(e.currentTarget).get("margin"),
          });
        }}
      >
        <fieldset>
          <legend>Who wins?</legend>
          <div className="pick-options">
            {[
              [game.AwayTeamID, game.AwayUniversity],
              [game.HomeTeamID, game.HomeUniversity],
            ].map(([id, name]) => (
              <label
                key={id}
                className={winner === id ? "pick-option chosen" : "pick-option"}
              >
                <input
                  type="radio"
                  name="winner"
                  value={id}
                  checked={winner === id}
                  onChange={() => setWinner(id)}
                />
                <span className="team-mark">{initials(name)}</span>
                <strong>{name}</strong>
                {winner === id && <Check size={17} />}
              </label>
            ))}
          </div>
        </fieldset>
        <label>
          Winning margin
          <input
            aria-label="Winning margin"
            name="margin"
            type="number"
            min="1"
            max="200"
            defaultValue={prediction?.PredictedMargin || 7}
            required
          />
          <small>How many points will your winner win by?</small>
        </label>
        <button className="button full" disabled={!!busy}>
          {busy ? "Saving…" : "Save prediction"}
          <Flag size={16} />
        </button>
      </form>
    </Modal>
  );
}
function Admin({ teams, stadiums, games, busy, run }) {
  const [selected, setSelected] = useState("");
  const game = games.find((g) => String(g.GameID) === selected);
  const teamOptions = teams.map((t) => (
    <option key={t.TeamID} value={t.TeamID}>
      {t.UniversityName}
    </option>
  ));
  return (
    <div className="admin-grid">
      <section className="panel">
        <div className="panel-heading">
          <CalendarDays size={22} />
          <div>
            <h2>Schedule a game</h2>
            <p>Enter kickoff times in Eastern time.</p>
          </div>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run(
              "/schedule_game",
              Object.fromEntries(new FormData(e.currentTarget)),
              "Game added to the schedule.",
            );
          }}
        >
          <label>
            Home team
            <select
              aria-label="Home team"
              name="home_team_id"
              required
              defaultValue=""
            >
              <option value="" disabled>
                Choose a home team
              </option>
              {teamOptions}
            </select>
          </label>
          <label>
            Away team
            <select
              aria-label="Away team"
              name="away_team_id"
              required
              defaultValue=""
            >
              <option value="" disabled>
                Choose an away team
              </option>
              {teamOptions}
            </select>
          </label>
          <div className="form-grid">
            <label>
              Game date
              <input
                aria-label="Game date"
                name="game_date"
                type="date"
                required
              />
            </label>
            <label>
              Kickoff (Eastern)
              <input
                aria-label="Kickoff (Eastern)"
                name="game_start_time"
                type="time"
                required
              />
            </label>
          </div>
          <label>
            Stadium
            <select
              aria-label="Stadium"
              name="stadium_id"
              required
              defaultValue=""
            >
              <option value="" disabled>
                Choose a stadium
              </option>
              {stadiums.map((s) => (
                <option key={s.StadiumID} value={s.StadiumID}>
                  {s.StadiumName} · {s.StadiumCity}
                </option>
              ))}
            </select>
          </label>
          <button className="button full" disabled={!!busy}>
            Schedule game
            <ArrowRight size={16} />
          </button>
        </form>
      </section>
      <section className="panel">
        <div className="panel-heading">
          <ShieldCheck size={22} />
          <div>
            <h2>Update final scores</h2>
            <p>Publishing scores settles predictions.</p>
          </div>
        </div>
        <form
          key={selected}
          onSubmit={(e) => {
            e.preventDefault();
            run(
              "/update_game_scores",
              Object.fromEntries(new FormData(e.currentTarget)),
              "Scores and prediction results updated.",
            );
          }}
        >
          <label>
            Game
            <select
              aria-label="Game"
              name="game_id"
              value={selected}
              required
              onChange={(e) => setSelected(e.target.value)}
            >
              <option value="" disabled>
                Choose a game
              </option>
              {games.map((g) => (
                <option key={g.GameID} value={g.GameID}>
                  {String(g.GameDate).slice(0, 10)} · {g.AwayUniversity} at{" "}
                  {g.HomeUniversity}
                </option>
              ))}
            </select>
          </label>
          {game && (
            <>
              <label>
                {game.HomeUniversity} score
                <input
                  aria-label="Home score"
                  name="home_team_score"
                  type="number"
                  min="0"
                  max="200"
                  defaultValue={game.HomeScore ?? 0}
                  required
                />
              </label>
              <label>
                {game.AwayUniversity} score
                <input
                  aria-label="Away score"
                  name="away_team_score"
                  type="number"
                  min="0"
                  max="200"
                  defaultValue={game.AwayScore ?? 0}
                  required
                />
              </label>
              <div className="admin-note">
                These are final scores. Predictions close immediately.
                Correcting a score also updates the leaderboard.
              </div>
            </>
          )}
          <button className="button full" disabled={!!busy || !game}>
            Publish final scores
            <Check size={17} />
          </button>
        </form>
      </section>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
