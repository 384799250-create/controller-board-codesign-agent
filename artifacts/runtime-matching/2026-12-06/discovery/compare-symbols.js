const s=await eda.lib_Symbol.getGeometry('ab6d2b3511b74d39abd52c51ea67bd67','0819f05c4eef4c71ace90d822a990e87');
const r=await eda.lib_Symbol.getGeometry('0f5b8bcd233d4b90baae01db6ffbd66d','0819f05c4eef4c71ace90d822a990e87');
return {selected:s,reference:r};
