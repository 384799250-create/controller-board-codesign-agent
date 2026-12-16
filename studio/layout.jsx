import { useState, useRef, useEffect } from 'react';
import { api } from './request.jsx';
import { arrange } from './graph.mjs';

export function useLayout(snap, mode, graph, feedback, flow, original) {
  const revision = snap.state.revision,
    locked = revision !== snap.current_revision;
  const source = snap.layouts[mode];
  const [layout, setLayout] = useState(
    () =>
      source.layout || {
        positions: arrange(graph.nodes, graph.edges),
        notes: [],
        groups: [],
        links: [],
        viewport: null,
      },
  );
  const ref = useRef(layout),
    past = useRef([]),
    future = useRef([]),
    drag = useRef(null);
  const [status, setStatus] = useState(
    locked ? '历史 · 只读' : source.layout ? '布局已保存' : '本地工程',
  );
  const job = useRef({ serial: source.serial }).current;
  async function flush() {
    clearTimeout(job.timer);
    while (job.active) await job.active;
    if (!job.pending || locked) return;
    const value = job.pending;
    job.active = api('/api/layout', { revision, mode, serial: job.serial, layout: value })
      .then((res) => {
        job.serial = res.serial;
        if (job.pending === value) {
          job.pending = null;
          setStatus('布局已保存');
        }
        source.layout = value;
        source.serial = res.serial;
      })
      .catch((err) => {
        setStatus('保存失败');
        feedback(err.message);
        throw err;
      })
      .finally(() => {
        job.active = null;
      });
    await job.active;
    if (job.pending) await flush();
  }
  useEffect(() => {
    function leave(e) {
      if (job.pending) {
        e.preventDefault();
        e.returnValue = true;
      }
    }
    window.addEventListener('beforeunload', leave);
    return () => {
      window.removeEventListener('beforeunload', leave);
      clearTimeout(job.timer);
    };
  }, []);
  function update(value, commit = true) {
    ref.current = value;
    setLayout(value);
    if (!commit || locked) return;
    if (value.viewport === null) value = { ...value, viewport: original.current || flow.getViewport() };
    job.pending = value;
    setStatus('保存中');
    clearTimeout(job.timer);
    job.timer = setTimeout(() => flush().catch(() => {}), 280);
  }
  function remember(previous) {
    past.current = [...past.current.slice(-39), previous];
    future.current = [];
  }
  function edit(patch) {
    if (locked) {
      update({ ...ref.current, ...patch }, false);
      return;
    }
    remember(ref.current);
    update({ ...ref.current, ...patch });
  }
  function undo(redo = false) {
    const from = redo ? future : past,
      to = redo ? past : future;
    if (!from.current.length || locked) return;
    to.current.push(ref.current);
    update({ ...from.current.pop(), viewport: ref.current.viewport });
  }
  function move(changes, items) {
    if (locked) return;
    if (!drag.current) drag.current = { before: ref.current, items };
    const { before, items: initial } = drag.current;
    const pos = { ...ref.current.positions };
    const moved = new Set();
    for (const c of changes) {
      if (!c.position) continue;
      const group = initial.find((n) => n.group && n.id === c.id);
      if (!group) continue;
      for (const id of group.members) {
        const p = before.positions[id];
        pos[id] = { x: p.x + c.position.x - group.x, y: p.y + c.position.y - group.y };
        moved.add(id);
      }
    }
    for (const c of changes)
      if (c.position && !moved.has(c.id) && Object.hasOwn(pos, c.id)) {
        const n = initial.find((n) => n.id === c.id);
        pos[c.id] = {
          x: before.positions[c.id].x + c.position.x - n.x,
          y: before.positions[c.id].y + c.position.y - n.y,
        };
      }
    const done = !changes.some((c) => c.dragging === true);
    if (done) {
      remember(before);
      drag.current = null;
    }
    update({ ...ref.current, positions: pos }, done);
  }
  function viewport(v) {
    const p = ref.current.viewport;
    if (!locked && (!p || v.x !== p.x || v.y !== p.y || v.zoom !== p.zoom))
      update({ ...ref.current, viewport: v });
  }
  return {
    layout,
    edit,
    move,
    undo,
    viewport,
    flush,
    locked,
    status,
    canUndo: !!past.current.length,
    canRedo: !!future.current.length,
  };
}
