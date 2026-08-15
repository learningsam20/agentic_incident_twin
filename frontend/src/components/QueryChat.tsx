import { useCallback, useEffect, useRef, useState, type ReactNode, type MouseEvent } from 'react';
import { apiDelete, apiGet, apiPost } from '../api';
import { useStore } from '../store';

interface ChatMsg {
  role: 'user' | 'assistant';
  text: string;
  intent?: string;
  tool?: string;
  sql?: string | null;
  cols?: string[];
  rows?: string[][];
  references?: any[];
  created_at?: string;
  conversation_id?: string;
  content?: string;
}

interface ConvMeta {
  conversation_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  last_question: string | null;
}

/** Minimal inline formatter: **bold**, `code`, and bullets per line. */
function renderInline(text: string): ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((p, i) => {
    if (p.startsWith('**') && p.endsWith('**')) return <b key={i}>{p.slice(2, -2)}</b>;
    if (p.startsWith('`') && p.endsWith('`')) return <code key={i} className="inline-code">{p.slice(1, -1)}</code>;
    return <span key={i}>{p}</span>;
  });
}

function RichText({ text }: { text: string }) {
  const lines = text.split('\n');
  return (
    <div className="rich-text">
      {lines.map((line, i) => {
        const t = line.trim();
        if (/^[-•]\s/.test(t)) {
          return <div key={i} className="rt-li">{renderInline(t.replace(/^[-•]\s/, ''))}</div>;
        }
        if (t === '') return <div key={i} className="rt-sp" />;
        return <p key={i} className="rt-p">{renderInline(t)}</p>;
      })}
    </div>
  );
}

function SqlBlock({ sql }: { sql: string }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch { /* clipboard unavailable */ }
  };
  return (
    <div className="sql-block">
      <div className="sql-toolbar">
        <button className="btn ghost" onClick={() => setOpen((o) => !o)}>
          {open ? 'hide query' : 'show query'}
        </button>
        {open && (
          <button className="btn ghost" onClick={copy}>
            {copied ? 'copied ✓' : 'copy'}
          </button>
        )}
      </div>
      {open && <pre className="script sql-pre">{sql}</pre>}
    </div>
  );
}

export default function QueryChat() {
  const openDetail = useStore((s) => s.openDetail);
  const user = useStore((s) => s.user);
  const pendingQuestion = useStore((s) => s.pendingQuestion);
  const setPendingQuestion = useStore((s) => s.setPendingQuestion);
  const [q, setQ] = useState('');
  const [chat, setChat] = useState<ChatMsg[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [convs, setConvs] = useState<ConvMeta[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const listEndRef = useRef<HTMLDivElement>(null);

  const scroll = () => listEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });

  const refreshConvs = useCallback(() => {
    apiGet<ConvMeta[]>('/api/chat/conversations')
      .then(setConvs)
      .catch(() => {});
  }, []);

  useEffect(() => { refreshConvs(); }, [refreshConvs]);

  const append = (m: ChatMsg) => {
    setChat((c) => [...c, m]);
    setTimeout(scroll, 50);
  };

  const runAsk = useCallback(async (question: string, conversationId: string | null) => {
    append({ role: 'user', text: question, created_at: new Date().toISOString() });
    setBusy(true); setErr('');
    try {
      const reply = await apiPost<any>('/api/chat', { question, conversation_id: conversationId });
      setActiveId(reply.conversation_id);
      append({
        role: 'assistant',
        text: reply.answer,
        intent: reply.intent,
        tool: reply.tool,
        sql: reply.sql,
        cols: reply.columns || [],
        rows: reply.rows || [],
        references: reply.references || [],
        conversation_id: reply.conversation_id,
        created_at: new Date().toISOString(),
      });
      refreshConvs();
    } catch (e: any) {
      setErr(e.message);
      append({ role: 'assistant', text: `I hit an error answering that: ${e.message}`, created_at: new Date().toISOString() });
    } finally {
      setBusy(false);
    }
  }, [append, refreshConvs]);

  // Questions typed in the Command Center ask-bar land here as a new chat.
  useEffect(() => {
    if (!pendingQuestion) return;
    const question = pendingQuestion;
    setPendingQuestion(null);
    setQ('');
    runAsk(question, null);
  }, [pendingQuestion, setPendingQuestion, runAsk]);

  const ask = () => {
    const question = q.trim();
    if (!question || busy) return;
    setQ('');
    runAsk(question, activeId);
  };

  const newChat = () => {
    setChat([]);
    setActiveId(null);
    setErr('');
    setTimeout(scroll, 20);
  };

  const loadConv = async (id: string) => {
    if (id === activeId) return;
    setBusy(true); setErr('');
    try {
      const conv = await apiGet<{ conversation_id: string; title: string; messages: ChatMsg[] }>(`/api/chat/conversations/${id}`);
      setActiveId(id);
      setChat(conv.messages.map((m) => ({ ...m, text: m.text ?? m.content ?? '' })));
      setTimeout(scroll, 50);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const removeConv = async (id: string, e: MouseEvent) => {
    e.stopPropagation();
    try {
      await apiDelete(`/api/chat/conversations/${id}`);
      refreshConvs();
      if (activeId === id) newChat();
    } catch { /* ignore */ }
  };

  const fmtTime = (iso?: string) =>
    iso ? new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';

  const RefCard = ({ r, i }: { r: any; i: number }) => {
    const onClick = r.type === 'incident' && r.id ? () => { if (r.id) openDetail(r.id); } : undefined;
    return (
      <button key={i} className="mem-item" style={{ textAlign: 'left', cursor: onClick ? 'pointer' : 'default', width: '100%' }}
        onClick={onClick}>
        <b>{r.title}</b>
        <div className="muted" style={{ marginTop: 2 }}>{r.snippet}</div>
      </button>
    );
  };

  return (
    <div className="query-wrap">
      <aside className="query-side">
        <div className="panel query-new-panel">
          <button className="btn approve" style={{ width: '100%' }} onClick={newChat}>+ New conversation</button>
        </div>
        <div className="panel query-history">
          <div className="section-label" style={{ marginTop: 0 }}>History {user ? `· ${user.display_name}` : ''}</div>
          {convs.length === 0 && <div className="muted" style={{ fontSize: 11 }}>No conversations yet.</div>}
          <div className="query-list">
            {convs.map((c) => (
              <div key={c.conversation_id} className={'query-item' + (activeId === c.conversation_id ? ' active' : '')}
                onClick={() => loadConv(c.conversation_id)}>
                <div className="query-item-title">{c.title}</div>
                <div className="query-item-meta">
                  <span>{new Date(c.updated_at).toLocaleString()}</span>
                  <span>{c.message_count} msg</span>
                  <button className="query-item-del" title="Delete conversation" onClick={(e) => removeConv(c.conversation_id, e)}>✕</button>
                </div>
              </div>
            ))}
          </div>
        </div>
      </aside>
      <div className="panel query-chat">
        <div className="panel-title">Cockroach Query Agent - ask across incidents / memory / tickets / KB / metrics</div>
        <div className="muted" style={{ fontSize: 11, marginBottom: 8 }}>
          A natural-language SQL agent over the CockroachDB tables. Different from <b>Recall</b> on the Learning Dashboard, which
          retrieves the agent's own durable memory by similarity. Conversations are saved per user and listed on the left.
        </div>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <input className="inp" style={{ flex: 3 }} value={q} onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && ask()}
            placeholder="e.g. how many incidents are open by status? or: what did we learn for checkout-api?" />
          <button className="btn approve" disabled={busy} onClick={ask}>{busy ? 'querying…' : 'Ask'}</button>
        </div>
        {err && <div className="muted" style={{ color: 'var(--danger)', marginTop: 6 }}>{err}</div>}
        <div className="query-thread">
          {chat.length === 0 && <div className="muted" style={{ fontSize: 12 }}>Ask a question to start a conversation.</div>}
          {chat.map((m, i) => m.role === 'user' ? (
            <div key={i} className="msg-row user">
              <div className="msg-bubble">
                <RichText text={m.text} />
                <div className="msg-time">{fmtTime(m.created_at)}</div>
              </div>
            </div>
          ) : (
            <div key={i} className="msg-row assistant">
              <div className="msg-bubble">
                <RichText text={m.text} />
                {m.intent && (
                  <div className="muted" style={{ fontSize: 10, marginTop: 6 }}>
                    intent: <span className="inline-code">{m.intent}</span>
                    {m.tool && <> · tool: <span className="inline-code">{m.tool}</span></>}
                  </div>
                )}
                {m.references && m.references.length > 0 && (
                  <>
                    <div className="section-label" style={{ marginTop: 8 }}>References ({m.references.length})</div>
                    <div className="mem-list">
                      {m.references.map((r, j) => <RefCard key={j} r={r} i={j} />)}
                    </div>
                  </>
                )}
                {m.sql && <SqlBlock sql={m.sql} />}
                {m.rows && m.rows.length > 0 && m.cols && m.cols.length > 0 && (
                  <div className="tbl-wrap">
                    <table className="tbl" style={{ marginTop: 8 }}>
                      <thead><tr>{m.cols.map((c, j) => <th key={j}>{c}</th>)}</tr></thead>
                      <tbody>
                        {m.rows.slice(0, 10).map((r, j) => (
                          <tr key={j}>{r.map((v, k) => <td key={k}>{v}</td>)}</tr>
                        ))}
                      </tbody>
                    </table>
                    {m.rows.length > 10 && <div className="muted" style={{ fontSize: 10, marginTop: 4 }}>showing 10 of {m.rows.length} rows</div>}
                  </div>
                )}
                <div className="msg-time">{fmtTime(m.created_at)}</div>
              </div>
            </div>
          ))}
          {busy && (
            <div className="msg-row assistant">
              <div className="msg-bubble"><span className="muted">thinking…</span></div>
            </div>
          )}
          <div ref={listEndRef} />
        </div>
      </div>
    </div>
  );
}
