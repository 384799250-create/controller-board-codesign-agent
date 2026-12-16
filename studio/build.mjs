import { build } from 'esbuild';
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';

process.chdir(fileURLToPath(new URL('.', import.meta.url)));
const dir = resolve('../codesign_agent/web');
const result = await build({
  entryPoints: ['studio.jsx'],
  bundle: true,
  metafile: true,
  minify: true,
  legalComments: 'inline',
  target: 'es2021',
  charset: 'utf8',
  define: { 'process.env.NODE_ENV': '"production"' },
  outfile: join(dir, 'studio.js'),
});
const packages = JSON.parse(readFileSync('package-lock.json', 'utf8')).packages;
const used = new Set(
  Object.keys(result.metafile.inputs).flatMap((name) => {
    const match = /^(node_modules\/(?:@[^/]+\/)?[^/]+)\//.exec(name);
    return match ? [match[1]] : [];
  }),
);
const notices = [...used].sort().map((p) => {
  const { version, license } = packages[p];
  if (!['MIT', 'ISC', 'BSD-3-Clause'].includes(license)) throw Error('Review license: ' + p);
  const filename = ['LICENSE', 'LICENSE.md'].map((n) => join(p, n)).find(existsSync);
  return p.slice(13) + ' ' + version + ' · ' + license + '\n' + readFileSync(filename, 'utf8').trim();
});
writeFileSync(join(dir, 'studio-licenses.txt'), notices.join('\n\n') + '\n');
console.log(used.size + ' dependency notices; bundled CSS and JavaScript for offline use');
