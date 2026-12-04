// Plugin de Vite de Sparkloom (solo en desarrollo): el panel de ajuste en vivo guarda tuning.json con POST /__sparkloom/tuning.
// vite.config.js:  import sparkloom from './src/sparkloom/vite-plugin-sparkloom.js';  export default { plugins: [sparkloom()] };
import { writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';

export default function sparkloom() {
  return {
    name: 'sparkloom',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use('/__sparkloom/tuning', (req, res) => {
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
