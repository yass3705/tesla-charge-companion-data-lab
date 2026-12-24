import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
// The identity and compiler modules live in the pinned issuer closure: load only the pure registry rule here.
const code=readFileSync(new URL('../scripts/ev_fr_national_operator_alias.mjs',import.meta.url),'utf8');
const pure=code.slice(code.indexOf('const n='),code.indexOf('const types=')).replaceAll('export ','');
const {operatorAlias}=await import('data:text/javascript,'+encodeURIComponent(pure+'export {operatorAlias};'));
const admitted=[
 ['Lidl','LIDL FRANCE','FR*LDL*E1','2026-12-22'],['Réseau eborn','EASYCHARGE','FREBNE1','2026-12-22'],
 ['Qwello','QWELLO GMBH | FR*QWC','FRQWCE1','2026-12-24'],['Enerstock','ENERSTOCK | FR*ENT','FRENTE1','2026-12-24'],
 ['MObiVE','CITEOS MOBILITÉ ELECTRIQUE PARIS - COGELUM IDF','FRMBIE1','2026-12-24'],['Easy Charge','EASY CHARGE | FR*ECH','FRECHE1','2026-12-24'],
 ['DRIVECO','DRIVECO PARTNER NETWORK','FRSSDE1','2026-12-24'],['Atlante','ATLANTE FRANCE','FRALDE1','2026-12-24'],
 ['Atlante','ATLANTE FRANCE','FRATLE1','2026-12-24','Recharge','Suspendu'],['Révéo Charge','REVEO SYADEN | FR*RVE','FRRVEE1','2026-12-24','Commun','Actif'],
 ['Road','ROAD | FR*EFL','FREFLE1','2026-12-24','Commun','Actif']];
test('registered pairs keep their own registry date and real registration type and status',()=>{
 for(const [a,b,id,day,type='Recharge',status='Actif'] of admitted){const x=operatorAlias(a,b,[id]);assert(x,a);
  assert.deepEqual([x.registryObserved,x.registrationType,x.registrationStatus,x.sourceLabel,x.nationalLabel],[day,type,status,a,b]);}
});
test('another prefix, another label, a mixed site or an incomplete identifier is refused',()=>{
 for(const [a,b,id] of admitted){
  for(const ids of [['FRONEE1'],[id,'FRONEE1'],['1'],[]])assert.equal(operatorAlias(a,b,ids),null);
  assert.equal(operatorAlias('Autre',b,[id]),null);assert.equal(operatorAlias(a,'AUTRE',[id]),null);}
});
test('suspended, unpaid or uncorroborated registrations without an authorised exception stay out',()=>{
 for(const [a,b,id] of [['reev','REEV GMBH','FRONEE1'],['ChargeGuru','CHARGEPOINT AUSTRIA GMBH | FR*CG0','FRCG0E1'],
  ['Shell Ubitricity','SHELL RECHARGE','FRUBIE1'],['IE Charge','NW IECHARGE','FRIENE1'],['Révéo Charge','REVEO SYADEN | FR*RVE','FRATLE1'],
  ['Carrefour Energies','ALLEGO','FRALLE1'],['MobilyGreen','PARERA MOBILITE | FR*MW1','FRMW1E1'],['Oreve','OBORNES','FRORVE1']])assert.equal(operatorAlias(a,b,[id]),null,a);
});
