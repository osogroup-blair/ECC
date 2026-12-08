import http from 'node:http';
import { readFileSync } from 'node:fs';
const html=readFileSync(new URL('./index.html',import.meta.url));
const server=http.createServer((req,res)=>{
 if(req.method==='GET'&&req.url==='/api/health'){res.writeHead(200,{'Content-Type':'application/json'});return res.end(JSON.stringify({status:'ok',service:'qualification-app'}));}
 if(req.method==='GET'&&req.url==='/'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});return res.end(html);}
 if(req.url==='/favicon.ico'){res.writeHead(204);return res.end();}
 res.writeHead(404,{'Content-Type':'application/json'});res.end(JSON.stringify({error:'not_found'}));
});
server.listen(Number(process.env.APP_PORT||0),'127.0.0.1',()=>console.log(JSON.stringify({port:server.address().port})));
