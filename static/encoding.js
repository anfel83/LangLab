'use strict';
// Decode text only when the chosen byte encoding is valid. Language and encoding are separate.
function decodeCorpusText(buffer, choice='') {
 const bytes=new Uint8Array(buffer);let encoding='utf-8',fallback=false;
 if(bytes.length>=4&&((bytes[0]===0xff&&bytes[1]===0xfe&&bytes[2]===0&&bytes[3]===0)||(bytes[0]===0&&bytes[1]===0&&bytes[2]===0xfe&&bytes[3]===0xff)))throw Error('UTF-32 is not supported by this browser. Convert a copy to UTF-8.');
 if(choice.startsWith('force:'))encoding=choice.slice(6);
 else if(bytes.length>=2&&bytes[0]===0xff&&bytes[1]===0xfe)encoding='utf-16le';
 else if(bytes.length>=2&&bytes[0]===0xfe&&bytes[1]===0xff)encoding='utf-16be';
 if(choice.startsWith('force:')&&bytes.length>=2&&((bytes[0]===0xff&&bytes[1]===0xfe&&encoding!=='utf-16le')||(bytes[0]===0xfe&&bytes[1]===0xff&&encoding!=='utf-16be')))throw Error('The UTF-16 byte-order mark does not match the selected encoding.');
 function decode(name){
  const text=new TextDecoder(name,{fatal:true}).decode(bytes);
  if(text.includes('\u0000'))throw Error('Text contains NUL characters; check its encoding.');
  if(name==='windows-1252' && /[\u0081\u008d\u008f\u0090\u009d]/.test(text))throw Error('Undefined Windows-1252 byte.');
  return text;
 }
 try{return {text:decode(encoding),encoding};}
 catch(error){
  if(!choice||choice.startsWith('force:')||encoding!=='utf-8')throw Error(`Could not decode as ${encoding}. Choose the original encoding or convert a copy to UTF-8.`);
  fallback=true;
 }
 if(fallback){try{return {text:decode(choice),encoding:choice};}catch(error){throw Error(`Could not decode as UTF-8 or ${choice}. Check the file encoding.`);}}
}
if(typeof module!=='undefined'&&module.exports)module.exports={decodeCorpusText};

// A valid decoding alone cannot identify a legacy encoding, so show alternatives for review.
function assessCorpusEncoding(buffer, candidates){
 const bytes=new Uint8Array(buffer);
 if(bytes.length>=4&&((bytes[0]===255&&bytes[1]===254&&bytes[2]===0&&bytes[3]===0)||(bytes[0]===0&&bytes[1]===0&&bytes[2]===254&&bytes[3]===255)))return {kind:'unsupported',candidates:[]};
 if(bytes.length>=2&&((bytes[0]===255&&bytes[1]===254)||(bytes[0]===254&&bytes[1]===255))){
  const little=bytes[0]===255;
  try{decodeCorpusText(buffer);return {kind:'bom',encoding:little?'UTF-16 little-endian':'UTF-16 big-endian',candidates:[]};}
  catch(_){return {kind:'invalidbom',candidates:[]};}
 }
 try{
  decodeCorpusText(buffer,'force:utf-8');
  return {kind:bytes.every(b=>b<128)?'ascii':'utf8',candidates:[]};
 }catch(_){}
 const possible=[];
 for(const c of candidates){try{decodeCorpusText(buffer,'force:'+c.value);possible.push(c);}catch(_){}}
 return {kind:'ambiguous',candidates:possible};
}
function initialiseEncodingAdvice(inputId,selectId,boxId){
 const input=document.getElementById(inputId),select=document.getElementById(selectId),box=document.getElementById(boxId);let generation=0;
 if(!input||!select||!box)return;
 async function update(){
  const id=++generation, files=[...input.files];box.replaceChildren();if(!files.length)return;
  const candidates=[...select.options].filter(o=>o.value.startsWith('force:')).map(o=>({value:o.value.slice(6),label:o.textContent})).filter(o=>!o.value.startsWith('utf-'));
  box.textContent='Checking selected files…';const lines=[];
  for(const file of files.slice(0,20)){
   if(file.size>8000000){lines.push(`${file.name}: too large to check (limit 8 MB).`);continue;}
   try{
    const buffer=await file.arrayBuffer();if(id!==generation)return;
    const result=assessCorpusEncoding(buffer,candidates);let advice;
    if(result.kind==='unsupported')advice='UTF-32 byte-order mark detected; convert a copy to UTF-8.';
    else if(result.kind==='bom')advice=`${result.encoding} byte-order mark detected. The default option detects it.`;
    else if(result.kind==='invalidbom')advice='UTF-16 byte-order mark detected, but the file could not be decoded. Check whether it is damaged or incomplete.';
    else if(result.kind==='ascii')advice='ASCII text: UTF-8 is a good choice, though many encodings produce the same text.';
    else if(result.kind==='utf8')advice='Valid UTF-8: recommend the UTF-8 option; check the preview.';
    else advice=result.candidates.length?`Not UTF-8. Possible encodings include ${result.candidates.map(c=>c.label).join(', ')}. These are possibilities, not a reliable ranking; choose the original encoding and inspect the preview.`:'Could not identify a supported encoding. Check the file source or convert a copy to UTF-8.';
    let preview='';try{preview=decodeCorpusText(buffer,select.value).text.replace(/\s+/g,' ').slice(0,160);if(preview)preview=` Preview with selected option: ${preview}`;}catch(_){}
    lines.push(`${file.name}: ${advice}${preview}`);
   }catch(_){lines.push(`${file.name}: Could not read the file.`);}
  }
  if(id!==generation)return;if(files.length>20)lines.push(`Checked the first 20 of ${files.length} files; others may use different encodings.`);
  box.replaceChildren(...lines.map(line=>{const p=document.createElement('p');p.textContent=line;return p;}));
 }
 input.addEventListener('change',update);select.addEventListener('change',update);
}
if(typeof document!=='undefined')document.addEventListener('DOMContentLoaded',()=>{
 initialiseEncodingAdvice('filesA','filesEncoding','filesEncodingAdvice');
 initialiseEncodingAdvice('filesB','filesEncoding','filesBEncodingAdvice');
 initialiseEncodingAdvice('addFiles','addFilesEncoding','addFilesEncodingAdvice');
 initialiseEncodingAdvice('learnerFiles','learnerEncoding','learnerEncodingAdvice');
});
if(typeof module!=='undefined'&&module.exports)module.exports={decodeCorpusText,assessCorpusEncoding};
