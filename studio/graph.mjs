import dagre from '@dagrejs/dagre';

export const labels = {
  pending: '待执行',
  in_progress: '进行中',
  awaiting_user: '待用户验收',
  blocked: '待解决',
  completed: '已有记录',
  not_applicable: '不适用',
  stale: '待复验',
};
const numeric = (a, b) => a.localeCompare(b, 'en', { numeric: true });
export function project(snapshot, mode) {
  const { stages, state, board } = snapshot,
    nodes = [],
    edges = [];
  if (mode === 'flow') {
    for (const s of stages.filter((r) => r.status !== 'not_applicable')) {
      const index = s.evidence.findIndex((r) => r.path.endsWith('.png'));
      const image =
        index >= 0 && ['circuit', 'pcb'].includes(s.id) && s.status === 'completed'
          ? '/artifact/' + state.revision + '/' + s.id + '/' + index
          : null;
      const info = s.assembly
        ? s.assembly.parts + ' 个位号 · ' + s.assembly.top_paste + ' 个开口'
        : s.plan
          ? s.plan.pads + ' 个焊盘 · ' + s.plan.steps + ' 项检查'
          : s.study
            ? s.study.cases + ' 个工况 · ' + s.study.review.length + ' 项复核'
            : s.id === 'solution'
              ? state.delivery.purchased.find((p) => p.id === 'controller')?.model?.split(' / ')[0]
              : s.id === 'pcb' && board
                ? board.outline.join(' × ') + ' mm · ' + board.pads + ' 焊盘'
                : s.id === 'firmware'
                  ? (state.firmware.generate ? '生成固件' : '使用现有固件') +
                    (state.firmware.reference ? ' · 参考源码' : '')
                  : null;
      nodes.push({
        id: s.id,
        title: s.title,
        stage: s.id,
        status: s.status,
        amount: s.evidence.length,
        image,
        info: info || s.note,
        width: 246,
        height: image ? 236 : 126,
      });
      for (const id of s.dependencies) edges.push({ id: id + '>' + s.id, source: id, target: s.id });
    }
  } else if (board) {
    const ports = new Map(),
      add = (id, net, pin) => {
        if (!ports.has(id)) ports.set(id, new Map());
        const group = ports.get(id);
        if (!group.has(net)) group.set(net, []);
        group.get(net).push(pin);
      };
    for (const [net, contacts] of Object.entries(board.nets)) {
      for (const pin of contacts) add(pin.split('.')[0], net, pin);
    }
    const kit = board.harness;
    if (kit)
      for (const row of Object.values(kit))
        add('host', row.net, row.devkit + (row.gpio == null ? '' : ' / GPIO' + row.gpio));
    const controller = state.delivery.purchased.find((p) => p.id === 'controller');
    for (const [id, pins] of ports) {
      const part = board.parts[id];
      const title = id === 'host' ? controller?.model || '采购主控板' : part?.mpn || id;
      const entries = [...pins].sort(([a], [b]) => numeric(a, b)).map(([net, pins]) => ({ net, pins }));
      nodes.push({
        id,
        title,
        ref: id === 'host' ? '采购板' : id,
        info: id === 'host' ? controller?.revision : part?.lcsc,
        ports: entries,
        stage: id === 'host' ? 'solution' : 'pcb',
        width: 280,
        height: 94 + entries.length * 28,
      });
    }
    for (const net of Object.keys(board.nets).sort(numeric)) {
      const members = nodes.filter((n) => n.ports.some((p) => p.net === net)).map((n) => n.id);
      // One shared net is drawn as a tree, not point-to-point routing or signal direction.
      const hub = members.includes('U1') ? 'U1' : members[0];
      const link = (source, target) =>
        edges.push({ id: [source, target, net].join(':'), source, target, net });
      for (const id of members.filter((x) => x !== hub)) {
        if (id === 'host' && members.includes('J1')) link(id, 'J1');
        else if (id.startsWith('J') || id === 'host') link(id, hub);
        else link(hub, id);
      }
    }
  } else {
    state.delivery.purchased.forEach((p, i) =>
      nodes.push({
        id: 'buy' + i,
        ref: p.locked ? '已锁定' : '采购件',
        title: p.model,
        info: p.revision || p.note,
        stage: 'solution',
        width: 280,
        height: 126,
      }),
    );
  }
  return { nodes, edges };
}
export function arrange(nodes, edges, groups = []) {
  if (!nodes.length) return {};
  if (groups.length) {
    // Arrange each group first; route inter-group edges between its bounding boxes.
    const parent = new Map(),
      children = new Map(),
      frames = [];
    for (const g of groups) {
      const members = nodes.filter((n) => g.members.includes(n.id));
      if (!members.length) continue;
      const pos = arrange(members, edges);
      for (const n of members) parent.set(n.id, g.id);
      children.set(g.id, pos);
      frames.push({
        id: g.id,
        width: Math.max(...members.map((n) => pos[n.id].x + n.width)) + 32,
        height: Math.max(...members.map((n) => pos[n.id].y + n.height)) + 64,
      });
    }
    const outer = arrange(
      [...frames, ...nodes.filter((n) => !parent.has(n.id))],
      edges
        .map((e) => ({
          source: parent.get(e.source) || e.source,
          target: parent.get(e.target) || e.target,
        }))
        .filter((e) => e.source !== e.target),
    );
    return Object.fromEntries(
      nodes.map((n) => {
        const g = parent.get(n.id);
        if (!g) return [n.id, outer[n.id]];
        const p = children.get(g)[n.id];
        return [n.id, { x: outer[g].x + p.x, y: outer[g].y + p.y + 12 }];
      }),
    );
  }
  const graph = new dagre.graphlib.Graph();
  graph.setGraph({
    rankdir: 'LR',
    nodesep: 40,
    ranksep: 80,
    marginx: 32,
    marginy: 48,
    ranker: 'tight-tree',
  });
  graph.setDefaultEdgeLabel(() => ({}));
  for (const n of nodes) graph.setNode(n.id, { width: n.width, height: n.height });
  for (const e of edges)
    if (graph.hasNode(e.source) && graph.hasNode(e.target)) graph.setEdge(e.source, e.target);
  dagre.layout(graph);
  return Object.fromEntries(
    nodes.map((n) => {
      const p = graph.node(n.id);
      return [n.id, { x: Math.round(p.x - n.width / 2), y: Math.round(p.y - n.height / 2) }];
    }),
  );
}

export function visible(graph, layout, filter = '') {
  const notes = layout.notes.map((n) => ({ ...n, width: 220, height: 136, note: true }));
  const all = [...graph.nodes, ...notes],
    representatives = new Map(),
    boxes = [];
  const base = all.map((n) => ({ ...n, ...layout.positions[n.id] }));
  for (const g of layout.groups) {
    const items = base.filter((n) => g.members.includes(n.id));
    if (!items.length) continue;
    const x = Math.min(...items.map((n) => n.x)) - 22,
      y = Math.min(...items.map((n) => n.y)) - 52;
    const width = Math.max(...items.map((n) => n.x + n.width)) - x + 22;
    const height = Math.max(...items.map((n) => n.y + n.height)) - y + 22;
    boxes.push({
      ...g,
      group: true,
      x,
      y,
      width: g.collapsed ? 245 : width,
      height: g.collapsed ? 76 : height,
    });
    if (g.collapsed) for (const n of items) representatives.set(n.id, g.id);
  }
  const edges = [],
    seen = new Set();
  for (const e of [...graph.edges, ...layout.links]) {
    if (filter && e.net !== filter) continue;
    const source = representatives.get(e.source) || e.source,
      target = representatives.get(e.target) || e.target;
    const key = [source, target, e.net || '', !!e.draft].join('|');
    if (source === target || seen.has(key)) continue;
    seen.add(key);
    edges.push({
      ...e,
      source,
      target,
      fromPort: e.net && e.source === source,
      toPort: e.net && e.target === target,
    });
  }
  return { nodes: [...boxes, ...base.filter((n) => !representatives.has(n.id))], edges };
}

// Temporary geometry only: never write these offsets to layout.positions.
export function expandView(view, opened, viewport) {
  if (!opened.length) return view;
  const cards = view.nodes.filter((n) => !n.group || n.collapsed).map((n) => ({ ...n }));
  const sizes = new Map();
  for (const id of opened) {
    const n = cards.find((n) => n.id === id);
    if (!n || !n.stage) continue;
    const wide = ['pcb', 'firmware', 'circuit'].includes(id) && !n.ref;
    const width = Math.min(wide ? 570 : 362, Math.max(300, viewport.width - 86));
    const height = Math.min(
      wide ? 632 : 566,
      Math.max(426, viewport.height - (viewport.width < 800 ? 274 : 235)),
    );
    sizes.set(id, { width, height, wide });
  }
  // Apply each expansion as a pair of stretches around the original card.
  for (const [id, size] of sizes) {
    const a = cards.find((n) => n.id === id);
    const dx = (size.width - a.width) / 2,
      dy = size.wide ? (size.height - a.height) / 2 : 0;
    const down = size.height - a.height - dy;
    for (const b of cards) {
      if (b === a) continue;
      if (b.x >= a.x + a.width) b.x += dx;
      else if (b.x + b.width <= a.x) b.x -= dx;
      else if (b.y >= a.y + a.height) b.y += down;
      else if (b.y + b.height <= a.y) b.y -= dy;
      else b.y = a.y + a.height + down + 32;
    }
    Object.assign(a, { ...size, x: a.x - dx, y: a.y - dy, expanded: true });
  }
  // Resolve secondary overlaps (e.g. diagonally offset cards in a hand-built layout).
  const placed = [];
  for (const a of [...cards].sort((a, b) => Number(!!b.expanded) - Number(!!a.expanded) || a.y - b.y)) {
    for (;;) {
      const other = placed.find(
        (b) =>
          a.x < b.x + b.width + 16 &&
          a.x + a.width + 16 > b.x &&
          a.y < b.y + b.height + 16 &&
          a.y + a.height + 16 > b.y,
      );
      if (!other) break;
      a.y = other.y + other.height + 20;
    }
    placed.push(a);
  }
  const frames = view.nodes
    .filter((n) => n.group && !n.collapsed)
    .map((frame) => {
      const members = cards.filter((n) => frame.members.includes(n.id));
      const x = Math.min(...members.map((n) => n.x)) - 22,
        y = Math.min(...members.map((n) => n.y)) - 52;
      return {
        ...frame,
        x,
        y,
        width: Math.max(...members.map((n) => n.x + n.width)) - x + 22,
        height: Math.max(...members.map((n) => n.y + n.height)) - y + 22,
      };
    });
  return { ...view, nodes: [...frames, ...cards] };
}
