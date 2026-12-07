import { test, expect } from "@playwright/test";

test("fan registers, follows, views schedule/results, predicts and signs out", async ({
  page,
}, testInfo) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Game center", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".topbar")).toContainText("DEMO DATA");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page
    .getByRole("button", { name: "Create an account", exact: true })
    .click();
  await page.getByLabel("First name").fill("Test");
  await page.getByLabel("Last name").fill("Supporter");
  await page
    .getByLabel("Email", { exact: true })
    .fill(`fan-${Date.now()}-${testInfo.project.name}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill("BrowserTest123!");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "My teams" }).click();
  await page
    .getByRole("button", { name: "Follow West Virginia", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Unfollow West Virginia", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Schedule", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("Iowa State");
  await page.getByRole("button", { name: "Close dialog" }).click();
  await page.getByRole("button", { name: "Results", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("31");
  await page.getByRole("button", { name: "Close dialog" }).click();
  await page.getByRole("button", { name: "Game center", exact: true }).click();
  await page
    .getByRole("button", {
      name: /Make a pick for Iowa State at West Virginia/,
    })
    .click();
  await page.getByLabel("Winning margin").fill("7");
  await page.getByRole("button", { name: "Save prediction" }).click();
  await expect(page.getByRole("status")).toContainText("Prediction saved");
  await page.getByRole("button", { name: "My predictions" }).click();
  await expect(
    page.getByRole("cell", { name: "West Virginia", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("button", { name: "Sign in", exact: true }),
  ).toBeVisible();
  expect(errors).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: `test-results/${testInfo.project.name}-game-center.png`,
    fullPage: true,
  });
});

test("admin schedules, publishes scores, and settles a prediction", async ({
  page,
  request,
}, testInfo) => {
  const fan = await request.post("http://127.0.0.1:8001/authenticate_user", {
    params: {
      app_user_email: "fan@example.com",
      app_user_password: "FootballDemo123!",
    },
  });
  const user = await fan.json();
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByLabel("Email", { exact: true }).fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("FootballAdmin123!");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Sign in", exact: true })
    .click();
  await page.getByRole("button", { name: "Admin desk" }).click();
  await page.getByLabel("Home team", { exact: true }).selectOption("1");
  await page.getByLabel("Away team", { exact: true }).selectOption("2");
  await page
    .getByLabel("Game date", { exact: true })
    .fill(testInfo.project.name === "mobile" ? "2038-11-21" : "2038-11-20");
  await page.getByLabel("Kickoff (Eastern)", { exact: true }).fill("19:00");
  await page.getByLabel("Stadium", { exact: true }).selectOption("1");
  const scheduled = page.waitForResponse(
    (r) =>
      r.url().includes("/schedule_game") && r.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Schedule game", exact: true })
    .click();
  const game = (await (await scheduled).json()).GameID;
  await expect(page.getByRole("status")).toContainText("Game added");
  await request.post("http://127.0.0.1:8001/submit_prediction", {
    headers: { Authorization: `Bearer ${user.SessionToken}` },
    params: {
      app_user_id: user.AppUserID,
      game_id: game,
      predicted_winner_team_id: 1,
      predicted_margin: 7,
    },
  });
  await page.getByLabel("Game", { exact: true }).selectOption(String(game));
  await page.getByRole("spinbutton", { name: "Home score" }).fill("35");
  await page.getByRole("spinbutton", { name: "Away score" }).fill("28");
  await page.getByRole("button", { name: "Publish final scores" }).click();
  await expect(page.getByRole("status")).toContainText(
    "Scores and prediction results updated",
  );
  await page.getByRole("button", { name: "Leaderboard", exact: true }).click();
  await expect(
    page.getByRole("cell", { name: "Demo Fan", exact: true }),
  ).toBeVisible();
  await expect(
    page.locator("tbody tr").filter({ hasText: "Demo Fan" }),
  ).toContainText("100%");
});

test("prediction bars aggregate users and update when another user changes a pick", async ({
  page,
  request,
}) => {
  const games = await (
    await request.get("http://127.0.0.1:8001/get_games")
  ).json();
  const game = games.find((g) => g.GameID === 1);
  const response = await request.post("http://127.0.0.1:8001/register_user", {
    params: {
      first_name: "Live",
      last_name: "Voter",
      app_user_email: `live-${Date.now()}@example.com`,
      app_user_password: "LiveVoteTest123!",
    },
  });
  expect(response.ok()).toBeTruthy();
  const user = await response.json();
  await page.clock.install({ time: new Date() });
  await page.goto("/");
  const card = page
    .locator(".game-card")
    .filter({
      has: page.getByRole("heading", { name: "West Virginia", exact: true }),
    });
  await expect(card.locator(".prediction-count-home")).toHaveText(
    `${game.HomeVotes} ${game.HomeVotes === 1 ? "user" : "users"}`,
  );
  async function vote(winner) {
    const response = await request.post(
      "http://127.0.0.1:8001/submit_prediction",
      {
        headers: { Authorization: `Bearer ${user.SessionToken}` },
        params: {
          app_user_id: user.AppUserID,
          game_id: game.GameID,
          predicted_winner_team_id: winner,
          predicted_margin: 7,
        },
      },
    );
    expect(response.ok()).toBeTruthy();
  }
  await vote(game.AwayTeamID);
  await page.clock.fastForward(11000);
  const away = game.AwayVotes + 1;
  await expect(card.locator(".prediction-count-away")).toHaveText(
    `${away} ${away === 1 ? "user" : "users"}`,
  );
  await vote(game.HomeTeamID);
  await page.clock.fastForward(11000);
  const home = game.HomeVotes + 1;
  await expect(card.locator(".prediction-count-home")).toHaveText(
    `${home} ${home === 1 ? "user" : "users"}`,
  );
  await expect(card.locator(".prediction-count-away")).toHaveText(
    `${game.AwayVotes} ${game.AwayVotes === 1 ? "user" : "users"}`,
  );
  const left = await card.locator(".vote-label-home").boundingBox();
  const right = await card.locator(".vote-label-away").boundingBox();
  expect(left.x).toBeLessThan(right.x);
});
