"""Parse the published two-dimensional Bélib tariff sheet, never numeric presence alone."""
import re
import xml.etree.ElementTree as ET
from datetime import date

FR_MONTHS={"janvier":1,"février":2,"mars":3,"avril":4,"mai":5,"juin":6,"juillet":7,"août":8,"septembre":9,"octobre":10,"novembre":11,"décembre":12}
COLUMNS=("moto","flex","boost","boostPlus")
ROW_NAMES=("visitor","nonResident","day","night2000To2300","night2300To0800")
PRICE=re.compile(r"(?<![\d,.])([0-9]+(?:[,.][0-9]+)?)\s*€\s*TTC\s*/\s*(15\s*min|kWh|min|heure)\b",re.I)
def words(xml,page_index=0):
    root=ET.fromstring(xml)
    pages=[x for x in root.iter() if x.tag.rsplit("}",1)[-1]=="page"]
    if len(pages)<=page_index:raise ValueError("pdf_page_missing")
    page=pages[page_index]
    return [(e.text or "",float(e.attrib["xMin"]),float(e.attrib["xMax"]),float(e.attrib["yMin"]),float(e.attrib["yMax"])) for e in page.iter() if e.tag.rsplit("}",1)[-1]=="word"]
def lines(rows,tolerance=2.7):
    groups=[]
    for w in sorted(rows,key=lambda w:((w[3]+w[4])/2,w[1])):
        y=(w[3]+w[4])/2
        if not groups or abs(y-groups[-1][0])>tolerance:groups.append([y,[w]])
        else:groups[-1][1].append(w)
    result=[]
    for y,ws in groups:
        pos=[];text=""
        for w in sorted(ws,key=lambda w:w[1]):
            if text:text+=" "
            start=len(text);text+=w[0];pos.append((start,len(text),w))
        result.append((y,text,pos))
    return result
def headers(rows,count):
    groups=[]
    for w in sorted(rows,key=lambda w:((w[3]+w[4])/2,w[1])):
        norm=w[0].strip().upper()
        if norm not in {"MOTO","FLEX","BOOST","BOOST+"}:continue
        y=(w[3]+w[4])/2
        if not groups or abs(y-groups[-1][0])>11:groups.append([y,[w]])
        else:groups[-1][1].append(w)
    if len(groups)!=count:raise ValueError("pdf_header_count")
    result=[]
    for y,ws in groups:
        ws=sorted(ws,key=lambda w:w[1]);names=[w[0].upper() for w in ws]
        if names==["MOTO","FLEX","BOOST","BOOST"]:
            plus=[w for w in rows if w[0].strip()=="+" and abs((w[3]+w[4])/2-y)<11 and abs(w[1]-ws[3][2])<12]
            if len(plus)==1:names[-1]="BOOST+"
        if names!=["MOTO","FLEX","BOOST","BOOST+"]:raise ValueError("pdf_header_columns")
        center=[(w[1]+w[2])/2 for w in ws]
        if min(b-a for a,b in zip(center,center[1:]))<20:raise ValueError("pdf_column_width")
        result.append((y,center))
    return result
def get_date(text):
    hits=re.findall(r"en vigueur à partir du\s+(\d{1,2})\s+([a-zéûôî]+)\s+(\d{4})",text.lower())
    if len(hits)!=1 or hits[0][1] not in FR_MONTHS:raise ValueError("pdf_effective_date")
    d,m,y=hits[0];return date(int(y),FR_MONTHS[m],int(d)).isoformat()
def current_price(value):
    v=float(value.replace(",","."))
    if not 0.001<=v<=100:raise ValueError("pdf_price_range")
    return v
def matches(text,positions,pattern):
    for m in pattern.finditer(text):
        selected=[w for a,b,w in positions if a<m.end() and b>m.start()]
        if not selected:raise ValueError("pdf_price_coordinates")
        x=(min(w[1] for w in selected)+max(w[2] for w in selected))/2
        yield m,x
def column(x,centers):
    if x<centers[0]-(centers[1]-centers[0])*0.65 or x>centers[-1]+(centers[-1]-centers[-2])*0.65:
        raise ValueError("pdf_outside_tariff_columns")
    return COLUMNS[min(range(4),key=lambda i:abs(x-centers[i]))]
def one_y(ln,pattern):
    hits=[y for y,text,_ in ln if re.search(pattern,text,re.I)]
    if len(hits)!=1:raise ValueError("pdf_row_anchor")
    return hits[0]
def parse_charging(xml):
    rows=words(xml);ln=lines(rows);alltext=" ".join(x[1] for x in ln)
    # Row/column labels and explicit effective date are part of the authority.
    if not all(re.search(p,alltext,re.I) for p in (r"non\s+r[ée]sidents",r"r[ée]sidents",r"20h\s*[-–]\s*23h",r"23h\s*[-–]\s*08h")):
        raise ValueError("pdf_charging_group_labels")
    effective=get_date(alltext); groups=headers(rows,3)
    fee_matches=[]
    for y,text,pos in ln:
        hit=re.search(r"tarif de\s+([0-9]+(?:[,.][0-9]+)?)\s*€\s*TTC\s*/\s*heure\s+sera appliqu[ée]\s+apr[èe]s\s+(\d+)\s+heures de connexion",text,re.I)
        if hit:fee_matches.append((y,current_price(hit[1]),int(hit[2])))
    if len(fee_matches)!=1:raise ValueError("pdf_long_connection_fee")
    end,fee,hours=fee_matches[0]
    anchors=[one_y(ln,p) for p in (r"\bJour\b",r"20h\s*[-–]\s*23h",r"23h\s*[-–]\s*08h")]
    if not groups[0][0]<groups[1][0]<groups[2][0]<anchors[0]<anchors[1]<anchors[2]<end:
        raise ValueError("pdf_charging_row_order")
    bands=[(groups[0][0],groups[1][0],groups[0][1]),(groups[1][0],groups[2][0],groups[1][1]),
        (groups[2][0],(anchors[0]+anchors[1])/2,groups[2][1]),
        ((anchors[0]+anchors[1])/2,(anchors[1]+anchors[2])/2,groups[2][1]),
        ((anchors[1]+anchors[2])/2,end,groups[2][1])]
    result={name:{c:{} for c in COLUMNS} for name in ROW_NAMES}
    units={"kwh":"eurPerKwh","15min":"eurPer15MinConnected","min":"eurPerMinuteConnected"}
    for index,(lo,hi,centers) in enumerate(bands):
        for y,text,pos in ln:
            if not lo<y<hi:continue
            for m,x in matches(text,pos,PRICE):
                unit=re.sub(r"\s+","",m[2].lower())
                if unit not in units:raise ValueError("pdf_unexpected_cell_unit")
                cell=result[ROW_NAMES[index]][column(x,centers)];key=units[unit]
                if key in cell:raise ValueError("pdf_duplicate_cell_unit")
                cell[key]=current_price(m[1])
    for name,cells in result.items():
        for c,values in cells.items():
            wanted=({"eurPerKwh"} if name.startswith("night") else {"eurPerKwh","eurPer15MinConnected"}) if c in ("moto","flex") else ({"eurPer15MinConnected"} if c=="boost" else {"eurPerMinuteConnected"})
            if set(values)!=wanted:raise ValueError("pdf_missing_or_extra_cell")
            if name.startswith("night") and c in ("moto","flex"):values["connectedTimeComponentEur"]=0.0
    # TCC's existing Boost/Boost+ tariff profile is day-based. Reject rather
    # than lose newly differing resident-night values.
    if any(result[name][c]!=result["day"][c] for name in ROW_NAMES[3:] for c in ("boost","boostPlus")):
        raise ValueError("pdf_unsupported_boost_night_difference")
    return {"effectiveFrom":effective,"rows":result,"longConnection":{"thresholdHours":hours,"eurPerHourAfterThreshold":fee,
      "basis":"connection_time","scope":"published Belib tariff sheet; not further narrowed on sheet"}}
def parse_booking(xml):
    # The one-page official sheet is bilingual. Bind the French block by its
    # title and explicit 15-minute reservation sentence, not page-wide headers.
    rows=words(xml);ln=lines(rows)
    title=one_y(ln,r"\bTarifs de r[ée]servation\b")
    end=one_y(ln,r"La r[ée]servation bloque l['’]acc[èe]s .*? pour\s+15\s+minutes")
    if title>=end:raise ValueError("pdf_booking_scope_order")
    scoped=[w for w in rows if title<(w[3]+w[4])/2<end]
    ln=lines(scoped);alltext=" ".join(x[1] for x in ln)
    effective=get_date(alltext)
    head,=headers(scoped,1)
    result={}
    for y,text,pos in ln:
        if y<=head[0]:continue
        for m,x in matches(text,pos,re.compile(r"(?<![\d,.])([0-9]+(?:[,.][0-9]+)?)\s*€\s*TTC\b",re.I)):
            c=column(x,head[1])
            if c in result:raise ValueError("pdf_booking_duplicate")
            result[c]=current_price(m[1])
    if set(result)!=set(COLUMNS):raise ValueError("pdf_booking_cells")
    return {"effectiveFrom":effective,"blocksMinutes":15,**{c+"Eur":v for c,v in result.items()}}
