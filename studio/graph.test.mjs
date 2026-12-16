import test from 'node:test';
import assert from 'node:assert/strict';
import { project, arrange, visible } from './graph.mjs';

const state = {
  revision: 17,
  delivery: { purchased: [{ id: 'controller', model: 'DevKit', revision: 'v1.1', locked: true }] },
};
const board = {
  parts: { U1: { mpn: 'LM75BD,118', lcsc: 'C34565' } },
  nets: { SDA: ['U1.1', 'R1.2', 'J1.2'], GND: ['U1.4', 'U1.5', 'J1.4'] },
  harness: { 2: { devkit: 'J1.12', gpio: 8, net: 'SDA' }, 4: { devkit: 'J1.22', net: 'GND' } },
};
const graph = project({ board, state }, 'hardware');
const grouped = {
  notes: [],
  groups: [{ id: 'g-a', members: ['J1', 'U1'], collapsed: true }],
  links: [{ source: 'host', target: 'U1', id: 'l-a', draft: true }],
  positions: arrange(graph.nodes, graph.edges),
};

test('eligible workflow nodes follow host dependencies; stale artwork is not current', () => {
  const row = { status: 'completed', evidence: [], dependencies: [] };
  const stages = [
    { ...row, id: 'circuit', evidence: [{ path: 'drawing.png' }] },
    { ...row, id: 'pcb', status: 'stale', dependencies: ['circuit'], evidence: [{ path: 'old.png' }] },
    { ...row, id: 'firmware', status: 'not_applicable' },
  ];
  const { nodes, edges } = project({ state, stages }, 'flow');
  assert.deepEqual(
    nodes.map((n) => n.image),
    ['/artifact/17/circuit/0', null],
  );
  assert.deepEqual(
    edges.map((e) => [e.source, e.target]),
    [['circuit', 'pcb']],
  );
  const pos = arrange(nodes, edges);
  assert.ok(pos.pcb.x > pos.circuit.x + nodes[0].width);
});

test('host cable and expansion J1 retain distinct endpoints and all common pads', () => {
  const u = graph.nodes.find((n) => n.id === 'U1');
  assert.equal(u.info, 'C34565');
  assert.deepEqual(u.ports.find((p) => p.net === 'GND').pins, ['U1.4', 'U1.5']);
  assert.deepEqual(graph.nodes.find((n) => n.id === 'host').ports.find((p) => p.net === 'SDA').pins, [
    'J1.12 / GPIO8',
  ]);
  const shown = visible(graph, grouped, 'SDA');
  assert.deepEqual(shown.edges.map((e) => [e.source, e.target]).sort(), [
    ['g-a', 'R1'],
    ['host', 'g-a'],
  ]);
  assert.equal(shown.edges.find((e) => e.source === 'host').toPort, false);
  assert.equal(visible(graph, grouped).edges.filter((e) => e.draft).length, 1);
  assert.equal(graph.edges.length, 5);
});

test('group layout keeps other cards outside the frame', () => {
  const groups = [{ ...grouped.groups[0], collapsed: false }];
  const positions = arrange(graph.nodes, graph.edges, groups);
  const { nodes } = visible(graph, { ...grouped, groups, positions });
  const [box, ...rest] = nodes;
  for (const n of rest) {
    const outside =
      n.x + n.width <= box.x ||
      n.x >= box.x + box.width ||
      n.y + n.height <= box.y ||
      n.y >= box.y + box.height;
    assert.equal(outside, !box.members.includes(n.id));
  }
});

test('no custom board yields purchasing details and no fabricated PCB nets', () => {
  const result = project({ state, board: null }, 'hardware');
  assert.deepEqual(
    result.nodes.map((n) => n.title),
    ['DevKit'],
  );
  assert.deepEqual(result.edges, []);
  assert.deepEqual(arrange([], []), {});
});
