"""Build an independent apartment from a local licensed VX Ace project.

Never upload donor scripts/data, never mutate source. Uses the donor project's
existing Marshal editing tool; only original Imago assets are generated.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys
import tempfile
import zipfile
import zlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from probes.genesis.map_contract import ROOMS,EVENTS,OX,OY,WIDTH,HEIGHT,floor_cells
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations

def png(w,h,pixel):
    def chunk(k,d):return struct.pack(">I",len(d))+k+d+struct.pack(">I",zlib.crc32(k+d)&0xffffffff)
    raw=b"".join(b"\0"+bytes(c for x in range(w) for c in pixel(x,y)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,6,0,0,0))+chunk(b"IDAT",zlib.compress(raw,9))+chunk(b"IEND",b"")
def assets():
    def tiles(x,y):
        tx,ty=x//32,y//32;u,v=x%32,y%32
        if ty==0 and tx==0:return (105+(v//8%2)*8,83,65,255)
        if ty==0 and tx==1:return (65+(u//8%2)*8,74,82,255)
        if ty==0 and tx==2:
            return (94,107,110,255) if u%16==0 or v%16==0 else (177,187,181,255)
        if ty==0 and tx==3:
            shade=113+((u*17+v*31)%13)-6
            return (shade,shade+1,shade+3,255)
        return (0,0,0,0)
    yield "Graphics/Tilesets/ImagoFloor.png",png(256,512,tiles)
    def skin(x,y):
        if x<64 and y<64:return (25,39,66,255)
        if x<64:return (29,44,72,255)
        if x<128 and y<64:return (170,192,220,255) if x%64 in (0,1,62,63) or y in (0,1,62,63) else (45,69,102,255)
        if x<96 and y<96:return (95,131,180,200)
        return (245,245,245,255)
    yield "Graphics/System/Window.png",png(128,128,skin)
    # Stock Spriteset_Map creates a shadow sprite even without vehicles.
    yield "Graphics/System/Shadow.png",png(32,32,lambda x,y:(0,0,0,0))
    yield "Graphics/System/Balloon.png",png(256,320,lambda x,y:(0,0,0,0))
    yield "Graphics/System/IconSet.png",png(384,384,lambda x,y:(0,0,0,0))
    colors={"Resident":(95,165,193),"Person":(167,108,172),"Door":(158,103,59),"DoorOpen":(96,66,43),
            "Book":(174,67,52),"Bed":(113,158,190),"Table":(143,105,70),"Computer":(86,144,112)}
    colors["ResidentDiagonal"]=colors["Resident"]
    for suffix in ("Crouch","Sit"):
        for prefix in ("Resident","ResidentDiagonal"):colors[prefix+suffix]=colors["Resident"]
    for name,rgb in colors.items():
        def pix(x,y):
            u,v=x%32,y%32
            if name.startswith("Resident") or name=="Person":
                # RGSS rows are down, left, right, up; columns are walking phases.
                row=y//32;phase=x//32
                diagonal="Diagonal" in name
                # Shortened silhouettes anchored at the same feet position.
                pose="crouch" if name.endswith("Crouch") else "sit" if name.endswith("Sit") else None
                if pose:
                    height=22 if pose=="crouch" else 18
                    if v<32-height:return (0,0,0,0)
                    v=int((v-(32-height))*32/height)
                    if pose=="sit" and v>=25 and 6<=u<26:return (42,51,72,255)
                if diagonal:
                    # Four rows: SW, SE, NW, NE; offset face and shoulder.
                    u+=2 if row in (0,2) else -2
                skin=(224,181,137,255);hair=(62,43,37,255);eye=(24,30,38,255)
                if 9<=u<23 and 3<=v<15:
                    if (row==3 if not diagonal else row in (2,3)) or v<6:return hair
                    if v in (9,10) and ((not diagonal and ((row==0 and u in (12,19)) or (row==1 and u==10) or (row==2 and u==21))) or (diagonal and ((row==0 and u==12) or (row==1 and u==19)))):return eye
                    if row==1 and u>=19 or row==2 and u<=12:return hair
                    return skin
                if 6<=u<26 and 15<=v<25:
                    # Collar/front vs back seam, side arm and shoulder.
                    if row==0 and 14<=u<=17 and v<20:return (235,230,205,255)
                    if row==3 and 15<=u<=16:return (44,87,112,255)
                    if row in (1,2) and (u<10 if row==1 else u>21):return skin
                    return (*rgb,255)
                stride=(0,2,0)[phase]
                if 10<=u<=14 and 25<=v<30+stride:return (42,51,72,255)
                if 18<=u<=22 and 25<=v<32-stride:return (42,51,72,255)
                # Small yellow directional chevron, part of the sprite itself.
                if diagonal:
                    # Corner marker independent of face, easily seen on TV.
                    corner=[(4,29),(27,29),(4,2),(27,2)][row]
                    if abs(x%32-corner[0])+abs(v-corner[1])<=2:return (255,213,80,255)
                    return (0,0,0,0)
                if row==0 and v==31 and 15<=u<=17:return (255,213,80,255)
                if row==1 and u==2 and 14<=v<=17:return (255,213,80,255)
                if row==2 and u==29 and 14<=v<=17:return (255,213,80,255)
                if row==3 and v==1 and 15<=u<=17:return (255,213,80,255)
            elif name=="Door":
                if 3<=u<29 and 0<=v<32:return (*rgb,255)
            elif name=="DoorOpen":
                if 3<=u<9 and 0<=v<32:return (*rgb,255)
            elif 4<=u<28 and 10<=v<29:return (*rgb,255)
            return (0,0,0,0)
        yield "Graphics/Characters/$Imago"+name+".png",png(96,128,pix)
    def lying(x,y):
        # 64px frame covers the fixed +x horizontal occupancy (two tiles).
        u,v=x%64,y%32
        if 3<=u<17 and 12<=v<25:return (42,51,72,255)
        if 17<=u<40 and 9<=v<26:return (95,165,193,255)
        if 40<=u<52 and 10<=v<25:return (224,181,137,255) if u<49 else (62,43,37,255)
        return (0,0,0,0)
    yield "Graphics/Characters/$ImagoResidentLie.png",png(192,128,lying)

def load_helper(project):
    path=project/"tools/planet_aeon_vxace.py"
    spec=importlib.util.spec_from_file_location("imago_vxace_local_helper",path)
    v=importlib.util.module_from_spec(spec);sys.modules[spec.name]=v;spec.loader.exec_module(v)
    return v
def build(project,output,*,acceptance=False,tv_pairing=False,input_trace=False,aim_controls=False):
    project=project.resolve(strict=True);output=output.resolve()
    if project==output or project in output.parents:raise ValueError("output must be outside donor")
    v=load_helper(project);source=project/"Data"
    data,count,entries=v.read_script_entries(source/"Scripts.rvdata2")
    names=[e.name for e in entries]
    first=names.index("Vocab");last=names.index("Scene_Gameover")
    required={"Scene_Map","Scene_MenuBase","Window_Command","Window_Base","Game_Player","DataManager","SceneManager"}
    if not required.issubset(names[first:last+1]):raise ValueError("incomplete stock script input")
    # Only stock sections through Scene_Gameover; do not include Planet AEon
    # custom Materials or Main. Re-encode script arrays without symbol links.
    scripts=[(e.script_id,e.name,zlib.decompress(e.compressed_source)) for e in entries[first:last+1] if e.compressed_source]
    mapping={}
    for room,events in EVENTS.items():
        for i,(id,*_) in enumerate(events,1):mapping[(ROOMS[room][0],i)]=id
    ruby_map="{"+",".join("[%d,%d]=>'%s'"%(k[0],k[1],id) for k,id in sorted(mapping.items()))+"}"
    script=b"\n".join((HERE/n).read_bytes() for n in ("context_client.rb","stock_context.rb","stock_map.rb"))
    script+=("\nIMAGO_EVENTS="+ruby_map+"\n").encode()
    if acceptance and tv_pairing:raise ValueError("separate acceptance and TV pairing builds")
    if acceptance:
        script+=b"\n"+(HERE/"stock_acceptance.rb").read_bytes()+b"\n"
    if aim_controls:
        script+=b"\n"+(HERE/"aim_controls.rb").read_bytes()+b"\n"
    if tv_pairing:
        script+=b"\n"+(HERE/"controller_lifecycle.rb").read_bytes()+b"\n"
    if input_trace:
        if not tv_pairing:raise ValueError("input tracing is lab-only and requires TV pairing")
        script+=b"\n"+(HERE/"input_trace.rb").read_bytes()+b"\n"
    if tv_pairing:
        script+=b"\n"+(HERE/"tv_pairing.rb").read_bytes()+b"\n"
    script+=b'''
DataManager.init
DataManager.setup_new_game
root=File.directory?("/Save") ? "/Save/ImagoContext" : "ImagoContext"
ImagoApartment.install(ImagoContextClient.new(root))
SceneManager.goto(Scene_Map)
SceneManager.scene.main while SceneManager.scene
'''
    scripts.append((99099999,"Imago Apartment",script))
    from probes.mailbox.probe import marshal_int,marshal_string
    packed=b"\x04\x08["+marshal_int(len(scripts))
    for sid,name,body in scripts:
        packed+=b"["+marshal_int(3)+b"i"+marshal_int(sid)+marshal_string(name.encode("utf-8"))+marshal_string(zlib.compress(body,9))
    template=v.read_rvdata2(source/"Map001.rvdata2")
    sysdata=v.read_rvdata2(source/"System.rvdata2")
    sysdata.update({"@start_map_id":1,"@start_x":OX+1,"@start_y":OY+2,"@edit_map_id":1,
                   "@party_members":[1],"@game_title":b"Imago Apartment","@opt_followers":False,
                   "@opt_use_midi":False,"@opt_transparent":False})
    for sound in sysdata["@sounds"]:sound["@name"]=b""
    for name in ("@boat","@ship","@airship"):
        sysdata[name]["@character_name"]=b"";sysdata[name]["@start_map_id"]=0
    actors=v.read_rvdata2(source/"Actors.rvdata2")
    actors[1].update({"@name":b"Resident","@character_name":b"$ImagoResident","@character_index":0,"@face_name":b""})
    tilesets=v.read_rvdata2(source/"Tilesets.rvdata2")
    t=copy.deepcopy(tilesets[3]);t.update({"@id":1,"@name":b"Imago","@tileset_names":[b"",b"",b"",b"",b"ImagoFloor",b"",b"",b"",b""]})
    flags=[15]*8192;flags[0]=16;flags[1536]=0;flags[1537]=15;flags[1538]=0;flags[1539]=0
    t["@flags"]={"__class__":"Table","__dump__":struct.pack("<5I",1,8192,1,1,8192)+struct.pack("<8192H",*flags)}
    def event(i,id,x,y,sprite,through):
        def page(name,sw=None,hidden=False):
            p=v.rpg_event_page([],character_name=b"" if hidden else ("$Imago"+name).encode(),
                 priority_type=0 if hidden else 1,trigger=0,self_switch_ch=sw)
            p["@through"]=through or hidden
            return p
        pages=[page(sprite)]
        if id.startswith("door."):pages.append(page("DoorOpen",b"A"))
        elif id=="book":pages.append(page("Book",b"A",True))
        return {"__class__":"RPG::Event","@id":i,"@name":id.encode(),"@x":x+OX,"@y":y+OY,"@pages":pages}
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);world=World(root/"world")
        try:
            world.commit("seed","operator",0,playable_apartment_operations(),role="operator")
            output_data={"System":sysdata,"Actors":actors,"Tilesets":[None,t]}
            infos=[]
            for room,(mid,w,h) in ROOMS.items():
                m=copy.deepcopy(template);floor=floor_cells(world,room)
                values=[0]*(WIDTH*HEIGHT*4)
                for y in range(HEIGHT):
                    for x in range(WIDTH):
                        values[x+y*WIDTH]={"bedroom":1536,"living":1538,"landing":1539}[room] if (x,y) in floor else 1537
                m.update({"@width":WIDTH,"@height":HEIGHT,"@tileset_id":1,"@display_name":room.title().encode(),
                    "@autoplay_bgm":False,"@autoplay_bgs":False,"@parallax_name":b"","@parallax_show":False,
                    "@encounter_list":[],"@scroll_type":0,"@disable_dashing":True,
                    "@data":{"__class__":"Table","__dump__":v.pack_table_values(WIDTH,HEIGHT,4,values)},
                    "@events":v.HashPairs([(i,event(i,*entry)) for i,entry in enumerate(EVENTS[room],1)])})
                output_data["Map%03d"%mid]=m
                infos.append((mid,{"__class__":"RPG::MapInfo","@name":room.title().encode(),"@order":mid,
                                  "@parent_id":0,"@expanded":False,"@scroll_x":272,"@scroll_y":208}))
            output_data["MapInfos"]=v.HashPairs(infos)
            with zipfile.ZipFile(output,"x",zipfile.ZIP_DEFLATED) as z:
                def write(name,body):
                    info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.external_attr=0o100644<<16
                    info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,body)
                write("Game.ini",b"[Game]\nLibrary=System\\RGSS301.dll\nScripts=Data\\Scripts.rvdata2\nTitle=Imago Apartment\nRTP=\n")
                write("Data/Scripts.rvdata2",packed)
                for name,obj in output_data.items():
                    path=root/(name+".rvdata2");v.write_rvdata2(path,obj);v.read_rvdata2(path)
                    write("Data/"+path.name,path.read_bytes())
                for name in ("Animations","Armors","Classes","CommonEvents","Enemies","Items","Skills","States","Troops","Weapons"):
                    write("Data/"+name+".rvdata2",(source/(name+".rvdata2")).read_bytes())
                for name,body in assets():write(name,body)
            # Round-trip script structure and package integrity, without running
            # or redistributing donor sources.
            check=root/"Scripts.rvdata2";check.write_bytes(packed)
            _,_,out=v.read_script_entries(check)
            if out[-1].name!="Imago Apartment" or any("Planet AEon" in e.name for e in out):raise ValueError("unexpected script set")
            with zipfile.ZipFile(output) as z:
                if z.testzip() is not None:raise ValueError("invalid archive")
            return {"sha256":hashlib.sha256(output.read_bytes()).hexdigest(),"stock_scripts":len(out)-1,
                "maps":list(ROOMS),"events":len(mapping),"donor_scripts_sha256":hashlib.sha256((source/"Scripts.rvdata2").read_bytes()).hexdigest()}
        finally:world.close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--project",required=True,type=Path);p.add_argument("--output",required=True,type=Path);p.add_argument("--tv-pairing",action="store_true");p.add_argument("--input-trace",action="store_true");p.add_argument("--aim-controls",action="store_true")
    a=p.parse_args();print(json.dumps(build(a.project,a.output,tv_pairing=a.tv_pairing,input_trace=a.input_trace,aim_controls=a.aim_controls),indent=2))
