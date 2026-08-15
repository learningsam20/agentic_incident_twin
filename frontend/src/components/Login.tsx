import { useState, type FormEvent } from 'react';
import { useStore } from '../store';
import { apiPost, setToken } from '../api';

const DEMO_ACCOUNTS = [
  { username: 'ops', password: 'twin123', label: 'SRE Ops' },
  { username: 'sre', password: 'sre123', label: 'Senior SRE' },
];

export default function Login() {
  const setUser = useStore((s) => s.setUser);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!username.trim() || !password || busy) return;
    setBusy(true); setErr('');
    try {
      const r = await apiPost<{ token: string; user: any }>('/api/auth/login', { username: username.trim(), password });
      setToken(r.token);
      setUser(r.user);
    } catch (ex: any) {
      setErr(ex.message === '401 /api/auth/login' ? 'Invalid username or password.' : `Login failed: ${ex.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={submit}>
        <div className="login-logo">◉</div>
        <div className="login-title">IncidentTwin</div>
        <div className="login-sub">durable agentic memory on CockroachDB</div>

        <label className="login-field">
          <span>Username</span>
          <input className="inp" autoFocus value={username}
            onChange={(e) => setUsername(e.target.value)} placeholder="username" />
        </label>
        <label className="login-field">
          <span>Password</span>
          <input className="inp" type="password" value={password}
            onChange={(e) => setPassword(e.target.value)} placeholder="password" />
        </label>

        {err && <div className="login-err">{err}</div>}

        <button className="btn approve login-submit" disabled={busy || !username.trim() || !password}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>

        <div className="login-demo">
          <div className="muted">Demo accounts</div>
          {DEMO_ACCOUNTS.map((a) => (
            <button key={a.username} type="button" className="btn ghost"
              onClick={() => { setUsername(a.username); setPassword(a.password); }}>
              <span className="mono">{a.username}</span> / <span className="mono">{a.password}</span>
              <span className="muted" style={{ marginLeft: 'auto' }}>{a.label}</span>
            </button>
          ))}
        </div>
      </form>
    </div>
  );
}
