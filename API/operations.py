"""Classroom operations: stored procedures in Azure; equivalent SQLite demo operations."""

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from Data.database import backend, connection, procedure, query
from .security import utcnow

GAME_SELECT = """SELECT g.GameID, g.GameDate, g.GameTime, g.HomeTeamID, g.AwayTeamID,
 h.UniversityName HomeUniversity, h.TeamName HomeTeam, g.HomeScore,
 a.UniversityName AwayUniversity, a.TeamName AwayTeam, g.AwayScore,
 w.UniversityName Winner, g.WinnerTeamID, ABS(g.HomeScore-g.AwayScore) WinningMargin,
 s.StadiumID, s.StadiumName, s.StadiumCity, s.StadiumState,
 (SELECT COUNT(*) FROM GamePrediction p WHERE p.GameID=g.GameID AND p.PredictedWinnerTeamID=g.HomeTeamID) HomeVotes,
 (SELECT COUNT(*) FROM GamePrediction p WHERE p.GameID=g.GameID AND p.PredictedWinnerTeamID=g.AwayTeamID) AwayVotes
 FROM Game g JOIN Team h ON h.TeamID=g.HomeTeamID JOIN Team a ON a.TeamID=g.AwayTeamID
 JOIN Stadium s ON s.StadiumID=g.StadiumID LEFT JOIN Team w ON w.TeamID=g.WinnerTeamID"""

TEAM_SELECT = """SELECT t.TeamID, t.UniversityName, t.TeamName, c.ConferenceName, t.StadiumID
 FROM Team t JOIN Conference c ON c.ConferenceID=t.ConferenceID"""

LEADERBOARD = """SELECT u.AppUserID, u.FirstName, u.LastName, COUNT(p.GamePredictionID) Predictions,
 SUM(CASE WHEN g.HomeScore IS NOT NULL AND g.AwayScore IS NOT NULL THEN 1 ELSE 0 END) Settled,
 SUM(CASE WHEN g.WinnerTeamID=p.PredictedWinnerTeamID THEN 1 ELSE 0 END) Correct,
 COALESCE(SUM(CASE WHEN g.WinnerTeamID=p.PredictedWinnerTeamID
 THEN ABS(ABS(g.HomeScore-g.AwayScore)-p.PredictedMargin) ELSE 0 END),0) MarginError
 FROM AppUser u JOIN GamePrediction p ON p.AppUserID=u.AppUserID JOIN Game g ON g.GameID=p.GameID
 GROUP BY u.AppUserID,u.FirstName,u.LastName
 ORDER BY Correct DESC, MarginError ASC, Predictions DESC, u.AppUserID"""


def bad(message, code=400):
    raise HTTPException(code, message)


def kickoff_utc(game):
    day = date.fromisoformat(str(game["GameDate"])[:10])
    clock = time.fromisoformat(str(game["GameTime"]))
    return (
        datetime.combine(day, clock)
        .replace(tzinfo=ZoneInfo("America/New_York"))
        .astimezone(timezone.utc)
    )


def with_kickoff(games):
    return [{**game, "KickoffUTC": kickoff_utc(game).isoformat()} for game in games]


def get_all_teams_by_conference(conference=None):
    if backend() == "sqlserver":
        return procedure("procGetAllTeamsInAConference", {"ConferenceName": conference})
    return query(
        TEAM_SELECT
        + " WHERE (? IS NULL OR c.ConferenceName=?) ORDER BY t.UniversityName",
        (conference, conference),
    )


def get_favorite_teams(app_user_id):
    if backend() == "sqlserver":
        return procedure("procGetFavoriteTeams", {"AppUserID": app_user_id})
    return query(
        TEAM_SELECT
        + " JOIN AppUserTeam f ON f.TeamID=t.TeamID WHERE f.AppUserID=? ORDER BY t.UniversityName",
        (app_user_id,),
    )


def favorite(app_user_id, team_id, remove=False):
    if backend() == "sqlserver":
        return procedure(
            "procRemoveFavoriteTeam" if remove else "procAddFavoriteTeam",
            {"AppUserID": app_user_id, "TeamID": team_id},
        )
    with connection() as conn:
        if not query("SELECT TeamID FROM Team WHERE TeamID=?", (team_id,), conn):
            bad("Team not found.", 404)
        if remove:
            conn.execute(
                "DELETE FROM AppUserTeam WHERE AppUserID=? AND TeamID=?",
                (app_user_id, team_id),
            )
        else:
            conn.execute(
                "INSERT OR IGNORE INTO AppUserTeam (AppUserID,TeamID) VALUES (?,?)",
                (app_user_id, team_id),
            )
    return {"message": "Team removed." if remove else "Team followed."}


def add_favorite_team(app_user_id, team_id):
    return favorite(app_user_id, team_id)


def remove_favorite_team(app_user_id, team_id):
    return favorite(app_user_id, team_id, True)


def get_games(season_year=None):
    if backend() == "sqlserver":
        return with_kickoff(procedure("procGetGames", {"SeasonYear": season_year}))
    sql = GAME_SELECT
    args = ()
    if season_year:
        sql += " WHERE g.GameDate>=? AND g.GameDate<?"
        args = (f"{season_year}-01-01", f"{season_year + 1}-01-01")
    return with_kickoff(query(sql + " ORDER BY g.GameDate,g.GameTime,g.GameID", args))


def get_game_results(team_id):
    if backend() == "sqlserver":
        return with_kickoff(procedure("procGetGameResults", {"TeamID": team_id}))
    games = query(
        GAME_SELECT
        + """ WHERE (g.HomeTeamID=? OR g.AwayTeamID=?)
      AND g.HomeScore IS NOT NULL AND g.AwayScore IS NOT NULL ORDER BY g.GameDate DESC,g.GameTime DESC""",
        (team_id, team_id),
    )
    fields = (
        "GameID",
        "GameDate",
        "GameTime",
        "HomeUniversity",
        "HomeTeam",
        "HomeScore",
        "AwayUniversity",
        "AwayTeam",
        "AwayScore",
        "Winner",
        "WinningMargin",
        "StadiumName",
        "StadiumCity",
        "StadiumState",
    )
    return with_kickoff([{key: game[key] for key in fields} for game in games])


def get_team_schedule(team_id, season_year=None, home_away=None):
    if backend() == "sqlserver":
        return with_kickoff(
            procedure(
                "procGetTeamSchedule",
                {"TeamID": team_id, "SeasonYear": season_year, "HomeAway": home_away},
            )
        )
    games = [
        g
        for g in get_games(season_year)
        if team_id in (g["HomeTeamID"], g["AwayTeamID"])
    ]
    schedule = []
    for game in games:
        home = game["HomeTeamID"] == team_id
        side = "Home" if home else "Away"
        if home_away and side != home_away:
            continue
        schedule.append(
            {
                **{
                    key: game[key]
                    for key in (
                        "GameID",
                        "GameDate",
                        "GameTime",
                        "KickoffUTC",
                        "StadiumName",
                        "StadiumCity",
                        "StadiumState",
                    )
                },
                "HomeAway": side,
                "OpponentUniversity": game["AwayUniversity"]
                if home
                else game["HomeUniversity"],
                "OpponentTeam": game["AwayTeam"] if home else game["HomeTeam"],
                "TeamScore": game["HomeScore"] if home else game["AwayScore"],
                "OpponentScore": game["AwayScore"] if home else game["HomeScore"],
            }
        )
    return schedule


def get_stadiums():
    if backend() == "sqlserver":
        return procedure("procGetStadiums", {})
    return query(
        "SELECT StadiumID,StadiumName,StadiumCity,StadiumState FROM Stadium ORDER BY StadiumName"
    )


def schedule_game(home_team_id, away_team_id, game_date, game_start_time, stadium_id):
    if home_team_id == away_team_id:
        bad("Choose two different teams.")
    if backend() == "sqlserver":
        result = procedure(
            "procScheduleGame",
            {
                "HomeTeamID": home_team_id,
                "AwayTeamID": away_team_id,
                "GameDate": game_date,
                "GameTime": game_start_time,
                "StadiumID": stadium_id,
            },
        )
        return result[0]
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if (
            len(
                query(
                    "SELECT TeamID FROM Team WHERE TeamID IN (?,?)",
                    (home_team_id, away_team_id),
                    conn,
                )
            )
            != 2
        ):
            bad("Team not found.", 404)
        if not query(
            "SELECT StadiumID FROM Stadium WHERE StadiumID=?", (stadium_id,), conn
        ):
            bad("Stadium not found.", 404)
        conflict = query(
            """SELECT GameID FROM Game WHERE GameDate=? AND GameTime=?
             AND (HomeTeamID IN (?,?) OR AwayTeamID IN (?,?) OR StadiumID=?)""",
            (
                str(game_date),
                str(game_start_time),
                home_team_id,
                away_team_id,
                home_team_id,
                away_team_id,
                stadium_id,
            ),
            conn,
        )
        if conflict:
            bad("A team or stadium already has a game at that time.", 409)
        cursor = conn.execute(
            "INSERT INTO Game (HomeTeamID,AwayTeamID,GameDate,GameTime,StadiumID) VALUES (?,?,?,?,?)",
            (
                home_team_id,
                away_team_id,
                str(game_date),
                str(game_start_time),
                stadium_id,
            ),
        )
        return {"GameID": cursor.lastrowid, "message": "Game scheduled."}


def update_game_scores(game_id, home_team_score, away_team_score):
    if backend() == "sqlserver":
        return procedure(
            "procUpdateGameScores",
            {
                "GameID": game_id,
                "HomeScore": home_team_score,
                "AwayScore": away_team_score,
            },
        )[0]
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        games = query("SELECT * FROM Game WHERE GameID=?", (game_id,), conn)
        if not games:
            bad("Game not found.", 404)
        game = games[0]
        winner = (
            game["HomeTeamID"]
            if home_team_score > away_team_score
            else game["AwayTeamID"]
            if away_team_score > home_team_score
            else None
        )
        conn.execute(
            "UPDATE Game SET HomeScore=?,AwayScore=?,WinnerTeamID=? WHERE GameID=?",
            (home_team_score, away_team_score, winner, game_id),
        )
    return {
        "GameID": game_id,
        "WinnerTeamID": winner,
        "message": "Final scores updated.",
    }


def submit_prediction(app_user_id, game_id, predicted_winner_team_id, predicted_margin):
    if backend() == "sqlserver":
        return procedure(
            "procSubmitPrediction",
            {
                "AppUserID": app_user_id,
                "GameID": game_id,
                "PredictedWinnerTeamID": predicted_winner_team_id,
                "PredictedMargin": predicted_margin,
            },
        )[0]
    with connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        games = query("SELECT * FROM Game WHERE GameID=?", (game_id,), conn)
        if not games:
            bad("Game not found.", 404)
        game = games[0]
        if predicted_winner_team_id not in (game["HomeTeamID"], game["AwayTeamID"]):
            bad("Choose a team playing in this game.")
        kickoff = kickoff_utc(game).replace(tzinfo=None)
        if (
            kickoff <= utcnow()
            or game["HomeScore"] is not None
            or game["AwayScore"] is not None
        ):
            bad("Predictions are locked after kickoff or a final score.", 409)
        conn.execute(
            """INSERT INTO GamePrediction (GameID,AppUserID,PredictedWinnerTeamID,PredictedMargin,PredictionDateTime)
             VALUES (?,?,?,?,?) ON CONFLICT(GameID,AppUserID) DO UPDATE SET
             PredictedWinnerTeamID=excluded.PredictedWinnerTeamID,PredictedMargin=excluded.PredictedMargin,PredictionDateTime=excluded.PredictionDateTime""",
            (
                game_id,
                app_user_id,
                predicted_winner_team_id,
                predicted_margin,
                utcnow().isoformat(),
            ),
        )
    return {"message": "Prediction saved."}


def get_predictions(app_user_id):
    if backend() == "sqlserver":
        return procedure("procGetPredictions", {"AppUserID": app_user_id})
    return query(
        """SELECT p.*, t.UniversityName PredictedWinner,
      CASE WHEN g.HomeScore IS NULL OR g.AwayScore IS NULL THEN 'Pending'
           WHEN g.WinnerTeamID=p.PredictedWinnerTeamID THEN 'Correct' ELSE 'Incorrect' END Outcome
      FROM GamePrediction p JOIN Team t ON t.TeamID=p.PredictedWinnerTeamID JOIN Game g ON g.GameID=p.GameID
      WHERE p.AppUserID=? ORDER BY g.GameDate DESC""",
        (app_user_id,),
    )


def leaderboard():
    return (
        procedure("procLeaderboard", {})
        if backend() == "sqlserver"
        else query(LEADERBOARD)
    )
