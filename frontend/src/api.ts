const TOKEN_KEY = 'incidenttwin-token';

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

function headers(): Record<string, string> {
  const h: Record<string, string> = { 'Content-Type': 'application/json' };
  const t = getToken();
  if (t) h['Authorization'] = `Bearer ${t}`;
  return h;
}

async function handle<T>(res: Response, path: string): Promise<T> {
  if (res.status === 401) {
    setToken(null);
    window.dispatchEvent(new Event('auth-required'));
  }
  if (!res.ok) throw new Error(`${res.status} ${path}`);
  return res.json() as Promise<T>;
}

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(path, { headers: headers() });
  return handle<T>(res, path);
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method: 'POST',
    headers: headers(),
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return handle<T>(res, path);
}

export async function apiDelete<T>(path: string): Promise<T> {
  const res = await fetch(path, { method: 'DELETE', headers: headers() });
  return handle<T>(res, path);
}

export function connectWS(onEvent: (event: string, payload: any) => void): () => void {
  let closed = false;
  let retry = 0;

  const connect = () => {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onopen = () => { retry = 0; };
    ws.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data);
        onEvent(data.event, data.payload);
      } catch { /* ignore malformed frames */ }
    };
    ws.onclose = () => {
      if (!closed) setTimeout(connect, Math.min(1000 * 2 ** retry++, 8000));
    };
  };
  connect();
  return () => { closed = true; };
}
