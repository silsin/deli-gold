"const proxy = 
      // Dev only: forward every NestJS route to delly-api (port 4000) so the PWA
      // stays same-origin and avoids CORS. Routes: /auth, /users, /trade, /wallet,
      // /market, /reports, /stores, /uploads.
      '/auth': { target: 'http://127.0.0.1:4000', changeOrigin: true },
      '/users': { target: 'http://127.0.0.1:4000', changeOrigin: true },
      '/trade': { target: 'http://127.0.0.1:4000', changeOrigin: true },
      '/wallet': { target: 'http://127.0.0.1:4000', changeOrigin: true },
      '/market': { target: 'http://127.0.0.1:4000', changeOrigin: true },
      '/reports': { target: 'http://127.0.0.1:4000', changeOrigin: true },
      '/stores': { target: 'http://127.0.0.1:4000', changeOrigin: true },
      '/uploads': { target: 'http://127.0.0.1:4000', changeOrigin: true };
"
