const {ScanGate}=require('./static/app.js'),assert=require('node:assert/strict');
const gate=new ScanGate();
assert.equal(gate.observe('A',1000),true);
assert.equal(gate.observe('A',1100),false);
assert.equal(gate.observe('',1200),false);
assert.equal(gate.observe('A',1300),false); // A short blur is not a new item.
gate.observe('',1800);
assert.equal(gate.observe('A',1900),true); // Removed and re-presented.
assert.equal(gate.observe('B',2000),true); // Mixed products, no timer delay.
assert.equal(gate.observe('A',2100),true);
for(let i=0;i<30;i++)assert.equal(gate.observe('A',2200+i*100),false);
console.log('PASS: held code, blur, re-entry, mixed codes and repeated frames');
