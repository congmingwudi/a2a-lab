// Print every export of the 3D world's estate.js as JSON, for tests/unit/test_estate3d.py and
// the architecture-sweep 3D phase (D129). usage: node scripts/estate3d_facts.mjs
import { pathToFileURL } from 'node:url';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url));
const E = await import(pathToFileURL(resolve(here, '../src/console/static/estate3d/estate.js')).href);
process.stdout.write(JSON.stringify(E));
