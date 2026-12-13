await new Promise(r=>setTimeout(r,2350));
const out={};for(const model of ['LM75BD,118','TMP75AIDR','0603WAF4701T5E','ESP32-S3-DevKitC-1-N16R8']){ const hits=await eda.lib_Device.searchByProperties({partNumber:model},'0819f05c4eef4c71ace90d822a990e87',undefined,undefined,50,1);out[model]=hits.map(h=>[h.name,h.uuid,h.property?.supplierId,h.property?.manufacturerId,h.libraryUuid]);}return out;
