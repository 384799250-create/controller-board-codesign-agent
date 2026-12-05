const uuid = await eda.dmt_Project.createProject(
  'Codesign CLI Capability Probe 20261205',
  'codesign-cli-probe-20261205-' + Date.now(),
  undefined, undefined,
  'Independent disposable CLI capability validation; not a product hardware design.',
  undefined, 'eprj3'
);
if (!uuid) throw new Error('Project creation returned no identity');
if (!(await eda.dmt_Project.openProject(uuid))) throw new Error('Project open failed');
if (!(await eda.dmt_Project.waitForReady(uuid))) throw new Error('Project readiness failed');
const schematicId = await eda.dmt_Schematic.createSchematic();
if (!schematicId) throw new Error('Schematic creation failed');
if (!(await eda.dmt_Project.waitForReady(uuid))) throw new Error('Schematic tree readiness failed');
return {project:await eda.dmt_Project.getCurrentProjectInfo(),schematic:await eda.dmt_Schematic.getSchematicInfo(schematicId)};
