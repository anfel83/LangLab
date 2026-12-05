'use strict';
// Conservative offline hints; shared scripts alone do not identify a language.
function detectCorpusLanguage(text){
 const normal=text.normalize('NFC').toLowerCase(), tokens=normal.match(/[\p{L}\p{M}]+/gu)||[];
 if(tokens.length<3)return {code:'und',reason:'Too little text to identify the language.'};
 const joined=tokens.join(' ');
 if(/[\u3040-\u30ff]/u.test(joined))return {code:'ja',reason:'Japanese kana detected; verify the result.'};
 if(/[\uac00-\ud7af]/u.test(joined))return {code:'ko',reason:'Hangul detected; verify the result.'};
 const words={
  ar:'في من إلى على التي الذي هذا هذه كان كانت مع عن على أن و من ثم لم هي هو',
  fa:'است در که به از این برای با را یک می های بود آن',
  ur:'ہے کے کی کا میں اور سے کو یہ وہ ایک نہیں تھے',
  en:'the and of to in is it that for with was were this are as be on a',
  fr:'le la les des de du et dans une un est que pour sur avec au sont était',
  de:'der die das und ist ein eine den dem von zu mit im auf für nicht war',
  es:'el la los las de del que y en un una es por para con se estaba',
  pt:'o a os as de do da que e em um uma para com não por estava',
  it:'il lo la gli le di del che e in un una per con non era sono',
  ru:'и в не на что с как это по для из он она был есть',
  uk:'і в на не що з це для до як за він вона було',
 };
 const sets=Object.fromEntries(Object.entries(words).map(([k,v])=>[k,new Set(v.split(' '))]));
 const ranked=Object.entries(sets).map(([code,set])=>({code,score:tokens.reduce((n,t)=>{if(!set.has(t))return n;const shared=Object.values(sets).filter(other=>other.has(t)).length;return n+(shared===1?2:0.25);},0)})).sort((a,b)=>b.score-a.score);
 const first=ranked[0],second=ranked[1];
 if(first.score>=3&&first.score>=second.score*1.5&&first.score-second.score>=2)return {code:first.code,reason:'Estimated from common words; verify the result.'};
 return {code:'und',reason:'Language uncertain or mixed; choose the language if you know it.'};
}
if(typeof module!=='undefined'&&module.exports)module.exports={detectCorpusLanguage};
