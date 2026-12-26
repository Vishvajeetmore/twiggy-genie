import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import Markdown from './Markdown';
import './style.css';

type Profile = { id: number; email: string; city: string; address: string | null; diet: string; allergens: string[]; budget: number | null };
type Item = { dish_id: string; name: string; quantity: number; unit_price: number; subtotal: number };
type Cart = { cart_id: number | null; version: number; items: Item[]; total: number };
type Preview = Cart & { confirmation_id: string; requires_high_value_confirmation: boolean };
type Order = { id: number; status: string; total: number };
type Message = { role: 'user' | 'assistant'; content: string };
const cities = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const emptyCart: Cart = { cart_id: null, version: 0, items: [], total: 0 };

function App() {
  const [token, setToken] = useState(sessionStorage.getItem('twiggy_token') || '');
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart>(emptyCart);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const messagesRef = useRef<HTMLDivElement>(null);
  const followMessagesRef = useRef(true);
  const [activity, setActivity] = useState<string[]>([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [mode, setMode] = useState<'login' | 'signup'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [city, setCity] = useState('Bengaluru');
  const [diet, setDiet] = useState('veg');
  const [allergens, setAllergens] = useState('');
  const [budget, setBudget] = useState('500');
  const [address, setAddress] = useState('');
  const [editing, setEditing] = useState(false);
  const [highValue, setHighValue] = useState(false);

  async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
    const response = await fetch(path, { ...options, headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers } });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`);
    return body as T;
  }
  function adopt(p: Profile) { setProfile(p); setCity(p.city); setDiet(p.diet); setAllergens(p.allergens.join(', ')); setBudget(String(p.budget ?? '')); setAddress(p.address ?? ''); }
  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    const headers = { Authorization: `Bearer ${token}` };
    Promise.all([
      fetch('/api/profile', { headers }).then(r => { if (!r.ok) throw new Error(); return r.json(); }),
      fetch('/api/cart', { headers }).then(r => { if (!r.ok) throw new Error(); return r.json(); }),
      fetch('/api/genie/history', { headers }).then(r => { if (!r.ok) throw new Error(); return r.json(); }),
      fetch('/api/orders/latest', { headers }).then(r => { if (!r.ok) throw new Error(); return r.json(); }),
    ]).then(([p, c, h, latest]) => { if (cancelled) return; followMessagesRef.current = true; adopt(p); setCart(c); setOrder(latest); setMessages((h.messages || []).filter((m: Message) => m.role === 'user' || m.role === 'assistant')); })
      .catch(() => { if (cancelled) return; sessionStorage.removeItem('twiggy_token'); setToken(''); setProfile(null); setOrder(null); setCart(emptyCart); setMessages([]); });
    return () => { cancelled = true; };
  }, [token]);
  useLayoutEffect(() => {
    const area = messagesRef.current;
    if (area && followMessagesRef.current) area.scrollTop = area.scrollHeight;
  }, [messages, profile]);

  async function authenticate(e: React.FormEvent) {
    e.preventDefault(); setError(''); setBusy(true);
    try {
      const body = mode === 'login' ? { email, password } : { email, password, city, diet, allergens: allergens.split(',').map(x => x.trim()).filter(Boolean), budget: Number(budget), address: address || null };
      const response = await api<{ token: string }>(`/api/auth/${mode}`, { method: 'POST', body: JSON.stringify(body) });
      sessionStorage.setItem('twiggy_token', response.token); setToken(response.token); setPassword('');
    } catch (cause) { setError((cause as Error).message); } finally { setBusy(false); }
  }
  async function saveProfile(e: React.FormEvent) {
    e.preventDefault(); setError(''); setBusy(true);
    try {
      adopt(await api<Profile>('/api/profile', { method: 'PUT', body: JSON.stringify({ city, diet, allergens: allergens.split(',').map(x => x.trim()).filter(Boolean), budget: budget ? Number(budget) : null, address: address || null }) }));
      setPreview(null); setEditing(false);
    } catch (cause) { setError((cause as Error).message); } finally { setBusy(false); }
  }
  async function refreshCart() {
    const c = await api<Cart>('/api/cart'); setCart(c);
    if (!c.items.length) setPreview(null);
  }
  async function reviewOrder() {
    setError(''); setBusy(true);
    try { setPreview(await api<Preview>('/api/orders/preview', { method: 'POST' })); setHighValue(false); }
    catch (cause) { setError((cause as Error).message); setPreview(null); }
    finally { setBusy(false); }
  }
  async function quantity(id: string, value: number) {
    setError(''); setBusy(true); setPreview(null);
    try {
      if (value <= 0) await api(`/api/cart/items/${id}`, { method: 'DELETE' });
      else await api(`/api/cart/items/${id}`, { method: 'PATCH', body: JSON.stringify({ quantity: value }) });
      await refreshCart();
    } catch (cause) { setError((cause as Error).message); await refreshCart(); } finally { setBusy(false); }
  }
  async function chat(e: React.FormEvent) {
    e.preventDefault(); const prompt = text.trim(); if (!prompt || busy) return;
    followMessagesRef.current = true;
    setText(''); setError(''); setBusy(true); setPreview(null); setActivity([]);
    setMessages(current => [...current, { role: 'user', content: prompt }, { role: 'assistant', content: '' }]);
    let cartChangeAttempted = false;
    try {
      const response = await fetch('/api/genie/chat', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }, body: JSON.stringify({ message: prompt }) });
      if (!response.ok || !response.body) throw new Error('Genie could not start. Please sign in again.');
      const reader = response.body.getReader(), decoder = new TextDecoder(); let pending = '';
      while (true) {
        const { done, value } = await reader.read(); if (done) break;
        pending += decoder.decode(value, { stream: true }); const frames = pending.split('\n\n'); pending = frames.pop() || '';
        for (const frame of frames) {
          const line = frame.split('\n').find(x => x.startsWith('data: ')); if (!line) continue;
          const item = JSON.parse(line.slice(6));
          if (item.type === 'text') setMessages(current => { const next = [...current], last = next[next.length - 1]; next[next.length - 1] = { ...last, content: last.content + item.text }; return next; });
          if (item.type === 'tool') { if (['add_to_cart', 'update_cart_quantity', 'remove_from_cart', 'replace_cart_item'].includes(item.name)) cartChangeAttempted = true; setActivity(current => [...current, `Calling ${item.name} ${JSON.stringify(item.arguments)}`]); }
          if (item.type === 'tool_result') setActivity(current => [...current, `${item.name}: ${JSON.stringify(item.result)}`]);
          if (item.type === 'cart') setCart(item.cart);
          if (item.type === 'preview') { setPreview(item.preview); setHighValue(false); }
          if (item.type === 'error') {
            const message = item.message || 'Genie could not finish this reply. Please try again.';
            setError(message);
            setMessages(current => { const next = [...current], last = next[next.length - 1]; next[next.length - 1] = { ...last, content: [last.content, message].filter(Boolean).join('\n\n') }; return next; });
            if (!cartChangeAttempted) setText(prompt);
          }
        }
      }
    } catch (cause) {
      const message = (cause as Error).message;
      setError(message);
      setMessages(current => { const next = [...current], last = next[next.length - 1]; next[next.length - 1] = { ...last, content: [last.content, message].filter(Boolean).join('\n\n') }; return next; });
      if (!cartChangeAttempted) setText(prompt);
    } finally { setBusy(false); }
  }
  async function confirm() {
    if (!preview) return; setError(''); setBusy(true);
    try {
      const placed = await api<Order>('/api/genie/confirm', { method: 'POST', body: JSON.stringify({ confirmation_id: preview.confirmation_id, approved: true, confirm_high_value: highValue }) });
      setOrder(placed); setPreview(null); await refreshCart();
      setMessages(current => [...current, { role: 'assistant', content: `Order #${placed.id} placed. Track it in the order panel.` }]);
    } catch (cause) { setError((cause as Error).message); setPreview(null); await refreshCart(); } finally { setBusy(false); }
  }
  async function updateOrder(cancel = false) {
    if (!order) return; setBusy(true); setError('');
    try { setOrder(await api<Order>(`/api/orders/${order.id}${cancel ? '/cancel' : ''}`, cancel ? { method: 'POST' } : {})); }
    catch (cause) { setError((cause as Error).message); } finally { setBusy(false); }
  }
  async function logout() {
    try { await api('/api/auth/logout', { method: 'POST' }); } catch { /* Clear an expired local session. */ }
    sessionStorage.removeItem('twiggy_token'); setToken(''); setProfile(null); setMessages([]); setCart(emptyCart); setPreview(null); setOrder(null);
  }
  const preferences = <><label>City<select value={city} onChange={e => setCity(e.target.value)}>{cities.map(x => <option key={x}>{x}</option>)}</select></label><label>Diet<select value={diet} onChange={e => setDiet(e.target.value)}><option value="veg">Vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-vegetarian</option></select></label><label>Allergens (comma separated)<input value={allergens} onChange={e => setAllergens(e.target.value)} placeholder="peanut, dairy" /></label><label>Budget (₹)<input type="number" min="1" value={budget} onChange={e => setBudget(e.target.value)} /></label><label>Address<input value={address} onChange={e => setAddress(e.target.value)} /></label></>;

  if (!token || !profile) return <div className="auth-page"><div className="auth-card"><div className="brand">Twiggy <span>Genie</span></div><h1>{mode === 'login' ? 'Welcome back' : 'Create your account'}</h1><p>Food that fits you, with a preview before every order.</p><form onSubmit={authenticate}><label>Email<input type="email" required value={email} onChange={e => setEmail(e.target.value)} /></label><label>Password<input type="password" required minLength={mode === 'signup' ? 12 : undefined} value={password} onChange={e => setPassword(e.target.value)} /></label>{mode === 'signup' && preferences}{error && <div className="error" role="alert">{error}</div>}<button className="primary" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Log in' : 'Sign up'}</button></form><button className="text-button" onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setError(''); }}>{mode === 'login' ? 'New here? Sign up' : 'Already have an account? Log in'}</button></div></div>;

  return <div className="app"><header><div className="brand">Twiggy <span>Genie</span></div><div className="header-right"><span>{profile.city} · {profile.diet}</span><button onClick={() => setEditing(!editing)}>Profile</button><button onClick={logout}>Log out</button></div></header>
    {error && <div className="global-error" role="alert">{error}<button onClick={() => setError('')}>Dismiss</button></div>}
    {editing && <form className="profile-form" onSubmit={saveProfile}><h2>Your preferences</h2><div className="form-grid">{preferences}</div><button className="primary" disabled={busy}>Save preferences</button></form>}
    <main className="layout"><section className="chat card"><div className="section-title"><div><h1>What sounds good?</h1><p>Tell Genie your craving, budget or dietary needs.</p></div><span className="online">AI assistant</span></div><div className="messages" ref={messagesRef} aria-live="polite" onScroll={e => { const area = e.currentTarget; followMessagesRef.current = area.scrollHeight - area.scrollTop - area.clientHeight < 60; }}>{messages.length === 0 && <div className="empty"><div className="sparkle">✦</div><h2>Start with a craving</h2><p>Try “Find a spicy vegetarian dish under ₹300 with no peanuts.”</p></div>}{messages.map((m, i) => <div key={i} className={`message ${m.role}`}><span className="message-role">{m.role === 'user' ? 'You' : 'Genie'}</span><div className="message-content">{m.role === 'assistant' ? <Markdown text={m.content || (busy && i === messages.length - 1 ? 'Thinking…' : '')} /> : m.content}</div></div>)}</div><form className="composer" onSubmit={chat}><input aria-label="Message Genie" value={text} onChange={e => setText(e.target.value)} placeholder="Ask Genie for food…" disabled={busy} /><button className="primary" disabled={busy || !text.trim()}>{busy ? 'Working…' : 'Send'}</button></form><details className="activity"><summary>Tool activity {activity.length > 0 && `(${activity.length})`}</summary>{activity.length === 0 ? <p>No tools called yet.</p> : activity.map((a, i) => <pre key={i}>{a}</pre>)}</details></section>
    <aside><section className="card side-card"><div className="side-heading"><h2>Your cart</h2><span>{cart.items.length} {cart.items.length === 1 ? 'item' : 'items'}</span></div>{cart.items.length === 0 ? <p className="muted">Your cart is empty. Ask Genie to find a dish.</p> : <><div className="cart-items">{cart.items.map(item => <div className="cart-item" key={item.dish_id}><div><strong>{item.name}</strong><small>{item.dish_id} · ₹{item.unit_price} each</small></div><div className="quantity"><button aria-label={`Remove one ${item.name}`} disabled={busy} onClick={() => quantity(item.dish_id, item.quantity - 1)}>−</button><span>{item.quantity}</span><button aria-label={`Add one ${item.name}`} disabled={busy || item.quantity >= 20} onClick={() => quantity(item.dish_id, item.quantity + 1)}>+</button></div><strong>₹{item.subtotal}</strong></div>)}</div><div className="total"><span>Total</span><strong>₹{cart.total}</strong></div>{!preview && <button className="primary" disabled={busy} onClick={reviewOrder}>Review order</button>}</>}</section>
    {preview && <section className="card side-card preview"><h2>Review your order</h2><p>Check your cart. This preview expires in 10 minutes and changes when you edit it.</p><div className="total"><span>{preview.items.reduce((n, item) => n + item.quantity, 0)} {preview.items.reduce((n, item) => n + item.quantity, 0) === 1 ? 'dish' : 'dishes'}</span><strong>₹{preview.total}</strong></div>{preview.requires_high_value_confirmation && <label className="check"><input type="checkbox" checked={highValue} onChange={e => setHighValue(e.target.checked)} />I confirm this order is above ₹2,000.</label>}<button className="primary" disabled={busy || (preview.requires_high_value_confirmation && !highValue)} onClick={confirm}>Confirm simulated order</button><button className="text-button" onClick={() => setPreview(null)}>Not now</button></section>}
    {order && <section className="card side-card"><h2>Order #{order.id}</h2><p className="status">{order.status.replaceAll('_', ' ')}</p><p>Total ₹{order.total}</p><div className="order-actions"><button disabled={busy} onClick={() => updateOrder()}>Refresh status</button>{['PLACED', 'ACCEPTED', 'PREPARING'].includes(order.status) && <button disabled={busy} onClick={() => updateOrder(true)}>Cancel order</button>}</div></section>}</aside></main></div>;
}

createRoot(document.getElementById('root')!).render(<App />);
