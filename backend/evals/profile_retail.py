"""Optional public UCI Online Retail profile. No workbook, buyer ID or address is persisted.
Chen, D. (2015). https://doi.org/10.24432/C5BW33 (CC BY 4.0).
Run explicitly to download the public workbook into RAM. Not imported by the service.
"""
import xml.etree.ElementTree as ET
from collections import defaultdict
from zipfile import ZipFile
import urllib.request, io
from statistics import median
url="https://archive.ics.uci.edu/static/public/352/online+retail.zip"
with urllib.request.urlopen(url, timeout=60) as resp, ZipFile(io.BytesIO(resp.read())) as z:
    source=io.BytesIO(z.read(next(f for f in z.namelist() if f.lower().endswith(".xlsx"))))
ns="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
docs=defaultdict(set)
with ZipFile(source) as file:
    strings=["".join(n.itertext()) for n in ET.fromstring(file.read("xl/sharedStrings.xml"))]
    def value(c):
        v=c.findtext(ns+"v")
        return strings[int(v)] if c.get('t')=='s' else v
    n=0
    for _,row in ET.iterparse(file.open("xl/worksheets/sheet1.xml")):
        if row.tag!=ns+"row" or row.get('r')=='1': continue
        inv,sku=map(value,row[:2])
        if inv and sku:
            docs[inv].add(sku)
            n+=1
        row.clear()
print("lines",n)
for cancel in [False, True]:
    counts=[len(items) for invoice, items in docs.items() if invoice.upper().startswith("C")==cancel]
    print("cancellation",cancel,"invoices",len(counts),"multi_sku",sum(v>=2 for v in counts),"median_skus",median(counts))
