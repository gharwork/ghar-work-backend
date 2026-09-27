import { Router } from 'express'

const router = Router()

router.get('/', (req, res) => {
  res.json({ message: 'GharWork API' })
})

// TODO: mount feature routers here, e.g.
// import authRoutes from './auth.routes.js'
// router.use('/auth', authRoutes)

export default router
