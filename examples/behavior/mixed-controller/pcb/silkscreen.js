const t=await eda.dmt_EditorControl.openDocument(__CLI__.args.pcbId);await eda.dmt_EditorControl.waitForDocumentReady(t);
const labels=[];async function text(x,y,value,size=40){const s=await eda.pcb_PrimitiveString.create(3,x,y,value,'default',size,5,5,0,false,0,false,false);if(!s)throw new Error('Text failed');labels.push({id:s.getState_PrimitiveId(),x,y,text:value});}
for(const [x,v]of [[200,'3V3'],[300,'GND'],[400,'EN'],[500,'BOOT'],[850,'OUT1'],[950,'OUT2'],[1050,'OUT3'],[1150,'OUT4'],[1550,'3V3'],[1650,'GND'],[1750,'TX'],[1850,'RX']])await text(x,-1010,v,30);
await text(1000,-300,'MIXED CTRL R0.1',55);await text(1000,-400,'3.3V ONLY - HIGH Z OUTPUTS',38);await text(1000,-480,'UART0 115200 8N1',38);
await eda.pcb_Document.save();return {labels,drc:await eda.pcb_Drc.checkDetailed({includeGroups:true})};
