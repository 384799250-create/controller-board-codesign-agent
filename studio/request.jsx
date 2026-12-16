import React, { useState } from 'react';
import { ArrowLeft, X } from '@phosphor-icons/react';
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
const permission = {
  allowed: '允许修改',
  forbidden: '只读',
  unspecified: '未约定（只读）',
  not_applicable: '不适用',
};
function summary(f) {
  return [
    f.generate ? '生成固件' : '不生成固件',
    f.reference ? '参考源码' : '不参考源码',
    '修改权限：' + permission[f.modification],
    f.runnable ? '有可运行固件' : '无可运行固件',
  ].join(' · ');
}
export function FirmwareOptions({ ctx, item }) {
  const { snap, locked } = ctx;
  const previous = snap.state.firmware;
  const [current, update] = useState(previous),
    [confirm, review] = useState(false);
  const changed = summary(previous) !== summary(current);
  if (confirm)
    return (
      <Proposal
        {...ctx}
        items={[item]}
        configuration={{ delivery: snap.state.delivery, firmware: current }}
        text={'调整固件约定：' + summary(previous) + ' → ' + summary(current)}
        cancel={() => review(false)}
      />
    );
  return (
    <fieldset className="settings" disabled={locked}>
      <legend>固件约定</legend>
      {Object.entries({ generate: '生成固件', reference: '参考源码', runnable: '有可运行固件' }).map(
        ([key, title]) => (
          <label key={key}>
            <input
              type="checkbox"
              checked={current[key]}
              onChange={(e) => {
                const checked = e.target.checked;
                update({
                  ...current,
                  [key]: checked,
                  ...(key === 'reference'
                    ? { modification: checked ? 'unspecified' : 'not_applicable' }
                    : {}),
                });
              }}
            />
            {title}
          </label>
        ),
      )}
      <label>
        允许修改参考源码
        <select
          value={current.modification}
          disabled={!current.reference}
          onChange={(e) => update({ ...current, modification: e.target.value })}
        >
          {Object.entries(permission)
            .filter(([id]) => (current.reference ? id !== 'not_applicable' : id === 'not_applicable'))
            .map(([id, t]) => (
              <option key={id} value={id}>
                {t}
              </option>
            ))}
        </select>
      </label>
      {changed && (
        <button className="primary" onClick={() => review(true)}>
          核对固件变更
        </button>
      )}
    </fieldset>
  );
}
export function Proposal({ snap, items, flush, feedback, text, setText, cancel, configuration = null }) {
  const [edit, setEdit] = useState(compose),
    [busy, setBusy] = useState(false);
  const title = (id) => snap.stages.find((s) => s.id === id)?.title || id;
  const confirmButton = React.useRef(null);
  React.useLayoutEffect(() => {
    if (edit.impact) confirmButton.current?.scrollIntoView({ block: 'nearest' });
  }, [edit.impact]);
  function compose() {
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
    return {
      request: {
        base_revision: snap.state.revision,
        stage,
        note: (context ? '关联：' + context + '\n' : '') + text.trim(),
        areas: [configuration ? 'firmware' : area],
        configuration,
      },
    };
  }
  async function send(save) {
    setBusy(true);
    try {
      if (save) await flush();
      const result = await api(save ? '/api/change' : '/api/preview', edit.request);
      if (save) {
        setText?.('');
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
  return (
    <div className="proposal">
      <header>
        <button title="返回编辑" type="button" disabled={busy} onClick={cancel}>
          <ArrowLeft />
        </button>
        <b>
          修改 ·{' '}
          {items.length > 1
            ? `所选 ${items.length} 项`
            : items[0]?.ref || (items.length ? title(edit.request.stage) : '全局需求')}
        </b>
        <button type="button" title="取消预览" disabled={busy} onClick={cancel}>
          <X />
        </button>
      </header>
      <p>{edit.request.note}</p>
      {!configuration && (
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
      )}
      {edit.impact && (
        <p className="warn">
          {edit.impact.length ? '需复验：' + edit.impact.map(title).join('、') : '仅更新说明'}
          。保存会新建工程版本，等待宿主执行。
        </p>
      )}
      <button
        className="primary"
        type="button"
        ref={confirmButton}
        disabled={busy || !edit.request.areas.length}
        onClick={() => send(!!edit.impact)}
      >
        {busy ? '正在核对…' : edit.impact ? '确认保存修改请求' : '预览影响'}
      </button>
    </div>
  );
}
