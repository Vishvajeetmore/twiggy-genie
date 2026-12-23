import { chromium } from 'playwright-core';
import { mkdir } from 'node:fs/promises';

const base = process.env.TEST_BASE_URL;
const executablePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
if (!base) throw new Error('TEST_BASE_URL is required');
const browser = await chromium.launch({ executablePath, headless: true });
const email = `browser-${Date.now()}@example.invalid`;
const password = 'browser-test-password-123';
try {
  const desktop = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await desktop.newPage();
  await page.goto(base);
  await page.getByRole('button', { name: 'New here? Sign up' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByLabel('Budget (₹)').fill('5000');
  await page.getByRole('button', { name: 'Sign up' }).click();
  await page.getByRole('heading', { name: 'What sounds good?' }).waitFor();
  await mkdir('frontend/.screenshots', { recursive: true });
  await page.screenshot({ path: 'frontend/.screenshots/desktop.png', fullPage: true });
  await page.getByRole('button', { name: 'Profile' }).click();
  await page.getByLabel('Address').fill('Browser test address');
  await page.getByRole('button', { name: 'Save preferences' }).click();
  await page.getByLabel('Message Genie').fill('Find dinner');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.getByRole('alert').getByText('Groq is not configured').waitFor();
  const token = await page.evaluate(() => sessionStorage.getItem('twiggy_token'));
  if (!token) throw new Error('Signup did not retain session');
  const added = await page.evaluate(async () => {
    const response = await fetch('/api/cart/items', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${sessionStorage.getItem('twiggy_token')}` }, body: JSON.stringify({ dish_id: 'D0001', quantity: 1 }) });
    return response.status;
  });
  if (added !== 200) throw new Error(`Cart setup failed: ${added}`);
  await page.reload();
  await page.getByText('Mysore Masala Dosa').waitFor();
  await page.getByRole('button', { name: 'Add one Mysore Masala Dosa' }).click();
  await page.getByRole('heading', { name: 'Review your order' }).waitFor();
  await page.getByRole('button', { name: 'Confirm simulated order' }).click();
  await page.getByRole('heading', { name: /^Order #/ }).waitFor();
  await page.getByRole('button', { name: 'Refresh status' }).click();
  await page.getByRole('button', { name: 'Cancel order' }).click();
  await page.getByText('CANCELLED').waitFor();
  await page.getByRole('button', { name: 'Log out' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Log in' }).click();
  await page.getByRole('heading', { name: 'What sounds good?' }).waitFor();

  const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, deviceScaleFactor: 1 });
  const phone = await mobile.newPage();
  await phone.goto(base);
  await phone.getByLabel('Email').fill(email);
  await phone.getByLabel('Password').fill(password);
  await phone.getByRole('button', { name: 'Log in' }).click();
  await phone.getByRole('heading', { name: 'What sounds good?' }).waitFor();
  await phone.getByRole('button', { name: 'Profile' }).click();
  await phone.getByRole('heading', { name: 'Your preferences' }).waitFor();
  await phone.screenshot({ path: 'frontend/.screenshots/mobile.png', fullPage: true });
  const overflow = await phone.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (overflow) throw new Error('Mobile layout overflows horizontally');
  console.log('Desktop signup, profile, chat error, cart checkout, tracking, cancellation, logout/login passed');
  console.log('Mobile login, profile and responsive layout passed');
} finally {
  await browser.close();
}
