// Copies the agent core from ../src, so this app and the plain JavaScript demo run one implementation.
import { cpSync, mkdirSync, readdirSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const src = join(here, '..', '..', 'src');
const dest = join(here, '..', 'lib', 'core');
rmSync(dest, { recursive: true, force: true });
mkdirSync(dest, { recursive: true });
for (const f of readdirSync(src)) if (f.endsWith('.js')) cpSync(join(src, f), join(dest, f));
console.log(`agent core: ${readdirSync(dest).length} files copied from src/`);
