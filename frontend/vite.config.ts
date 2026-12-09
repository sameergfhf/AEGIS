import { createLogger, defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const logger = createLogger()
const defaultLoggerError = logger.error.bind(logger)

logger.error = (msg, options) => {
  const errCode = (options?.error as { code?: string } | null | undefined)?.code
  if (
    (errCode === 'ECONNABORTED' || errCode === 'ECONNRESET') &&
    (msg.includes('ws proxy error:') || msg.includes('ws proxy socket error:'))
  ) {
    return
  }
  defaultLoggerError(msg, options)
}

export default defineConfig({
  customLogger: logger,
  plugins: [
    react(),
    tailwindcss(),
  ],
  optimizeDeps: {
    include: [
      'react',
      'react-dom',
      'react-router-dom',
      'axios',
      'lucide-react',
      'react-hot-toast',
      'recharts',
      'reactflow',
      '@dagrejs/dagre',
    ],
  },
  server: {
    port: 3000,
    strictPort: true,
    host: '0.0.0.0',
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        ws: true,
      },
    },
  },
})
