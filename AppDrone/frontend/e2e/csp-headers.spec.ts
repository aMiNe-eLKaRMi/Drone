import { expect, test } from "@playwright/test";

// 30 Nov 2026: nginx dropped the security headers on the HTML pages (a
// location-level add_header replaces the inherited ones). The page must carry
// them AND still work under its CSP (no violation, login screen rendered).
test("les pages HTML portent les en-têtes de sécurité et fonctionnent sous la CSP", async ({ page }) => {
  const violations: string[] = [];
  page.on("console", (m) => { if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text()); });
  for (const path of ["/", "/inspections"]) {
    const response = await page.goto(path);
    const h = response!.headers();
    expect(h["content-security-policy"], path).toContain("frame-ancestors 'none'");
    // 7 Dec 2026: flight videos play from a blob: URL; without media-src the
    // browser fell back to default-src 'self' and refused them.
    expect(h["content-security-policy"], path).toContain("media-src 'self' blob:");
    expect(h["x-frame-options"], path).toBe("DENY");
    expect(h["x-content-type-options"], path).toBe("nosniff");
    await expect(page.locator("input[type=email], input[name=email]").first()).toBeVisible();
  }
  expect(violations).toEqual([]);
});
