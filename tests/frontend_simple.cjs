// Run with: node tests/frontend_simple.cjs
// Tests the generated report HTML with a minimal fake DOM; no browser/network needed.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {
    innerHTML: '', textContent: '', value: '', disabled: false,
    addEventListener() {}, requestSubmit() {},
    classList: { add() {}, remove() {}, toggle() {} }
  });
  return elements.get(id);
}
const context = vm.createContext({
  document: { getElementById: element, querySelectorAll: () => [] },
  window: { scrollTo() {} },
  fetch: async () => ({ ok: true, json: async () => ({}) }),
  setTimeout() { return 1; }, clearTimeout() {}, console
});
vm.runInContext(fs.readFileSync('static/app.js', 'utf8'), context);
const report = {
  repo: {full_name:'demo/example',url:'https://github.com/demo/example',stars:9,description:'Video editing example'},
  quality_score:65,purpose_fit_score:83,purpose:'edit videos', ai_used:true,
  signals: {breakdown:{documentation:8},license:'MIT'},
  review: {verdict:'Worth trying',summary:'A project',pros:['Some features'],cons:['Some limits'],risks:['Check it'],fit_for_purpose:'Maybe',recommendation:'Test it',
    simple_explanation:{what_it_does:'It puts clips together.',everyday_example:'Like assembling blocks.', benefits:['Useful for small films'],risks:['Learning takes practice'],bottom_line:'Try it first.'}},
  alternatives:[],disclaimer:'Not an audit.'
};
context.reportForTest = report;
vm.runInContext('renderReport(reportForTest)', context);
const html = element('report-output').innerHTML;
assert.match(html, /Explain it better/);
assert.match(html, /It puts clips together\./);
assert.match(html, /Useful for small films/);
assert.match(html, /Learning takes practice/);
assert.match(html, /Try it first\./);
assert.match(html, /Repository Quality/);
assert.match(html, /Purpose Compatibility/);

// Old saved reports should still render a clear placeholder.
context.reportForTest = {...report, review: {...report.review, simple_explanation: undefined}};
vm.runInContext('renderReport(reportForTest)', context);
assert.match(element('report-output').innerHTML, /created before plain-language explanations were added/);

// Text from repositories should be escaped before insertion in the page.
context.reportForTest = {...report, review: {...report.review, simple_explanation: {...report.review.simple_explanation, what_it_does:'<script>alert(1)</script>'}}};
vm.runInContext('renderReport(reportForTest)', context);
assert.match(element('report-output').innerHTML, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
console.log('Frontend report tests passed (new, old, HTML escaping).');
