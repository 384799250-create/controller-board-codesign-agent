"""Prepare a JLC BOM from native EDA exports and reviewed public catalog facts.

This local adapter does not upload files, reserve stock, place orders or claim
that an authenticated website matched the prepared BOM.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

FIELDS = ['Comment', 'Designator', 'Footprint', '嘉立创元件编号']


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_table(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle, delimiter='\t'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(bom_path, placement_path, catalog_path, output):
    require(not output.exists(), 'Output already exists; refusing overwrite')
    native = load_table(bom_path)
    placements = load_table(placement_path)
    catalog = json.loads(catalog_path.read_text(encoding='utf-8-sig'))
    require(catalog.get('kind') == 'actual_public_browser_observation', 'Reviewed catalog observation required')
    items = catalog['items']
    lookup = {row['code']: row for row in items}
    require(len(lookup) == len(items), 'Duplicate catalog C number')
    require(native and placements, 'Empty native BOM or placement')
    by_ref = {}
    for row in placements:
        ref = row['Designator']
        require(ref not in by_ref, 'Duplicate placement designator: ' + ref)
        require(row['SMD'] in ('Yes', 'No'), 'Unknown assembly group: ' + ref)
        require(row['Layer'] == 'T', 'This adapter is validated for top-side case only')
        # Reject an unexpected unit rather than relabeling it as millimeters.
        for field in ('Mid X', 'Mid Y'):
            require(re.fullmatch(r'-?\d+(?:\.\d+)?mm', row[field]) is not None, 'Expected explicit mm coordinate: ' + ref)
        by_ref[ref] = row
    groups = {'all': [], 'smd': [], 'tht': []}
    mappings, seen, standard = [], set(), False
    for row in native:
        refs = row['Designator'].split(',')
        require(all(re.fullmatch(r'[A-Za-z]+\d+(?:_\d+)*', ref) for ref in refs), 'Invalid designator list')
        require(len(refs) == len(set(refs)) and not seen.intersection(refs), 'Duplicate BOM designator')
        require(len(refs) <= 200 and len(row['Designator']) <= 600, 'Official designator row limit exceeded')
        require(str(len(refs)) == row['Quantity'], 'BOM quantity differs from designator count')
        seen.update(refs)
        code, model = row['Supplier Part'], row['Manufacturer Part']
        require(re.fullmatch(r'C\d+', code) is not None and code in lookup, 'Unreviewed C number: ' + code)
        fact = lookup[code]
        require(model and model == fact['model'], 'Exact manufacturer model/C number mismatch: ' + code)
        require(fact['package'] and fact['observed_at_utc'] and fact['url'].startswith('https://www.jlc-smt.com/'), 'Incomplete public catalog evidence: ' + code)
        require(all(ref in by_ref for ref in refs), 'BOM designator lacks placement')
        mapped = dict(zip(FIELDS, [model, ','.join(refs), fact['package'], code]))
        groups['all'].append(mapped)
        for kind, flag in [('smd', 'Yes'), ('tht', 'No')]:
            selected = [ref for ref in refs if by_ref[ref]['SMD'] == flag]
            if selected:
                groups[kind].append({**mapped, 'Designator': ','.join(selected)})
                if kind == 'smd' and fact['standard_only']:
                    standard = True
        mappings.append(dict(code=code,designators=refs,quantity_per_board=len(refs),original_comment=row['Comment'],prepared_comment=model,original_cad_footprint=row['Footprint'],prepared_catalog_footprint=fact['package'],catalog_observed_at_utc=fact['observed_at_utc']))
    require(seen == set(by_ref), 'Placement has extra or missing BOM designators')
    output.mkdir(parents=True, exist_ok=False)
    for kind, rows in groups.items():
        with (output / ('bom-' + kind + '.csv')).open('w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        # The authenticated BOM-stock entry parsed the labeled CSV header as a
        # seventh component, both with and without a UTF-8 signature. Keep the
        # labeled review copy, and provide a separate headerless entry file.
        # Column order stays identical; this is not a generic SMT-order format.
        with (output / ('bom-stock-' + kind + '.csv')).open('w', encoding='utf-8', newline='') as handle:
            csv.DictWriter(handle, fieldnames=FIELDS).writerows(rows)
    cpl_columns = ['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation']
    for kind, flag in [('smd', 'Yes'), ('tht', 'No')]:
        with (output / ('placement-' + kind + '.csv')).open('w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=cpl_columns)
            writer.writeheader()
            for row in placements:
                if row['SMD'] == flag:
                    writer.writerow({'Designator': row['Designator'], 'Mid X': row['Mid X'].removesuffix('mm'), 'Mid Y': row['Mid Y'].removesuffix('mm'), 'Layer': 'Top', 'Rotation': row['Rotation']})
    report = dict(status='local_import_files_prepared',source_files_sha256={str(bom_path):sha(bom_path),str(placement_path):sha(placement_path),str(catalog_path):sha(catalog_path)},bom_fields=FIELDS,quantity_basis='One PCB; inferred from explicit designators, not quantity ordered',components_per_board=len(seen),smd_components=sum(row['SMD']=='Yes' for row in placements),tht_components=sum(row['SMD']=='No' for row in placements),recommended_smt_service='standard' if standard else 'verify_with_service',reason='At least one selected SMD part is marked standard-only in observed public catalog' if standard else 'No standard-only label recorded; not a guarantee of economy eligibility',mappings=mappings,checks=dict(local_model_c_number_pairing='passed',local_bom_cpl_designator_pairing='passed',coordinates='mm; signed coordinates and rotations retained; no origin translation',public_catalog='recorded exact match; stock/price can change',official_template_download='not_checked_by_local_adapter; see browser evidence',authenticated_upload='not_run',online_bom_match='not_run',placement_preview='not_run',supplier_dfm='not_run',orders='not_run',physical_test='not_run'))
    report['output_files_sha256']={p.name:sha(p)for p in sorted(output.iterdir())if p.is_file()}
    report['bom_stock_import'] = dict(files=['bom-stock-' + kind + '.csv' for kind in groups], header=False, encoding='UTF-8 without signature', column_order=FIELDS, scope='JLC BOM-stock entry only; verify all rows after import; labeled bom-*.csv retained for review')
    (output/'preparation-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bom',type=Path,required=True)
    parser.add_argument('--placement',type=Path,required=True)
    parser.add_argument('--catalog-check',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        result=prepare(args.bom,args.placement,args.catalog_check,args.output)
        print(json.dumps({k:result[k]for k in ('status','components_per_board','smd_components','tht_components','recommended_smt_service','checks')},ensure_ascii=True,indent=2))
    except (OSError,ValueError,KeyError,TypeError) as error:
        parser.exit(1,str(error)+'\n')
