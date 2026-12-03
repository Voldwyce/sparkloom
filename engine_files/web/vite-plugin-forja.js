// Plugin de Vite de Forja (solo en desarrollo): el panel de ajuste en vivo guarda tuning.json con POST /__forja/tuning.
// vite.config.js:  import forja from './src/forja/vite-plugin-forja.js';  export default { plugins: [forja()] };
import { writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';

export default function forja() {
  return {
    name: 'forja',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use('/__forja/tuning', (req, res) => {
        if (req.method !== 'POST') { res.statusCode = 405; res.end(); return; }
        let body = '';
        req.on('data', (c) => { body += c; if (body.length > 1e6) req.destroy(); });
        req.on('end', () => {
          try {
            const data = JSON.parse(body);
            if (data.schemaVersion !== 1 || !Array.isArray(data.values)) throw new Error('formato');
            const root = server.config.root;
            const pub = join(root, 'public');
            const file = existsSync(pub) ? join(pub, 'tuning.json') : join(root, 'tuning.json');
            writeFileSync(file, JSON.stringify(data, null, 2) + '\n');
            res.statusCode = 200; res.end('ok');
          } catch (e) {
            res.statusCode = 400; res.end(String(e));
          }
        });
      });
    },
  };
}
