import { chromium } from 'playwright-core';
import { mkdir } from 'node:fs/promises';

const browser = await chromium.launch({ executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true });
const base = 'http://127.0.0.1:8000';
await mkdir('frontend/.screenshots', { recursive: true });
try {
  for (const [name, viewport, isMobile] of [
    ['desktop-live', { width: 1280, height: 800 }, false],
    ['mobile-live', { width: 390, height: 844 }, true],
  ].filter(([name]) => !process.env.LIVE_BROWSER_TARGET || process.env.LIVE_BROWSER_TARGET === name)) {
    const context = await browser.newContext({ viewport, isMobile });
    const page = await context.newPage();
    await page.goto(base);
    await page.getByRole('button', { name: 'New here? Sign up' }).click();
    await page.getByLabel('Email').fill(`${name}-${Date.now()}@example.invalid`);
    await page.getByLabel('Password').fill('browser-test-password-123');
    await page.getByRole('button', { name: 'Sign up' }).click();
    await page.getByRole('heading', { name: 'What sounds good?' }).waitFor();
    await page.getByLabel('Message Genie').fill('I want food.');
    await page.getByRole('button', { name: 'Send' }).click();
    await page.getByRole('button', { name: 'Send' }).waitFor({ timeout: 90000 });
    await page.screenshot({ path: `frontend/.screenshots/${name}.png`, fullPage: true });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
    const answer = await page.locator('.message.assistant').last().innerText();
    const alert = await page.getByRole('alert').allTextContents();
    console.log(`${name}: answer=${JSON.stringify(answer.slice(0, 200))}; alerts=${JSON.stringify(alert)}; horizontal overflow=${overflow}`);
    if (!answer || alert.length) throw new Error(`${name} did not show a successful live response`);
    if (overflow) throw new Error(`${name} overflow`);
    await context.close();
  }
} finally {
  await browser.close();
}
