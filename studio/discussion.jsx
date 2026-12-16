import React, { useEffect, useState, useRef } from 'react';
import { ArrowUp, ChatsCircle, CaretDown, NotePencil } from '@phosphor-icons/react';
import { Proposal, api } from './request.jsx';

export function useDiscussion(snap, feedback) {
  const [rows, setRows] = useState([]);
  const revision = snap.state.revision;
  function accept(next) {
    setRows((old) => (next.length >= old.length ? next : old));
  }
  useEffect(() => {
    let active = true;
    async function read() {
      try {
        const result = await api('/api/discussion?revision=' + revision);
        if (active) accept(result);
      } catch (e) {
        if (active) feedback('讨论记录读取失败：' + e.message);
      }
    }
    read();
    const timer = setInterval(() => {
      if (!document.hidden) read();
    }, 4500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [revision]);
  return { rows, accept };
}

export function Discussion({ ctx, item, selected = [] }) {
  const { snap, locked, flush, feedback, rows, accept, mode } = ctx;
  const topic = item ? mode + ':' + item.id : 'global';
  const title = item ? item.ref || item.title : '全局';
  const thread = rows.filter((m) => m.topic === topic);
  const revision = snap.state.revision;
  const key = ['studio', snap.draft_key, revision, topic].join('/');
  const [text, write] = useState(() => {
    try {
      return localStorage.getItem(key) || '';
    } catch {
      return '';
    }
  });
  const [busy, sending] = useState(false),
    [editing, edit] = useState(null),
    [show, open] = useState(false);
  const history = useRef(null);
  const last = thread.at(-1);
  useEffect(() => {
    if (history.current) history.current.scrollTop = history.current.scrollHeight;
  }, [last?.id, show, editing]);
  function setText(value) {
    write(value);
    try {
      if (value) localStorage.setItem(key, value);
      else localStorage.removeItem(key);
    } catch {
      feedback('当前浏览器无法保存草稿，离开前请复制文字。');
    }
  }
  async function send() {
    if (!text.trim() || busy || locked) return;
    sending(true);
    try {
      const result = await api('/api/discussion', {
        revision,
        topic,
        after: last?.id || 0,
        text,
        reply_to: null,
      });
      accept(result);
      setText('');
      open(true);
    } catch (e) {
      feedback(e.message);
    } finally {
      sending(false);
    }
  }
  const answers = new Set(thread.map((m) => m.reply_to));
  const pending = thread.filter((m) => m.role === 'user' && !answers.has(m.id)).length;
  const expanded = show || editing;
  return (
    <div className={item ? 'talk' : 'talk global glass' + (expanded ? ' opened' : '')}>
      {editing ? (
        <Proposal
          snap={snap}
          locked={locked}
          text={text}
          setText={setText}
          items={editing}
          flush={flush}
          feedback={feedback}
          cancel={() => edit(null)}
        />
      ) : (
        <>
          <div className="threadbar">
            <button className="threadlabel" aria-expanded={show} onClick={() => open(!show)}>
              <ChatsCircle size={19} weight="duotone" />
              {item ? '节点讨论' : '全局讨论'}
              {thread.length ? ' · ' + thread.length : ''}
              <CaretDown className={show ? 'up' : ''} />
            </button>
            {!item && !show ? null : (
              <small>{locked ? '历史只读' : pending ? pending + ' 条待宿主回复' : '本地异步讨论'}</small>
            )}
            {!item && locked && <a href="/">返回当前版本</a>}
          </div>
          {show && (
            <div className="messages" ref={history}>
              {!thread.length && (
                <p>发送后保存在本版工程。宿主读取并回复后，消息会显示在这里。讨论不会修改工程。</p>
              )}
              {thread.map((m) => (
                <article key={m.id} className={m.role}>
                  <small>
                    {m.role === 'host' ? '宿主 · 回复 #' + m.reply_to : '我 · #' + m.id}
                    {' · '}
                    {new Date(m.time).toLocaleTimeString('zh-CN')}
                  </small>
                  <p>{m.text}</p>
                  {!locked && (
                    <button disabled={busy} onClick={() => setText(m.text)} title="带入输入框">
                      引用
                    </button>
                  )}
                </article>
              ))}
            </div>
          )}
          {!locked && (
            <div className="entry">
              <textarea
                rows={1}
                aria-label={title + '讨论或修改要求'}
                placeholder={item ? '讨论或提出修改…' : '讨论整个项目…'}
                value={text}
                maxLength={5000}
                disabled={busy}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    send();
                  }
                }}
              />
              <button
                title="预览修改请求"
                disabled={busy || !text.trim()}
                onClick={() => edit(item ? [item] : selected.length > 1 ? selected : [])}
              >
                <NotePencil size={17} />
                {selected.length > 1 ? `联合修改 (${selected.length})` : '修改'}
              </button>
              <button
                className="primary"
                aria-label="发送讨论"
                title="发送讨论，等待宿主回复"
                disabled={busy || !text.trim()}
                onClick={send}
              >
                <ArrowUp size={18} weight="bold" />
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
