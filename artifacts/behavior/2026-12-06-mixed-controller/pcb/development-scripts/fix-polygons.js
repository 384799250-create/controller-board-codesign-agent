const a=__CLI__.args;const rectangle=(x,y,w,h)=>eda.pcb_MathPolygon.createPolygon([x,-y,'L',x+w,-y,x+w,-(y+h),x,-(y+h),x,-y]);
await eda.pcb_PrimitivePolyline.modify(a.outlineId,{polygon:rectangle(0,-1100,2000,1800)});
const pours=await eda.pcb_PrimitivePour.getAll();const centers=[];
for(const p of pours){p.setState_ComplexPolygon(rectangle(20,-1080,1960,1760));await p.done();}
await eda.pcb_Document.save();const rebuilt=await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
for(const p of await eda.pcb_PrimitivePour.getAll())centers.push(await p.getState_ComplexPolygon().getCenter());
await eda.pcb_Document.save();return {rebuilt:rebuilt.length,centers,drc:await eda.pcb_Drc.checkDetailed({includeGroups:true}),ratlines:await eda.pcb_Document.getRatlines()};
