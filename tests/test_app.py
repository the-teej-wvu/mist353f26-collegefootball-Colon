from datetime import timedelta
from Data import database
from API.security import utcnow


def headers(person):
    return {"Authorization": "Bearer " + person["SessionToken"]}


def new_game(client, admin):
    teams = client.get("/get_all_teams_by_conference").json()
    home, away = teams[:2]
    import uuid

    offset = int(uuid.uuid4().hex[:5], 16) % 20000
    day = (utcnow() + timedelta(days=30 + offset)).date().isoformat()
    # Unique future dates avoid conflicts with the real schedule; all Azure writes roll back.
    params = {
        "home_team_id": home["TeamID"],
        "away_team_id": away["TeamID"],
        "game_date": day,
        "game_start_time": "17:00:00",
        "stadium_id": home["StadiumID"],
    }
    r = client.post("/schedule_game", params=params, headers=headers(admin))
    assert r.status_code == 200, r.text
    return r.json()["GameID"], home, away, params


def test_health_and_conferences(client):
    assert client.get("/health").json()["status"] == "ok"
    all_teams = client.get("/get_all_teams_by_conference").json()
    assert len(all_teams) >= 10
    for conference in set(t["ConferenceName"] for t in all_teams):
        rows = client.get(
            "/get_all_teams_by_conference", params={"conference": conference}
        ).json()
        assert rows and all(t["ConferenceName"] == conference for t in rows)
    assert (
        client.get(
            "/get_all_teams_by_conference", params={"conference": "' OR 1=1 --"}
        ).json()
        == []
    )


def test_login_hash_and_logout(client, fan):
    row = database.query(
        "SELECT AppUserPassword,AppUserPasswordHash FROM AppUser WHERE AppUserID=?",
        (fan["AppUserID"],),
    )[0]
    assert row["AppUserPassword"] == "<managed>"
    assert row["AppUserPasswordHash"].startswith("pbkdf2_sha256$")
    assert "AppUserPassword" not in fan
    r = client.post(
        "/authenticate_user",
        params={
            "app_user_email": fan["AppUserEmail"],
            "app_user_password": "TestPassword123!",
        },
    )
    assert r.status_code == 200
    session = r.json()
    assert client.get("/me", headers=headers(session)).status_code == 200
    assert client.post("/logout", headers=headers(session)).status_code == 200
    assert client.get("/me", headers=headers(session)).status_code == 401


def test_bad_login_and_anonymous_access(client):
    assert (
        client.post(
            "/authenticate_user",
            params={"app_user_email": "absent@example.com", "app_user_password": "bad"},
        ).status_code
        == 401
    )
    assert (
        client.get("/get_favorite_teams", params={"app_user_id": 1}).status_code == 401
    )
    assert (
        client.post(
            "/schedule_game",
            params={
                "home_team_id": 1,
                "away_team_id": 2,
                "game_date": "2035-01-01",
                "game_start_time": "12:00",
                "stadium_id": 1,
            },
        ).status_code
        == 401
    )


def test_admin_registration_is_gated(client):
    r = client.post(
        "/register_user",
        params={
            "first_name": "No",
            "last_name": "Admin",
            "app_user_email": "no-admin@example.com",
            "app_user_password": "TestPassword123!",
            "app_user_role": "Admin",
        },
    )
    assert r.status_code == 403


def test_favorites_idempotence_and_ownership(client, fan, admin):
    team = client.get("/get_all_teams_by_conference").json()[0]
    params = {"app_user_id": fan["AppUserID"], "team_id": team["TeamID"]}
    for _ in range(2):
        assert (
            client.post(
                "/add_favorite_team", params=params, headers=headers(fan)
            ).status_code
            == 200
        )
    assert (
        len(
            client.get(
                "/get_favorite_teams",
                params={"app_user_id": fan["AppUserID"]},
                headers=headers(fan),
            ).json()
        )
        == 1
    )
    assert (
        client.get(
            "/get_favorite_teams",
            params={"app_user_id": admin["AppUserID"]},
            headers=headers(fan),
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/remove_favorite_team", params=params, headers=headers(fan)
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/get_favorite_teams",
            params={"app_user_id": fan["AppUserID"]},
            headers=headers(fan),
        ).json()
        == []
    )


def test_prediction_scoring_corrections_and_multiple_results(client, fan, admin):
    game, home, away, _ = new_game(client, admin)
    pred = {
        "app_user_id": fan["AppUserID"],
        "game_id": game,
        "predicted_winner_team_id": home["TeamID"],
        "predicted_margin": 7,
    }
    for margin in [10, 7]:
        r = client.post(
            "/submit_prediction",
            params={**pred, "predicted_margin": margin},
            headers=headers(fan),
        )
        assert r.status_code == 200, r.text
    mine = client.get(
        "/get_predictions",
        params={"app_user_id": fan["AppUserID"]},
        headers=headers(fan),
    ).json()
    assert (
        len(mine) == 1
        and mine[0]["PredictedMargin"] == 7
        and mine[0]["Outcome"] == "Pending"
    )
    score = {"game_id": game, "home_team_score": 31, "away_team_score": 24}
    assert (
        client.post(
            "/update_game_scores", params=score, headers=headers(fan)
        ).status_code
        == 403
    )
    r = client.post("/update_game_scores", params=score, headers=headers(admin))
    assert r.status_code == 200, r.text
    board = client.get("/leaderboard").json()
    own = next(p for p in board if p["AppUserID"] == fan["AppUserID"])
    assert own["Correct"] == 1 and own["Settled"] == 1 and own["MarginError"] == 0
    r = client.post(
        "/update_game_scores",
        params={**score, "home_team_score": 24, "away_team_score": 31},
        headers=headers(admin),
    )
    assert r.status_code == 200, r.text
    own = next(
        p
        for p in client.get("/leaderboard").json()
        if p["AppUserID"] == fan["AppUserID"]
    )
    assert own["Correct"] == 0
    second, _, _, _ = new_game(client, admin)
    assert (
        client.post(
            "/update_game_scores",
            params={**score, "game_id": second},
            headers=headers(admin),
        ).status_code
        == 200
    )
    results = client.get("/get_game_results", params={"team_id": home["TeamID"]}).json()
    assert {game, second}.issubset({g["GameID"] for g in results})
    assert all("HomeUniversity" in g and "WinningMargin" in g for g in results)
    assert all("HomeTeamID" not in g and "AwayTeamID" not in g for g in results)
    # Last request may abort the outer Azure transaction (XACT_ABORT); no further writes.
    assert client.post(
        "/submit_prediction", params=pred, headers=headers(fan)
    ).status_code in (400, 409)


def test_schedule_filters_and_conflict(client, admin):
    game, home, away, params = new_game(client, admin)
    for side, team in [("Home", home), ("Away", away)]:
        r = client.get(
            "/get_team_schedule",
            params={
                "team_id": team["TeamID"],
                "season_year": params["game_date"][:4],
                "home_away": side,
            },
        )
        assert r.status_code == 200, r.text
        assert any(g["GameID"] == game for g in r.json())
        assert all(g["HomeAway"] == side for g in r.json())
        assert all(
            "HomeTeamID" not in g and "OpponentTeamID" not in g for g in r.json()
        )
    assert client.post(
        "/schedule_game", params=params, headers=headers(admin)
    ).status_code in (400, 409)


def test_invalid_predictions_and_scores(client, fan, admin):
    game, home, away, _ = new_game(client, admin)
    base = {
        "app_user_id": fan["AppUserID"],
        "game_id": game,
        "predicted_winner_team_id": home["TeamID"],
        "predicted_margin": 0,
    }
    assert (
        client.post("/submit_prediction", params=base, headers=headers(fan)).status_code
        == 422
    )
    assert (
        client.post(
            "/update_game_scores",
            params={"game_id": game, "home_team_score": -1, "away_team_score": 0},
            headers=headers(admin),
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/submit_prediction",
            params={**base, "predicted_margin": 7, "predicted_winner_team_id": 999999},
            headers=headers(fan),
        ).status_code
        == 400
    )


def test_validation_and_cors(client):
    r = client.options(
        "/authenticate_user",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert (
        client.options(
            "/health",
            headers={
                "Origin": "https://untrusted.invalid",
                "Access-Control-Request-Method": "GET",
            },
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/register_user",
            params={
                "first_name": "X",
                "last_name": "Y",
                "app_user_email": "bad",
                "app_user_password": "short",
            },
        ).status_code
        == 422
    )


def test_expired_session(client, fan):
    database.command(
        "UPDATE AppUserSession SET ExpiresAt=? WHERE AppUserID=?",
        ("2000-01-01T00:00:00", fan["AppUserID"]),
    )
    assert client.get("/me", headers=headers(fan)).status_code == 401


def test_eastern_kickoff_is_converted_and_locks_votes(client, fan, admin):
    from zoneinfo import ZoneInfo
    from datetime import timezone
    from API.operations import kickoff_utc

    assert (
        kickoff_utc({"GameDate": "2026-09-05", "GameTime": "19:00:00"}).isoformat()
        == "2026-09-05T23:00:00+00:00"
    )
    assert (
        kickoff_utc({"GameDate": "2026-12-05", "GameTime": "19:00:00"}).isoformat()
        == "2026-12-06T00:00:00+00:00"
    )
    game, home, away, _ = new_game(client, admin)
    eastern = utcnow().replace(tzinfo=timezone.utc).astimezone(
        ZoneInfo("America/New_York")
    ) - timedelta(minutes=5)
    database.command(
        "UPDATE Game SET GameDate=?,GameTime=? WHERE GameID=?",
        (eastern.date().isoformat(), eastern.strftime("%H:%M:%S"), game),
    )
    rows = client.get("/get_games").json()
    assert all("KickoffUTC" in row for row in rows)
    result = client.post(
        "/submit_prediction",
        params={
            "app_user_id": fan["AppUserID"],
            "game_id": game,
            "predicted_winner_team_id": home["TeamID"],
            "predicted_margin": 7,
        },
        headers=headers(fan),
    )
    assert result.status_code in (400, 409)


def test_vote_totals_count_users_and_follow_changed_predictions(client, fan, admin):
    import uuid

    game, home, away, _ = new_game(client, admin)
    response = client.post(
        "/register_user",
        params={
            "first_name": "Second",
            "last_name": "Fan",
            "app_user_email": f"other-{uuid.uuid4().hex[:12]}@example.com",
            "app_user_password": "OtherPassword123!",
        },
    )
    assert response.status_code == 200, response.text
    other = response.json()

    def vote(person, winner):
        response = client.post(
            "/submit_prediction",
            headers=headers(person),
            params={
                "app_user_id": person["AppUserID"],
                "game_id": game,
                "predicted_winner_team_id": winner,
                "predicted_margin": 7,
            },
        )
        assert response.status_code == 200, response.text

    def counts():
        response = client.get("/get_games")
        assert response.status_code == 200
        current = next(g for g in response.json() if g["GameID"] == game)
        return current["HomeVotes"], current["AwayVotes"]

    assert counts() == (0, 0)
    vote(fan, home["TeamID"])
    vote(other, away["TeamID"])
    assert counts() == (1, 1)
    vote(fan, away["TeamID"])
    assert counts() == (0, 2)
