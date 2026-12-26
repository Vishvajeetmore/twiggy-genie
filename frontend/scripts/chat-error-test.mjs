import { chromium } from 'playwright-core';

const base = process.env.TEST_BASE_URL;
if (!base) throw new Error('TEST_BASE_URL is required');
const browser = await chromium.launch({ executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true });
try {
  const page = await browser.newPage();
  let chatCalls = 0;
  let writeCalls = 0;
  await page.addInitScript(() => sessionStorage.setItem('twiggy_token', 'browser-test-token'));
  await page.route('**/api/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (route.request().method() !== 'GET' && path !== '/api/genie/chat') writeCalls += 1;
    const values = {
      '/api/profile': { id: 1, email: 'test@example.invalid', city: 'Pune', address: null, diet: 'veg', allergens: [], budget: 500 },
      '/api/cart': { cart_id: null, version: 0, items: [], total: 0 },
      '/api/genie/history': { messages: [] },
      '/api/orders/latest': null,
    };
    if (path !== '/api/genie/chat') return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(values[path]) });
    chatCalls += 1;
    const prompt = route.request().postDataJSON().message;
    const mutation = prompt.includes('Add');
    const frames = mutation
      ? [{ type: 'tool', name: 'add_to_cart', arguments: { dish_id: 'D0001', quantity: 1 } }, { type: 'error', message: 'Groq rate limit reached. Try again shortly.' }]
      : prompt.includes('Timeout')
        ? [{ type: 'error', message: 'Groq did not respond in time. Please retry.' }]
        : [{ type: 'text', text: 'I found a few options.' }, { type: 'error', message: 'Groq rate limit reached. Try again shortly.' }];
    return route.fulfill({ status: 200, contentType: 'text/event-stream', body: frames.map(value => `data: ${JSON.stringify(value)}\n\n`).join('') });
  });
  await page.goto(base);
  await page.getByRole('heading', { name: 'What sounds good?' }).waitFor();
  await page.getByLabel('Message Genie').fill('Find dinner');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.locator('.message.assistant').getByText('I found a few options.').waitFor();
  await page.locator('.message.assistant').getByText('Groq rate limit reached. Try again shortly.').waitFor();
  if (await page.getByLabel('Message Genie').inputValue() !== 'Find dinner') throw new Error('Safe retry draft was not restored');
  await page.getByLabel('Message Genie').fill('Add a dish');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.locator('.message.assistant').last().getByText('Groq rate limit reached. Try again shortly.').waitFor();
  if (await page.getByLabel('Message Genie').inputValue()) throw new Error('Potential cart mutation was prepared for blind retry');
  if (await page.getByText('Add a dish').count() !== 1) throw new Error('User message was lost');
  await page.getByLabel('Message Genie').fill('Timeout test');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.locator('.message.assistant').last().getByText('Groq did not respond in time. Please retry.').waitFor();
  if (await page.getByLabel('Message Genie').inputValue() !== 'Timeout test') throw new Error('Timeout draft was not restored');
  if (chatCalls !== 3) throw new Error(`Unexpected automatic chat retry: ${chatCalls} requests`);
  if (writeCalls !== 0) throw new Error(`Unexpected automatic cart or order write: ${writeCalls} requests`);
  console.log('Mocked 429 and timeout: chat errors visible, partial text preserved, safe drafts restored, mutation not retried');
} finally {
  await browser.close();
}
