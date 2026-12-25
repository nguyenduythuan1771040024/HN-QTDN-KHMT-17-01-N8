const http = require('http');
const httpProxy = require('http-proxy');
const fs = require('fs');
const path = require('path');

const proxy = httpProxy.createProxyServer({});
const ROOT_DIR = path.resolve(__dirname);
const BLOCKED_FILES = new Set(['py_proxy.py', 'proxy-server.js', 'start.sh', 'README.md']);

const mimeTypes = {
    '.html': 'text/html; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.gif': 'image/gif',
    '.svg': 'image/svg+xml',
    '.ico': 'image/x-icon',
    '.woff': 'font/woff',
    '.woff2': 'font/woff2',
    '.ttf': 'font/ttf',
    '.eot': 'application/vnd.ms-fontobject'
};

proxy.on('error', (err, req, res) => {
    console.error('Proxy error:', err);
    res.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ success: false, error: 'Proxy error', message: err.message }));
});

const server = http.createServer((req, res) => {
    const cleanUrl = (req.url || '/').split('?')[0];

    if (cleanUrl.startsWith('/api/') || cleanUrl.startsWith('/chatbot/') || cleanUrl.startsWith('/mkt/')) {
        res.setHeader('Access-Control-Allow-Origin', '*');
        res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS');
        res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization, Accept');

        if (req.method === 'OPTIONS') {
            res.writeHead(200);
            res.end();
            return;
        }

        proxy.web(req, res, {
            target: process.env.ODOO_URL || 'http://127.0.0.1:8069',
            changeOrigin: true
        });
        return;
    }

    const relPath = cleanUrl === '/' ? 'index.html' : cleanUrl.replace(/^\/+/, '');
    const resolvedPath = path.resolve(ROOT_DIR, relPath);
    if (!resolvedPath.startsWith(ROOT_DIR + path.sep) && resolvedPath !== ROOT_DIR) {
        res.writeHead(403);
        res.end('Forbidden');
        return;
    }

    const baseName = path.basename(resolvedPath);
    const extname = path.extname(resolvedPath).toLowerCase();
    if (baseName.startsWith('.') || BLOCKED_FILES.has(baseName) || ['.py', '.sh', '.md'].includes(extname)) {
        res.writeHead(403);
        res.end('Forbidden');
        return;
    }

    const contentType = mimeTypes[extname] || 'application/octet-stream';
    fs.readFile(resolvedPath, (error, content) => {
        if (error) {
            if (error.code === 'ENOENT') {
                res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
                res.end('404 Not Found');
            } else {
                res.writeHead(500);
                res.end('Server Error: ' + error.code);
            }
        } else {
            res.writeHead(200, { 'Content-Type': contentType });
            res.end(content);
        }
    });
});

const PORT = Number(process.env.WEB_PORT || 3000);
server.listen(PORT, () => {
    console.log(`Proxy server running at http://localhost:${PORT}/`);
});

process.on('SIGINT', () => {
    server.close(() => process.exit(0));
});
