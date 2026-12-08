// Host-side credential reader. Never export credentials to the browser or isolated agent.
import {readFileSync,lstatSync,realpathSync,openSync,fstatSync,closeSync,constants} from 'node:fs';
import {dirname} from 'node:path';
const need=(x,m)=>{if(!x)throw Error(m)};
export function readKey(p){const d=lstatSync(dirname(p));need(realpathSync(dirname(p))===dirname(p)&&d.isDirectory()&&d.uid===process.getuid()&&(d.mode&0o777)===0o700,'Unsafe secrets directory');const fd=openSync(p,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);try{const s=fstatSync(fd);need(s.isFile()&&s.uid===process.getuid()&&s.nlink===1&&(s.mode&0o777)===0o600&&s.size>0&&s.size<=4096,'Unsafe credential file');const bytes=readFileSync(fd);need(bytes.every(b=>b<128),'Invalid credential encoding');const key=bytes.toString('ascii').replace(/\n$/,'');need(/^[\x21-\x7e]+$/.test(key),'Invalid credential');return key;}finally{closeSync(fd)}}
