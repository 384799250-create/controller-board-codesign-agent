import React from 'react';
import { Handle, Position } from '@xyflow/react';
import {
  Cpu,
  Circuitry,
  Code,
  ClipboardText,
  Package,
  TestTube,
  Stack,
  Waveform,
  Plugs,
  CheckCircle,
  Clock,
  WarningCircle,
  UserCircle,
  FileText,
  GitBranch,
  SelectionAll,
  Notebook,
  ArrowsIn,
  ArrowsOut,
  HardDrives,
  MonitorPlay,
  Wrench,
  Toolbox,
  ArrowSquareOut,
  DownloadSimple,
  LockSimple,
} from '@phosphor-icons/react';
import { labels } from './graph.mjs';
export const symbols = {
  inventory: Package,
  requirements: ClipboardText,
  solution: Cpu,
  circuit: Circuitry,
  pcb: Stack,
  firmware: Code,
  agent_test: TestTube,
  user_test: MonitorPlay,
  physical: Wrench,
  electrical: Waveform,
  assembly: Plugs,
  bench: Toolbox,
  manufacturing: HardDrives,
  delivery: Package,
};
const statuses = {
  completed: CheckCircle,
  blocked: WarningCircle,
  stale: WarningCircle,
  awaiting_user: UserCircle,
};
export function State({ value }) {
  const Icon = statuses[value] || Clock;
  return (
    <span className={'state ' + value}>
      <Icon weight="fill" size={15} />
      {labels[value]}
    </span>
  );
}
function Ports({ net, top, connect = false }) {
  return (
    <>
      {['target', 'source'].map((type, i) => (
        <Handle
          key={type}
          id={net || 'main'}
          type={type}
          isConnectable={connect}
          position={i ? Position.Right : Position.Left}
          style={{ top }}
        />
      ))}
    </>
  );
}
export function Card({ data: d, selected }) {
  const Icon = symbols[d.id] || Cpu;
  if (d.group)
    return (
      <section className="folder">
        <div>
          <SelectionAll size={19} />
          <strong>{d.title}</strong>
          <small>{d.members.length} 项</small>
          <button
            className="nodrag"
            title={d.collapsed ? '展开组' : '折叠组'}
            onClick={(e) => {
              e.stopPropagation();
              d.toggle(d.id);
            }}
          >
            {d.collapsed ? <ArrowsOut /> : <ArrowsIn />}
          </button>
        </div>
        {d.collapsed && <Ports />}
      </section>
    );
  if (d.note)
    return (
      <section className="sticky">
        <b>
          <Notebook />
          设计便签
        </b>
        <p>{d.title}</p>
        <Ports connect={!d.locked} />
      </section>
    );
  if (d.ref)
    return (
      <section className="part">
        <header>
          <span className="glyph">
            <Cpu weight="duotone" />
          </span>
          <strong>{d.ref}</strong>
          <code>{d.info}</code>
        </header>
        <b title={d.title}>{d.title}</b>
        {d.ports?.map(({ net, pins }, i) => (
          <div className={'pin ' + (d.filter === net ? 'focused' : '')} key={net}>
            <Ports net={net} top={94 + i * 28} />
            <button
              className="nodrag"
              onClick={(e) => {
                e.stopPropagation();
                d.focus(net);
              }}
              title={'筛选 ' + net}
            >
              {net}
            </button>
            <code title={pins.join(' · ')}>{pins.join(' · ')}</code>
          </div>
        ))}
        <Ports connect={!d.locked} top={35} />
      </section>
    );
  return (
    <section className={'task ' + d.id}>
      <header>
        <span className="glyph">
          <Icon weight="duotone" />
        </span>
        <strong>{d.title}</strong>
      </header>
      {d.image && <img src={d.image} draggable="false" alt={d.title + '预览'} />}
      <p title={d.info}>{d.info}</p>
      <footer>
        <State value={d.status} />
        <small>
          {d.amount > 0 ? (
            <>
              <FileText />
              {d.amount}
            </>
          ) : null}
        </small>
      </footer>
      <Ports connect={!d.locked} />
    </section>
  );
}
export function Details({ item, snap, filter, focus, change, remove, locked }) {
  const s = snap.stages.find((r) => r.id === item.stage);
  const rev = snap.state.revision;
  const board = snap.board;
  const stage = s?.id;
  const items = Object.fromEntries(snap.stages.map((r) => [r.id, r]));
  const resources = [
    [
      items.assembly?.assembly && ['pcb', 'assembly', 'manufacturing'].includes(stage),
      'assembly',
      '装配、钢网与改版差异',
    ],
    [
      items.bench?.plan && ['pcb', 'bench', 'physical', 'electrical'].includes(stage),
      'bench',
      '板面测点与验收计划',
    ],
    [
      items.bench?.scope?.total && ['pcb', 'bench', 'physical', 'electrical'].includes(stage),
      'scope',
      '波形与测点读数',
    ],
    [items.electrical?.study && ['pcb', 'electrical'].includes(stage), 'circuit', '局部电路分析'],
  ];
  if (item.note || item.group)
    return (
      <>
        <h2>{item.note ? '设计便签' : '节点分组'}</h2>
        <p>{item.title}</p>
        <button disabled={locked} onClick={() => change(item)}>
          编辑{item.group ? '组名' : '便签'}
        </button>
        <button disabled={locked} onClick={() => remove(item)}>
          {item.group ? '解除分组' : '删除便签'}
        </button>
      </>
    );
  return (
    <>
      {s && <State value={s.status} />}
      <h2>
        {item.ref ? item.ref + ' · ' : ''}
        {item.title}
      </h2>
      {item.image && (
        <a href={item.image} target="_blank" rel="noreferrer">
          <img src={item.image} alt="查看完整图纸" />
        </a>
      )}
      {item.ref && (
        <>
          <p>
            {item.info} {board?.parts[item.id]?.value}
          </p>
          {item.ports?.map((p) => (
            <button
              key={p.net}
              className={'netrow ' + (filter === p.net ? 'on' : '')}
              onClick={() => focus(p.net)}
            >
              <b>{p.net}</b>
              <span>{p.pins.join(' · ')}</span>
            </button>
          ))}
          {board?.i2c && item.ports?.some((p) => ['SCL', 'SDA'].includes(p.net)) && (
            <p>
              I²C · 0x{board.i2c.address.toString(16)} · {board.i2c.frequency_hz / 1000} kHz
            </p>
          )}
        </>
      )}
      {s && (
        <>
          <p>{s.note}</p>
          {s.stale_reason && <p className="warn">{s.stale_reason}</p>}
          {stage === 'solution' &&
            snap.state.delivery.purchased.map((p) => (
              <p key={p.id}>
                {p.locked && <LockSimple />} {p.model} {p.revision}
                <br />
                {p.note}
              </p>
            ))}
          {resources
            .filter(([ok]) => !!ok)
            .map(([, path, title]) => (
              <a key={path} className="jump" href={'/' + path + '/' + rev + '/'}>
                {title}
                <ArrowSquareOut />
              </a>
            ))}
          {s.blockers.length > 0 && (
            <>
              <h3>待解决事项</h3>
              {s.blockers.map((b, i) => (
                <p key={i} className="warn">
                  {b}
                </p>
              ))}
            </>
          )}
          <h3>
            {s.status === 'stale' ? '历史证据' : '工程资料'} · {s.evidence.length}
          </h3>
          {s.evidence.map((e, i) => (
            <a
              key={i}
              className="file"
              href={'/artifact/' + rev + '/' + stage + '/' + i}
              download={/\.(png|txt|md|json|enet)$/i.test(e.path) ? undefined : e.path.split('/').pop()}
              target="_blank"
              rel="noreferrer"
            >
              <DownloadSimple size={17} />
              <span>
                {e.description}
                <small>
                  {e.path.split('.').pop().toUpperCase()} · {e.sha256.slice(0, 12)}
                </small>
              </span>
            </a>
          ))}
          <a className="jump" href={'/records?revision=' + rev + '&stage=' + stage}>
            <GitBranch />
            阶段记录与参数
            <ArrowSquareOut />
          </a>
        </>
      )}
    </>
  );
}
