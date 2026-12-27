import { expect, test } from "@playwright/test";

test("F15-2: the public site comes from the newest commit", async ({ request, baseURL }) => {
  test.setTimeout(300_000);
  const commit = process.env.ZRI_PUBLISHED_COMMIT;
  // The servers of GitHub may give an old page for some minutes.
  const page = async () => (await request.get(`${baseURL}?${commit}`)).text();
  await expect.poll(page, { timeout: 280_000, intervals: [5_000] }).toContain(`name="commit" content="${commit}"`);
});
