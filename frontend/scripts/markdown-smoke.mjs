import { chromium } from 'playwright-core';

const browser = await chromium.launch({ executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await page.goto('http://127.0.0.1:8000');
  await page.getByRole('button', { name: 'New here? Sign up' }).click();
  await page.getByLabel('Email').fill(`markdown-${Date.now()}@example.invalid`);
  await page.getByLabel('Password').fill('markdown-test-password-123');
  await page.getByRole('button', { name: 'Sign up' }).click();
  await page.getByRole('heading', { name: 'What sounds good?' }).waitFor();
  await page.route('**/api/genie/chat', route => {
    if (JSON.parse(route.request().postData()).message === 'Rate me') {
      return route.fulfill({ status: 200, contentType: 'text/event-stream',
        body: `data: ${JSON.stringify({ type: 'error', message: 'Groq rate limit reached. Try again in about 30 seconds.' })}\n\n` });
    }
    const body = [
      { type: 'text', text: '**Open now**\n\n| Dish | Price |\n|---|---|\n| Idli | ₹120 |\n\n- *Vegetarian*\n<script>alert(1)</script>' },
      { type: 'done' },
    ].map(event => `data: ${JSON.stringify(event)}\n\n`).join('');
    return route.fulfill({ status: 200, contentType: 'text/event-stream', body });
  });
  await page.getByLabel('Message Genie').fill('Show food');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.locator('.message.assistant strong').getByText('Open now').waitFor();
  await page.locator('.message.assistant table td').getByText('Idli').waitFor();
  await page.locator('.message.assistant em').getByText('Vegetarian').waitFor();
  if (await page.locator('.message.assistant script').count()) throw new Error('Untrusted HTML was rendered');
  if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error('Mobile overflow');
  await page.getByLabel('Message Genie').fill('Rate me');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.getByRole('alert').getByText('Groq rate limit reached').waitFor();
  if (await page.getByLabel('Message Genie').inputValue() !== 'Rate me') throw new Error('Rate-limited prompt was lost');
  console.log('Markdown rendered safely; mobile layout fits; rate-limited prompt retained');
} finally {
  await browser.close();
}
