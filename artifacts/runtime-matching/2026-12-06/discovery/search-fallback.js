const model='ESP32-S3-WROOM-1-N16R8';
const hits=await eda.lib_Device.search(model,'0819f05c4eef4c71ace90d822a990e87',undefined,undefined,100,1);
const details=[];
for(const h of hits){const d=await eda.lib_Device.get(h.uuid,h.libraryUuid);details.push({hit:h,device:d});}
return {model,hits:details,referenceFootprint:await eda.lib_Footprint.getGeometry('bacdc9b3530d4b9ca5f35adac008b474','0819f05c4eef4c71ace90d822a990e87')};
