import { chromium } from 'playwright-core';

const base = process.env.TEST_BASE_URL;
if (!base) throw new Error('TEST_BASE_URL is required');
const browser = await chromium.launch({ executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', headless: true });
try {
  const page = await browser.newPage();
  let chatCalls = 0;
  let writeCalls = 0;
  let releaseScrollReply;
  const latestVisible = () => page.locator('.messages').evaluate(area => {
    const message = area.querySelector('.message.assistant:last-child');
    const viewport = area.getBoundingClientRect(), bounds = message.getBoundingClientRect();
    return bounds.top >= viewport.top && bounds.bottom <= viewport.bottom;
  });
  await page.addInitScript(() => sessionStorage.setItem('twiggy_token', 'browser-test-token'));
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (route.request().method() !== 'GET' && path !== '/api/genie/chat') writeCalls += 1;
    const values = {
      '/api/profile': { id: 1, email: 'test@example.invalid', city: 'Pune', address: null, diet: 'veg', allergens: [], budget: 500 },
      '/api/cart': { cart_id: null, version: 0, items: [], total: 0 },
      '/api/genie/history': { messages: Array.from({ length: 20 }, (_, i) => ({ role: i % 2 ? 'assistant' : 'user', content: 'Earlier conversation line '.repeat(5) })) },
      '/api/orders/latest': null,
    };
    if (path !== '/api/genie/chat') return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(values[path]) });
    chatCalls += 1;
    const prompt = route.request().postDataJSON().message;
    if (prompt.includes('Scroll test')) await new Promise(resolve => { releaseScrollReply = resolve; });
    const mutation = prompt.includes('Add');
    const frames = mutation
      ? [{ type: 'tool', name: 'add_to_cart', arguments: { dish_id: 'D0001', quantity: 1 } }, { type: 'error', message: 'Groq rate limit reached. Try again shortly.' }]
      : prompt.includes('Timeout')
        ? [{ type: 'error', message: 'Groq did not respond in time. Please retry.' }]
        : prompt.includes('Partial') || prompt.includes('Scroll test')
          ? [{ type: 'text', text: 'I found a few options.' }, { type: 'error', message: 'Groq rate limit reached. Try again shortly.' }]
          : [{ type: 'error', message: 'Groq rate limit reached. Try again shortly.' }];
    return route.fulfill({ status: 200, contentType: 'text/event-stream', body: frames.map(value => `data: ${JSON.stringify(value)}\n\n`).join('') });
  });
  await page.goto(base);
  await page.getByRole('heading', { name: 'What sounds good?' }).waitFor();
  const restoredAtBottom = await page.locator('.messages').evaluate(area => area.scrollHeight - area.scrollTop - area.clientHeight < 2);
  if (!restoredAtBottom) throw new Error('Restored history did not scroll to the newest message');
  await page.getByLabel('Message Genie').fill('Find dinner');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.locator('.message.assistant').last().getByText('Groq rate limit reached. Try again shortly.').waitFor();
  if (!await latestVisible()) throw new Error('Groq 429 reply is outside the chat viewport');
  if (await page.getByLabel('Message Genie').inputValue() !== 'Find dinner') throw new Error('Safe retry draft was not restored');
  await page.getByLabel('Message Genie').fill('Partial reply');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.locator('.message.assistant').last().getByText('I found a few options.').waitFor();
  await page.locator('.message.assistant').last().getByText('Groq rate limit reached. Try again shortly.').waitFor();
  if (!await latestVisible()) throw new Error('Partial reply error is outside the chat viewport');
  await page.getByLabel('Message Genie').fill('Add a dish');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.locator('.message.assistant').last().getByText('Groq rate limit reached. Try again shortly.').waitFor();
  if (await page.getByLabel('Message Genie').inputValue()) throw new Error('Potential cart mutation was prepared for blind retry');
  if (await page.getByText('Add a dish').count() !== 1) throw new Error('User message was lost');
  await page.getByLabel('Message Genie').fill('Timeout test');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.locator('.message.assistant').last().getByText('Groq did not respond in time. Please retry.').waitFor();
  if (await page.getByLabel('Message Genie').inputValue() !== 'Timeout test') throw new Error('Timeout draft was not restored');
  await page.getByLabel('Message Genie').fill('Scroll test');
  await page.getByRole('button', { name: 'Send' }).click();
  for (let i = 0; !releaseScrollReply && i < 100; i++) await page.waitForTimeout(10);
  if (!releaseScrollReply) throw new Error('Delayed mocked stream did not start');
  await page.locator('.messages').evaluate(area => { area.scrollTop = 0; });
  await page.waitForTimeout(50);
  releaseScrollReply();
  await page.locator('.message.assistant').last().getByText('Groq rate limit reached. Try again shortly.').waitFor();
  if (await page.locator('.messages').evaluate(area => area.scrollTop) !== 0) throw new Error('Chat pulled the reader away from older messages');
  if (chatCalls !== 5) throw new Error(`Unexpected automatic chat retry: ${chatCalls} requests`);
  if (writeCalls !== 0) throw new Error(`Unexpected automatic cart or order write: ${writeCalls} requests`);
  console.log('Mocked 429 and timeout: newest errors visible with restored history, partial text preserved, upward reading respected, mutation not retried');
} finally {
  await browser.close();
}
