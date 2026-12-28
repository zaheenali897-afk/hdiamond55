import { defineConfig } from 'vite'

// `npm run build` writes static/error-page/, which Django serves; commit the result.
export default defineConfig({
  base: './',
  server: { port: 5340 },
  build: {
    outDir: '../static/error-page', emptyOutDir: true, cssMinify: false, chunkSizeWarningLimit: 900,
    rollupOptions: { input: 'src/main.js', output: { entryFileNames: 'scene.js', assetFileNames: '[name][extname]' } },
  },
})
