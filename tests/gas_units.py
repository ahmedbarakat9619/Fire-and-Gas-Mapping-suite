"""Synthetic plot plans of eight gas plant units, for the tests: an item a row, with its tag and its name on two lines of text.
Nothing here comes from a real project."""
# ruff: noqa
import ezdxf
# (shape, x, y, L|D, W, tag, name, expected eq_type)
PV="Pressure vessel/reactor"; COL="Column/tower/contactor"; HX="Shell & tube heat exchanger"; FF="Air-cooled heat exchanger"; PU="Centrifugal pump"; CO="Compressor/expander"; FH="Fired heater"; TK="Atmospheric storage tank"; PL="Pig launcher/receiver"; MF="Piping manifold"; SU="Sump/sump pump"; LP="LP storage tank"
U={
"inlet":[("r",3,3,9,1.2,"PR-101","PIG RECEIVER",PL),("h",16,3,14,3,"V-100","SLUG CATCHER",PV),("h",16,12,8,2.6,"V-101","INLET SEPARATOR",PV),("h",28,12,8,2.6,"V-105","3 PHASE SEPARATOR",PV),("r",4,12,5,1.2,"F-101","INLET FILTER SEPARATOR",PV),("r",4,20,6,2.4,"H-101","WATER BATH HEATER",FH),("h",16,20,6,2,"V-104","PRODUCED WATER FLASH DRUM",PV),("r",27,20,2,1,"P-101A","CONDENSATE PUMP",PU),("r",31,20,2,1,"P-101B","CONDENSATE PUMP",PU),("c",36,21,2.0,0,"C-201","CONDENSATE STABILISER",COL)],
"amine":[("c",5,5,2.4,0,"C-301","AMINE CONTACTOR",COL),("c",12,5,2.0,0,"C-302","AMINE REGENERATOR",COL),("h",18,4,7,2.4,"V-302","AMINE FLASH DRUM",PV),("r",28,4,6,1.2,"E-301","LEAN/RICH EXCHANGER",HX),("r",28,9,5,1.4,"E-302","AMINE REBOILER",HX),("r",4,12,9,4,"E-303","LEAN AMINE AIR COOLER",FF),("r",18,12,2,1,"P-301A","LEAN AMINE PUMP",PU),("r",22,12,2,1,"P-301B","LEAN AMINE PUMP",PU),("h",28,14,4,1.6,"V-303","REFLUX DRUM",PV),("c",38,8,5,0,"TK-301","AMINE STORAGE TANK",TK)],
"dehy":[("c",5,5,2.0,0,"C-401","TEG CONTACTOR",COL),("c",12,5,2.4,0,"V-402A","MOLECULAR SIEVE ADSORBER",PV),("c",16,5,2.4,0,"V-402B","MOLECULAR SIEVE ADSORBER",PV),("r",22,4,8,3.5,"X-401","GLYCOL REGENERATION PACKAGE",PV),("r",4,12,5,2.5,"H-402","REGENERATION GAS HEATER",FH),("c",13,13,1.8,0,"V-403","MERCURY GUARD BED",PV),("r",18,12,4,1.2,"F-401","DUST FILTER",PV),("h",25,12,5,1.8,"V-401","GLYCOL FLASH DRUM",PV)],
"ngl":[("r",4,3,8,4,"E-501","COLD BOX",HX),("r",16,3,5,2.5,"K-501","TURBO-EXPANDER / RECOMPRESSOR",CO),("c",26,5,3,0,"T-501","DEMETHANISER",COL),("c",32,5,2.4,0,"T-502","DEETHANISER",COL),("c",38,5,2.2,0,"T-503","DEPROPANISER",COL),("c",44,5,2,0,"T-504","DEBUTANISER",COL),("h",5,12,6,2.4,"V-501","COLD SEPARATOR",PV),("h",15,12,5,2,"V-503","REFLUX DRUM",PV),("r",24,12,5,1.2,"E-502","PROPANE CHILLER",HX),("r",33,12,6,3,"K-502","PROPANE REFRIGERANT COMPRESSOR",CO),("r",5,19,2,1,"P-501A","REFLUX PUMP",PU),("r",9,19,2,1,"P-501B","REFLUX PUMP",PU),("r",16,18,10,4,"E-505","AIR COOLER",FF)],
"comp":[("r",4,4,9,4,"K-601A","SALES GAS COMPRESSOR",CO),("r",16,4,9,4,"K-601B","SALES GAS COMPRESSOR",CO),("c",6,13,1.8,0,"V-601A","SUCTION SCRUBBER",PV),("c",18,13,1.8,0,"V-601B","SUCTION SCRUBBER",PV),("c",11,13,1.5,0,"V-602A","DISCHARGE SCRUBBER",PV),("r",28,3,9,5,"E-601","DISCHARGE COOLER",FF),("r",28,12,6,3,"X-601","LUBE OIL SKID",PV),("r",38,12,5,2,"X-602","FUEL GAS SKID",PV),("r",4,19,6,3,"G-601","GAS ENGINE GENERATOR",CO)],
"lpg":[("c",10,10,14,0,"T-701","LPG SPHERE",LP),("c",30,10,14,0,"T-702","LPG SPHERE",LP),("r",42,3,20,3.2,"V-701","BUTANE BULLET",PV),("r",42,9,20,3.2,"V-702","MOUNDED LPG VESSEL",PV),("r",44,18,2,1,"P-701A","LPG LOADING PUMP",PU),("r",48,18,2,1,"P-701B","LPG LOADING PUMP",PU),("r",54,17,4,2.5,"K-701","VAPOUR RETURN COMPRESSOR",CO),("r",8,28,3,1,"LA-701","LPG TRUCK LOADING ARM",MF),("r",18,28,3,1,"LA-702","LPG TRUCK LOADING ARM",MF),("r",28,28,3,1.5,"X-701","ODORANT INJECTION SKID",PV)],
"flare":[("h",4,4,9,3,"V-801","HP FLARE KO DRUM",PV),("r",16,4,2,1,"P-801A","KO DRUM PUMP",PU),("c",24,5,1.2,0,"FL-801","FLARE STACK",None),("c",30,5,2,0,"V-802","WATER SEAL DRUM",PV),("h",4,12,6,2.2,"V-803","CLOSED DRAIN DRUM",SU),("r",15,12,8,3.5,"X-801","FLARE GAS RECOVERY PACKAGE",PV)],
"sru":[("h",4,4,5,2,"V-901","ACID GAS KO DRUM",PV),("r",13,4,7,2.6,"F-901","REACTION FURNACE",FH),("r",22,4,6,2.4,"B-901","WASTE HEAT BOILER",FH),("r",31,4,6,1.6,"E-901","SULPHUR CONDENSER",HX),("r",4,11,8,3,"R-901","CLAUS CONVERTER",PV),("r",16,11,6,4,"TK-901","SULPHUR PIT",SU),("c",27,13,2,0,"C-902","TAIL GAS ABSORBER",COL),("c",33,13,1.8,0,"C-903","SOUR WATER STRIPPER",COL),("r",4,18,5,2.4,"F-902","TAIL GAS INCINERATOR",FH),("r",14,18,3,2,"K-901","AIR BLOWER",None)],
}
FL=dict(inlet=("Natural gas",70,30,0),amine=("Sour gas",70,40,20000),dehy=("Natural gas",70,35,0),ngl=("Ethane",30,-30,0),comp=("Natural gas",70,60,0),lpg=("LPG",10,35,0),flare=("Natural gas",2,40,0),sru=("H2S",0.6,120,700000))
def make(u,path,only=None,name=True,pipes=True,layers=None):
    d=ezdxf.new("R2010",setup=True); d.header["$INSUNITS"]=4; m=d.modelspace(); k=1000
    ly=dict(eq="EQUIPMENT",pipe="PIPING",txt="TEXT"); ly.update(layers or {})
    for l in ly.values():
        if l not in d.layers: d.layers.add(l)
    E=U[u]; mids=[]
    for s,x,y,L,W,tag,nm,_ in E:
        a=dict(layer=ly["eq"])
        if s=="c": m.add_circle((x*k,y*k),L/2*k,dxfattribs=a); cx,cy=x,y; b=(x-L/2,y-L/2,x+L/2,y+L/2)
        else:
            if s=="h":
                r=W/2; m.add_lwpolyline([((x+r)*k,y*k,0),((x+L-r)*k,y*k,.4),((x+L-r)*k,(y+W)*k,0),((x+r)*k,(y+W)*k,.4)],format="xyb",close=True,dxfattribs=a)
            else: m.add_lwpolyline([(x*k,y*k),((x+L)*k,y*k),((x+L)*k,(y+W)*k),(x*k,(y+W)*k)],close=True,dxfattribs=a)
            b=(x,y,x+L,y+W); cx,cy=x+L/2,y+W/2
        mids.append((cx,cy,b))
        m.add_text(tag,height=250,dxfattribs=dict(layer=ly["txt"],insert=((b[0])*k,(b[1]-.5)*k)))
        if name: m.add_text(nm,height=250,dxfattribs=dict(layer=ly["txt"],insert=((b[0])*k,(b[1]-.95)*k)))
    if pipes:
        hw=.1095; 
        # vertical stubs up from each item to a header above everything
        top=max(b[3] for *_,b in mids)+3
        rows=sorted({round(b[3],1) for *_,b in mids})
        xs=[]
        for i,(cx,cy,b) in enumerate(mids):
            x=cx; y0=b[3]
            if any(j!=i and o[0]-.3<x<o[2]+.3 and o[1]>y0-.01 for j,(_,_,o) in enumerate(mids)): continue
            for sx in(-hw,hw): m.add_line(((x+sx)*k,y0*k),((x+sx)*k,(top-hw)*k),dxfattribs=dict(layer=ly["pipe"]))
            xs.append(x)
        for sy in(-hw,hw): m.add_line(((min(xs)-1)*k,(top+sy)*k),((max(xs)+1)*k,(top+sy)*k),dxfattribs=dict(layer=ly["pipe"]))
    d.saveas(path)
