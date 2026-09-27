import express from 'express'
import cors from 'cors'
import morgan from 'morgan'
import 'dotenv/config'

import router from './routes/index.js'

const app = express()

// core middleware
app.use(cors())
app.use(express.json())
app.use(morgan('dev'))

// health check
app.get('/health', (req, res) => {
  res.json({ status: 'ok', service: 'gharwork-api' })
})

// api routes
app.use('/api', router)

// 404 fallback
app.use((req, res) => {
  res.status(404).json({ error: 'Not found' })
})

// central error handler
// eslint-disable-next-line no-unused-vars
app.use((err, req, res, next) => {
  // eslint-disable-next-line no-console
  console.error(err)
  res.status(err.status || 500).json({ error: err.message || 'Server error' })
})

export default app
