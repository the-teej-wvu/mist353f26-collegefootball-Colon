"""SQLite-only development fixtures. These are never seeded into Azure."""

from datetime import datetime, timedelta, timezone
from .database import connection

DEMO_PASSWORD_HASHES = {
    "FootballDemo123!": "pbkdf2_sha256$600000$local-demo-fan-fixture$8163af60bba4aa78d5d73f1f1864474bac7abaf5da84a62f19dfc13f770085f3",
    "FootballAdmin123!": "pbkdf2_sha256$600000$local-demo-admin-fixture$2721b7fdf2d0cfd924cd5d42ef1cbf3b2ed7c8a9f5a3d57b5773e2a219dbcfdb",
}


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def initialize_local():
    with connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS Conference (ConferenceID INTEGER PRIMARY KEY, ConferenceName TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS Stadium (StadiumID INTEGER PRIMARY KEY, StadiumName TEXT, StadiumCity TEXT, StadiumState TEXT);
        CREATE TABLE IF NOT EXISTS Team (TeamID INTEGER PRIMARY KEY, UniversityName TEXT, TeamName TEXT, ConferenceID INTEGER REFERENCES Conference, StadiumID INTEGER REFERENCES Stadium);
        CREATE TABLE IF NOT EXISTS AppUser (AppUserID INTEGER PRIMARY KEY AUTOINCREMENT, FirstName TEXT, LastName TEXT, AppUserEmail TEXT UNIQUE COLLATE NOCASE,
            AppUserPassword TEXT NOT NULL DEFAULT '<managed>', AppUserPasswordHash TEXT, AppUserRole TEXT CHECK(AppUserRole IN ('User','Admin')));
        CREATE TABLE IF NOT EXISTS AppUserSession (TokenHash TEXT PRIMARY KEY, AppUserID INTEGER REFERENCES AppUser, ExpiresAt TEXT);
        CREATE TABLE IF NOT EXISTS AppUserTeam (AppUserTeamID INTEGER PRIMARY KEY, AppUserID INTEGER REFERENCES AppUser, TeamID INTEGER REFERENCES Team, UNIQUE(AppUserID,TeamID));
        CREATE TABLE IF NOT EXISTS Game (GameID INTEGER PRIMARY KEY AUTOINCREMENT, GameDate TEXT, GameTime TEXT, HomeScore INTEGER, AwayScore INTEGER,
            HomeTeamID INTEGER REFERENCES Team, AwayTeamID INTEGER REFERENCES Team, WinnerTeamID INTEGER REFERENCES Team, StadiumID INTEGER REFERENCES Stadium,
            UNIQUE(HomeTeamID,GameDate,GameTime));
        CREATE TABLE IF NOT EXISTS GamePrediction (GamePredictionID INTEGER PRIMARY KEY, GameID INTEGER REFERENCES Game, AppUserID INTEGER REFERENCES AppUser,
            PredictedWinnerTeamID INTEGER REFERENCES Team, PredictedMargin INTEGER, PredictionDateTime TEXT, UNIQUE(GameID,AppUserID));
        """)
        if conn.execute("SELECT COUNT(*) FROM Team").fetchone()[0]:
            return
        conn.executemany(
            "INSERT INTO Conference VALUES (?, ?)",
            [(1, "Big 12"), (2, "SEC"), (3, "Big Ten"), (4, "ACC")],
        )
        teams = [
            (1, "West Virginia", "Mountaineers", 1, 1),
            (2, "Iowa State", "Cyclones", 1, 2),
            (3, "Kansas State", "Wildcats", 1, 3),
            (4, "Colorado", "Buffaloes", 1, 4),
            (5, "Texas", "Longhorns", 2, 5),
            (6, "Georgia", "Bulldogs", 2, 6),
            (7, "Ohio State", "Buckeyes", 3, 7),
            (8, "Oregon", "Ducks", 3, 8),
            (9, "Clemson", "Tigers", 4, 9),
            (10, "Miami", "Hurricanes", 4, 10),
        ]
        stadiums = [
            ("Milan Puskar Stadium", "Morgantown", "WV"),
            ("Jack Trice Stadium", "Ames", "IA"),
            ("Bill Snyder Family Stadium", "Manhattan", "KS"),
            ("Folsom Field", "Boulder", "CO"),
            ("Darrell K Royal Stadium", "Austin", "TX"),
            ("Sanford Stadium", "Athens", "GA"),
            ("Ohio Stadium", "Columbus", "OH"),
            ("Autzen Stadium", "Eugene", "OR"),
            ("Memorial Stadium", "Clemson", "SC"),
            ("Hard Rock Stadium", "Miami Gardens", "FL"),
        ]
        conn.executemany(
            "INSERT INTO Stadium VALUES (?, ?, ?, ?)",
            [(i + 1, *s) for i, s in enumerate(stadiums)],
        )
        conn.executemany("INSERT INTO Team VALUES (?, ?, ?, ?, ?)", teams)
        for i, (home, away, days, hs, aws) in enumerate(
            [
                (1, 2, 7, None, None),
                (3, 4, 8, None, None),
                (5, 6, 9, None, None),
                (7, 8, 10, None, None),
                (9, 10, 11, None, None),
                (1, 3, -7, 31, 24),
                (2, 4, -8, 21, 28),
                (5, 6, -9, 35, 28),
            ]
        ):
            day = (utcnow() + timedelta(days=days)).date().isoformat()
            winner = (
                home
                if hs is not None and hs > aws
                else away
                if hs is not None and aws > hs
                else None
            )
            conn.execute(
                "INSERT INTO Game (GameDate,GameTime,HomeTeamID,AwayTeamID,StadiumID,HomeScore,AwayScore,WinnerTeamID) VALUES (?,?,?,?,?,?,?,?)",
                (day, "19:00:00", home, away, home, hs, aws, winner),
            )
        for first, email, role, password in [
            ("Demo", "fan@example.com", "User", "FootballDemo123!"),
            ("Coach", "admin@example.com", "Admin", "FootballAdmin123!"),
        ]:
            conn.execute(
                "INSERT INTO AppUser (FirstName,LastName,AppUserEmail,AppUserPasswordHash,AppUserRole) VALUES (?,?,?,?,?)",
                (first, "Fan", email, DEMO_PASSWORD_HASHES[password], role),
            )
        conn.execute("INSERT INTO AppUserTeam (AppUserID,TeamID) VALUES (1,1)")
