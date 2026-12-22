import { defineConfig } from 'e2e';
import { web } from '@e2e-dev/web';

export default defineConfig({
  targets: [{ name: 'web', engine: web(), app: { url: 'https://api.usehumanless.com' } }],
});
