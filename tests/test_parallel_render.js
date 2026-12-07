'use strict';
// Exercise the actual parallel-search rendering with a small DOM stand-in.
const assert = require('assert');
const fs = require('fs');
const script = fs.readFileSync('static/library.js', 'utf8');
const start = script.indexOf('    function passage(label, filename, segments, fallback) {');
const end = script.indexOf('    parallelStatus(result.total', start);
assert(start >= 0 && end > start);
function node(tag, text) {
  return {tag, text: text || '', children: [], append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
    set textContent(value) { this.text = value; }, get textContent() { return this.text; }};
}
const document = {createElement: tag => node(tag), createTextNode: text => node('#text', text)};
const results = node('div');
const lib = id => { assert.strictEqual(id, 'parallelResults'); return results; };
const result = {alignment_type: 'semantic', word_matching: true, results: [{
  source_file:'fr.txt', target_file:'en.txt', target:'city', reviewed:false,
  source_segments:[{text:'La ',highlight:false},{text:'ville',highlight:true}],
  target_segments:[{text:'The ',highlight:false},{text:'city',highlight:true}],
  matches:['city'], estimate_available:true,
}]};
new Function('document', 'lib', 'result', 'first', 'second', script.slice(start,end))(document,lib,result,'French','English');
assert.strictEqual(results.children.length, 1);
const card = results.children[0];
assert.strictEqual(card.children[0].children[1].tag, 'mark');
assert.strictEqual(card.children[0].children[1].text, 'ville');
assert.strictEqual(card.children[1].children[1].tag, 'mark');
assert.strictEqual(card.children[1].children[1].text, 'city');
assert.strictEqual(card.children[3].text, 'Suggested correspondence: city');
console.log('Parallel search renders source and target highlights.');
