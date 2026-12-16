import React, { useState } from 'react';
import { ArrowUp, ArrowLeft, Sparkle, X } from '@phosphor-icons/react';
export async function api(url, body) {
  const res = await fetch(
    url,
    body
      ? {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Workflow-Token': document.querySelector('[name=workflow-token]').content,
          },
          body: JSON.stringify(body),
        }
      : {},
  );
  const result = await res.json();
  if (!res.ok)
    throw Error(
      res.status === 409 ? '版本冲突，其他窗口已更新。请先重新加载。' : result.error || '读取失败',
    );
  return result;
}
export function Proposal({ snap, items, flush, feedback, locked, text, setText }) {
  const [edit, setEdit] = useState(null),
    [busy, setBusy] = useState(false);
  const title = (id) => snap.stages.find((s) => s.id === id)?.title || id;
  function compose(e) {
    e.preventDefault();
    if (!text.trim()) return;
    const stage = items.find((n) => n.stage)?.stage || 'requirements';
    const suggestion = {
      pcb: 'mechanical',
      electrical: 'electrical',
      bench: 'bench',
      assembly: 'assembly',
      firmware: 'firmware',
      agent_test: 'models',
      user_test: 'models',
      circuit: 'pins',
      manufacturing: 'assembly',
    }[stage];
    const area = items.some((n) => n.ref)
      ? 'pins'
      : snap.areas[suggestion]
        ? suggestion
        : 'requirements';
    const context = items.map((n) => (n.ref ? n.ref + ' ' : '') + n.title).join('、');
    setEdit({
      request: {
        base_revision: snap.state.revision,
        stage,
        note: (context ? '关联：' + context + '\n' : '') + text.trim(),
        areas: [area],
        configuration: null,
      },
    });
  }
  async function send(save) {
    setBusy(true);
    try {
      if (save) await flush();
      const result = await api(save ? '/api/change' : '/api/preview', edit.request);
      if (save) {
        location.assign('/?revision=' + result.revision + '&stage=' + edit.request.stage + '&saved=1');
        return;
      }
      setEdit({ ...edit, impact: result.affected });
    } catch (err) {
      feedback(err.message);
    } finally {
      setBusy(false);
    }
  }
  if (locked)
    return (
      <div className="composer glass">
        历史版本 · 只读　<a href="/">返回当前版本</a>
      </div>
    );
  return (
    <form className="composer glass" onSubmit={compose}>
      {edit ? (
        <>
          <header>
            <button title="返回编辑" type="button" onClick={() => setEdit(null)}>
              <ArrowLeft />
            </button>
            <b>提交给宿主 Agent · {title(edit.request.stage)}</b>
            <button type="button" title="取消预览" onClick={() => setEdit(null)}>
              <X />
            </button>
          </header>
          <p>{edit.request.note}</p>
          <fieldset disabled={busy}>
            <legend>选择实际影响范围</legend>
            {Object.entries(snap.areas).map(([k, v]) => (
              <label key={k}>
                <input
                  type="checkbox"
                  checked={edit.request.areas.includes(k)}
                  onChange={(e) => {
                    const areas = e.target.checked
                      ? [...edit.request.areas, k]
                      : edit.request.areas.filter((x) => x !== k);
                    setEdit({ request: { ...edit.request, areas } });
                  }}
                />
                {v}
              </label>
            ))}
          </fieldset>
          {edit.impact && (
            <p className="warn">
              {edit.impact.length ? '需复验：' + edit.impact.map(title).join('、') : '仅更新说明'}
              。保存会新建工程版本，等待宿主执行。
            </p>
          )}
          <button
            className="primary"
            type="button"
            disabled={busy || !edit.request.areas.length}
            onClick={() => send(!!edit.impact)}
          >
            {busy ? '正在核对…' : edit.impact ? '确认保存修改请求' : '预览影响'}
          </button>
        </>
      ) : (
        <>
          <Sparkle weight="fill" size={22} />
          <input
            aria-label="设计修改要求"
            placeholder={
              items.length
                ? '针对所选 ' + items.length + ' 项提出修改…'
                : '告诉 Agent 你的设计要求，先预览影响…'
            }
            maxLength={5000}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button type="submit" className="primary" disabled={!text.trim()} title="准备修改请求">
            <ArrowUp weight="bold" />
          </button>
        </>
      )}
    </form>
  );
}
