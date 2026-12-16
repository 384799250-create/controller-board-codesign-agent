import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  MiniMap,
  SelectionMode,
  MarkerType,
  useReactFlow,
  useViewport,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import './studio.css';
import {
  Cursor,
  Hand,
  NotePencil,
  SelectionAll,
  TreeStructure,
  ArrowsOut,
  Plus,
  Minus,
  Cpu,
  ArrowCounterClockwise,
  ArrowClockwise,
  ClockCounterClockwise,
  FlowArrow,
  Circuitry,
  X,
  MagnifyingGlass,
  ListBullets,
  Stack,
  Question,
  ArrowRight,
  FloppyDisk,
  SpinnerGap,
} from '@phosphor-icons/react';
import { project, visible, arrange, expandView } from './graph.mjs';
import { Card, Details } from './cards.jsx';
import { api } from './request.jsx';
import { Discussion, useDiscussion } from './discussion.jsx';
import { useLayout } from './layout.jsx';
const types = { card: Card };
const route = new URLSearchParams(location.search);
const uid = (prefix) => prefix + '-' + crypto.randomUUID();
function Tool({ icon: Icon, name, onClick, active = false, disabled = false }) {
  return (
    <button
      aria-label={name}
      title={name}
      onClick={onClick}
      disabled={disabled}
      className={active ? 'active' : ''}
    >
      <Icon weight={active ? 'fill' : 'regular'} size={20} />
    </button>
  );
}
function Zoom() {
  const { zoom } = useViewport();
  return <output>{Math.round(zoom * 100)}%</output>;
}
function Canvas({ snap, mode, switchMode }) {
  const rev = snap.state.revision,
    hw = mode === 'hardware';
  const graph = useMemo(() => project(snap, mode), [snap, mode]);
  const flow = useReactFlow();
  const [tool, setTool] = useState(innerWidth < 680 ? 'pan' : 'pointer');
  const [selection, select] = useState([]);
  const [side, open] = useState(null);
  const [modal, ask] = useState(null);
  const [filter, setFilter] = useState('');
  const [search, query] = useState('');
  const [message, notify] = useState(route.has('saved') ? '修改请求已保存，等待宿主执行。' : '');
  useEffect(() => {
    if (!message.startsWith('修改请求已保存')) return;
    const url = new URL(location.href);
    url.searchParams.delete('saved');
    history.replaceState(null, '', url);
    const timer = setTimeout(() => notify(''), 3800);
    return () => clearTimeout(timer);
  }, [message]);
  const original = React.useRef(null),
    reveal = React.useRef(null);
  const { layout, edit, move, undo, viewport, flush, locked, status, canUndo, canRedo } = useLayout(
    snap,
    mode,
    graph,
    notify,
    flow,
    original,
  );
  const [opened, expand] = useState([]),
    [pinned, pin] = useState([]),
    [solo, zoomInto] = useState(null);
  const [size, resize] = useState({ width: innerWidth, height: innerHeight });
  const discussion = useDiscussion(snap, notify);
  const base = useMemo(() => visible(graph, layout, filter), [graph, layout, filter]);
  const shown = useMemo(() => expandView(base, opened, size), [base, opened, size]);
  useEffect(() => {
    const update = () => {
      reveal.current = solo || opened.at(-1);
      resize({ width: innerWidth, height: innerHeight });
    };
    window.addEventListener('resize', update);
    return () => window.removeEventListener('resize', update);
  }, [opened, solo]);
  function inspect(id) {
    if (!base.nodes.find((n) => n.id === id)?.stage) {
      open(id);
      return;
    }
    open(null);
    select([id]);
    if (solo && solo !== id) zoomInto(null);
    if (opened.includes(id)) return;
    if (!opened.length) original.current = flow.getViewport();
    reveal.current = id;
    expand((old) => [...old, id]);
  }
  function closeCards(ids) {
    const keep = opened.filter((id) => !ids.includes(id));
    expand(keep);
    pin(pinned.filter((id) => keep.includes(id)));
    if (ids.includes(solo)) zoomInto(null);
    if (keep.length && keep.length !== opened.length) reveal.current = keep.at(-1);
    if (!keep.length && original.current) {
      flow.setViewport(original.current);
      original.current = null;
    }
  }
  function spotlight(id) {
    zoomInto(solo === id ? null : id);
    reveal.current = id;
  }
  useEffect(() => {
    const id = reveal.current;
    const node = shown.nodes.find((n) => n.id === id);
    if (!node) return;
    reveal.current = null;
    const mobile = size.width <= 800;
    const room = size.height - (mobile ? 284 : 228);
    // Keep nearby open cards together when the text can stay readable.
    const cards = shown.nodes.filter((n) => n.expanded);
    if (!mobile && !solo && cards.length > 1) {
      const left = Math.min(...cards.map((n) => n.x));
      const top = Math.min(...cards.map((n) => n.y));
      const width = Math.max(...cards.map((n) => n.x + n.width)) - left;
      const height = Math.max(...cards.map((n) => n.y + n.height)) - top;
      const zoom = Math.min(1, (size.width - 144) / width, room / height);
      if (zoom >= 0.85) {
        flow.setViewport({
          x: size.width / 2 + 32 - (left + width / 2) * zoom,
          y: size.height / 2 + 8 - (top + height / 2) * zoom,
          zoom,
        });
        return;
      }
    }
    const zoom = Math.max(
      0.35,
      Math.min(solo ? 1.38 : 1, (size.width - (mobile ? 82 : 196)) / node.width, room / node.height),
    );
    flow.setViewport({
      x: size.width / 2 + (mobile ? 18 : 0) - (node.x + node.width / 2) * zoom,
      y: size.height / 2 + (mobile ? 18 : 8) - (node.y + node.height / 2) * zoom,
      zoom,
    });
  }, [opened, solo, shown, size]);
  const context = { ...discussion, mode, snap, locked, flush, feedback: notify };
  const chosen = shown.nodes.filter((n) => selection.includes(n.id));
  const inspected = shown.nodes.find((n) => n.id === side);
  const grouping = chosen.filter(
    (n) => !n.group && !layout.groups.some((g) => g.members.includes(n.id)),
  );
  const target = (id) => shown.nodes.find((n) => n.id === id);
  const fit = (ids = [], all = false, save = true) => {
    const subset = shown.nodes.filter((n) => !ids.length || ids.includes(n.id));
    if (!subset.length) return;
    const left = Math.min(...subset.map((n) => n.x)),
      right = Math.max(...subset.map((n) => n.x + n.width));
    const top = Math.min(...subset.map((n) => n.y)),
      bottom = Math.max(...subset.map((n) => n.y + n.height));
    const mobile = innerWidth < 700;
    const zoom = Math.max(
      all ? 0.08 : mobile ? 0.75 : hw ? 0.69 : 0.79,
      Math.min(
        mobile ? 1 : ids.length === 1 ? 1.14 : 1,
        (innerWidth - (mobile ? 85 : 188)) / (right - left),
        (innerHeight - 224) / (bottom - top),
      ),
    );
    const v = {
      x: innerWidth / 2 + (mobile ? 18 : 0) - ((left + right) / 2) * zoom,
      y: innerHeight / 2 + (mobile ? 48 : 0) - ((top + bottom) / 2) * zoom,
      zoom,
    };
    flow.setViewport(v);
    if (save && !opened.length) viewport(v);
  };
  function initial() {
    const selected = route.get('stage');
    if (selected && target(selected)) {
      if (layout.viewport) flow.setViewport(layout.viewport);
      else fit([], false, false);
      inspect(selected);
      route.delete('stage');
      return;
    }
    if (
      layout.viewport &&
      shown.nodes.some((n) => {
        const { x, y, zoom } = layout.viewport;
        return (
          n.x * zoom + x < innerWidth - 32 &&
          (n.x + n.width) * zoom + x > 50 &&
          n.y * zoom + y < innerHeight - 75 &&
          (n.y + n.height) * zoom + y > 100
        );
      })
    ) {
      flow.setViewport(layout.viewport);
      return;
    }
    if (innerWidth < 700) {
      fit(
        [hw ? (target('U1') ? 'U1' : graph.nodes[0]?.id) : target('pcb') ? 'pcb' : 'solution'],
        false,
        false,
      );
      return;
    }
    const ids = hw
      ? graph.nodes.length > 8
        ? ['J1', 'J2', 'U1', 'C2']
        : []
      : ['circuit', 'firmware', 'pcb', 'electrical', 'user_test', 'assembly', 'agent_test'];
    fit(ids.some(target) ? ids : [], false, false);
  }
  function focus(net) {
    const next = filter === net ? '' : net;
    setFilter(next);
    if (next) {
      const ids = graph.nodes.filter((n) => n.ports?.some((p) => p.net === next)).map((n) => n.id);
      const matches = shown.nodes.filter(
        (n) => ids.includes(n.id) || n.members?.some((id) => ids.includes(id)),
      );
      if (matches.length)
        fit(
          matches.map((n) => n.id),
          true,
        );
    }
  }
  function toggle(id) {
    closeCards(layout.groups.find((g) => g.id === id).members);
    edit({ groups: layout.groups.map((g) => (g.id === id ? { ...g, collapsed: !g.collapsed } : g)) });
    select([id]);
    open(null);
  }
  function remove(n) {
    if (n.group) edit({ groups: layout.groups.filter((g) => g.id !== n.id) });
    else {
      const positions = { ...layout.positions };
      delete positions[n.id];
      edit({
        positions,
        notes: layout.notes.filter((x) => x.id !== n.id),
        links: layout.links.filter((l) => ![l.source, l.target].includes(n.id)),
        groups: layout.groups
          .map((g) => ({ ...g, members: g.members.filter((x) => x !== n.id) }))
          .filter((g) => g.members.length > 1),
      });
    }
    select([]);
    open(null);
  }
  function saveItem(e) {
    e.preventDefault();
    const title = new FormData(e.target).get('title').trim();
    if (!title) return;
    const id = modal.id;
    if (id) {
      const key = modal.group ? 'groups' : 'notes';
      edit({ [key]: layout[key].map((n) => (n.id === id ? { ...n, title } : n)) });
    } else if (modal.group) {
      const id = uid('g');
      edit({
        groups: [...layout.groups, { id, title, members: grouping.map((n) => n.id), collapsed: false }],
      });
      select([]);
    } else {
      const id = uid('n'),
        p = flow.screenToFlowPosition({ x: innerWidth / 2, y: innerHeight / 2 });
      edit({
        notes: [...layout.notes, { id, title }],
        positions: { ...layout.positions, [id]: { x: p.x - 110, y: p.y - 68 } },
      });
      select([id]);
    }
    ask(null);
    open(null);
  }
  function connect({ source, target: to }) {
    if (
      locked ||
      source === to ||
      !target(source) ||
      !target(to) ||
      target(source).group ||
      target(to).group
    )
      return;
    if (layout.links.some((l) => l.source === source && l.target === to)) return;
    edit({ links: [...layout.links, { id: uid('l'), source, target: to, draft: true }] });
    notify('已添加虚线提议。点击虚线可删除；不会改变真实连线或执行顺序。');
  }
  function tidy() {
    closeCards(opened);
    const all = [...graph.nodes, ...layout.notes.map((n) => ({ ...n, width: 220, height: 136 }))];
    const positions = arrange(all, [...graph.edges, ...layout.links], layout.groups);
    edit({ positions, groups: layout.groups.map((g) => ({ ...g, collapsed: false })), viewport: null });
    open(null);
    select([]);
    setFilter('');
    requestAnimationFrame(() =>
      flow
        .fitView({ padding: 0.15, minZoom: 0.08, maxZoom: 1 })
        .then(() => !original.current && viewport(flow.getViewport())),
    );
  }
  function change(changes) {
    const picks = changes.filter((c) => c.type === 'select');
    if (picks.length)
      select((old) => {
        const next = new Set(old);
        for (const p of picks) p.selected ? next.add(p.id) : next.delete(p.id);
        return [...next];
      });
    const moves = changes.filter((c) => c.type === 'position');
    if (moves.length) move(moves, shown.nodes);
  }
  const nodes = shown.nodes.map((n) => ({
    id: n.id,
    position: { x: n.x, y: n.y },
    type: 'card',
    data: {
      ...n,
      filter,
      focus,
      toggle,
      locked,
      ctx: context,
      pinned: pinned.includes(n.id),
      solo: solo === n.id,
      spotlight: () => spotlight(n.id),
      close: () => closeCards([n.id]),
      pin: () => pin((old) => (old.includes(n.id) ? old.filter((x) => x !== n.id) : [...old, n.id])),
    },
    selected: selection.includes(n.id),
    width: n.width,
    height: n.height,
    zIndex: n.expanded ? 4 : n.group && !n.collapsed ? -2 : 1,
    ariaLabel: n.title,
    className:
      (n.group ? 'frame ' : '') +
      (filter && n.ports && !n.ports.some((p) => p.net === filter) ? 'faded' : ''),
  }));
  const edges = shown.edges.map((e) => {
    const hot = selection.includes(e.source) || selection.includes(e.target) || !!filter;
    const stroke = e.draft ? '#b37624' : hot ? '#086c59' : e.net ? '#85a69f' : '#8c9f9e';
    return {
      ...e,
      type: 'default',
      sourceHandle: e.fromPort ? e.net : 'main',
      targetHandle: e.toPort ? e.net : 'main',
      label: e.draft ? '提议' : undefined,
      style: { stroke, strokeWidth: hot ? 2.8 : 1.75, strokeDasharray: e.draft ? '7 5' : undefined },
      markerEnd: hw ? undefined : { type: MarkerType.ArrowClosed, color: stroke, width: 16, height: 16 },
    };
  });
  const nav = async (fn) => {
    try {
      await flush();
      fn();
    } catch {}
  };
  useEffect(() => {
    function key(e) {
      if (e.key === 'Escape') {
        if (!modal && !side) {
          if (solo) spotlight(solo);
          else closeCards(opened.filter((id) => !pinned.includes(id)));
        }
        ask(null);
        open(null);
        notify('');
        return;
      }
      if (modal || e.target.closest('input,textarea,select,button')) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        undo(e.shiftKey);
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        if (!locked) {
          viewport(original.current || flow.getViewport());
          nav(() => notify('布局已保存'));
        }
        return;
      }
      if (e.key === '1') fit([], true);
      if (e.key === 'v') setTool('pointer');
      if (e.key === 'h') setTool('pan');
      if (e.key === 'Enter' && chosen.length === 1) inspect(chosen[0].id);
    }
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  });
  const panelNames = { history: '版本历史', find: '定位节点', help: '画布操作' };
  const step = side === 'history' || side === 'find' || side === 'help' || inspected;
  const title = snap.state.project.title.split(' · ')[0];
  return (
    <div className={'space ' + (tool === 'pan' ? 'pan' : 'pointer')}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={change}
        nodeTypes={types}
        onInit={() => requestAnimationFrame(initial)}
        minZoom={0.08}
        maxZoom={2.6}
        onMoveEnd={(e, v) => {
          if (e && !opened.length) viewport(v);
        }}
        onConnect={connect}
        onEdgeClick={(_, e) => {
          if (e.draft && !locked) edit({ links: layout.links.filter((l) => l.id !== e.id) });
          else if (e.net) focus(e.net);
        }}
        onNodeClick={(e, n) => {
          if (!e.shiftKey && !e.ctrlKey && !e.metaKey) {
            select([n.id]);
            inspect(n.id);
          }
        }}
        onPaneClick={() => {
          closeCards(opened.filter((id) => !pinned.includes(id)));
          open(null);
          select([]);
          notify('');
        }}
        nodesDraggable={!locked && tool === 'pointer'}
        nodesConnectable={!locked && tool === 'pointer'}
        edgesReconnectable={false}
        deleteKeyCode={null}
        elevateNodesOnSelect={false}
        selectionOnDrag={tool === 'pointer'}
        selectionMode={SelectionMode.Partial}
        selectionKeyCode="Shift"
        multiSelectionKeyCode={['Meta', 'Control', 'Shift']}
        panActivationKeyCode="Space"
        panOnDrag={tool === 'pan' ? [0, 1, 2] : [1, 2]}
        zoomOnDoubleClick={false}
        attributionPosition="bottom-left"
      >
        <Background gap={22} size={1.2} color="#c9d2d3" />
        <MiniMap
          pannable
          zoomable
          nodeColor={(n) =>
            n.selected ? '#007761' : n.data.group ? '#c9e6df' : n.data.note ? '#eec573' : '#9dbbb5'
          }
          maskColor="#f4f7f8bd"
          nodeBorderRadius={5}
        />
      </ReactFlow>

      <header className="top">
        <div className="identity">
          <span className="logo">
            <Cpu size={24} weight="duotone" />
          </span>
          <div>
            <h1>{title}</h1>
            <small>
              嘉立创 EDA ·{' '}
              {snap.state.delivery.custom_pcb
                ? snap.forms[snap.state.delivery.form].custom
                : '采购主控板'}
            </small>
          </div>
          <button className="version" onClick={() => open('history')}>
            v{rev} ▾
          </button>
        </div>
        <nav className="tabs">
          {[
            ['flow', '工作流', FlowArrow],
            ['hardware', '硬件架构', Circuitry],
          ].map(([key, title, Icon]) => (
            <button
              key={key}
              className={mode === key ? 'current' : ''}
              onClick={() => nav(() => switchMode(key))}
            >
              <Icon size={18} />
              {title}
            </button>
          ))}
        </nav>
        <div className="actions">
          <small className={status === '保存失败' ? 'warn' : ''}>{status}</small>
          <Tool
            icon={ArrowCounterClockwise}
            name="撤销布局"
            onClick={() => undo()}
            disabled={!canUndo}
          />
          <Tool icon={ArrowClockwise} name="重做布局" onClick={() => undo(true)} disabled={!canRedo} />
          <Tool icon={ClockCounterClockwise} name="版本历史" onClick={() => open('history')} />
          <button
            className="primary"
            onClick={() => nav(() => location.assign('/records?revision=' + rev))}
          >
            <ListBullets size={18} />
            工程记录
          </button>
        </div>
      </header>
      <div className="subtitle">
        <b>{hw ? '硬件架构' : '开发工作流'}</b>
        {locked && <span className="warn">历史只读</span>}
        {hw ? (
          snap.board ? (
            <>
              <span>{Object.keys(snap.board.nets).length} 个网络</span>
              <select aria-label="筛选网络" value={filter} onChange={(e) => focus(e.target.value)}>
                <option value="">全部网络</option>
                {Object.keys(snap.board.nets).map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
              <span className="explain">同网关系 · 非走线路径</span>
            </>
          ) : (
            <span>暂无适用的 PCB 网表，仅展示采购资料</span>
          )
        ) : (
          <>
            <span>{graph.nodes.length} 个阶段</span>
            <span className="done">
              {graph.nodes.filter((n) => n.status === 'completed').length} 项已有记录
            </span>
          </>
        )}
      </div>
      {hw && !graph.nodes.length && (
        <div className="empty">尚无可展示的器件。请先在方案中记录采购件，或导入本版 PCB 检查结果。</div>
      )}
      <aside className="tools glass" aria-label="画布工具">
        <Tool
          icon={Cursor}
          name="选择与框选 (V)"
          active={tool === 'pointer'}
          onClick={() => setTool('pointer')}
        />
        <Tool icon={Hand} name="平移 (H)" active={tool === 'pan'} onClick={() => setTool('pan')} />
        <Tool icon={MagnifyingGlass} name="定位节点" onClick={() => open('find')} />
        <hr />
        <Tool icon={NotePencil} name="新建设计便签" disabled={locked} onClick={() => ask({})} />
        <Tool
          icon={SelectionAll}
          name="将所选节点分组"
          disabled={locked || grouping.length < 2}
          onClick={() => ask({ group: true })}
        />
        <Tool icon={TreeStructure} name="横向自动整理" disabled={locked} onClick={tidy} />
        <hr />
        <Tool
          icon={FloppyDisk}
          name="保存布局"
          disabled={locked}
          onClick={() => {
            viewport(original.current || flow.getViewport());
            nav(() => notify('布局已保存'));
          }}
        />
        <Tool icon={Question} name="画布操作帮助" onClick={() => open('help')} />
      </aside>
      <div className="zoom glass">
        <Tool
          icon={Minus}
          name="缩小"
          onClick={() => flow.zoomOut().then(() => !original.current && viewport(flow.getViewport()))}
        />
        <Zoom />
        <Tool
          icon={Plus}
          name="放大"
          onClick={() => flow.zoomIn().then(() => !original.current && viewport(flow.getViewport()))}
        />
        <Tool icon={ArrowsOut} name="适应画布 (1)" onClick={() => fit([], true)} />
      </div>
      <div className="hint">
        <Stack size={16} />
        {chosen.length ? '已选 ' + chosen.length + ' 项 · Shift 加选' : '空格拖动 · 滚轮缩放 · 框选节点'}
      </div>
      <Discussion ctx={context} selected={chosen.filter((n) => n.stage)} />
      {step && (
        <aside className="drawer glass" aria-label="画布详情">
          <header>
            <b>{panelNames[side] || (hw ? '器件与网络' : '节点详情')}</b>
            <Tool icon={X} name="收起详情" onClick={() => open(null)} />
          </header>
          <div
            className="body"
            onClick={(e) => {
              const link = e.target.closest('a');
              if (link && !link.target && !e.ctrlKey && !e.metaKey) {
                e.preventDefault();
                nav(() => location.assign(link.href));
              }
            }}
          >
            {inspected && (
              <Details
                item={inspected}
                snap={snap}
                filter={filter}
                focus={focus}
                change={ask}
                remove={remove}
                locked={locked}
              />
            )}
            {side === 'history' &&
              [...snap.history].reverse().map((h) => (
                <button
                  key={h.revision}
                  className={'row ' + (h.revision === rev ? 'on' : '')}
                  onClick={() =>
                    nav(() => location.assign('/?mode=' + mode + '&revision=' + h.revision))
                  }
                >
                  <strong>
                    v{h.revision}
                    {h.revision === snap.current_revision ? ' · 当前' : ''}
                  </strong>
                  <div>
                    {h.event.note}
                    <small>{new Date(h.created_at).toLocaleString('zh-CN')}</small>
                  </div>
                </button>
              ))}
            {side === 'find' && (
              <>
                <input
                  aria-label="搜索节点"
                  autoFocus
                  placeholder="搜索名称、位号、网络或料号"
                  value={search}
                  onChange={(e) => query(e.target.value)}
                />
                {shown.nodes
                  .filter((n) =>
                    [n.title, n.id, n.info, ...(n.ports || []).map((p) => p.net)]
                      .join(' ')
                      .toLowerCase()
                      .includes(search.toLowerCase()),
                  )
                  .map((n) => (
                    <button
                      key={n.id}
                      className="row"
                      onClick={() => {
                        fit([n.id]);
                        select([n.id]);
                        open(null);
                      }}
                    >
                      {n.ref} {n.title}
                      <ArrowRight />
                    </button>
                  ))}
              </>
            )}
            {side === 'help' && (
              <>
                <h2>画布操作</h2>
                <p>V 选择，H 平移。按住空格或鼠标中键拖动，滚轮缩放。按 1 查看全图。手机可双指缩放。</p>
                <p>
                  点击节点原地展开，双击展开的标题专注查看。图钉固定，点击空白收起未固定节点。Shift
                  加选或从空白处框选。选中至少两项后按左侧分组按钮。双向箭头折叠或展开组。
                </p>
                <p>
                  从卡片右侧圆点拖到另一张卡片的左侧圆点，建立虚线提议。点虚线可删除。提议和便签仅存于布局；实线来自任务依赖或同版
                  PCB 网络。点网络名筛选。
                </p>
                <p>
                  Ctrl+Z 撤销布局，Ctrl+Shift+Z
                  重做。布局按视图和工程版本保存。在节点或底部全局输入框中，回车发送异步讨论，Shift+回车换行。点“修改”预览影响并确认后才创建待宿主处理的工程版本。多选阶段或器件后，底部“联合修改”会带上所选对象，发送讨论仍在全局。
                </p>
                <a className="jump" href={'/records?revision=' + rev}>
                  工程记录与参数
                </a>
                <a href="/studio-licenses.txt" target="_blank" rel="noreferrer">
                  开源组件与许可
                </a>
              </>
            )}
          </div>
        </aside>
      )}
      {message && (
        <div role="status" className="feedback glass">
          {message}
          <Tool icon={X} name="关闭消息" onClick={() => notify('')} />
        </div>
      )}
      {modal && (
        <div className="shade">
          <form className="dialog glass" onSubmit={saveItem}>
            <h2>{modal.group ? '分组名称' : '设计便签'}</h2>
            <textarea
              name="title"
              autoFocus
              maxLength={modal.group ? 40 : 500}
              required
              rows={modal.group ? 2 : 5}
              defaultValue={modal.title || ''}
              placeholder={modal.group ? '例如：硬件验证' : '写下设计要求或需要确认的事项'}
            />
            <footer>
              <button type="button" onClick={() => ask(null)}>
                取消
              </button>
              <button className="primary">保存</button>
            </footer>
          </form>
        </div>
      )}
    </div>
  );
}
function Studio() {
  const [snap, update] = useState(null),
    [error, fail] = useState(null);
  const [mode, choose] = useState(route.get('mode') === 'hardware' ? 'hardware' : 'flow');
  useEffect(() => {
    api('/api/studio' + (route.get('revision') ? '?revision=' + Number(route.get('revision')) : ''))
      .then((data) => {
        update(data);
        document.title = data.state.project.title + ' · 协同画布';
      })
      .catch((e) => fail(e.message));
  }, []);
  if (error)
    return (
      <section className="loading">
        {error}
        <a href="/records">打开工程记录</a>
        <a href="/">重新载入</a>
      </section>
    );
  if (!snap)
    return (
      <section className="loading">
        <SpinnerGap size={25} />
        正在读取嘉立创工程…
      </section>
    );
  function switchMode(next) {
    route.delete('saved');
    route.delete('stage');
    const url = new URL(location.href);
    url.searchParams.set('mode', next);
    url.searchParams.delete('stage');
    url.searchParams.delete('saved');
    history.replaceState(null, '', url);
    choose(next);
  }
  return (
    <ReactFlowProvider key={mode}>
      <Canvas snap={snap} mode={mode} switchMode={switchMode} />
    </ReactFlowProvider>
  );
}
createRoot(document.getElementById('root')).render(<Studio />);
