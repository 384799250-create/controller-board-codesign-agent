// Load only checked numeric data; the renderer is shipped with this application.
const statusLine = document.getElementById('load-status');
const viewer = document.querySelector('main');
const revision = viewer.querySelector('nav').dataset.revision;
try {
  const response = await fetch('/api/circuit/' + revision);
  const study = await response.json();
  if (!response.ok) throw new Error(study.error || '无法读取波形');
  if (study.revision !== Number(revision) || viewer.dataset.key !== study.key)
    throw new Error('工程版本已改变，请从工作流重新打开');
  const requested = location.hash.slice(1);
  const index = study.cases.findIndex(c => c.id === requested);
  if (requested && index < 0) throw new Error('本版本没有指定工况');
  window.study = study;
  viewer.classList.remove('loading');
  await import('/circuit.js');
  const list = document.getElementById('list');
  if (index >= 0) list.children[index].click();
  const remember = () => {
    const current = study.cases[document.getElementById('choose').selectedIndex];
    history.replaceState(null, '', '#' + current.id);
  };
  list.addEventListener('click', remember);
  document.getElementById('choose').addEventListener('change', remember);
  remember();
  statusLine.hidden = true;
} catch (error) {
  viewer.classList.add('loading');
  statusLine.textContent = '未显示电路数据：' + error.message;
  statusLine.classList.add('alert');
}
