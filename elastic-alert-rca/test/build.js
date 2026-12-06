const path = require('path');
const K = path.resolve(__dirname, '../kibana');
const map = {
  '@kbn/zod/v4': require.resolve('zod/v4'),
  '@kbn/zod': require.resolve('zod'),
  '@kbn/i18n': path.resolve(__dirname, 'stubs/i18n.ts'),
  '@kbn/workflows': path.resolve(__dirname, 'stubs/workflows.ts'),
};
require('esbuild').build({
  entryPoints: ['entry.ts'], bundle: true, platform: 'node', format: 'cjs', outfile: 'kibana_bundle.js',
  nodePaths: [path.resolve(__dirname, 'node_modules')], logLevel: 'error',
  plugins: [{ name: 'kbn', setup(b) {
    b.onResolve({ filter: /^@kbn\// }, (a) => {
      if (map[a.path]) return { path: map[a.path] };
      if (a.path.startsWith('@kbn/workflows/')) return { path: path.join(K, 'src/platform/packages/shared/kbn-workflows', a.path.slice('@kbn/workflows/'.length) + '.ts') };
      return { path: a.path, external: true };
    });
  }}],
}).then(() => console.log('built'));
