"""Create small, local XLSX exports without an additional dependency."""
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape
import math
import re
from engine import InputError


def workbook(sheets):
    if not isinstance(sheets, list) or not 1 <= len(sheets) <= 5:
        raise InputError('Provide one to five sheets.')
    output = BytesIO()
    clean = lambda v: re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]', '', str(v))[:32767]
    with ZipFile(output, 'w', ZIP_DEFLATED) as z:
        parts = []
        relations = []
        for i, sheet in enumerate(sheets, 1):
            name, rows = sheet.get('name'), sheet.get('rows')
            if not isinstance(name, str) or not name or len(name) > 31 or re.search(r'[\[\]:*?/\\]', name):
                raise InputError('Invalid sheet name.')
            if not isinstance(rows, list) or len(rows) > 100000 or any(not isinstance(row, list) or len(row) > 100 for row in rows):
                raise InputError('Spreadsheet exceeds the export limits.')
            parts.append(f'<sheet name="{escape(name, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>')
            relations.append(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>')
            xml = ['<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
            for row in rows:
                xml.append('<row>')
                for value in row:
                    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                        xml.append(f'<c t="n"><v>{value}</v></c>')
                    else:
                        text = '' if value is None else clean(value)
                        xml.append(f'<c t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>')
                xml.append('</row>')
            xml.append('</sheetData></worksheet>')
            z.writestr(f'xl/worksheets/sheet{i}.xml', ''.join(xml))
        z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>' + ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,len(sheets)+1)) + '</Types>')
        z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+''.join(parts)+'</sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(relations)+'</Relationships>')
    return output.getvalue()
