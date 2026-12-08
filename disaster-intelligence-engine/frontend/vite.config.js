import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,       // needed so the container's dev server is reachable
    port: 5173,
    strictPort: true,
    watch: {
      // Docker on Windows does not forward inotify events to bind mounts,
      // so file changes are picked up by polling instead.
      usePolling: true,
    },
  },
})
