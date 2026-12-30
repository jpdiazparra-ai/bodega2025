const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'web/index.html'),'utf8');
function model(){
 const context=vm.createContext({Intl,Date,Map,Set,Object,Number,Array,String,Math,console,sum:(rows,key)=>rows.reduce((n,r)=>n+(Number(r[key])||0),0)});
 vm.runInContext(html.slice(html.indexOf('const BILL={'),html.indexOf('function renderMonthlyStatement(){'))+';globalThis.model={billSpaces,billCommonTenants,billSpaceOptions,buildBill,billAnalytics};',context);
 return context.model;
}
function row(month,space,tenant,canon,pending=canon){return {Mes:month+'-01',Vence:month+'-04',Bodega:space,Arrendatario:tenant,Canon:canon,'Gasto común':0,Electricidad:0,Seguridad:0,Otros:0,'Deuda inicial':0,Total:canon,Aplicado:canon-pending,'Por cobrar':pending,'A favor':0,'Pago Canon':canon-pending,'Pago Gasto común':0,'Pago Electricidad':0,'Pago Seguridad':0,'Pago Otros':0}}
function source(){return [row('2026-12','E-3','Compartido',100,30),row('2026-12','E-4','Compartido',200,40),row('2027-01','E-3','Compartido',110,80),row('2027-01','E-4','Compartido',220,160),row('2027-01','E-1','Otro',900),row('2026-11','E-4','Anterior',700)]}
test('el selector ofrece pares solo para un mismo arrendatario del mes',()=>{
 const m=model(),rows=source().filter(r=>r.Mes.startsWith('2027-01')),options=m.billSpaceOptions(rows);
 assert(options.includes('E-3|E-4'));assert(!options.includes('E-1|E-3'));
 rows.find(r=>r.Bodega==='E-4').Arrendatario='Distinto';assert(!m.billSpaceOptions(rows).includes('E-3|E-4'));
 rows.forEach(r=>r.Arrendatario='');assert(!m.billSpaceOptions(rows).some(v=>v.includes('|')));
});
test('el detalle conjunto suma cargos, aplicaciones y saldos una sola vez',()=>{
 const m=model(),s=m.buildBill('2027-01','E-3|E-4','Compartido',false,source());
 assert.equal(s.space,'E-3 + E-4');assert.equal(s.rows.length,2);assert.equal(s.total,330);assert.equal(s.pending,240);assert.equal(s.applied,90);assert.equal(s.prior,70);assert.equal(s.amountDue,240);
 assert.equal(m.buildBill('2027-01','E-4|E-3|E-3','Compartido',true,source()).amountDue,310);
 assert.equal(m.buildBill('2027-01','E-3','Compartido',false,source()).total,110);
 assert.equal(m.buildBill('2027-01','E-1|E-3','Compartido',false,source()),null);
});
test('el historial conjunto conserva solo ambas bodegas y el mismo arrendatario',()=>{
 const m=model(),rows=source(),s=m.buildBill('2027-01','E-3|E-4','Compartido',false,rows),a=m.billAnalytics(s,rows);
 assert.equal(a.history.length,2);assert.equal(a.history[0].total,300);assert.equal(a.history[1].total,330);assert.equal(a.history[1].concepts.Canon,330);assert.equal(a.concepts[0].applied,90);
});
test('no presenta como completo un aplicado que falta en una de las bodegas',()=>{
 const m=model(),rows=source();delete rows[3].Aplicado;delete rows[3]['Pago Canon'];
 const s=m.buildBill('2027-01','E-3|E-4','Compartido',false,rows);assert.equal(s.applied,null);assert.equal(m.billAnalytics(s,rows).concepts[0].applied,null);
});
test('la deuda inicial de una bodega impide volver a sumar sus saldos anteriores',()=>{
 const m=model(),rows=source();rows[2]['Deuda inicial']=100;rows[3]['Deuda inicial']=-100;
 const s=m.buildBill('2027-01','E-3|E-4','Compartido',true,rows);assert.equal(s.canInclude,false);assert.equal(s.include,false);assert.equal(s.amountDue,240);
});
test('la escala de gráficos aumenta letras y conserva el tamaño de los marcadores y los datos',()=>{
 const context=vm.createContext({});vm.runInContext(html.slice(html.indexOf('function scaleChartTypography('),html.indexOf('function plot('))+';globalThis.scale=scaleChartTypography;',context);
 const input={font:{size:10},xaxis:{tickfont:{size:9}},marker:{size:5},x:[1,2],textfont:{size:12}};
 const result=context.scale(input);assert.equal(result.font.size,12);assert(Math.abs(result.xaxis.tickfont.size-10.8)<1e-9);assert.equal(result.marker.size,5);assert.equal(result.x[1],2);assert.equal(input.font.size,10);
});
