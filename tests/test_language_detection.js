'use strict';
const assert = require('assert');
const {detectCorpusLanguage} = require('../static/language.js');
const samples = {
 es: 'En la ciudad los estudiantes estudian la historia de la lengua y hablan con sus profesores para aprender en una escuela.',
 en: 'The students in the city study the history of language and speak with their teachers in a school.',
 fr: 'Les étudiants dans la ville étudient la langue et parlent avec les professeurs pour apprendre dans une école.',
 ar: 'في المدينة يدرس الطلاب اللغة في المدرسة، وكان المعلم يتحدث عن اللغة في الفصل مع الطلاب.',
};
for(const [language,text] of Object.entries(samples))assert.strictEqual(detectCorpusLanguage(text).code,language,language);
assert.strictEqual(detectCorpusLanguage('xyz qwerty zzz').code,'und');
console.log('Language detection examples and uncertainty passed');
