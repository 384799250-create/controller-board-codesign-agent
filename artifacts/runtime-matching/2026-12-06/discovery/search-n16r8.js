const model='ESP32-S3-WROOM-1-N16R8';
const hits=await eda.lib_Device.searchByProperties({partNumber:model},'0819f05c4eef4c71ace90d822a990e87',undefined,undefined,100,1);
const details=[];
for(const h of hits){const d=await eda.lib_Device.get(h.uuid,h.libraryUuid);details.push({hit:h,device:d});}
return {model,hits:details};
