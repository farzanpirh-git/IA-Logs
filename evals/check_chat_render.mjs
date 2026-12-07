import {createRequire} from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const web=path.resolve('apps/web/frontend-app');
const require=createRequire(path.join(web,'package.json'));
const ts=require('typescript');
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const source=path.join(web,'src/components/chat/ChatReply.tsx');
const temporary=path.join(web,'.chat-render-check.mjs');
try {
 fs.writeFileSync(temporary,ts.transpileModule(fs.readFileSync(source,'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,jsx:ts.JsxEmit.ReactJSX}}).outputText);
 const {default:Reply}=await import(pathToFileURL(temporary));
 const message={content:'**Observed assertion**\n\n1. Check status\n2. Check logs\n\n- Cause unknown\n\n```sh\nkubectl get pods\n```\n\n<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>',generation:{truncated:true,finishReason:'length',usage:{promptTokens:500,completionTokens:16},requestedMaxTokens:16,contextTokens:2048}};
 const html=renderToStaticMarkup(React.createElement(Reply,{message}));
 for(const fragment of ['<strong>Observed assertion</strong>','<ol>','<ul>','<pre><code','Reply cut short','length']) assert.ok(html.includes(fragment),fragment);
 assert.ok(!html.includes('<script'));assert.ok(!html.includes('<img'));assert.ok(!html.includes('onerror'));
 const legacy=renderToStaticMarkup(React.createElement(Reply,{message:{content:'Saved legacy reply'}}));
 assert.ok(legacy.includes('Saved legacy reply'));assert.ok(!legacy.includes('Reply cut short'));
 console.log('Markdown, HTML-disabled rendering, truncation warning and legacy rendering passed.');
} finally {fs.rmSync(temporary,{force:true});}
