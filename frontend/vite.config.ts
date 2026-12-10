import { existsSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { config as loadDotenv } from 'dotenv'
import { createLogger, defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const configDir = dirname(fileURLToPath(import.meta.url))
const envFiles = [
  resolve(configDir, '.env.local'),
  resolve(configDir, '.env'),
  resolve(configDir, '..', '.env'),
].filter((envPath) => existsSync(envPath))

if (envFiles.length > 0) {
  loadDotenv({ path: envFiles, override: false, quiet: true })
}

const parsedDevPort = Number(process.env.VITE_DEV_PORT)
const devPort = Number.isInteger(parsedDevPort) && parsedDevPort > 0 ? parsedDevPort : 3000
const apiProxyTarget = process.env.VITE_API_PROXY_TARGET?.trim() || 'http://127.0.0.1:8000'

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
    port: devPort,
    strictPort: true,
    host: '0.0.0.0',
    proxy: {
      '/api': {
        target: apiProxyTarget,
        changeOrigin: true,
        ws: true,
      },
    },
  },
})
