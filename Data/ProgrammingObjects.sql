create or alter procedure procGetAllTeamsInAConference
(
    @ConferenceName nvarchar(50)
)
as
begin
select UniversityName, TeamName
from Conference C inner join Team T
    on C.ConferenceID = T.ConferenceID
where ConferenceName = 'Big 12';
end;