import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiGet, apiPost } from '../api';

interface KBEntry {
  kb_id: string;
  category: string;
  title: string;
  content: string;
  service_id: string | null;
  tags: string[];
  source: string;
  script?: string | null;
  distance?: number;
  created_at?: string;
}

interface KBList {
  items: KBEntry[];
  total: number;
  offset: number;
  limit: number;
}

const PAGE_SIZE = 12;

export default function KnowledgeBase() {
  const [entries, setEntries] = useState<KBEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState('');
  const [category, setCategory] = useState('');
  const [service, setService] = useState('');
  const [services, setServices] = useState<string[]>([]);
  const [page, setPage] = useState(0);
  const [searching, setSearching] = useState(false);
  const [msg, setMsg] = useState('');
  const [detail, setDetail] = useState<KBEntry | null>(null);
  const [form, setForm] = useState({
    category: 'sop',
    title: '',
    content: '',
    script: '',
    service_id: 'checkout-api',
    tags: '',
  });

  const load = useCallback(async (search: string, cat: string, svc: string, off: number) => {
    try {
      const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(off) });
      if (cat) params.set('category', cat);
      if (svc) params.set('service_id', svc);
      if (search.trim()) params.set('q', search.trim());
      const path = search.trim() ? '/api/knowledge/search' : '/api/knowledge';
      const res = await apiGet<KBList>(`${path}?${params}`);
      setEntries(res.items);
      setTotal(res.total);
      setPage(off);
    } catch {
      setEntries([]);
      setTotal(0);
    }
  }, []);

  useEffect(() => {
    load(q, category, service, 0);
  }, [load, q, category, service]);

  useEffect(() => {
    apiGet<any[]>('/api/cmdb')
      .then((r) => setServices((r || []).map((c) => c.service_id).sort()))
      .catch(() => setServices(['checkout-api', 'checkout-db', 'inventory-api', 'storefront-api']));
  }, []);

  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const runSearch = () => { setSearching(q.trim().length > 0); load(q, category, service, 0); };

  const add = async () => {
    if (!form.title.trim() || !form.content.trim()) { setMsg('Title and content are required.'); return; }
    try {
      await apiPost('/api/knowledge', {
        ...form,
        tags: form.tags.split(',').map((t) => t.trim()).filter(Boolean),
      });
      setMsg(`Added "${form.title}" - embedded & vectorized in CockroachDB.`);
      setForm({ ...form, title: '', content: '', script: '', tags: '' });
      runSearch();
    } catch (e: any) {
      setMsg(`Failed: ${e.message}`);
    }
  };

  const resultCounts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const e of entries) c[e.category] = (c[e.category] || 0) + 1;
    return c;
  }, [entries]);

  return (
    <div className="dash">
      <div className="panel">
        <div className="panel-title">Knowledge Base - Runbooks / SOPs / KB Articles</div>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <input className="inp" style={{ flex: 3 }} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && runSearch()} placeholder="Semantic search (vector_l2_ops) - e.g. 'checkout latency spike'" />
          <select className="inp" value={category} onChange={(e) => { setCategory(e.target.value); }}>
            <option value="">all categories</option>
            <option value="runbook">runbook</option>
            <option value="sop">sop</option>
            <option value="kb">kb</option>
          </select>
          <select className="inp" value={service} onChange={(e) => setService(e.target.value)}>
            <option value="">all services</option>
            {services.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <button className="btn approve" style={{ flex: '0 0 auto' }} onClick={runSearch}>Search</button>
        </div>
        <div className="muted" style={{ fontSize: 11, marginTop: 8 }}>
          {total} artifact(s)
          {searching && q.trim() ? ` matched "${q.trim()}"` : ' in the store'}
          {Object.entries(resultCounts).map(([c, n]) => (
            <span key={c} style={{ marginLeft: 10 }}>{c}: {n}</span>
          ))}
        </div>
      </div>

      <div className="panel">
        <div className="panel-title">Add Runbook / SOP / KB (auto-embedded on insert)</div>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <select className="inp" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option value="sop">sop</option>
            <option value="runbook">runbook</option>
            <option value="kb">kb</option>
          </select>
          <input className="inp" style={{ flex: 2 }} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Title, e.g. SOP-007: Restart Checkout Pods" />
          <input className="inp" value={form.service_id} onChange={(e) => setForm({ ...form, service_id: e.target.value })} placeholder="service_id" />
          <input className="inp" style={{ flex: 2 }} value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} placeholder="tags, comma separated" />
        </div>
        <textarea className="inp" rows={3} value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} placeholder="Procedure / content (what the agent will read)" />
        <textarea className="inp" rows={2} value={form.script} onChange={(e) => setForm({ ...form, script: e.target.value })} placeholder="Optional executable script (shown to the human at the approval gate)" />
        <div className="btn-row" style={{ marginTop: 8 }}>
          <button className="btn approve" style={{ flex: '0 0 auto', padding: '7px 18px' }} onClick={add}>Store + Vectorize</button>
          <span className="muted" style={{ alignSelf: 'center' }}>{msg}</span>
        </div>
      </div>

      {entries.length === 0 ? (
        <div className="panel muted" style={{ textAlign: 'center', padding: 24 }}>
          No knowledge artifacts found. Adjust filters or add a runbook above.
        </div>
      ) : (
        <div className="cards" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))' }}>
          {entries.map((e) => (
            <div key={e.kb_id} className="card" style={{ display: 'flex', flexDirection: 'column', cursor: 'pointer' }} onClick={() => setDetail(e)}>
              <div className="feed-item-head">
                <span className={`mem-oc ${e.category === 'sop' ? 'success' : e.category === 'runbook' ? 'waiting' : 'success'}`}>{e.category}</span>
                <span className="feed-item-svc" style={{ overflowWrap: 'anywhere' }}>{e.title}</span>
                {e.distance != null && <span className="muted">sim {e.distance.toFixed(3)}</span>}
              </div>
              <div className="muted" style={{ fontSize: 11, marginBottom: 6 }}>
                {e.service_id || 'global'} · tags: {(e.tags || []).join(', ') || '—'} · src: {e.source}
              </div>
              <div className="sym" style={{ fontSize: 12, lineHeight: 1.45, flex: 1 }}>{e.content}</div>
              <div className="btn ghost" style={{ marginTop: 10, flex: '0 0 auto', padding: '6px', textAlign: 'center', fontSize: 11 }} onClick={(ev) => { ev.stopPropagation(); setDetail(e); }}>
                View details
              </div>
            </div>
          ))}
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="pager">
          <button className="btn ghost" style={{ flex: '0 0 auto', padding: '5px 12px' }} disabled={page === 0} onClick={() => load(q, category, service, page - PAGE_SIZE)}>Prev</button>
          <span className="muted">page {page / PAGE_SIZE + 1} of {pages} · {total} total</span>
          <button className="btn ghost" style={{ flex: '0 0 auto', padding: '5px 12px' }} disabled={page + PAGE_SIZE >= total} onClick={() => load(q, category, service, page + PAGE_SIZE)}>Next</button>
        </div>
      )}

      {detail && (
        <div className="drawer-backdrop" onClick={() => setDetail(null)}>
          <div className="drawer" onClick={(e) => e.stopPropagation()}>
            <div className="drawer-head">
              <span className="drawer-num">{detail.title}</span>
              <button className="drawer-close" onClick={() => setDetail(null)}>Close</button>
            </div>
            <dl className="kv">
              <dt>Category</dt><dd><span className={`mem-oc ${detail.category === 'sop' ? 'success' : detail.category === 'runbook' ? 'waiting' : 'success'}`}>{detail.category}</span></dd>
              <dt>Service</dt><dd>{detail.service_id || 'global'}</dd>
              <dt>Source</dt><dd>{detail.source}</dd>
              <dt>Tags</dt><dd>{(detail.tags || []).join(', ') || '—'}</dd>
              {detail.distance != null && <><dt>Similarity</dt><dd>{(detail.distance * 1).toFixed(4)}</dd></>}
              <dt>Added</dt><dd>{detail.created_at ? new Date(detail.created_at).toLocaleString() : '—'}</dd>
            </dl>
            <div>
              <div className="section-label">Content</div>
              <div style={{ fontSize: 13, lineHeight: 1.5, overflowWrap: 'anywhere' }}>{detail.content}</div>
            </div>
            {detail.script && (
              <div>
                <div className="section-label">Script</div>
                <pre className="script">{detail.script}</pre>
              </div>
            )}
            {detail.content && detail.content.length > 400 && (
              <div className="section-label" style={{ marginTop: 'auto', color: 'var(--text-faint)' }}>
                {detail.content.length.toLocaleString()} characters
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
