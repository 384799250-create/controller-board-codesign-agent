const a=__CLI__.args;
const tab=await eda.dmt_EditorControl.openDocument(a.pageId);
if(!tab||!(await eda.dmt_EditorControl.waitForDocumentReady(tab)))throw new Error('Reopened page not ready');
const consistency=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000});
if(!consistency.ok)throw new Error('Reopened model not consistent');
const netlist=JSON.parse(await eda.sch_Netlist.getNetlist('JLCEDA'));
const actualNets={};
const partIdentities=Object.values(netlist.components).map(c=>({designator:c.props.Designator,
  lcsc_id:c.props['Supplier Part'],manufacturer_part:c.props['Manufacturer Part']}));
for(const c of Object.values(netlist.components))for(const [n,p]of Object.entries(c.pinInfoMap))if(p.net)(actualNets[p.net]||=[]).push(c.props.Designator+'.'+n);
const drc=await eda.sch_Drc.check(true,false,true);
const passed=await eda.sch_Drc.check(true,false,false);
return {actualNets,drc,passed,consistency,partIdentities,componentCount:Object.keys(netlist.components).length};
