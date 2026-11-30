/* The Bridge: the page's route grammar and Home Assistant deep links (docs/BRIDGE.md §15).
   Home Assistant always loads the ingress root in its iframe; the panel's sub-path (the HA URL /<add-on slug>/ticket/7)
   reaches the page only by postMessage: the page posts {type: "home-assistant/subscribe-properties"} to its parent and
   gets {type: "home-assistant/properties", route: {prefix, path}} on load and on every outer route change. The page
   posts {type: "home-assistant/navigate", path, options: {replace: true}} so the HA URL follows it.
   Pure functions here (tested with node: tests/bridge/test_routes.py); app.js does the wiring. */
(function(g){
'use strict';
const RE={
  agent:/^(n8n|svc|claude|oc):[\w:.-]{1,80}$/,
  run:/^[0-9]{1,20}$/,
  ticket:/^[0-9]{1,9}$/,
  thread:/^th_[0-9a-f]{32}$/,
  machine:/^[\w.-]{1,64}$/,
  session:/^[\w.:-]{1,128}$/,
  ocSession:/^[\w.:-]{1,128}$/,
};
const SIMPLE=['now','tasks','library','inbox','more','settings'];
const TFILTER=['open','needs','progress','done'];
const PREFIX=/^\/[A-Za-z0-9_-]{1,64}(\/[A-Za-z0-9_-]{1,64})?$/;
const enc=encodeURIComponent;
function dec(x){try{return decodeURIComponent(x);}catch(e){return null;}}

/* "ticket/7" | "/ticket/7" | "#/ticket/7" -> the canonical route ("" = Now), or null when it isn't one of ours */
function canon(path){
  if(typeof path!=='string'||path.length>400)return null;
  const p=path.replace(/^#/,'').replace(/^\/+/,'').replace(/\/+$/,'');
  if(p==='')return '';
  const s=p.split('/').map(dec);
  if(s.some(x=>x==null||x===''))return null;
  const n=s.length,v=s[0],out=(...k)=>k.map(enc).join('/');
  if(SIMPLE.includes(v)&&n===1)return v==='now'?'':v;
  if(v==='crew')return n===1?'crew':n===2&&s[1]==='agents'?'crew/agents':null;
  if(v==='chat'){if(n===1)return 'chat';if(n===2&&(s[1]==='list'||RE.thread.test(s[1])))return out('chat',s[1]);return null;}
  if(v==='tickets'){if(n===1)return 'tickets';if(n===2&&(s[1]==='new'||TFILTER.includes(s[1])))return 'tickets/'+s[1];return null;}
  if(v==='ticket')return n===2&&RE.ticket.test(s[1])?out('ticket',String(+s[1])):null;
  if(v==='agent'){if(!RE.agent.test(s[1]||''))return null;if(n===2)return out('agent',s[1]);
    return n===4&&s[2]==='run'&&RE.run.test(s[3])?out('agent',s[1],'run',s[3]):null;}
  if(v==='oc')return n===3&&/^oc:/.test(s[1])&&RE.agent.test(s[1])&&(s[2]==='new'||RE.ocSession.test(s[2]))?out('oc',s[1],s[2]):null;
  if(v==='session')return n===3&&RE.machine.test(s[1])&&RE.session.test(s[2])?out('session',s[1],s[2]):null;
  return null;
}
/* the HA panel prefix from a properties message ("/<add-on slug>" or "/app/<add-on slug>"), else null */
function prefixOf(route){const p=route&&route.prefix;return typeof p==='string'&&PREFIX.test(p)?p:null;}
/* a properties message -> {prefix, route} (route null: not ours, leave the page alone), or null when it isn't one */
function fromProps(msg){
  if(!msg||typeof msg!=='object'||msg.type!=='home-assistant/properties'||!msg.route||typeof msg.route!=='object')return null;
  const prefix=prefixOf(msg.route),path=msg.route.path;
  if(!prefix||typeof path!=='string')return null;
  return {prefix,route:canon(path)};
}
/* the HA URL for a route under a panel prefix */
function haPath(prefix,route){const r=canon(route);if(!PREFIX.test(prefix||'')||r==null)return null;return prefix+(r?'/'+r:'');}

/* an n8n link ("/<add-on slug>/<route>", or "/app/<add-on slug>/<route>"; inbox rows, notifications) -> the route
   in the app: everything up to and including the slug segment goes, the rest must be one of our routes; else null */
const SLUG=/^[A-Za-z0-9_-]{1,64}$/;
function fromLink(link){
  if(typeof link!=='string'||link.length>400||link[0]!=='/'||link[1]==='/')return null;
  const s=link.slice(1).split('/'),skip=s[0]==='app'&&s.length>1?2:1;
  if(!SLUG.test(s[skip-1]||''))return null;
  return canon('/'+s.slice(skip).join('/'));
}

const X={canon,prefixOf,fromProps,haPath,fromLink};
if(typeof module==='object'&&module.exports)module.exports=X;else g.BridgeRoute=X;
})(this);
