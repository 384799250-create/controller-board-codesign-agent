// Python prefixes `request` and optional `cached`; this operation creates no project.
const family=request.family, model=request.model;
const audit={searches:[],rejected:[],cache:'miss'};
async function inspect(raw) {
  const d=familyDevice(raw,model,family);
  const symbol=await eda.lib_Symbol.getGeometry(d.symbol.uuid,d.symbol.libraryUuid);
  const pins=validateFamilySymbol(symbol,family);
  const footprint=await eda.lib_Footprint.getGeometry(d.footprint.uuid,d.footprint.libraryUuid);
  if (JSON.stringify(footprintSignature(footprint))!==JSON.stringify(family.footprint_geometry))
    throw new Error('FAMILY_FOOTPRINT_GEOMETRY');
  return {model,device:raw,symbol,footprint,
    expected:{lcsc_id:d.property.supplierId,name:d.name,manufacturer_part:model,
      symbol_uuid:d.symbol.uuid,footprint_uuid:d.footprint.uuid,device_uuid:d.uuid,library_uuid:d.libraryUuid,pins}};
}
if (cached) {
  try {
    if (cached.model!==model || cached.profile_sha256!==family.profile_sha256) throw new Error('CACHE_PROFILE_MISMATCH');
    const d=await eda.lib_Device.get(cached.expected.device_uuid,cached.expected.library_uuid);
    pinnedDevice(d,cached.expected);
    const match=await inspect(d);
    audit.cache='revalidated';
    return {status:'matched',source:'cache_revalidated',audit,...match};
  } catch (error) {
    audit.cache='invalidated';
    audit.rejected.push({stage:'cache',reason:String(error.message||error)});
  }
}
async function search(method) {
  const hits=[];
  for(let page=1;page<=5;page++) {
    const rows=method==='properties'
      ?await eda.lib_Device.searchByProperties({partNumber:model},family.trusted_library_uuid,undefined,undefined,100,page)
      :await eda.lib_Device.search(model,family.trusted_library_uuid,undefined,undefined,100,page);
    if(!Array.isArray(rows))throw new Error('LIBRARY_SEARCH_SHAPE');
    audit.searches.push({method,page,count:rows.length});hits.push(...rows);
    if(rows.length<100)return hits;
  }
  throw new Error('LIBRARY_SEARCH_INCOMPLETE');
}
const visited=new Set();
async function evaluate(hits) {
  const matches=[];
  for(const h of hits) {
    const id=h.libraryUuid+':'+h.uuid;
    if(visited.has(id))continue;
    visited.add(id);
    try {
      const raw=await eda.lib_Device.get(h.uuid,h.libraryUuid);
      matches.push(await inspect(raw));
    } catch(error) {
      audit.rejected.push({stage:'candidate',uuid:h.uuid,libraryUuid:h.libraryUuid,reason:String(error.message||error)});
    }
  }
  return matches;
}
const hits=[];
try { hits.push(...await search('properties')); }
catch(error){
  if(String(error.message||error).includes('LIBRARY_SEARCH_INCOMPLETE'))throw error;
  audit.rejected.push({stage:'properties',reason:String(error.message||error)});
}
hits.push(...await search('keyword'));
const matches=await evaluate(hits);
if(matches.length!==1)throw new Error((matches.length?'LIBRARY_AMBIGUOUS: ':'LIBRARY_NO_VERIFIED_MATCH: ')+
  JSON.stringify({model,matches:matches.map(m=>m.expected),audit}));
return {status:'matched',source:'live_search',audit,...matches[0]};
