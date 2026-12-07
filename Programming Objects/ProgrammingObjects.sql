-- Complete classroom catch-up migration. Run through python -m Data.database.
-- Existing class tables and data are preserved. Game dates/times are Eastern, matching load_games.py.
IF COL_LENGTH('dbo.AppUser','AppUserPasswordHash') IS NULL
    ALTER TABLE dbo.AppUser ADD AppUserPasswordHash NVARCHAR(256) NULL;
IF OBJECT_ID('dbo.AppUserSession','U') IS NULL
    CREATE TABLE dbo.AppUserSession (
        TokenHash CHAR(64) NOT NULL PRIMARY KEY,
        AppUserID INT NOT NULL REFERENCES dbo.AppUser(AppUserID),
        ExpiresAt DATETIME2 NOT NULL
    );
GO
CREATE OR ALTER VIEW dbo.AppGameDetails AS
SELECT g.GameID,g.GameDate,g.GameTime,g.HomeTeamID,g.AwayTeamID,
 h.UniversityName HomeUniversity,h.TeamName HomeTeam,g.HomeScore,
 a.UniversityName AwayUniversity,a.TeamName AwayTeam,g.AwayScore,
 w.UniversityName Winner,g.WinnerTeamID,ABS(g.HomeScore-g.AwayScore) WinningMargin,
 s.StadiumID,s.StadiumName,s.StadiumCity,s.StadiumState,
 (SELECT COUNT(*) FROM dbo.GamePrediction p WHERE p.GameID=g.GameID AND p.PredictedWinnerTeamID=g.HomeTeamID) HomeVotes,
 (SELECT COUNT(*) FROM dbo.GamePrediction p WHERE p.GameID=g.GameID AND p.PredictedWinnerTeamID=g.AwayTeamID) AwayVotes
FROM dbo.Game g JOIN dbo.Team h ON h.TeamID=g.HomeTeamID JOIN dbo.Team a ON a.TeamID=g.AwayTeamID
JOIN dbo.Stadium s ON s.StadiumID=g.StadiumID LEFT JOIN dbo.Team w ON w.TeamID=g.WinnerTeamID;
GO
CREATE OR ALTER PROCEDURE dbo.procGetAllTeamsInAConference @ConferenceName NVARCHAR(50)=NULL
AS
BEGIN
 SET NOCOUNT ON;
 SELECT t.TeamID,t.UniversityName,t.TeamName,c.ConferenceName,t.StadiumID
 FROM dbo.Team t JOIN dbo.Conference c ON c.ConferenceID=t.ConferenceID
 WHERE @ConferenceName IS NULL OR c.ConferenceName=@ConferenceName ORDER BY t.UniversityName;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procRegisterUser
 @FirstName NVARCHAR(50),@LastName NVARCHAR(50),@Email NVARCHAR(50),@PasswordHash NVARCHAR(256),@Role NVARCHAR(50)='User'
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 IF @Role NOT IN ('User','Admin') THROW 50001,'Invalid account role.',1;
 INSERT INTO dbo.AppUser (FirstName,LastName,AppUserEmail,AppUserPassword,AppUserPasswordHash,AppUserRole)
 VALUES (@FirstName,@LastName,@Email,'<managed>',@PasswordHash,@Role);
 SELECT AppUserID,FirstName,LastName,AppUserEmail,AppUserRole FROM dbo.AppUser WHERE AppUserID=SCOPE_IDENTITY();
END;
GO
CREATE OR ALTER PROCEDURE dbo.procGetFavoriteTeams @AppUserID INT
AS
BEGIN
 SET NOCOUNT ON;
 SELECT t.TeamID,t.UniversityName,t.TeamName,c.ConferenceName,t.StadiumID
 FROM dbo.AppUserTeam f JOIN dbo.Team t ON t.TeamID=f.TeamID JOIN dbo.Conference c ON c.ConferenceID=t.ConferenceID
 WHERE f.AppUserID=@AppUserID ORDER BY t.UniversityName;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procAddFavoriteTeam @AppUserID INT,@TeamID INT
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 IF NOT EXISTS(SELECT 1 FROM dbo.Team WHERE TeamID=@TeamID) THROW 50001,'Team not found.',1;
 BEGIN TRAN;
 IF NOT EXISTS(SELECT 1 FROM dbo.AppUserTeam WITH (UPDLOCK,HOLDLOCK) WHERE AppUserID=@AppUserID AND TeamID=@TeamID)
 INSERT INTO dbo.AppUserTeam (AppUserID,TeamID) VALUES (@AppUserID,@TeamID);
 COMMIT;
 SELECT 'Team followed.' message;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procRemoveFavoriteTeam @AppUserID INT,@TeamID INT
AS
BEGIN
 SET NOCOUNT ON;
 DELETE FROM dbo.AppUserTeam WHERE AppUserID=@AppUserID AND TeamID=@TeamID;
 SELECT 'Team removed.' message;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procGetGames @SeasonYear INT=NULL
AS
BEGIN
 SET NOCOUNT ON;
 SELECT * FROM dbo.AppGameDetails WHERE @SeasonYear IS NULL OR YEAR(GameDate)=@SeasonYear
 ORDER BY GameDate,GameTime,GameID;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procGetGameResults @TeamID INT
AS
BEGIN
 SET NOCOUNT ON;
 SELECT GameID,GameDate,GameTime,HomeUniversity,HomeTeam,HomeScore,AwayUniversity,AwayTeam,AwayScore,
 Winner,WinningMargin,StadiumName,StadiumCity,StadiumState
 FROM dbo.AppGameDetails WHERE (HomeTeamID=@TeamID OR AwayTeamID=@TeamID)
 AND HomeScore IS NOT NULL AND AwayScore IS NOT NULL ORDER BY GameDate DESC,GameTime DESC;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procGetTeamSchedule @TeamID INT,@SeasonYear INT=NULL,@HomeAway NVARCHAR(4)=NULL
AS
BEGIN
 SET NOCOUNT ON;
 SELECT GameID,GameDate,GameTime,
 CASE WHEN HomeTeamID=@TeamID THEN 'Home' ELSE 'Away' END HomeAway,
 CASE WHEN HomeTeamID=@TeamID THEN AwayUniversity ELSE HomeUniversity END OpponentUniversity,
 CASE WHEN HomeTeamID=@TeamID THEN AwayTeam ELSE HomeTeam END OpponentTeam,
 StadiumName,StadiumCity,StadiumState,
 CASE WHEN HomeTeamID=@TeamID THEN HomeScore ELSE AwayScore END TeamScore,
 CASE WHEN HomeTeamID=@TeamID THEN AwayScore ELSE HomeScore END OpponentScore
 FROM dbo.AppGameDetails WHERE (HomeTeamID=@TeamID OR AwayTeamID=@TeamID)
 AND (@SeasonYear IS NULL OR YEAR(GameDate)=@SeasonYear)
 AND (@HomeAway IS NULL OR (@HomeAway='Home' AND HomeTeamID=@TeamID) OR (@HomeAway='Away' AND AwayTeamID=@TeamID))
 ORDER BY GameDate,GameTime;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procGetStadiums
AS
BEGIN
 SET NOCOUNT ON;
 SELECT StadiumID,StadiumName,StadiumCity,StadiumState FROM dbo.Stadium ORDER BY StadiumName;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procScheduleGame
 @HomeTeamID INT,@AwayTeamID INT,@GameDate DATE,@GameTime TIME,@StadiumID INT,@GameID INT=NULL OUTPUT
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 IF @HomeTeamID=@AwayTeamID THROW 50001,'Choose two different teams.',1;
 IF (SELECT COUNT(*) FROM dbo.Team WHERE TeamID IN (@HomeTeamID,@AwayTeamID))<>2 THROW 50001,'Team not found.',1;
 IF NOT EXISTS(SELECT 1 FROM dbo.Stadium WHERE StadiumID=@StadiumID) THROW 50001,'Stadium not found.',1;
 BEGIN TRAN;
 IF EXISTS(SELECT 1 FROM dbo.Game WITH (UPDLOCK,HOLDLOCK) WHERE GameDate=@GameDate AND GameTime=@GameTime
 AND (HomeTeamID IN (@HomeTeamID,@AwayTeamID) OR AwayTeamID IN (@HomeTeamID,@AwayTeamID) OR StadiumID=@StadiumID))
 THROW 50001,'A team or stadium already has a game at that time.',1;
 INSERT INTO dbo.Game (HomeTeamID,AwayTeamID,GameDate,GameTime,StadiumID) VALUES (@HomeTeamID,@AwayTeamID,@GameDate,@GameTime,@StadiumID);
 SET @GameID=CONVERT(INT,SCOPE_IDENTITY());
 COMMIT;
 SELECT @GameID GameID,'Game scheduled.' message;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procUpdateGameScores @GameID INT,@HomeScore INT,@AwayScore INT
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 IF @HomeScore<0 OR @AwayScore<0 OR @HomeScore>200 OR @AwayScore>200 THROW 50001,'Scores must be between 0 and 200.',1;
 BEGIN TRAN;
 IF NOT EXISTS(SELECT 1 FROM dbo.Game WITH (UPDLOCK,HOLDLOCK) WHERE GameID=@GameID) THROW 50001,'Game not found.',1;
 UPDATE dbo.Game SET HomeScore=@HomeScore,AwayScore=@AwayScore,
 WinnerTeamID=CASE WHEN @HomeScore>@AwayScore THEN HomeTeamID WHEN @AwayScore>@HomeScore THEN AwayTeamID ELSE NULL END
 WHERE GameID=@GameID;
 -- Recompute weekly totals so corrections to scores also correct prediction results.
 MERGE dbo.WeeklyPredictionResults AS target
 USING (SELECT p.AppUserID,DATEADD(DAY,-(DATEDIFF(DAY,'19000101',g.GameDate)%7),g.GameDate) StartDate,
 SUM(CASE WHEN p.PredictedWinnerTeamID=g.WinnerTeamID THEN 1 ELSE 0 END) NumberOfCorrectPredictions
 FROM dbo.GamePrediction p JOIN dbo.Game g ON g.GameID=p.GameID
 WHERE g.HomeScore IS NOT NULL AND g.AwayScore IS NOT NULL
 GROUP BY p.AppUserID,DATEADD(DAY,-(DATEDIFF(DAY,'19000101',g.GameDate)%7),g.GameDate)) AS source
 ON target.AppUserID=source.AppUserID AND target.StartDate=source.StartDate
 WHEN MATCHED THEN UPDATE SET NumberOfCorrectPredictions=source.NumberOfCorrectPredictions
 WHEN NOT MATCHED THEN INSERT (AppUserID,StartDate,NumberOfCorrectPredictions)
 VALUES (source.AppUserID,source.StartDate,source.NumberOfCorrectPredictions);
 COMMIT;
 SELECT GameID,WinnerTeamID,'Final scores updated.' message FROM dbo.Game WHERE GameID=@GameID;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procSubmitPrediction @AppUserID INT,@GameID INT,@PredictedWinnerTeamID INT,@PredictedMargin INT
AS
BEGIN
 SET NOCOUNT ON; SET XACT_ABORT ON;
 IF @PredictedMargin<1 OR @PredictedMargin>200 THROW 50001,'Winning margin must be between 1 and 200.',1;
 DECLARE @Home INT,@Away INT,@Kickoff DATETIME2,@Scored INT;
 BEGIN TRAN;
 SELECT @Home=HomeTeamID,@Away=AwayTeamID,
 @Kickoff=DATEADD(SECOND,DATEDIFF(SECOND,CONVERT(TIME,'00:00:00'),GameTime),CONVERT(DATETIME2,GameDate)),
 @Scored=CASE WHEN HomeScore IS NOT NULL OR AwayScore IS NOT NULL THEN 1 ELSE 0 END
 FROM dbo.Game WITH (UPDLOCK,HOLDLOCK) WHERE GameID=@GameID;
 IF @Home IS NULL THROW 50001,'Game not found.',1;
 IF @PredictedWinnerTeamID NOT IN (@Home,@Away) THROW 50001,'Choose a team playing in this game.',1;
 IF CONVERT(DATETIME2,@Kickoff AT TIME ZONE 'Eastern Standard Time' AT TIME ZONE 'UTC')<=SYSUTCDATETIME()
 OR @Scored=1 THROW 50001,'Predictions are locked after kickoff or a final score.',1;
 IF EXISTS(SELECT 1 FROM dbo.GamePrediction WHERE GameID=@GameID AND AppUserID=@AppUserID)
 UPDATE dbo.GamePrediction SET PredictedWinnerTeamID=@PredictedWinnerTeamID,PredictedMargin=@PredictedMargin,PredictionDateTime=SYSUTCDATETIME()
 WHERE GameID=@GameID AND AppUserID=@AppUserID;
 ELSE INSERT INTO dbo.GamePrediction (GameID,AppUserID,PredictedWinnerTeamID,PredictedMargin,PredictionDateTime)
 VALUES (@GameID,@AppUserID,@PredictedWinnerTeamID,@PredictedMargin,SYSUTCDATETIME());
 COMMIT;
 SELECT 'Prediction saved.' message;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procGetPredictions @AppUserID INT
AS
BEGIN
 SET NOCOUNT ON;
 SELECT p.GamePredictionID,p.GameID,p.AppUserID,p.PredictedWinnerTeamID,p.PredictedMargin,p.PredictionDateTime,t.UniversityName PredictedWinner,
 CASE WHEN g.HomeScore IS NULL OR g.AwayScore IS NULL THEN 'Pending'
 WHEN g.WinnerTeamID=p.PredictedWinnerTeamID THEN 'Correct' ELSE 'Incorrect' END Outcome
 FROM dbo.GamePrediction p JOIN dbo.Team t ON t.TeamID=p.PredictedWinnerTeamID JOIN dbo.Game g ON g.GameID=p.GameID
 WHERE p.AppUserID=@AppUserID ORDER BY g.GameDate DESC;
END;
GO
CREATE OR ALTER PROCEDURE dbo.procLeaderboard
AS
BEGIN
 SET NOCOUNT ON;
 SELECT u.AppUserID,u.FirstName,u.LastName,COUNT(p.GamePredictionID) Predictions,
 SUM(CASE WHEN g.HomeScore IS NOT NULL AND g.AwayScore IS NOT NULL THEN 1 ELSE 0 END) Settled,
 SUM(CASE WHEN g.WinnerTeamID=p.PredictedWinnerTeamID THEN 1 ELSE 0 END) Correct,
 COALESCE(SUM(CASE WHEN g.WinnerTeamID=p.PredictedWinnerTeamID THEN ABS(ABS(g.HomeScore-g.AwayScore)-p.PredictedMargin) ELSE 0 END),0) MarginError
 FROM dbo.AppUser u JOIN dbo.GamePrediction p ON p.AppUserID=u.AppUserID JOIN dbo.Game g ON g.GameID=p.GameID
 GROUP BY u.AppUserID,u.FirstName,u.LastName
 ORDER BY Correct DESC,MarginError ASC,Predictions DESC,u.AppUserID;
END;
